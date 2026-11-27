;;; compiler.scm -- a small Scheme -> 6502 compiler for Atari 8-bit.
;;;
;;; Design notes:
;;;  * 8-bit arithmetic (modulo 256) and unsigned comparisons.
;;;  * Procedures are non-reentrant; non-tail recursion is rejected. All-tail
;;;    recursion cycles compile to argument staging plus JMP.
;;;  * Arguments are staged on the 6502 stack, then copied into per-procedure
;;;    zero-page parameter slots.
;;;  * First-class functions use 8-bit closure ids and a $0B00 table; lambdas
;;;    capture lexical values by value, with per-closure writeback.
;;;  * No raw-byte peephole optimizer. Correctness beats an unsafe optimization.
;;;  * Code is loaded at $2000. The entry trampoline jumps over procedure
;;;    bodies into the top-level executable forms.

(import (chicken base)
        (chicken bitwise)
        (chicken file)
        (chicken io)
        (chicken string)
        scheme)

;; ---------------------------------------------------------------------
;; Association lists
;; ---------------------------------------------------------------------

(define (alist-set! key value lst)
  (cond ((null? lst) (list (cons key value)))
        ((eq? (caar lst) key) (cons (cons key value) (cdr lst)))
        (else (cons (car lst) (alist-set! key value (cdr lst))))))

(define (alist-ref-default key lst default)
  (let ((entry (assoc key lst)))
    (if entry (cdr entry) default)))

;; ---------------------------------------------------------------------
;; Memory layout and assembler state
;; ---------------------------------------------------------------------

(define ORG #x2000)
(define CODE-LIMIT #x8000)   ; video memory starts at $8000
(define SCREEN-BASE #x8000)  ; default 24x40 text screen
(define SCREEN-LO #xCF)      ; runtime screen pointer low byte (always 0)
(define SCREEN-HI #xD0)      ; runtime screen high byte

;; Compiler temporaries live in the user zero-page area.
(define TEMP1 #x80)
(define TEMP2 #x81)
(define TEMP3 #x82)
(define TEMP4 #x83)
(define ZP-START #x84)
(define ZP-LIMIT #xCE)       ; $CF/$D0 = screen pointer; $D4-$FF = OS FP

(define PORTB #xD301)

;; First-class function runtime.
(define CLOSURE-BASE #x0B00) ; 256 entries x 16 bytes, $0B00-$1AFF
(define CLOSURE-BASE-HI #x0B)
(define CLOSURE-NEXT #xD1)   ; next dynamic closure id
(define CLOSURE-PTR-LO #xD2) ; current closure entry pointer
(define CLOSURE-PTR-HI #xD3)
(define ARG-BASE #x0AE0)     ; uniform 12-argument block
(define CALL-ID #x0AD0)
(define SAVED-CLO-LO #x0AEE)
(define SAVED-CLO-HI #x0AEF)
(define MAX-CLOSURE-ARGS 12)

(define lambda-defs '())
(define lambda-info '())          ; hidden name -> (user-arity capture-count)
(define lambda-counter 0)
(define first-class-used? #f)
(define user-procedure-ids '())   ; name -> static closure id
(define used-procedure-ids '())   ; subset actually used as values
(define user-procedure-order '())
(define funcall-procedures '())
(define current-captures '())

(define memory-model 'xl)

(define (bank-supported? model)
  (memq model '(xe 130xe rambo 320xe)))

(define (bank-limit model)
  (case model
    ((xe 130xe) 4)
    ((rambo 320xe) 16)
    (else 0)))

(define code (list))
(define code-len 0)
(define labels '())
(define fixups '())
(define abs-fixups '())
(define low-fixups '())
(define high-fixups '())
(define variables '())
(define zp-next ZP-START)
(define errors '())
(define label-counter 0)
(define procedures '())          ; name -> parameter-name list
(define procedure-params '())   ; name -> ((param . address) ...)
(define procedure-let-arena '()) ; name -> base address
(define procedure-let-size '())  ; name -> slot count
(define main-let-base 0)
(define main-let-size 0)
(define let-base 0)
(define let-next ZP-START)
(define let-limit ZP-START)
(define env-stack '())
(define current-procedure #f)
(define const-fold-count 0)

;; ---------------------------------------------------------------------
;; Diagnostics and byte emission
;; ---------------------------------------------------------------------

(define (fail msg)
  (set! errors (cons msg errors)))

(define (check-byte! value context)
  (unless (and (integer? value) (>= value 0) (<= value 255))
    (fail (string-append context ": byte out of range: "
                         (number->string value))))
  value)

(define (check-word! value context)
  (unless (and (integer? value) (>= value 0) (<= value 65535))
    (fail (string-append context ": word out of range: "
                         (number->string value))))
  value)

(define (check-symbol! value context)
  (unless (symbol? value)
    (fail (string-append context ": expected a symbol")))
  value)

(define (reserved-label? name)
  (and (symbol? name)
       (let ((s (symbol->string name)))
         (and (>= (string-length s) 2)
              (char=? (string-ref s 0) #\%)
              (char=? (string-ref s 1) #\%)))))

(define (emit! byte)
  (check-byte! byte "emit!")
  (set! code (cons byte code))
  (set! code-len (+ code-len 1)))

(define (emit2! value)
  (check-word! value "emit2!")
  (emit! (bitwise-and value #xFF))
  (emit! (arithmetic-shift value -8)))

(define (here) code-len)

(define (define-label! name)
  (if (assoc name labels)
      (fail (string-append "duplicate label: " (symbol->string name)))
      (set! labels (alist-set! name (here) labels))))

(define (emit-jump! opcode label)
  (emit! opcode)
  (set! fixups (cons (cons label (here)) fixups))
  (emit! 0))

(define (emit-abs-jump! opcode label)
  (emit! opcode)
  (set! abs-fixups (cons (cons label (here)) abs-fixups))
  (emit2! 0))

(define (jmp! label) (emit-abs-jump! #x4C label))
(define (jsr! label) (emit-abs-jump! #x20 label))

(define (long-branch! opposite-opcode label)
  (let ((skip (fresh-label "brskip")))
    (emit-jump! opposite-opcode skip)
    (emit-abs-jump! #x4C label)
    (define-label! skip)))

(define (bne! label) (long-branch! #xF0 label))
(define (beq! label) (long-branch! #xD0 label))
(define (bcc! label) (long-branch! #xB0 label))
(define (bcs! label) (long-branch! #x90 label))

(define (fresh-label prefix)
  (set! label-counter (+ label-counter 1))
  (string->symbol (string-append "%%" prefix (number->string label-counter))))

;; ---------------------------------------------------------------------
;; Fixups and output vector
;; ---------------------------------------------------------------------

(define code-vec #f)

(define (code-vector)
  (if code-vec code-vec
      (begin
        (set! code-vec (list->vector (reverse code)))
        code-vec)))

(define (resolve-relative-fixups!)
  (for-each
   (lambda (f)
     (let* ((name (car f))
            (lo-position (cdr f))
            (target (alist-ref-default name labels #f)))
       (if target
           (let ((rel (- target (+ lo-position 1))))
             (unless (and (>= rel -128) (<= rel 127))
               (fail (string-append "branch out of range: "
                                    (symbol->string name))))
             (vector-set! (code-vector) lo-position (bitwise-and rel #xFF)))
           (fail (string-append "unknown label: "
                                (symbol->string name))))))
   fixups))

(define (resolve-absolute-fixups!)
  (for-each
   (lambda (f)
     (let* ((name (car f))
            (pos (cdr f))
            (target-offset (alist-ref-default name labels #f)))
       (if target-offset
           (let ((addr (+ ORG target-offset)))
             (vector-set! (code-vector) pos (bitwise-and addr #xFF))
             (vector-set! (code-vector) (+ pos 1)
                          (arithmetic-shift addr -8)))
           (fail (string-append "unknown absolute label: "
                                (symbol->string name))))))
   abs-fixups))

;; ---------------------------------------------------------------------
;; Variables, parameters, and zero page
;; ---------------------------------------------------------------------

(define (allocate-variable! name)
  (let ((existing (alist-ref-default name variables #f)))
    (if existing
        existing
        (if (> zp-next ZP-LIMIT)
            (begin
              (fail (string-append "zero page exhausted at: "
                                   (symbol->string name)))
              #f)
            (let ((addr zp-next))
              (set! zp-next (+ zp-next 1))
              (set! variables (alist-set! name addr variables))
              addr)))))

(define (param-address proc param)
  (alist-ref-default param
                     (alist-ref-default proc procedure-params '())
                     #f))

(define (variable-address name)
  (let loop ((frames env-stack))
    (if (null? frames)
        (alist-ref-default name variables #f)
        (let ((entry (assoc name (car frames))))
          (if entry (cdr entry) (loop (cdr frames)))))))

;; ---------------------------------------------------------------------
;; 6502 instruction helpers
;; ---------------------------------------------------------------------

(define (lda-imm! n)  (emit! #xA9) (emit! (check-byte! n "lda-imm!")))
(define (lda-zp! a)   (emit! #xA5) (emit! a))
(define (sta-zp! a)   (emit! #x85) (emit! a))
(define (lda-abs! a)  (emit! #xAD) (emit2! a))
(define (sta-abs! a)  (emit! #x8D) (emit2! a))
(define (pha!)        (emit! #x48))
(define (pla!)        (emit! #x68))
(define (tax!)        (emit! #xAA))
(define (tay!)        (emit! #xA8))
(define (txa!)        (emit! #x8A))
(define (rts!)        (emit! #x60))
(define (php!)        (emit! #x08))
(define (plp!)        (emit! #x28))
(define (rti!)        (emit! #x40))
(define (sei!)        (emit! #x78))
(define (cli!)        (emit! #x58))
(define (tya!)        (emit! #x98))
(define (brk!)        (emit! #x00))
(define (clc!)        (emit! #x18))
(define (sec!)        (emit! #x38))
(define (adc-zp! a)   (emit! #x65) (emit! a))
(define (sbc-zp! a)   (emit! #xE5) (emit! a))
(define (cmp-zp! a)   (emit! #xC5) (emit! a))
(define (cmp-imm! n)  (emit! #xC9) (emit! (check-byte! n "cmp-imm!")))
(define (and-zp! a)   (emit! #x25) (emit! a))
(define (and-imm! n)  (emit! #x29) (emit! (check-byte! n "and-imm!")))
(define (ora-zp! a)   (emit! #x05) (emit! a))
(define (ora-imm! n)  (emit! #x09) (emit! (check-byte! n "ora-imm!")))
(define (adc-imm! n)  (emit! #x69) (emit! (check-byte! n "adc-imm!")))
(define (sbc-imm! n)  (emit! #xE9) (emit! (check-byte! n "sbc-imm!")))
(define (ldy-imm! n)  (emit! #xA0) (emit! (check-byte! n "ldy-imm!")))
(define (asl-zp! a)   (emit! #x06) (emit! a))
(define (asl-a!)      (emit! #x0A))
(define (lsr-zp! a)   (emit! #x46) (emit! a))
(define (lsr-a!)      (emit! #x4A))
(define (lda-ind-y! zp) (emit! #xB1) (emit! zp))
(define (sta-ind-y! zp) (emit! #x91) (emit! zp))
(define (rol-zp! a)   (emit! #x26) (emit! a))
(define (inc-zp! a)   (emit! #xE6) (emit! a))
(define (dec-zp! a)   (emit! #xC6) (emit! a))

;; ---------------------------------------------------------------------
;; Arithmetic helpers
;; ---------------------------------------------------------------------

(define (emit-multiply!)
  (lda-imm! 0)
  (sta-zp! TEMP3)
  (lda-imm! 8)
  (sta-zp! TEMP4)
  (let ((loop (fresh-label "mul"))
        (skip (fresh-label "mulskip")))
    (define-label! loop)
    (lda-zp! TEMP2)
    (and-imm! 1)
    (beq! skip)
    (clc!)
    (lda-zp! TEMP3)
    (adc-zp! TEMP1)
    (sta-zp! TEMP3)
    (define-label! skip)
    (asl-zp! TEMP1)
    (lsr-zp! TEMP2)
    (dec-zp! TEMP4)
    (lda-zp! TEMP4)
    (bne! loop)
    (lda-zp! TEMP3)))

(define (boolean-result! branch-op done)
  (let ((set-one (fresh-label "boolone")))
    (branch-op set-one)
    (lda-imm! 0)
    (jmp! done)
    (define-label! set-one)
    (lda-imm! 1)
    (define-label! done)))

(define (emit-divmod! want-quotient)
  (let ((loop (fresh-label "div"))
        (done (fresh-label "divdone")))
    ;; Initialise before the zero check so division by zero is deterministic.
    (lda-imm! 0)
    (sta-zp! TEMP3)
    (lda-zp! TEMP2)
    (beq! done)
    (define-label! loop)
    (lda-zp! TEMP1)
    (cmp-zp! TEMP2)
    (bcc! done)
    (sec!)
    (lda-zp! TEMP1)
    (sbc-zp! TEMP2)
    (sta-zp! TEMP1)
    (inc-zp! TEMP3)
    (jmp! loop)
    (define-label! done)
    (lda-zp! (if want-quotient TEMP3 TEMP1))))

;; ---------------------------------------------------------------------
;; Constant folding: 8-bit modulo-256 semantics, matching runtime.
;; ---------------------------------------------------------------------

(define (const-folded?! expr)
  (let ((op (car expr))
        (args (cdr expr)))
    (if (and (= (length args) 2)
             (integer? (car args))
             (integer? (cadr args)))
        (let ((a (bitwise-and (car args) #xFF))
              (b (bitwise-and (cadr args) #xFF))
              (value #f)
              (ok #t))
          (case op
            ((+)  (set! value (bitwise-and (+ a b) #xFF)))
            ((-)  (set! value (bitwise-and (- a b) #xFF)))
            ((*)  (set! value (bitwise-and (* a b) #xFF)))
            ((=)  (set! value (if (= a b) 1 0)))
            ((<)  (set! value (if (< a b) 1 0)))
            ((>)  (set! value (if (> a b) 1 0)))
            ((band) (set! value (bitwise-and a b)))
            ((bor)  (set! value (bitwise-ior a b)))
            (else (set! ok #f)))
          (if ok
              (begin
                (set! const-fold-count (+ const-fold-count 1))
                (lda-imm! value)
                #t)
              #f))
        #f)))

(define (emit-label-byte! label high?)
  (emit! #xA9)
  (if high?
      (set! high-fixups (cons (cons label (here)) high-fixups))
      (set! low-fixups (cons (cons label (here)) low-fixups)))
  (emit! 0))

(define (resolve-byte-fixups!)
  (for-each
   (lambda (f)
     (let ((target (alist-ref-default (car f) labels #f)))
       (if target
           (vector-set! (code-vector) (cdr f)
                        (bitwise-and (+ ORG target) #xFF))
           (fail (string-append "unknown label: "
                                (symbol->string (car f)))))))
   low-fixups)
  (for-each
   (lambda (f)
     (let ((target (alist-ref-default (car f) labels #f)))
       (if target
           (vector-set! (code-vector) (cdr f)
                        (arithmetic-shift (+ ORG target) -8))
           (fail (string-append "unknown label: "
                                (symbol->string (car f)))))))
   high-fixups))

;; ---------------------------------------------------------------------
;; Expression compiler: result in A
;; ---------------------------------------------------------------------

(define (expression-form? form)
  (and (pair? form)
       (memq (car form)
             '(+ - * = < > band bor or quotient modulo remainder
               if begin let call funcall make-closure
               peek abyte mem-read))))

(define (compile-value expr)
  (if (or (integer? expr) (symbol? expr) (expression-form? expr))
      (compile-expr expr)
      (begin
        (compile-stmt expr)
        (lda-imm! 0))))

(define (compile-body-value body)
  (cond ((null? body) (lda-imm! 0))
        ((null? (cdr body))
         (compile-value (car body)))
        (else
         (for-each compile-stmt (reverse (cdr (reverse body))))
         (compile-value (car (reverse body))))))

(define (emit-call! stmt)
  (let* ((name (cadr stmt))
         (params (alist-ref-default name procedures #f))
         (args (cddr stmt)))
    (unless params
      (fail (string-append "unknown procedure: " (symbol->string name))))
    (when (and params (not (= (length params) (length args))))
      (fail (string-append "argument count mismatch for "
                           (symbol->string name))))
    ;; Stage every argument on the stack before writing any parameter slot.
    (for-each (lambda (arg) (compile-expr arg) (pha!)) args)
    (for-each
     (lambda (param)
       (let ((addr (param-address name param)))
         (if addr
             (begin (pla!) (sta-zp! addr))
             (fail (string-append "unknown parameter: "
                                  (symbol->string param))))))
     (reverse params))
    (emit-abs-jump! #x20 name)))

(define (emit-tail-call! stmt)
  (let* ((name (cadr stmt))
         (params (alist-ref-default name procedures #f))
         (args (cddr stmt)))
    (unless params
      (fail (string-append "unknown procedure: " (symbol->string name))))
    (for-each (lambda (arg) (compile-expr arg) (pha!)) args)
    (for-each
     (lambda (param)
       (let ((addr (param-address name param)))
         (if addr
             (begin (pla!) (sta-zp! addr))
             (fail (string-append "unknown parameter: "
                                  (symbol->string param))))))
     (reverse params))
    (jmp! name)))

(define (compile-let bindings body value?)
  ;; Initialisers are evaluated in the outer environment and staged on the
  ;; 6502 stack. Only then are the frame slots allocated, so a let inside an
  ;; initialiser cannot overlap the new frame. Slots are reused after the
  ;; body because let-next is restored.
  (let* ((saved-next let-next)
         (frame '())
         (next let-next))
    (for-each
     (lambda (binding)
       (compile-expr (cadr binding))
       (pha!))
     bindings)
    (for-each
     (lambda (binding)
       (check-symbol! (car binding) "let binding")
       (when (>= next let-limit)
         (fail (string-append "let arena exhausted at: "
                              (symbol->string (car binding)))))
       (set! frame (cons (cons (car binding) next) frame))
       (set! next (+ next 1)))
     bindings)
    (for-each
     (lambda (binding)
       (pla!)
       (sta-zp! (alist-ref-default (car binding) frame #f)))
     (reverse bindings))
    (set! let-next next)
    (set! env-stack (cons frame env-stack))
    (if value?
        (compile-body-value body)
        (for-each compile-stmt body))
    (set! env-stack (cdr env-stack))
    (set! let-next saved-next)))

(define (compile-bank! expr base?)
  ;; Direct switching is only safe while the currently executing code is in
  ;; base memory. Bank-library routines are emitted first for this reason.
  (when (and (not base?)
             (>= (+ ORG (here) 24) #x4000))
    (fail "direct bank! above $4000 is unsafe; use bank-read/write/fill"))
  (case memory-model
    ((xl atari800)
     ;; 64 KB has no extended bank. Evaluate the argument (for side effects)
     ;; and leave PORTB/base memory unchanged.
     (if base?
         #t
         (compile-expr expr)))
    ((xe 130xe)
     (if base?
         (begin
           (lda-abs! PORTB)
           (and-imm! #xC3)
           (ora-imm! #x30)
           (sta-abs! PORTB))
         (begin
           (compile-expr expr)
           (and-imm! #x03)
           (asl-a!) (asl-a!)
           (sta-zp! TEMP2)
           (lda-abs! PORTB)
           (and-imm! #xC3)
           (ora-zp! TEMP2)
           (sta-abs! PORTB))))
    ((rambo)
     (if base?
         (begin
           (lda-abs! PORTB)
           (and-imm! #x83)
           (ora-imm! #x10)
           (sta-abs! PORTB))
         (begin
           (compile-expr expr)
           (and-imm! #x0F)
           (sta-zp! TEMP1)
           (lda-zp! TEMP1)
           (and-imm! #x03)
           (asl-a!) (asl-a!)
           (sta-zp! TEMP2)
           (lda-zp! TEMP1)
           (and-imm! #x0C)
           (asl-a!) (asl-a!) (asl-a!)
           (ora-zp! TEMP2)
           (sta-zp! TEMP2)
           (lda-abs! PORTB)
           (and-imm! #x83)
           (ora-zp! TEMP2)
           (sta-abs! PORTB))))
    ((320xe)
     (if base?
         (begin
           (lda-abs! PORTB)
           (and-imm! #x03)
           (ora-imm! #x30)
           (sta-abs! PORTB))
         (begin
           (compile-expr expr)
           (and-imm! #x0F)
           (sta-zp! TEMP1)
           (lda-zp! TEMP1)
           (and-imm! #x03)
           (asl-a!) (asl-a!)
           (sta-zp! TEMP2)
           (lda-zp! TEMP1)
           (and-imm! #x0C)
           (asl-a!) (asl-a!) (asl-a!) (asl-a!)
           (ora-zp! TEMP2)
           (sta-zp! TEMP2)
           (lda-abs! PORTB)
           (and-imm! #x03)
           (ora-zp! TEMP2)
           (sta-abs! PORTB))))
    (else (fail "unknown memory model"))))

(define (compile-screen! row col code)
  (if (and (integer? row) (integer? col))
      (if (and (< row 24) (< col 40))
          (let ((offset (+ (* row 40) col)))
            (if (< offset 256)
                ;; Low page: screen pointer at $CF/$D0 is low=0, high=page.
                (begin
                  (compile-expr code)
                  (ldy-imm! offset)
                  (emit! #x91) (emit! SCREEN-LO))
                ;; Crossing a page: build a temporary pointer after evaluating
                ;; the value so expression temporaries cannot clobber it.
                (let ((page (arithmetic-shift offset -8))
                      (low (bitwise-and offset #xFF)))
                  (compile-expr code) (pha!)
                  (lda-zp! SCREEN-HI) (clc!) (adc-imm! page)
                  (sta-zp! TEMP4)
                  (lda-imm! 0) (sta-zp! TEMP3)
                  (pla!) (ldy-imm! low)
                  (emit! #x91) (emit! TEMP3))))
          ;; Constant but clipped: preserve evaluation side effects, no store.
          (compile-expr code))
      (compile-screen-runtime! row col code)))

(define (compile-screen-runtime! row col code)
  (let ((invalid (fresh-label "scrinvalid"))
        (done (fresh-label "scrdone")))
    (compile-expr code) (pha!)
    (compile-expr col)  (pha!)
    (compile-expr row)  (sta-zp! TEMP1)
    (pla!) (tax!)                          ; column safely off the stack
    ;; Runtime clip: invalid coordinates are ignored, never written.
    (lda-zp! TEMP1) (cmp-imm! 24) (bcs! invalid)
    (txa!) (cmp-imm! 40) (bcs! invalid)
    ;; address = $4000 + row*40 + col
    (lda-zp! TEMP1)
    (asl-a!) (asl-a!)
    (clc!) (adc-zp! TEMP1)                 ; A = row * 5 (0..115)
    (sta-zp! TEMP3)
    (lda-imm! 0) (sta-zp! TEMP4)
    (asl-zp! TEMP3) (rol-zp! TEMP4)
    (asl-zp! TEMP3) (rol-zp! TEMP4)
    (asl-zp! TEMP3) (rol-zp! TEMP4)        ; row * 40
    (clc!) (txa!) (adc-zp! TEMP3) (sta-zp! TEMP3)
    (lda-zp! TEMP4) (adc-imm! 0) (sta-zp! TEMP4)
    (clc!) (lda-zp! TEMP4) (adc-zp! SCREEN-HI) (sta-zp! TEMP4)
    (pla!)
    (ldy-imm! 0)
    (emit! #x91) (emit! TEMP3)
    (jmp! done)
    (define-label! invalid)
    (pla!)                                 ; discard the code value
    (define-label! done)))

(define (emit-equal-result!)
  (boolean-result! beq! (fresh-label "bool")))

(define (emit-less-result!)
  (let ((yes (fresh-label "lt"))
        (done (fresh-label "ltdone")))
    (bcc! yes)
    (lda-imm! 0) (jmp! done)
    (define-label! yes) (lda-imm! 1)
    (define-label! done)))

(define (emit-greater-result!)
  (let ((no (fresh-label "gtno"))
        (done (fresh-label "gtdone")))
    (beq! no) (bcc! no)
    (lda-imm! 1) (jmp! done)
    (define-label! no) (lda-imm! 0)
    (define-label! done)))

(define (power-of-two? n)
  (and (> n 0) (zero? (bitwise-and n (- n 1)))))

(define (setup-closure-pointer!)
  ;; A = closure id; leave entry pointer in $D2/$D3.
  (sta-abs! CALL-ID)
  (asl-a!) (asl-a!) (asl-a!) (asl-a!)
  (sta-zp! CLOSURE-PTR-LO)
  (lda-abs! CALL-ID)
  (lsr-a!) (lsr-a!) (lsr-a!) (lsr-a!)
  (clc!) (adc-imm! CLOSURE-BASE-HI)
  (sta-zp! CLOSURE-PTR-HI))

(define (load-closure-code!)
  (ldy-imm! 0)
  (lda-ind-y! CLOSURE-PTR-LO)
  (sta-zp! TEMP1)
  (ldy-imm! 1)
  (lda-ind-y! CLOSURE-PTR-LO)
  (sta-zp! TEMP2))

(define (compile-make-closure! expr)
  (let* ((hidden (cadr expr))
         (captures (cddr expr))
         (info (assoc hidden lambda-info)))
    (unless info (fail "unknown lambda closure"))
    (for-each (lambda (c) (compile-expr c) (pha!)) captures)
    (lda-zp! CLOSURE-PTR-LO) (sta-abs! SAVED-CLO-LO)
    (lda-zp! CLOSURE-PTR-HI) (sta-abs! SAVED-CLO-HI)
    (lda-zp! CLOSURE-NEXT)
    (sta-abs! CALL-ID)
    (inc-zp! CLOSURE-NEXT)
    (lda-abs! CALL-ID)
    (setup-closure-pointer!)
    (emit-label-byte! hidden #f)
    (ldy-imm! 0) (sta-ind-y! CLOSURE-PTR-LO)
    (emit-label-byte! hidden #t)
    (ldy-imm! 1) (sta-ind-y! CLOSURE-PTR-LO)
    (lda-imm! (car (cdr info)))
    (ldy-imm! 2) (sta-ind-y! CLOSURE-PTR-LO)
    (lda-imm! (cdr (cdr info)))
    (ldy-imm! 3) (sta-ind-y! CLOSURE-PTR-LO)
    (let loop ((i (- (length captures) 1)))
      (when (>= i 0)
        (pla!)
        (ldy-imm! (+ 4 i))
        (sta-ind-y! CLOSURE-PTR-LO)
        (loop (- i 1))))
    (lda-abs! SAVED-CLO-HI) (sta-zp! CLOSURE-PTR-HI)
    (lda-abs! SAVED-CLO-LO) (sta-zp! CLOSURE-PTR-LO)
    (lda-abs! CALL-ID)))

(define (compile-funcall! expr tail?)
  (let ((fn (cadr expr))
        (args (cddr expr)))
    (compile-expr fn) (pha!)
    (for-each (lambda (a) (compile-expr a) (pha!)) args)
    (let loop ((i (- (length args) 1)))
      (when (>= i 0)
        (pla!)
        (sta-abs! (+ ARG-BASE i))
        (loop (- i 1))))
    (pla!)
    (sta-abs! CALL-ID)
    (unless tail?
      (lda-zp! CLOSURE-PTR-LO) (sta-abs! SAVED-CLO-LO)
      (lda-zp! CLOSURE-PTR-HI) (sta-abs! SAVED-CLO-HI))
    (lda-abs! CALL-ID)
    (setup-closure-pointer!)
    (load-closure-code!)
    (if tail?
        (begin (emit! #x6C) (emit! TEMP1) (emit! 0))
        (begin
          (emit-abs-jump! #x20 '%%call-closure)
          (sta-zp! TEMP4)
          (lda-abs! SAVED-CLO-HI) (sta-zp! CLOSURE-PTR-HI)
          (lda-abs! SAVED-CLO-LO) (sta-zp! CLOSURE-PTR-LO)
          (lda-zp! TEMP4)))))

(define (compile-multiply-constant expr n)
  (cond ((zero? n)
         (compile-expr expr)
         (lda-imm! 0))
        ((= n 1) (compile-expr expr))
        (else
         (compile-expr expr)
         (let loop ((v n))
           (when (> v 1)
             (asl-a!)
             (loop (quotient v 2)))))))

(define (compile-expr expr)
  (cond
   ((integer? expr) (lda-imm! expr))
   ((symbol? expr)
    (let ((addr (variable-address expr)))
      (if addr
          (lda-zp! addr)
          (let ((id (assoc expr used-procedure-ids)))
            (if (and first-class-used? id)
                (lda-imm! (cdr id))
                (fail (string-append "unknown variable: "
                                     (symbol->string expr))))))))
   ((pair? expr)
    (let ((op (car expr)))
      (unless (const-folded?! expr)
        (case op
          ((+)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((integer? b)
                    (if (zero? b)
                        (compile-expr a)
                        (begin (compile-expr a) (clc!) (adc-imm! b))))
                   ((integer? a)
                    (if (zero? a)
                        (compile-expr b)
                        (begin (compile-expr b) (clc!) (adc-imm! a))))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (clc!) (adc-zp! TEMP2)))))
          ((-)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((and (integer? b) (zero? b))
                    (compile-expr a))
                   ((integer? b)
                    (compile-expr a) (sec!) (sbc-imm! b))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (sec!) (sbc-zp! TEMP2)))))
          ((=)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((integer? b)
                    (compile-expr a) (cmp-imm! b))
                   ((integer? a)
                    (compile-expr b) (cmp-imm! a))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (cmp-zp! TEMP2)))
             (emit-equal-result!)))
          ((<)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((integer? b)
                    (compile-expr a) (cmp-imm! b)
                    (emit-less-result!))
                   ((integer? a)
                    (compile-expr b) (cmp-imm! a)
                    (emit-greater-result!))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (cmp-zp! TEMP2)
                    (emit-less-result!)))))
          ((>)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((integer? b)
                    (compile-expr a) (cmp-imm! b)
                    (emit-greater-result!))
                   ((integer? a)
                    (compile-expr b) (cmp-imm! a)
                    (emit-less-result!))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (cmp-zp! TEMP2)
                    (emit-greater-result!)))))
          ((*)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((and (integer? b)
                         (or (zero? b) (= b 1) (power-of-two? b)))
                    (compile-multiply-constant a b))
                   ((and (integer? a)
                         (or (zero? a) (= a 1) (power-of-two? a)))
                    (compile-multiply-constant b a))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (sta-zp! TEMP1)
                    (emit-multiply!)))))
          ((call) (emit-call! expr))
          ((funcall) (compile-funcall! expr #f))
          ((make-closure) (compile-make-closure! expr))
          ((mem-read)
           (compile-expr (cadr expr)) (pha!)
           (compile-expr (caddr expr)) (sta-zp! TEMP3)
           (pla!) (sta-zp! TEMP4)
           (ldy-imm! 0)
           (lda-ind-y! TEMP3))
          ((peek)
           (let ((addr (cadr expr)))
             (if (integer? addr) (lda-abs! addr)
                 (fail "peek needs a literal address"))))
          ((peek-page)
           ;; (peek-page page off): read $4000 + page*256 + off, 0<=page<64.
           (compile-expr (cadr expr)) (pha!)
           (compile-expr (caddr expr)) (sta-zp! TEMP3)
           (pla!) (clc!) (adc-imm! 64) (sta-zp! TEMP4)
           (ldy-imm! 0)
           (emit! #xB1) (emit! TEMP3))
          ((abyte)
           (let ((base (cadr expr))
                 (idx (caddr expr)))
             (if (integer? idx)
                 (lda-abs! (bitwise-and (+ base idx) #xFFFF))
                 (begin
                   (compile-expr idx)
                   (tax!)
                   (emit! #xBD) (emit2! base)))))
          ((if)
           (let ((else-label (fresh-label "expr-else"))
                 (done-label (fresh-label "expr-done")))
             (compile-expr (cadr expr))
             (beq! else-label)
             (compile-value (caddr expr))
             (jmp! done-label)
             (define-label! else-label)
             (if (pair? (cdddr expr))
                 (compile-value (cadddr expr))
                 (lda-imm! 0))
             (define-label! done-label)))
          ((begin) (compile-body-value (cdr expr)))
          ((let)
           (compile-let (cadr expr) (cddr expr) #t))
          ((or)
           (if (null? (cdr expr))
               (lda-imm! 0)
               (let ((done (fresh-label "ordone")))
                 (compile-expr (cadr expr)) (sta-zp! TEMP1)
                 (for-each
                  (lambda (e)
                    (lda-zp! TEMP1) (bne! done)
                    (compile-expr e) (sta-zp! TEMP1))
                  (cddr expr))
                 (define-label! done)
                 (lda-zp! TEMP1))))
          ((quotient modulo remainder)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((and (integer? b) (zero? b))
                    (compile-expr a)
                    (when (eq? op 'quotient) (lda-imm! 0)))
                   ((and (integer? b) (power-of-two? b))
                    (compile-expr a)
                    (if (eq? op 'quotient)
                        (let loop ((v b))
                          (when (> v 1)
                            (lsr-a!)
                            (loop (quotient v 2))))
                        (and-imm! (- b 1))))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (sta-zp! TEMP1)
                    (emit-divmod! (eq? op 'quotient))))))
          ((band)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((integer? b)
                    (cond ((= b 255) (compile-expr a))
                          ((zero? b) (compile-expr a) (lda-imm! 0))
                          (else (compile-expr a) (and-imm! b))))
                   ((integer? a)
                    (cond ((= a 255) (compile-expr b))
                          ((zero? a) (compile-expr b) (lda-imm! 0))
                          (else (compile-expr b) (and-imm! a))))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (and-zp! TEMP2)))))
          ((bor)
           (let ((a (cadr expr)) (b (caddr expr)))
             (cond ((integer? b)
                    (cond ((zero? b) (compile-expr a))
                          ((= b 255) (compile-expr a) (lda-imm! 255))
                          (else (compile-expr a) (ora-imm! b))))
                   ((integer? a)
                    (cond ((zero? a) (compile-expr b))
                          ((= a 255) (compile-expr b) (lda-imm! 255))
                          (else (compile-expr b) (ora-imm! a))))
                   (else
                    (compile-expr a) (pha!)
                    (compile-expr b) (sta-zp! TEMP2)
                    (pla!) (ora-zp! TEMP2)))))
          (else
           (fail (string-append "unknown operator: "
                                (symbol->string op))))))))
   (else (fail "bad expression"))))

;; ---------------------------------------------------------------------
;; Statement compiler
;; ---------------------------------------------------------------------

(define (compile-stmt stmt)
  (cond
   ((integer? stmt) (lda-imm! stmt))
   ((symbol? stmt) (compile-expr stmt))
   ((not (pair? stmt)) (fail "bad statement"))
   (else
    (let ((op (car stmt)))
      (case op
        ((let) (compile-let (cadr stmt) (cddr stmt) #f))
        ((define)
         (if (pair? (cadr stmt))
             (fail "procedure definitions are only supported at top level")
             (let* ((name (cadr stmt))
                    (addr (or (variable-address name)
                              (allocate-variable! name))))
               (if addr
                   (begin (compile-expr (caddr stmt)) (sta-zp! addr))))))
        ((set!)
         (let ((addr (variable-address (cadr stmt))))
           (if addr
               (begin (compile-expr (caddr stmt)) (sta-zp! addr))
               (fail (string-append "set! unknown variable: "
                                    (symbol->string (cadr stmt)))))))
        ((begin) (for-each compile-stmt (cdr stmt)))
        ((if)
         (let ((else-label (fresh-label "else"))
               (done-label (fresh-label "ifdone")))
           (compile-expr (cadr stmt))
           (beq! else-label)
           (compile-stmt (caddr stmt))
           (if (pair? (cdddr stmt))
               (begin (jmp! done-label)
                      (define-label! else-label)
                      (compile-stmt (cadddr stmt)))
               (define-label! else-label))
           (define-label! done-label)))
        ((while)
         (let ((top (fresh-label "while"))
               (done (fresh-label "whiledone")))
           (define-label! top)
           (compile-expr (cadr stmt))
           (beq! done)
           (for-each compile-stmt (cddr stmt))
           (jmp! top)
           (define-label! done)))
        ((screen-page!)
         (compile-expr (cadr stmt)) (sta-zp! SCREEN-HI)
         (lda-imm! 0) (sta-zp! SCREEN-LO))
        ((php) (php!))
        ((plp) (plp!))
        ((rti) (rti!))
        ((pha) (pha!))
        ((pla) (pla!))
        ((tax) (tax!))
        ((tay) (tay!))
        ((txa) (txa!))
        ((tya) (tya!))
        ((sei) (sei!))
        ((cli) (cli!))
        ((brk) (brk!))
        ((dli!)
         (let ((name (cadr stmt)))
           (emit-label-byte! name #f)
           (sta-abs! 512)
           (emit-label-byte! name #t)
           (sta-abs! 513)))
        ((bank!) (compile-bank! (cadr stmt) #f))
        ((bank-base!) (compile-bank! #f #t))
        ((mem-write)
         ;; (mem-write page offset value): write page*256 + offset.
         (compile-expr (cadr stmt)) (pha!)
         (compile-expr (caddr stmt)) (pha!)
         (compile-expr (cadddr stmt)) (pha!)
         (pla!) (sta-zp! TEMP1)
         (pla!) (sta-zp! TEMP3)
         (pla!) (sta-zp! TEMP4)
         (lda-zp! TEMP1)
         (ldy-imm! 0)
         (sta-ind-y! TEMP3))
        ((poke-page)
         ;; (poke-page page off value): write $4000 + page*256 + off.
         (compile-expr (cadddr stmt)) (pha!)
         (compile-expr (cadr stmt)) (pha!)
         (compile-expr (caddr stmt)) (sta-zp! TEMP3)
         (pla!) (clc!) (adc-imm! 64) (sta-zp! TEMP4)
         (pla!) (ldy-imm! 0)
         (emit! #x91) (emit! TEMP3))
        ((poke)
         (let ((addr (cadr stmt)))
           (if (integer? addr)
               (begin (compile-expr (caddr stmt)) (sta-abs! addr))
               (fail "poke needs a literal address"))))
        ((screen!) (compile-screen! (cadr stmt) (caddr stmt) (cadddr stmt)))
        ((aset!)
         (let ((base (cadr stmt))
               (idx (caddr stmt))
               (value (cadddr stmt)))
           (if (integer? idx)
               (begin
                 (compile-expr value)
                 (sta-abs! (bitwise-and (+ base idx) #xFFFF)))
               (begin
                 (compile-expr value) (pha!)
                 (compile-expr idx) (tax!)
                 (pla!)
                 (emit! #x9D) (emit2! base)))))
        ((return)
         (let ((e (cadr stmt)))
           (cond ((and current-procedure
                       (pair? e) (eq? (car e) 'call))
                  (emit-tail-call! e))
                 ((and current-procedure first-class-used?
                       (pair? e) (eq? (car e) 'funcall))
                  (compile-funcall! e #t))
                 (else
                  (compile-expr e)
                  (emit-capture-writeback!)
                  (rts!)))))
        ((label)
         (let ((name (cadr stmt)))
           (if (reserved-label? name)
               (fail (string-append "label uses reserved prefix: "
                                    (symbol->string name)))
               (define-label! name))))
        ((goto) (jmp! (cadr stmt)))
        ((call) (emit-call! stmt))
        (else
         (if (expression-form? stmt)
             (compile-expr stmt)
             (fail (string-append "unknown statement: "
                                  (symbol->string op))))))))))

;; ---------------------------------------------------------------------
;; Validation
;; ---------------------------------------------------------------------

(define (arity! expr min max context)
  (let ((n (length (cdr expr))))
    (cond
     ((< n min)
      (fail (string-append context ": expected at least "
                           (number->string min) " argument(s), got "
                           (number->string n))))
     ((and max (> n max))
      (fail (string-append context ": expected at most "
                           (number->string max) " argument(s), got "
                           (number->string n)))))))

(define (arg-at expr n)
  ;; Safe positional access for diagnostics; #f means "missing".
  (if (> (length expr) n) (list-ref expr n) #f))

(define (validate-int! v context)
  (unless (and (integer? v) (>= v 0) (<= v 255))
    (fail (string-append context ": literal must be 0..255"
                         (if (integer? v)
                             (string-append ", got " (number->string v))
                             "")))))

(define (validate-addr! v context)
  (unless (and (integer? v) (>= v 0) (<= v 65535))
    (fail (string-append context ": address must be a literal 0..65535"
                         (if (integer? v)
                             (string-append ", got " (number->string v))
                             "")))))

(define (validate-procedure-call! expr context)
  (arity! expr 1 #f context)
  (let ((name (arg-at expr 1))
        (args (cddr expr)))
    (when name
      (check-symbol! name context)
      (for-each (lambda (a) (validate-expr! a "call argument")) args)
      (let ((params (alist-ref-default name procedures #f)))
        (cond
         ((not params)
          (fail (string-append "unknown procedure: " (symbol->string name))))
         ((not (= (length params) (length args)))
          (fail (string-append "argument count mismatch for "
                               (symbol->string name)))))))))

(define (validate-expr! expr context)
  (cond
   ((integer? expr) (validate-int! expr context))
   ((symbol? expr) #t)
   ((pair? expr)
    (let ((op (car expr)))
      (case op
        ((+ - * = < > band bor quotient modulo remainder)
         (arity! expr 2 2 "binary operator")
         (for-each (lambda (e) (validate-expr! e context)) (cdr expr)))
        ((or)
         (arity! expr 0 #f "or")
         (for-each (lambda (e) (validate-expr! e context)) (cdr expr)))
        ((not zero? even? odd? 1+ 1-)
         (arity! expr 1 1 (symbol->string op))
         (let ((a (arg-at expr 1)))
           (when a (validate-expr! a context))))
        ((if)
         (arity! expr 2 3 "if expression")
         (let ((c (arg-at expr 1)))
           (when c (validate-expr! c context)))
         (for-each (lambda (e) (validate-value! e context)) (cddr expr)))
        ((begin)
         (for-each (lambda (e) (validate-value! e context)) (cdr expr)))
        ((let)
         (validate-let! expr context #t))
        ((call) (validate-procedure-call! expr context))
        ((funcall)
         (arity! expr 1 #f "funcall")
         (when (> (length (cddr expr)) MAX-CLOSURE-ARGS)
           (fail "funcall has too many arguments"))
         (for-each (lambda (e) (validate-expr! e "funcall argument"))
                   (cdr expr)))
        ((mem-read)
         (arity! expr 2 2 "mem-read")
         (for-each (lambda (e) (validate-expr! e "mem-read"))
                   (cdr expr)))
        ((make-closure)
         (arity! expr 1 #f "make-closure")
         (check-symbol! (cadr expr) "make-closure")
         (unless (assoc (cadr expr) lambda-info)
           (fail "unknown lambda closure"))
         (for-each (lambda (e) (validate-expr! e "closure capture"))
                   (cddr expr)))
        ((lambda)
         (unless (and (list? (cadr expr))
                      (all? symbol? (cadr expr))
                      (pair? (cddr expr)))
           (fail "malformed lambda"))
         (for-each (lambda (e) (validate-expr! e "lambda body"))
                   (cddr expr)))
        ((peek)
         (arity! expr 1 1 "peek")
         (let ((a (arg-at expr 1))) (when a (validate-addr! a "peek address"))))
        ((peek-page)
         (arity! expr 2 2 "peek-page")
         (for-each (lambda (e) (validate-expr! e "peek-page")) (cdr expr)))
        ((abyte)
         (arity! expr 2 2 "abyte")
         (let ((base (arg-at expr 1)) (idx (arg-at expr 2)))
           (when base (validate-addr! base "abyte base"))
           (when idx (validate-expr! idx context))))
        (else
         (fail (string-append "unknown expression operator: "
                              (symbol->string op)))))))
   (else (fail (string-append context ": malformed expression")))))

(define (validate-value! expr context)
  (if (or (integer? expr) (symbol? expr) (expression-form? expr))
      (validate-expr! expr context)
      (validate-stmt! expr context)))

(define (validate-let! expr context value?)
  (arity! expr 2 #f "let")
  (unless (list? (cadr expr))
    (fail "let: bindings must be a list"))
  (for-each
   (lambda (binding)
     (if (not (and (pair? binding) (= (length binding) 2)))
         (fail "let: each binding must be (name init)")
         (begin
           (check-symbol! (car binding) "let binding")
           (validate-expr! (cadr binding) "let init"))))
   (cadr expr))
  (if value?
      (for-each (lambda (b) (validate-value! b context)) (cddr expr))
      (for-each (lambda (b) (validate-stmt! b context)) (cddr expr))))

(define (validate-bank! expr base?)
  (when base?
    (arity! expr 0 0 "bank-base!"))
  (unless base?
    (arity! expr 1 1 "bank!")
    (let ((n (arg-at expr 1)))
      (when n (validate-expr! n "bank!"))
      (when (integer? n)
      (let ((n n)
            (limit (bank-limit memory-model)))
        (when (bank-supported? memory-model)
          (when (or (< n 0) (>= n limit))
            (fail (string-append "bank number out of range: "
                                 (number->string n))))))))))

(define (validate-stmt! stmt context)
  (cond
   ((integer? stmt) (validate-int! stmt context))
   ((symbol? stmt) #t)
   ((not (pair? stmt)) (fail (string-append context ": malformed statement")))
   (else
    (let ((op (car stmt)))
      (case op
        ((let) (validate-let! stmt context #f))
        ((define)
         (if (pair? (arg-at stmt 1))
             (fail "procedure definitions are only supported at top level")
             (begin
               (arity! stmt 2 2 "define")
               (let ((name (arg-at stmt 1)) (init (arg-at stmt 2)))
                 (when name (check-symbol! name context))
                 (when init (validate-expr! init context))))))
        ((set!)
         (arity! stmt 2 2 "set!")
         (let ((name (arg-at stmt 1)) (value (arg-at stmt 2)))
           (when name (check-symbol! name context))
           (when value (validate-expr! value context))))
        ((if)
         (arity! stmt 2 3 "if")
         (let ((c (arg-at stmt 1)))
           (when c (validate-expr! c context)))
         (for-each (lambda (s) (validate-stmt! s context)) (cddr stmt)))
        ((while)
         (arity! stmt 1 #f "while")
         (let ((c (arg-at stmt 1)))
           (when c (validate-expr! c context)))
         (for-each (lambda (s) (validate-stmt! s context)) (cddr stmt)))
        ((begin) (for-each (lambda (s) (validate-stmt! s context)) (cdr stmt)))
        ((screen-page!)
         (arity! stmt 1 1 "screen-page!")
         (validate-expr! (cadr stmt) "screen-page!"))
        ((php plp rti pha pla tax tay txa tya sei cli brk)
         (arity! stmt 0 0 (symbol->string op)))
        ((dli!)
         (arity! stmt 1 1 "dli!")
         (let ((name (arg-at stmt 1)))
           (when name
             (check-symbol! name "dli! handler")
             (unless (assoc name procedures)
               (fail (string-append "unknown DLI handler: "
                                    (symbol->string name)))))))
        ((bank!) (validate-bank! stmt #f))
        ((bank-base!) (validate-bank! stmt #t))
        ((poke-page)
         (arity! stmt 3 3 "poke-page")
         (for-each (lambda (e) (validate-expr! e "poke-page")) (cdr stmt)))
        ((poke)
         (arity! stmt 2 2 "poke")
         (let ((addr (arg-at stmt 1)) (value (arg-at stmt 2)))
           (when addr (validate-addr! addr "poke address"))
           (when value (validate-expr! value "poke value"))))
        ((mem-write)
         (arity! stmt 3 3 "mem-write")
         (for-each (lambda (e) (validate-expr! e "mem-write")) (cdr stmt)))
        ((screen!)
         (arity! stmt 3 3 "screen!")
         (for-each (lambda (e) (validate-expr! e "screen!")) (cdr stmt)))
        ((aset!)
         (arity! stmt 3 3 "aset!")
         (let ((base (arg-at stmt 1)) (idx (arg-at stmt 2)) (val (arg-at stmt 3)))
           (when base (validate-addr! base "aset! base"))
           (when idx (validate-expr! idx "aset! index"))
           (when val (validate-expr! val "aset! value"))))
        ((abyte)
         (arity! stmt 2 2 "abyte")
         (let ((base (arg-at stmt 1)) (idx (arg-at stmt 2)))
           (when base (validate-addr! base "abyte base"))
           (when idx (validate-expr! idx "abyte index"))))
        ((return)
         (arity! stmt 1 1 "return")
         (let ((e (arg-at stmt 1))) (when e (validate-expr! e context))))
        ((label goto)
         (arity! stmt 1 1 (symbol->string op))
         (let ((name (arg-at stmt 1)))
           (when name
             (check-symbol! name context)
             (when (reserved-label? name)
               (fail (string-append "reserved label prefix: "
                                    (symbol->string name)))))))
        ((call) (validate-procedure-call! stmt context))
        (else
         (if (expression-form? stmt)
             (validate-expr! stmt context)
             (fail (string-append "unknown statement operator: "
                                  (symbol->string op))))))))))

(define (collect-tag form tag acc)
  (if (pair? form)
      (let ((acc (if (and (eq? (car form) tag)
                          (pair? (cdr form))
                          (symbol? (cadr form)))
                     (cons (cadr form) acc)
                     acc)))
        (let loop ((xs form) (acc acc))
          (if (null? xs) acc
              (loop (cdr xs) (collect-tag (car xs) tag acc)))))
      acc))

(define (check-gotos! forms context)
  (let ((labels (let loop ((fs forms) (acc '()))
                  (if (null? fs) acc
                      (loop (cdr fs) (collect-tag (car fs) 'label acc)))))
        (gotos (let loop ((fs forms) (acc '()))
                 (if (null? fs) acc
                     (loop (cdr fs) (collect-tag (car fs) 'goto acc))))))
    (for-each
     (lambda (target)
       (unless (member target labels)
         (fail (string-append context ": goto without matching label: "
                              (symbol->string target)))))
     gotos)))

(define (validate-procedure-def! form)
  (let* ((sig (cadr form))
         (name (car sig))
         (params (cdr sig))
         (body (cddr form)))
    (check-symbol! name "procedure name")
    (when (reserved-label? name)
      (fail "procedure name uses reserved prefix"))
    (for-each (lambda (p) (check-symbol! p "procedure parameter")) params)
    (when (let loop ((ps params))
            (and (pair? ps)
                 (or (member (car ps) (cdr ps)) (loop (cdr ps)))))
      (fail (string-append "duplicate parameter in "
                           (symbol->string name))))
    (when (null? body)
      (fail (string-append "empty procedure: " (symbol->string name))))
    (check-gotos! body (string-append "procedure " (symbol->string name)))
    (for-each (lambda (s) (validate-stmt! s "procedure body")) body)))

(define (validate-forms! forms)
  (let ((top (filter-list (lambda (f)
                            (not (and (pair? f) (eq? (car f) 'define)
                                      (pair? (cadr f)))))
                          forms)))
    (check-gotos! top "top level")
    (for-each
     (lambda (form)
       (if (and (pair? form) (eq? (car form) 'define)
                (pair? (cadr form)))
           (validate-procedure-def! form)
           (validate-stmt! form "top level")))
     forms)))

;; ---------------------------------------------------------------------
;; Macro expansion
;; ---------------------------------------------------------------------

(define (expand-and args)
  (cond ((null? args) 1)
        ((null? (cdr args)) (car args))
        (else `(if ,(car args) ,(expand-and (cdr args)) 0))))

(define (expand-cond clauses)
  (if (null? clauses)
      0
      (let ((clause (car clauses)))
        (if (and (pair? clause) (eq? (car clause) 'else))
            `(begin ,@(cdr clause))
            `(if ,(car clause)
                 (begin ,@(cdr clause))
                 ,(expand-cond (cdr clauses)))))))

(define (proper-arity? form n)
  (and (pair? form) (= (length (cdr form)) n)))

(define (all? pred lst)
  (or (null? lst)
      (and (pred (car lst)) (all? pred (cdr lst)))))

(define (filter-list pred lst)
  (cond ((null? lst) '())
        ((pred (car lst)) (cons (car lst) (filter-list pred (cdr lst))))
        (else (filter-list pred (cdr lst)))))

(define (expand-form form)
  (if (pair? form)
      (let ((op (car form)))
        (case op
          ((not)
           (if (proper-arity? form 1)
               `(if ,(expand-form (cadr form)) 0 1)
               (begin (fail "not expects one argument") form)))
          ((<=)
           (if (proper-arity? form 2)
               `(if (< ,(expand-form (caddr form))
                        ,(expand-form (cadr form))) 0 1)
               (begin (fail "<= expects two arguments") form)))
          ((>=)
           (if (proper-arity? form 2)
               `(if (< ,(expand-form (cadr form))
                        ,(expand-form (caddr form))) 0 1)
               (begin (fail ">= expects two arguments") form)))
          ((neq?)
           (if (proper-arity? form 2)
               `(if (= ,(expand-form (cadr form))
                        ,(expand-form (caddr form))) 0 1)
               (begin (fail "neq? expects two arguments") form)))
          ((zero?)
           (if (proper-arity? form 1)
               `(= ,(expand-form (cadr form)) 0)
               (begin (fail "zero? expects one argument") form)))
          ((even?)
           (if (proper-arity? form 1)
               `(= (band ,(expand-form (cadr form)) 1) 0)
               (begin (fail "even? expects one argument") form)))
          ((odd?)
           (if (proper-arity? form 1)
               `(= (band ,(expand-form (cadr form)) 1) 1)
               (begin (fail "odd? expects one argument") form)))
          ((1+)
           (if (proper-arity? form 1)
               `(+ ,(expand-form (cadr form)) 1)
               (begin (fail "1+ expects one argument") form)))
          ((1-)
           (if (proper-arity? form 1)
               `(- ,(expand-form (cadr form)) 1)
               (begin (fail "1- expects one argument") form)))
          ((and) (expand-and (map expand-form (cdr form))))
          ((cond)
           (let ((clauses (cdr form)))
             (if (and (list? clauses)
                      (all? (lambda (c) (and (pair? c) (list? c))) clauses))
                 (expand-cond (map (lambda (c) (map expand-form c)) clauses))
                 (begin (fail "malformed cond") form))))
          ((when)
           (if (and (pair? (cdr form)) (pair? (cddr form)))
               `(if ,(expand-form (cadr form))
                    (begin ,@(map expand-form (cddr form))))
               (begin (fail "malformed when") form)))
          ((unless)
           (if (and (pair? (cdr form)) (pair? (cddr form)))
               `(if ,(expand-form (cadr form))
                    (begin)
                    (begin ,@(map expand-form (cddr form))))
               (begin (fail "malformed unless") form)))
          (else (map expand-form form))))
      form))

(define (expand-forms! forms)
  (map expand-form forms))

;; ---------------------------------------------------------------------
;; Lambda lifting and lexical captures
;; ---------------------------------------------------------------------

(define (unique-symbols lst)
  (let loop ((xs lst) (seen '()) (out '()))
    (cond ((null? xs) (reverse out))
          ((memq (car xs) seen) (loop (cdr xs) seen out))
          (else (loop (cdr xs) (cons (car xs) seen)
                      (cons (car xs) out))))))

(define (free-vars-body body bound)
  (let loop ((bs body) (acc '()))
    (if (null? bs)
        (unique-symbols acc)
        (loop (cdr bs)
              (append (free-vars (car bs) bound) acc)))))

(define (free-vars form bound)
  (cond
   ((symbol? form) (if (memq form bound) '() (list form)))
   ((not (pair? form)) '())
   (else
    (let ((op (car form)))
      (case op
        ((lambda)
         (free-vars-body (cddr form) (append (cadr form) bound)))
        ((let)
         (let* ((bindings (cadr form))
                (names (map car bindings))
                (inits (apply append
                              (map (lambda (b) (free-vars (cadr b) bound))
                                   bindings)))
                (body (free-vars-body (cddr form) (append names bound))))
           (unique-symbols (append inits body))))
        ((define)
         (if (pair? (cadr form)) '()
             (free-vars (caddr form) bound)))
        ((set!)
         (append (if (memq (cadr form) bound) '() (list (cadr form)))
                 (free-vars (caddr form) bound)))
        ((call)
         (apply append
                (map (lambda (a) (free-vars a bound)) (cddr form))))
        ((funcall make-closure)
         (apply append
                (map (lambda (a) (free-vars a bound))
                     (if (eq? op 'make-closure) (cddr form) (cdr form)))))
        ((peek label goto dli! php plp rti pha pla tax tay txa tya
               sei cli brk bank-base!) '())
        ((abyte) (free-vars (caddr form) bound))
        ((poke) (free-vars (caddr form) bound))
        ((aset!)
         (append (free-vars (caddr form) bound)
                 (free-vars (cadddr form) bound)))
        ((screen-page! bank!) (free-vars (cadr form) bound))
        ((poke-page)
         (append (free-vars (cadr form) bound)
                 (free-vars (caddr form) bound)
                 (free-vars (cadddr form) bound)))
        (else
         (apply append
                (map (lambda (a) (free-vars a bound)) (cdr form)))))))))

(define (fresh-lambda-name)
  (set! lambda-counter (+ lambda-counter 1))
  (string->symbol (string-append "lambda$" (number->string lambda-counter))))

(define (valid-let-binding? b)
  (and (pair? b) (= (length b) 2) (symbol? (car b))))

(define (expand-lambda-form form bound)
  (cond
   ((symbol? form) form)
   ((not (pair? form)) form)
   (else
    (let ((op (car form)))
      (case op
        ((lambda)
         (if (not (and (>= (length form) 2)
                       (list? (cadr form))
                       (all? symbol? (cadr form))
                       (pair? (cddr form))))
             form
         (let* ((params (cadr form))
                (raw-body (cddr form))
                (free (free-vars-body raw-body params))
                (captures (unique-symbols
                           (filter-list (lambda (v) (memq v bound)) free)))
                (hidden (fresh-lambda-name))
                (hidden-params (append params captures))
                (expanded-body
                 (map (lambda (s)
                        (expand-lambda-form s hidden-params))
                      raw-body)))
           (when (> (length params) MAX-CLOSURE-ARGS)
             (fail "lambda has too many parameters"))
           (when (> (length captures) 12)
             (fail "lambda captures too many variables"))
           (set! lambda-info
                 (alist-set! hidden (cons (length params) (length captures))
                             lambda-info))
           (set! lambda-defs
                 (cons `(define (,hidden ,@hidden-params) ,@expanded-body)
                       lambda-defs))
           `(make-closure ,hidden ,@captures))))
        ((let)
         (if (not (and (>= (length form) 2)
                       (list? (cadr form))
                       (all? valid-let-binding? (cadr form))))
             form
             (let* ((bindings (cadr form))
                    (names (map car bindings))
                    (new-bound (append names bound))
                    (new-bindings
                     (map (lambda (b)
                            (list (car b)
                                  (expand-lambda-form (cadr b) bound)))
                          bindings))
                    (body (map (lambda (s)
                                 (expand-lambda-form s new-bound))
                               (cddr form))))
               `(let ,new-bindings ,@body))))
        ((define)
         (cond ((not (>= (length form) 3)) form)
               ((pair? (cadr form))
                `(define (,(car (cadr form)) ,@(cdr (cadr form)))
                   ,@(map (lambda (s)
                            (expand-lambda-form s (cdr (cadr form))))
                          (cddr form))))
               (else
                `(define ,(cadr form)
                   ,(expand-lambda-form (caddr form) bound)))))
        ((call)
         (if (< (length form) 2)
             form
             `(call ,(cadr form)
                    ,@(map (lambda (a) (expand-lambda-form a bound))
                           (cddr form)))))
        ((funcall)
         `(funcall ,@(map (lambda (a) (expand-lambda-form a bound))
                          (cdr form))))
        ((make-closure)
         (if (< (length form) 2)
             form
             `(make-closure ,(cadr form)
                            ,@(map (lambda (a)
                                     (expand-lambda-form a bound))
                                   (cddr form)))))
        (else
         (map (lambda (e) (expand-lambda-form e bound)) form)))))))

(define (expand-lambdas! forms)
  (set! lambda-defs '())
  (set! lambda-info '())
  (set! lambda-counter 0)
  (let ((expanded (map (lambda (f) (expand-lambda-form f '())) forms)))
    (append expanded (reverse lambda-defs))))

(define (form-contains-op? form op)
  (cond
   ((not (pair? form)) #f)
   ((eq? (car form) op) #t)
   (else (let loop ((xs form))
           (cond ((null? xs) #f)
                 ((form-contains-op? (car xs) op) #t)
                 (else (loop (cdr xs))))))))

(define (collect-user-procedures forms)
  (let loop ((fs forms) (out '()))
    (if (null? fs)
        (reverse out)
        (let ((f (car fs)))
          (if (and (pair? f) (eq? (car f) 'define)
                   (pair? (cadr f))
                   (not (assoc (car (cadr f)) lambda-info)))
              (loop (cdr fs) (cons (car (cadr f)) out))
              (loop (cdr fs) out))))))

(define (collect-value-procedure-refs form names acc)
  (cond
   ((symbol? form)
    (if (memq form names) (cons form acc) acc))
   ((not (pair? form)) acc)
   (else
    (let ((op (car form)))
      (cond
       ((eq? op 'define)
        (if (and (pair? (cdr form)) (pair? (cadr form)))
            (collect-value-procedure-refs
             `(begin ,@(cddr form)) names acc)
            (if (>= (length form) 3)
                (collect-value-procedure-refs (caddr form) names acc)
                acc)))
       ((eq? op 'lambda)
        (if (>= (length form) 3)
            (collect-value-procedure-refs
             `(begin ,@(cddr form)) names acc)
            acc))
       ((eq? op 'let)
        (if (and (>= (length form) 2) (list? (cadr form)))
            (let loop ((bs (cadr form)) (acc acc))
              (if (null? bs)
                  (collect-value-procedure-refs
                   `(begin ,@(cddr form)) names acc)
                  (loop (cdr bs)
                        (if (and (pair? (car bs)) (pair? (cdr (car bs))))
                            (collect-value-procedure-refs
                             (cadr (car bs)) names acc)
                            acc))))
            acc))
       ((eq? op 'call)
        (if (>= (length form) 2)
            (collect-value-procedure-refs
             `(begin ,@(cddr form)) names acc)
            acc))
       ((memq op '(label goto dli!)) acc)
       (else
        (let loop ((xs (cdr form)) (acc acc))
          (if (null? xs) acc
              (loop (cdr xs)
                    (collect-value-procedure-refs (car xs) names acc))))))))))

(define (collect-used-procedures forms names)
  (unique-symbols
   (collect-value-procedure-refs `(begin ,@forms) names '())))

(define (collect-funcall-procedures forms)
  (let loop ((fs forms) (out '()))
    (if (null? fs)
        (reverse out)
        (let ((f (car fs)))
          (if (and (pair? f) (eq? (car f) 'define)
                   (pair? (cadr f))
                   (form-contains-op? (cddr f) 'funcall))
              (loop (cdr fs) (cons (car (cadr f)) out))
              (loop (cdr fs) out))))))

;; ---------------------------------------------------------------------
;; Procedure pre-scan, parameter allocation, and recursion rejection
;; ---------------------------------------------------------------------

(define (pre-scan-procedures! forms)
  (for-each
   (lambda (form)
     (when (and (pair? form) (eq? (car form) 'define)
                (pair? (cadr form)))
       (let ((name (car (cadr form)))
             (params (cdr (cadr form))))
         (cond
          ((not (symbol? name))
           (fail "procedure name must be a symbol"))
          ((reserved-label? name)
           (fail "procedure name uses reserved prefix"))
          ((not (list? params))
           (fail "procedure parameter list is malformed"))
          ((not (all? symbol? params))
           (fail "procedure parameters must be symbols"))
          ((let loop ((ps params))
             (and (pair? ps)
                  (or (member (car ps) (cdr ps))
                      (loop (cdr ps)))))
           (fail (string-append "duplicate parameter in "
                                (symbol->string name))))
          ((assoc name procedures)
           (fail (string-append "duplicate procedure: "
                                (symbol->string name))))
          (else
           (set! procedures (alist-set! name params procedures)))))))
   forms))

(define (calls-in-form form)
  (cond
   ((pair? form)
    (if (and (eq? (car form) 'call) (pair? (cdr form)))
        (cons (cadr form)
              (let loop ((args (cddr form)) (acc '()))
                (if (null? args) acc
                    (loop (cdr args)
                          (append (calls-in-form (car args)) acc)))))
        (let loop ((parts form) (acc '()))
          (if (null? parts) acc
              (loop (cdr parts)
                    (append (calls-in-form (car parts)) acc))))))
   (else '())))

(define (procedure-call-targets proc forms)
  (let loop ((fs forms) (acc '()))
    (if (null? fs) acc
        (let ((f (car fs)))
          (if (and (pair? f) (eq? (car f) 'define)
                   (pair? (cadr f)) (eq? (car (cadr f)) proc))
              (loop (cdr fs)
                    (append (apply append (map calls-in-form (cddr f))) acc))
              (loop (cdr fs) acc))))))

(define (procedure-call-graph forms)
  (map (lambda (p)
         (let ((name (car p)))
           (cons name
                 (filter-list (lambda (t) (assoc t procedures))
                              (procedure-call-targets name forms)))))
       procedures))

(define (reachable? from to graph)
  (let loop ((todo (list from)) (seen '()))
    (cond ((null? todo) #f)
          ((eq? (car todo) to) #t)
          ((member (car todo) seen) (loop (cdr todo) seen))
          (else
           (loop (append (alist-ref-default (car todo) graph '())
                         (cdr todo))
                 (cons (car todo) seen))))))

(define (call-conflict? a b graph)
  (or (reachable? a b graph) (reachable? b a graph)
      ;; Dynamic funcall may target any procedure, so its caller's parameter
      ;; slots must not alias any other procedure's slots.
      (memq a funcall-procedures)
      (memq b funcall-procedures)))

(define (assign-parameter-slots! graph)
  (let* ((procs (map car graph))
         (assign
          (let loop ((ps procs) (acc '()))
            (if (null? ps) acc
                (let* ((p (car ps))
                       (used
                        (map (lambda (q) (cdr (assoc q acc)))
                             (filter-list
                              (lambda (q)
                                (and (assoc q acc)
                                     (call-conflict? p q graph)))
                              (map car acc))))
                       (pick
                        (let choose ((c 0))
                          (if (member c used) (choose (+ c 1)) c))))
                  (loop (cdr ps) (cons (cons p pick) acc)))))))
    (let ((max-color
           (let loop ((as assign) (m -1))
             (if (null? as) m
                 (loop (cdr as) (max m (cdr (car as))))))))
      (let loop ((c 0))
        (when (<= c max-color)
          (let ((members
                 (filter-list (lambda (p) (= (cdr p) c)) assign)))
            (when (pair? members)
              (let ((maxp
                     (let loop ((ms members) (m 0))
                       (if (null? ms) m
                           (loop (cdr ms)
                                 (max m (length
                                         (alist-ref-default
                                          (car (car ms)) procedures '()))))))))
                (let ((base zp-next))
                  (when (> (+ base maxp -1) ZP-LIMIT)
                    (fail "zero page exhausted by procedure parameters"))
                  (for-each
                   (lambda (member)
                     (let* ((proc (car member))
                            (params (alist-ref-default proc procedures '()))
                            (alist
                             (let loop ((ps params) (i 0) (a '()))
                               (if (null? ps) a
                                   (loop (cdr ps) (+ i 1)
                                         (alist-set! (car ps) (+ base i) a))))))
                       (set! procedure-params
                             (alist-set! proc alist procedure-params))))
                   members)
                  (set! zp-next (+ base maxp))))))
          (loop (+ c 1)))))
    assign))

(define (list-let-demand forms)
  (let loop ((fs forms) (m 0))
    (if (null? fs) m
        (loop (cdr fs) (max m (max-let-demand (car fs)))))))

(define (max-let-demand form)
  (if (pair? form)
      (if (eq? (car form) 'let)
          (let* ((bindings (if (list? (cadr form)) (cadr form) '()))
                 (body (cddr form))
                 (init-demand
                  (let loop ((bs bindings) (m 0))
                    (if (null? bs) m
                        (loop (cdr bs)
                              (max m
                                   (if (pair? (car bs))
                                       (max-let-demand (cadr (car bs)))
                                       0))))))
                 (body-demand (list-let-demand body)))
            (max init-demand (+ (length bindings) body-demand)))
          (list-let-demand form))
      0))

(define (procedure-let-demand name forms)
  (let loop ((fs forms))
    (cond ((null? fs) 0)
          ((and (pair? (car fs)) (eq? (car (car fs)) 'define)
                (pair? (cadr (car fs)))
                (eq? (car (cadr (car fs))) name))
           (list-let-demand (cddr (car fs))))
          (else (loop (cdr fs))))))

(define (main-let-demand forms)
  (list-let-demand
   (filter-list
    (lambda (f)
      (not (and (pair? f) (eq? (car f) 'define) (pair? (cadr f)))))
    forms)))

(define (assign-let-arenas! graph assign forms)
  (let ((max-color
         (let loop ((as assign) (m -1))
           (if (null? as) m
               (loop (cdr as) (max m (cdr (car as))))))))
    (let loop ((c 0))
      (when (<= c max-color)
        (let ((members (filter-list (lambda (p) (= (cdr p) c)) assign)))
          (when (pair? members)
            (let* ((maxd
                    (let loop ((ms members) (m 0))
                      (if (null? ms) m
                          (loop (cdr ms)
                                (max m
                                     (procedure-let-demand
                                      (car (car ms)) forms))))))
                   (base zp-next))
              (when (and (> maxd 0) (> (+ base maxd -1) ZP-LIMIT))
                (fail "zero page exhausted by let arenas"))
              (for-each
               (lambda (member)
                 (set! procedure-let-arena
                       (alist-set! (car member) base procedure-let-arena))
                 (set! procedure-let-size
                       (alist-set! (car member) maxd procedure-let-size)))
               members)
              (set! zp-next (+ base maxd)))))
        (loop (+ c 1))))
    (let ((d (main-let-demand forms)))
      (set! main-let-base zp-next)
      (set! main-let-size d)
      (when (and (> d 0) (> (+ zp-next d -1) ZP-LIMIT))
        (fail "zero page exhausted by top-level let arena"))
      (set! zp-next (+ zp-next d)))))

(define (procedure-body name forms)
  (let loop ((fs forms))
    (cond ((null? fs) '())
          ((and (pair? (car fs)) (eq? (car (car fs)) 'define)
                (pair? (cadr (car fs)))
                (eq? (car (cadr (car fs))) name))
           (cddr (car fs)))
          (else (loop (cdr fs))))))

(define (call-edges form)
  (cond
   ((not (pair? form)) '())
   ((and (eq? (car form) 'return)
         (pair? (cdr form))
         (pair? (cadr form))
         (eq? (car (cadr form)) 'call)
         (pair? (cdr (cadr form)))
         (symbol? (cadr (cadr form))))
    (let ((call (cadr form)))
      (cons (cons (cadr call) #t)
            (apply append
                   (map call-edges (cddr call))))))
   ((and (eq? (car form) 'call)
         (pair? (cdr form))
         (symbol? (cadr form)))
    (cons (cons (cadr form) #f)
          (apply append (map call-edges (cddr form)))))
   ((eq? (car form) 'lambda) '())
   (else
    (apply append (map call-edges (cdr form))))))

(define (unsafe-recursion-graph graph forms)
  (map (lambda (entry)
         (let* ((name (car entry))
                (edges (apply append
                              (map call-edges
                                   (procedure-body name forms))))
                (unsafe
                 (map car
                      (filter-list (lambda (e) (not (cdr e))) edges))))
           (cons name
                 (filter-list (lambda (t) (memq t unsafe))
                              (cdr entry)))))
       graph))

(define (check-recursion! graph forms)
  (let ((graph (unsafe-recursion-graph graph forms)))
    (define (visit name path)
      (if (member name path)
          (fail (string-append "non-tail recursion is not supported: "
                               (symbol->string name)))
          (for-each (lambda (target) (visit target (cons name path)))
                    (alist-ref-default name graph '()))))
    (for-each (lambda (p) (visit (car p) '())) graph)))

;; ---------------------------------------------------------------------
;; XEX output
;; ---------------------------------------------------------------------

(define (write-xex path bytes org run-address)
  (when (= (vector-length bytes) 0)
    (fail "refusing to write an empty XEX"))
  (let ((port (open-output-file path)))
    (write-byte #xFF port)
    (write-byte #xFF port)
    (write-byte (bitwise-and org #xFF) port)
    (write-byte (arithmetic-shift org -8) port)
    (let ((end (+ org (vector-length bytes) -1)))
      (write-byte (bitwise-and end #xFF) port)
      (write-byte (arithmetic-shift end -8) port))
    (for-each (lambda (b) (write-byte b port)) (vector->list bytes))
    (write-byte #xE0 port) (write-byte #x02 port)
    (write-byte #xE1 port) (write-byte #x02 port)
    (write-byte (bitwise-and run-address #xFF) port)
    (write-byte (arithmetic-shift run-address -8) port)
    (close-output-port port)))

;; ---------------------------------------------------------------------
;; Program compilation
;; ---------------------------------------------------------------------

(define (procedure-definition? form)
  (and (pair? form) (eq? (car form) 'define) (pair? (cadr form))))

(define (closure-label name)
  (string->symbol (string-append (symbol->string name) "$closure")))

(define (copy-arg-params! name params count)
  (let loop ((ps params) (i 0))
    (when (and (pair? ps) (< i count))
      (lda-abs! (+ ARG-BASE i))
      (let ((addr (param-address name (car ps))))
        (if addr
            (sta-zp! addr)
            (fail (string-append "unknown parameter: "
                                 (symbol->string (car ps))))))
      (loop (cdr ps) (+ i 1)))))

(define (compile-closure-entry! name params)
  (let ((hidden (assoc name lambda-info)))
    (if hidden
        (let* ((arity (car (cdr hidden)))
               (captures (cdr (cdr hidden))))
          (copy-arg-params! name params arity)
          (let loop ((i 0))
            (when (< i captures)
              (ldy-imm! (+ 4 i))
              (lda-ind-y! CLOSURE-PTR-LO)
              (let ((addr (param-address name (list-ref params (+ arity i)))))
                (if addr
                    (sta-zp! addr)
                    (fail "unknown captured parameter")))
              (loop (+ i 1)))))
        (begin
          (copy-arg-params! name params (length params))
          (jmp! name)))))

(define (emit-capture-writeback!)
  (when (pair? current-captures)
    (sta-zp! TEMP4)
    (let loop ((addrs current-captures) (i 0))
      (when (pair? addrs)
        (lda-zp! (car addrs))
        (ldy-imm! (+ 4 i))
        (sta-ind-y! CLOSURE-PTR-LO)
        (loop (cdr addrs) (+ i 1))))
    (lda-zp! TEMP4)))

(define (compile-procedure! form)
  (let* ((sig (cadr form))
         (name (car sig))
         (params (cdr sig))
         (body (cddr form))
         (hidden (assoc name lambda-info))
         (capture-addrs
          (if hidden
              (let ((arity (car (cdr hidden)))
                    (count (cdr (cdr hidden))))
                (let loop ((i 0) (out '()))
                  (if (= i count)
                      (reverse out)
                      (let ((addr (param-address
                                   name (list-ref params (+ arity i)))))
                        (if addr
                            (loop (+ i 1) (cons addr out))
                            (fail "unknown captured parameter"))))))
              '()))
         (frame (map (lambda (p)
                       (cons p (param-address name p)))
                     params)))
    (when (and first-class-used?
               (or hidden (assoc name used-procedure-ids)))
      (if hidden
          (define-label! name)
          (define-label! (closure-label name)))
      (compile-closure-entry! name params))
    (unless hidden (define-label! name))
    (set! env-stack (cons frame env-stack))
    (set! current-procedure name)
    (set! current-captures capture-addrs)
    (let ((saved-next let-next)
          (saved-limit let-limit))
      (set! let-next (alist-ref-default name procedure-let-arena 0))
      (set! let-limit (+ let-next
                        (alist-ref-default name procedure-let-size 0)))
      (for-each compile-stmt body)
      (set! let-next saved-next)
      (set! let-limit saved-limit))
    (emit-capture-writeback!)
    (rts!)
    (set! current-procedure #f)
    (set! current-captures '())
    (set! env-stack (cdr env-stack))))

(define (preallocate-globals! forms)
  (for-each
   (lambda (form)
     (when (and (pair? form) (eq? (car form) 'define)
                (symbol? (cadr form)))
       (allocate-variable! (cadr form))))
   forms))

(define (compile-program forms path)
  (set! code '())
  (set! code-len 0)
  (set! labels '())
  (set! fixups '())
  (set! abs-fixups '())
  (set! low-fixups '())
  (set! high-fixups '())
  (set! variables '())
  (set! zp-next ZP-START)
  (set! errors '())
  (set! code-vec #f)
  (set! label-counter 0)
  (set! procedures '())
  (set! procedure-params '())
  (set! procedure-let-arena '())
  (set! procedure-let-size '())
  (set! main-let-base ZP-START)
  (set! main-let-size 0)
  (set! let-next ZP-START)
  (set! let-limit ZP-START)
  (set! env-stack '())
  (set! current-procedure #f)
  (set! const-fold-count 0)
  (set! lambda-defs '())
  (set! lambda-info '())
  (set! lambda-counter 0)
  (set! first-class-used? #f)
  (set! user-procedure-ids '())
  (set! used-procedure-ids '())
  (set! user-procedure-order '())
  (set! funcall-procedures '())
  ;; PASS 0: expand macros, then lift lambdas into hidden procedures.
  (set! forms (expand-forms! forms))
  (set! forms (expand-lambdas! forms))
  (set! first-class-used?
        (or (form-contains-op? forms 'make-closure)
            (form-contains-op? forms 'funcall)))
  (set! user-procedure-order (collect-user-procedures forms))
  (when (and first-class-used? (> (length user-procedure-order) 255))
    (fail "too many procedures for first-class function IDs"))
  (set! user-procedure-ids
        (let loop ((names user-procedure-order) (i 0) (out '()))
          (if (null? names) (reverse out)
              (loop (cdr names) (+ i 1)
                    (cons (cons (car names) i) out)))))
  (let ((used-names (if first-class-used?
                        (collect-used-procedures forms user-procedure-order)
                        '())))
    (set! used-procedure-ids
          (filter-list (lambda (entry) (memq (car entry) used-names))
                       user-procedure-ids)))
  (set! funcall-procedures (collect-funcall-procedures forms))
  ;; PASS 1: signatures, parameter slots, recursion check, validation.
  (pre-scan-procedures! forms)
  (when first-class-used?
    (for-each
     (lambda (entry)
       (let ((params (alist-ref-default (car entry) procedures '())))
         (when (> (length params) MAX-CLOSURE-ARGS)
           (fail "first-class procedure has too many parameters"))))
     user-procedure-ids))
  (let* ((graph (procedure-call-graph forms))
         (assign (assign-parameter-slots! graph)))
    (check-recursion! graph forms)
    (assign-let-arenas! graph assign forms))
  (validate-forms! forms)
  (if (pair? errors)
      (begin
        (for-each (lambda (e) (print "VALIDATION ERROR: " e))
                  (reverse errors))
        #f)
      (begin
        (preallocate-globals! forms)
        ;; Entry trampoline: run initialization, not a procedure body.
        (let ((init (fresh-label "init")))
          (jmp! init)
          (when first-class-used?
            (define-label! '%%call-closure)
            (emit! #x6C) (emit! TEMP1) (emit! 0))
          (for-each (lambda (f)
                      (when (procedure-definition? f)
                        (compile-procedure! f)))
                    forms)
          (define-label! init)
          (lda-imm! (arithmetic-shift SCREEN-BASE -8))
          (sta-zp! SCREEN-HI)
          (lda-imm! 0)
          (sta-zp! SCREEN-LO)
          (when first-class-used?
            (lda-imm! (length user-procedure-order))
            (sta-zp! CLOSURE-NEXT)
            (for-each
             (lambda (entry)
               (let* ((name (car entry))
                      (id (cdr entry))
                      (addr (+ CLOSURE-BASE (* id 16)))
                      (params (alist-ref-default name procedures '())))
                 (emit-label-byte! (closure-label name) #f)
                 (sta-abs! addr)
                 (emit-label-byte! (closure-label name) #t)
                 (sta-abs! (+ addr 1))
                 (lda-imm! (length params))
                 (sta-abs! (+ addr 2))
                 (lda-imm! 0)
                 (sta-abs! (+ addr 3))))
             used-procedure-ids))
          (let ((executable
                 (filter-list (lambda (f) (not (procedure-definition? f))) forms)))
            (set! let-next main-let-base)
            (set! let-limit (+ main-let-base main-let-size))
            (for-each compile-stmt executable)
            (rts!))
          (resolve-relative-fixups!)
          (resolve-absolute-fixups!)
          (resolve-byte-fixups!)
          (if (pair? errors)
              (begin
                (for-each (lambda (e) (print "ERROR: " e)) (reverse errors))
                #f)
              (if (> (+ ORG code-len) CODE-LIMIT)
                  (begin
                    (print "ERROR: code overlaps reserved Atari memory: ends at $"
                           (number->string (+ ORG code-len) 16))
                    #f)
                  (begin
                    (write-xex path (code-vector) ORG ORG)
                    (print "Wrote " path " (" code-len " bytes, zp used up to "
                           (- zp-next 1) ")")
                    (print "Constant folds: " const-fold-count)
                    #t)))))))
