;;; compiler-tests.scm -- compiler unit/negative tests.
;;; Semantic execution is in tests/run_semantic_tests.py.
(import (chicken base) (chicken bitwise) (chicken file) (chicken io)
        (chicken process-context) scheme)

(load "compiler.scm")

(define passed 0)
(define failed 0)

(define (check name actual expected)
  (if (equal? actual expected)
      (begin (set! passed (+ passed 1)) (print "PASS: " name))
      (begin (set! failed (+ failed 1))
             (print "FAIL: " name " (expected " expected ", got " actual ")"))))

(define (check-true name v) (check name (if v #t #f) #t))

(define (reset-emitter!)
  (set! code '())
  (set! code-len 0)
  (set! data-ranges '())
  (set! code-vec #f)
  (set! errors '())
  (set! labels '())
  (set! fixups '())
  (set! abs-fixups '())
  (set! low-fixups '())
  (set! high-fixups '())
  (set! variables '())
  (set! zp-next ZP-START)
  (set! env-stack '())
  (set! procedures '())
  (set! procedure-params '())
  (set! label-counter 0))

(define (bytes) (vector->list (code-vector)))

(define (opcode-test name proc expected)
  (reset-emitter!)
  (proc)
  (check name (bytes) expected))

(define (compile-ok? forms)
  (compile-program forms "test-out.xex"))

(define (compile-errors forms)
  (compile-program forms "test-out.xex")
  errors)

(define (take-n lst n)
  (if (or (= n 0) (null? lst)) '()
      (cons (car lst) (take-n (cdr lst) (- n 1)))))

(define (bytes-contain? needle)
  (let ((hay (vector->list (code-vector))))
    (let loop ((xs hay))
      (cond ((null? xs) #f)
            ((and (>= (length xs) (length needle))
                  (equal? (take-n xs (length needle)) needle)) #t)
            (else (loop (cdr xs)))))))

;; ---------------------------------------------------------------------
;; Association lists and simple helpers
;; ---------------------------------------------------------------------
(check "alist-set! inserts" (alist-set! 'a 1 '()) '((a . 1)))
(check "alist-set! replaces" (alist-set! 'a 2 '((a . 1) (b . 3)))
       '((a . 2) (b . 3)))
(check "alist-ref-default found" (alist-ref-default 'a '((a . 7)) 0) 7)
(check "alist-ref-default fallback" (alist-ref-default 'z '((a . 7)) 0) 0)
(check-true "fresh labels unique" (not (eq? (fresh-label "x") (fresh-label "x"))))
(check-true "reserved label detected" (reserved-label? '%%init1))
(check-true "normal label not reserved" (not (reserved-label? 'START)))

;; ---------------------------------------------------------------------
;; Byte/word/address validation
;; ---------------------------------------------------------------------
(reset-emitter!)
(check-byte! 255 "x")
(check-true "check-byte! accepts 255" (null? errors))
(check-byte! 256 "x")
(check-true "check-byte! rejects 256" (pair? errors))

(reset-emitter!)
(check-word! 65535 "x")
(check-true "check-word! accepts 65535" (null? errors))
(check-word! 65536 "x")
(check-true "check-word! rejects 65536" (pair? errors))

(reset-emitter!)
(validate-int! 5 "x")
(check-true "validate-int! accepts byte" (null? errors))
(validate-int! 300 "x")
(check-true "validate-int! rejects 300" (pair? errors))

(reset-emitter!)
(validate-addr! 4096 "x")
(check-true "validate-addr! accepts 4096" (null? errors))
(validate-addr! 70000 "x")
(check-true "validate-addr! rejects 70000" (pair? errors))

;; ---------------------------------------------------------------------
;; Emitter, labels, fixups
;; ---------------------------------------------------------------------
(opcode-test "emit!" (lambda () (emit! #xEA)) '(#xEA))
(opcode-test "emit2!" (lambda () (emit2! #x1234)) '(#x34 #x12))
(opcode-test "lda-imm!" (lambda () (lda-imm! #x42)) '(#xA9 #x42))
(opcode-test "sta-abs!" (lambda () (sta-abs! #x1234)) '(#x8D #x34 #x12))
(opcode-test "pha!" (lambda () (pha!)) '(#x48))
(opcode-test "pla!" (lambda () (pla!)) '(#x68))
(opcode-test "tax!" (lambda () (tax!)) '(#xAA))
(opcode-test "txa!" (lambda () (txa!)) '(#x8A))
(opcode-test "rol-zp!" (lambda () (rol-zp! #x7A)) '(#x26 #x7A))
(opcode-test "ora-imm!" (lambda () (ora-imm! 3)) '(#x09 #x03))
(opcode-test "bne!" (lambda () (bne! 'L)) '(#xF0 #x00 #x4C #x00 #x00))
(opcode-test "beq!" (lambda () (beq! 'L)) '(#xD0 #x00 #x4C #x00 #x00))
(opcode-test "bcc!" (lambda () (bcc! 'L)) '(#xB0 #x00 #x4C #x00 #x00))
(opcode-test "bcs!" (lambda () (bcs! 'L)) '(#x90 #x00 #x4C #x00 #x00))

(reset-emitter!)
(define-label! 'L)
(check "define-label! records offset" (alist-ref-default 'L labels #f) 0)
(define-label! 'L)
(check-true "duplicate label rejected" (pair? errors))

(reset-emitter!)
(emit-jump! #xD0 'L)
(emit! #xEA)
(emit! #xEA)
(define-label! 'L)
(resolve-relative-fixups!)
(check "relative fixup offset" (vector-ref (code-vector) 1) 2)

(reset-emitter!)
(emit-abs-jump! #x20 'L)
(define-label! 'L)
(resolve-absolute-fixups!)
(check "absolute fixup low" (vector-ref (code-vector) 1)
       (bitwise-and (+ ORG 3) #xFF))
(check "absolute fixup high" (vector-ref (code-vector) 2)
       (arithmetic-shift (+ ORG 3) -8))

;; ---------------------------------------------------------------------
;; Zero page allocation
;; ---------------------------------------------------------------------
(reset-emitter!)
(check "first variable at ZP-START" (allocate-variable! 'v) ZP-START)
(check "same variable reused" (allocate-variable! 'v) ZP-START)
(check "next variable advances" (allocate-variable! 'w) (+ ZP-START 1))
(check "variable-address finds" (variable-address 'w) (+ ZP-START 1))
(check "variable-address missing" (variable-address 'nope) #f)
(set! zp-next (+ ZP-LIMIT 1))
(check "zero-page exhaustion diagnosed" (allocate-variable! 'boom) #f)
(check-true "zero-page exhaustion error" (pair? errors))

;; ---------------------------------------------------------------------
;; Program shape and trampoline
;; ---------------------------------------------------------------------
(check-true "compile simple program" (compile-ok? '((return 42))))
(check "trampoline plus LDA/RTS" (bytes) '(#xA9 #x80 #x85 #xD0 #xA9 #x00 #x85 #xCF #xA9 #x2A #x60))

;; ---------------------------------------------------------------------
;; Second-pass optimizer
;; ---------------------------------------------------------------------
(reset-emitter!)
(define-label! 'LOOP)
(lda-imm! 1)
(bne! 'LOOP)
(rts!)
(check "branch relaxation shortens backward long branch"
       (begin (optimize-code!) (bytes))
       '(#xA9 #x01 #xD0 #xFC #x60))

(reset-emitter!)
(lda-imm! 1)
(beq! 'FAR)
(let loop ((i 0)) (when (< i 130) (emit! #xEA) (loop (+ i 1))))
(define-label! 'FAR)
(lda-imm! 9)
(rts!)
(optimize-code!)
(resolve-relative-fixups!)
(resolve-absolute-fixups!)
(check "long forward branch stays long"
       (take-n (list-tail (bytes) 2) 5)
       '(#xD0 #x03 #x4C #x89 #x20))

(reset-emitter!)
(jmp! 'NEXT)
(define-label! 'NEXT)
(rts!)
(check "JMP to next instruction removed"
       (begin (optimize-code!) (bytes))
       '(#x60))

(reset-emitter!)
(define-label! 'ENTRY)
(jsr! 'TARGET)
(rts!)
(define-label! 'AFTER)
(lda-imm! 5)
(rts!)
(define-label! 'TARGET)
(lda-imm! 7)
(rts!)
(optimize-code!)
(check "JSR/RTS becomes JMP"
       (take-n (bytes) 3)
       '(#x4C #x06 #x20))

(reset-emitter!)
(rts!)
(emit! #xEA)
(define-label! 'AFTER)
(rts!)
(check "dead bytes after RTS removed"
       (begin (optimize-code!) (bytes))
       '(#x60 #x60))

(reset-emitter!)
(lda-imm! 7)
(pha!)
(pla!)
(sta-zp! #x90)
(rts!)
(check "PHA/PLA pair removed"
       (begin (optimize-code!) (bytes))
       '(#xA9 #x07 #x85 #x90 #x60))

(reset-emitter!)
(lda-zp! #x90)
(cmp-imm! 0)
(lda-imm! 0)
(rts!)
(check "CMP #0 becomes SEC"
       (begin (optimize-code!) (bytes))
       '(#xA5 #x90 #x38 #xA9 #x00 #x60))

(reset-emitter!)
(lda-zp! #x91)
(sta-zp! #x90)
(lda-zp! #x90)
(lda-imm! 0)
(rts!)
(check "STA/LDA reload removed"
       (begin (optimize-code!) (bytes))
       '(#xA5 #x91 #x85 #x90 #xA9 #x00 #x60))

(reset-emitter!)
(define-label! 'RET)
(rts!)
(define-label! 'ENTRY)
(jmp! 'RET)
(define-label! 'AFTER)
(lda-imm! 1)
(rts!)
(check "JMP to RTS becomes RTS"
       (take-n (begin (optimize-code!) (bytes)) 2)
       '(#x60 #x60))

(compile-ok? '((define (unused) (return 1))
               (return 42)))
(check "unused procedure removed"
       (alist-ref-default 'unused labels #f) #f)

(compile-ok? '((define (used) (return 1))
               (return (call used))))
(check "called procedure kept"
       (number? (alist-ref-default 'used labels #f)) #t)

(compile-ok? '((define (provider)
                 (define shared 7)
                 (return 0))
               (define (consumer) (return shared))
               (return (call consumer))))
(check "procedure defining shared global kept"
       (number? (alist-ref-default 'provider labels #f)) #t)

(compile-ok? '((return (+ 2 3))))
(check "fold + emits 5" (bytes-contain? '(#xA9 #x05)) #t)

(compile-ok? '((return (- 0 1))))
(check "fold - wraps to 255" (bytes-contain? '(#xA9 #xFF)) #t)

(compile-ok? '((return (+ 200 100))))
(check "fold + wraps to 44" (bytes-contain? '(#xA9 #x2C)) #t)

(compile-ok? '((return (* 16 16))))
(check "fold * wraps to 0" (bytes-contain? '(#xA9 #x00)) #t)

(compile-ok? '((label START) (goto END) (label END)))
(check "trailing label maps to final RTS"
       (alist-ref-default 'END labels #f)
       (- code-len 1))
(check "redundant JMP to trailing label removed" (bytes-contain? '(#x4C)) #f)

;; ---------------------------------------------------------------------
;; Error paths / hardening
;; ---------------------------------------------------------------------
(check-true "byte literal 256 rejected" (pair? (compile-errors '((return 256)))))
(check-true "negative literal rejected" (pair? (compile-errors '((return -1)))))
(check-true "bad poke address rejected" (pair? (compile-errors '((poke 70000 1)))))
(check-true "poke needs literal" (pair? (compile-errors '((poke (+ 1 2) 3)))))
(check-true "variadic + rejected" (pair? (compile-errors '((return (+ 1 2 3))))))
(check-true "extra if arg rejected" (pair? (compile-errors '((if 1 2 3 4)))))
(check-true "malformed not rejected" (pair? (compile-errors '((return (not))))))
(check-true "malformed let reported, no crash"
            (pair? (compile-errors '((let (x) (return 1))))))
(check-true "missing return arg rejected"
            (pair? (compile-errors '((return)))))
(check-true "bad goto rejected" (pair? (compile-errors '((goto 1)))))
(check-true "reserved label rejected"
            (pair? (compile-errors '((label %%bad) (return 1)))))
(check-true "duplicate parameter rejected"
            (pair? (compile-errors '((define (f x x) (return x))))))
(check-true "duplicate procedure rejected"
            (pair? (compile-errors
                    '((define (f) (return 1))
                      (define (f) (return 2))))))
(check-true "unknown procedure rejected"
            (pair? (compile-errors '((return (call nope 1))))))
(check-true "arity mismatch rejected"
            (pair? (compile-errors '((define (f x) (return x))
                                    (return (call f 1 2))))))
(check-true "non-tail recursion accepted"
            (compile-ok?
             '((define (fact n)
                 (if (= n 0) (return 1))
                 (return (* n (call fact (- n 1)))))
               (return (call fact 5)))))
(check-true "tail recursion accepted"
            (compile-ok?
             '((define (count n)
                 (if (zero? n)
                     (return 0)
                     (return (call count (- n 1)))))
               (return (call count 5)))))
(check-true "lambda and funcall compile"
            (compile-ok?
             '((define f (lambda (x) (+ x 1)))
               (return (funcall f 2)))))
(check-true "memory page access compiles"
            (compile-ok?
             '((mem-write 3 32 77) (return (mem-read 3 32)))))
(check-true "forward call accepted"
            (compile-ok? '((label START)
                           (return (call later 1))
                           (define (later n) (return (+ n 1))))))

(check-true "100 sibling lets reuse let arena"
            (compile-ok?
             (list
              (cons 'begin
                    (let loop ((i 0) (acc '()))
                      (if (= i 100) (reverse acc)
                          (loop (+ i 1)
                                (cons `(let ((x ,i)) (poke 1536 x)) acc))))))))
(opcode-test "php!" (lambda () (php!)) '(#x08))
(opcode-test "plp!" (lambda () (plp!)) '(#x28))
(opcode-test "rti!" (lambda () (rti!)) '(#x40))
(opcode-test "lda absolute" (lambda () (lda-abs! #x1234)) '(#xAD #x34 #x12))
(opcode-test "sta absolute" (lambda () (sta-abs! #x1234)) '(#x8D #x34 #x12))
(opcode-test "ldx absolute" (lambda () (ldx-abs! #x1234)) '(#xAE #x34 #x12))
(opcode-test "ldy absolute" (lambda () (ldy-abs! #x1234)) '(#xAC #x34 #x12))
(opcode-test "stx absolute" (lambda () (stx-abs! #x1234)) '(#x8E #x34 #x12))
(opcode-test "sty absolute" (lambda () (sty-abs! #x1234)) '(#x8C #x34 #x12))
(check-true "absolute register statements compile"
            (compile-ok?
             '((label START)
               (lda 1536) (sta 1537)
               (ldx 1538) (stx 1539)
               (ldy 1540) (sty 1541)
               (return 0))))

(check-true "DLI handler compiles"
            (compile-ok?
             '((define (dli) (php) (pha) (pla) (plp) (rti))
               (label START)
               (dli! dli)
               (return 0))))
(let ((a (+ ORG (alist-ref-default 'dli labels 0))))
  (check-true "DLI vector points at handler"
              (bytes-contain?
               (list #xA9 (bitwise-and a #xFF) #x8D 0 2
                     #xA9 (arithmetic-shift a -8) #x8D 1 2))))
(check-true "DLI handler uses RTI" (bytes-contain? '(#x08 #x28 #x40)))

(check-true "interrupt vector compiles"
            (compile-ok?
             '((define (timer) (php) (pha) (pla) (plp) (rti))
               (label START)
               (vector! 530 timer)
               (return 0))))
(let ((a (+ ORG (alist-ref-default 'timer labels 0))))
  (check-true "interrupt vector points at handler"
              (bytes-contain?
               (list #xA9 (bitwise-and a #xFF) #x8D 18 2
                     #xA9 (arithmetic-shift a -8) #x8D 19 2))))
(check "interrupt vector rejects a non-procedure"
       (begin
         (reset-emitter!)
         (compile-errors '((label START) (vector! 530 missing)))
         (and (pair? errors) #t))
       #t)

(check-true "macro expansion skips procedure parameter names"
            (compile-ok?
             '((define-macro (m) 5)
               (define (id m) (return m))
               (label START)
               (call id 7))))
(check-true "macro expansion skips let binding names"
            (compile-ok?
             '((define-macro (m) 5)
               (define (f) (let ((m 2)) (return m)))
               (label START)
               (call f))))

(check "vector! rejects address 65535"
       (begin
         (reset-emitter!)
         (compile-errors '((define (h) (rti))
                           (label START)
                           (vector! 65535 h)))
         (pair? errors))
       #t)
(check "duplicate let binding rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((label START)
                           (return (let ((x 1) (x 2)) x))))
         (pair? errors))
       #t)
(check "let binding with extra element rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((label START)
                           (return (let ((x 1 2)) x))))
         (pair? errors))
       #t)

(check "call with #f name is rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((label START) (call #f)))
         (pair? errors))
       #t)
(check "lda #f is rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((label START) (lda #f)))
         (pair? errors))
       #t)
(check "goto #f is rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((label START) (goto #f)))
         (pair? errors))
       #t)
(check "vector! with #f handler is rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((label START) (vector! 530 #f)))
         (pair? errors))
       #t)

(check "improper argument list is rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((define (f x) (return x))
                           (label START)
                           (return (call f 1 . 2))))
         (pair? errors))
       #t)

(check "macro wrong arity is rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((define-macro (m a) a)
                           (label START)
                           (return (m))))
         (pair? errors))
       #t)
(check "macro transformer exception is rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((define-macro (m) (error "boom"))
                           (label START)
                           (return (m))))
         (pair? errors))
       #t)
(check "macro expansion loop is rejected"
       (begin
         (reset-emitter!)
         (compile-errors '((define-macro (m) (list 'm))
                           (label START)
                           (return (m))))
         (pair? errors))
       #t)

(reset-emitter!)
(set! memory-model 'xe)
(set! code-len #x2000)          ; here = $4000
(set! code-vec #f)
(compile-bank! '1 #f)
(check-true "direct bank! above $4000 rejected" (pair? errors))
(set! memory-model 'xl)

(check-true "cross-procedure goto rejected"
            (pair? (compile-errors
                    '((define (f) (goto L))
                      (label L)
                      (return 0)))))
(check-true "label/goto in same procedure accepted"
            (compile-ok?
             '((define (f) (goto L) (label L) (return 1))
               (return 0))))

;; ---------------------------------------------------------------------
;; Bank switching
;; ---------------------------------------------------------------------
(set! memory-model 'xl)
(check-true "bank! is a no-op on xl"
            (compile-ok? '((bank! 0) (return 0))))
(set! memory-model 'xe)
(check-true "bank! range checked" (pair? (compile-errors '((bank! 4)))))
(check-true "xe bank! compiles" (compile-ok? '((bank! 1) (return 0))))
(check-true "xe bank! sets D2-D3"
            (bytes-contain? '(#x29 #x03 #x0A #x0A #x85 #x81
                              #xAD #x01 #xD3 #x29 #xC3 #x05 #x81
                              #x8D #x01 #xD3)))
(check-true "xe bank-base! compiles" (compile-ok? '((bank-base!) (return 0))))
(check-true "xe bank-base! sets D4-D5"
            (bytes-contain? '(#xAD #x01 #xD3 #x29 #xC3
                              #x09 #x30 #x8D #x01 #xD3)))
(set! memory-model 'rambo)
(check-true "rambo bank! compiles" (compile-ok? '((bank! 5) (return 0))))
(check-true "rambo preserves OS bits"
            (bytes-contain? '(#xAD #x01 #xD3 #x29 #x83)))
(set! memory-model '320xe)
(check-true "320xe bank! compiles" (compile-ok? '((bank! 5) (return 0))))
(check-true "320xe preserves low bits"
            (bytes-contain? '(#xAD #x01 #xD3 #x29 #x03)))
(set! memory-model 'xl)

;; ---------------------------------------------------------------------
;; screen! and XEX output
;; ---------------------------------------------------------------------
(check-true "constant screen! uses direct pointer store"
            (begin
              (compile-ok? '((screen! 1 2 3)))
              (and (bytes-contain? '(#xA9 #x03 #xA0 #x2A #x91 #xCF))
                   (not (bytes-contain? '(#x26))))))
(check-true "constant screen! crossing page uses temp pointer"
            (begin
              (compile-ok? '((screen! 12 15 39)))
              (and (bytes-contain? '(#xA5 #xD0 #x18 #x69 #x01 #x85 #x83))
                   (bytes-contain? '(#xA0 #xEF #x91 #x82)))))
(check-true "runtime screen! compiles"
            (compile-ok? '((define r 1) (define c 2)
                           (screen! r c 3))))
(check-true "runtime screen! uses ROL" (bytes-contain? '(#x26)))
(check-true "runtime screen! bounds checks row/column"
            (and (bytes-contain? '(#xC9 #x18))
                 (bytes-contain? '(#xC9 #x28))))
(check-true "constant aset! uses absolute store"
            (begin
              (compile-ok? '((aset! 2048 3 9)))
              (bytes-contain? '(#xA9 #x09 #x8D #x03 #x08))))
(check-true "variable aset! uses indexed store"
            (begin
              (compile-ok? '((define i 3) (aset! 2048 i 9)))
              (bytes-contain? '(#x9D #x00 #x08))))
(check-true "constant abyte uses absolute load"
            (begin
              (compile-ok? '((return (abyte 2048 3))))
              (bytes-contain? '(#xAD #x03 #x08))))
(check-true "variable abyte uses indexed load"
            (begin
              (compile-ok? '((define i 3) (return (abyte 2048 i))))
              (bytes-contain? '(#xBD #x00 #x08))))
(check-true "constant quotient by power of two uses LSR"
            (begin
              (compile-ok? '((define i 9) (return (quotient i 8))))
              (bytes-contain? '(#x4A))))
(check-true "constant modulo by power of two uses AND"
            (begin
              (compile-ok? '((define i 9) (return (modulo i 16))))
              (bytes-contain? '(#x29 #x0F))))
(check-true "constant quotient by zero returns zero"
            (begin
              (compile-ok? '((define i 9) (return (quotient i 0))))
              (bytes-contain? '(#xA9 #x00))))

(check-true "XEX written" (compile-ok? '((label START) (return 1))))
(let ((data (call-with-input-file "test-out.xex"
              (lambda (p)
                (let loop ((acc '()))
                  (let ((b (read-byte p)))
                    (if (eof-object? b) (reverse acc)
                        (loop (cons b acc)))))))))
  (check "XEX magic" (take-n data 2) '(#xFF #xFF))
  (check "XEX RUNAD signature" (take-n (list-tail data (- (length data) 6)) 4)
         '(#xE0 #x02 #xE1 #x02))
  (check "XEX run address is ORG"
         (list (list-ref data (- (length data) 2))
               (list-ref data (- (length data) 1)))
         (list (bitwise-and ORG #xFF) (arithmetic-shift ORG -8))))

(delete-file* "test-out.xex")

(print "---")
(print "passed: " passed ", failed: " failed)
(if (> failed 0) (exit 1))
