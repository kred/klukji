;; Native symbol/interning runtime.
(define-abs-word symbol-table 0)
(define-abs-word (string->symbol s)
  (let-word ((p symbol-table))
    (label sym-loop)
    (if (null? p)
        (let-word ((sym (%make-symbol s)))
          (set-word! symbol-table (cons sym symbol-table))
          (return-word sym))
        (if (string=? (symbol->string (car p)) s)
            (return-word (car p))
            (begin (set-word! p (cdr p)) (goto sym-loop))))))

;; Target list/association support.
(define-abs-word (append a b)
  (if (null? a) (return-word b))
  (return-word (cons (car a) (call-word append (cdr a) b))))

(define-abs-word (memv x lst)
  (if (null? lst) (return-word 0))
  (if (w= (car lst) x) (return-word lst))
  (return-word (call-word memv x (cdr lst))))

;; Instruction accessors.
(portable-word make-insn)
(define (make-insn op arg labels start)
  (vector op arg labels start))
(portable-word insn-op)
(define (insn-op insn) (vector-ref insn 0))
(portable-word insn-arg)
(define (insn-arg insn) (vector-ref insn 1))
(portable-word insn-labels)
(define (insn-labels insn) (vector-ref insn 2))
(portable-word insn-start)
(define (insn-start insn) (vector-ref insn 3))

;; The body below is the unmodified fixups-on-boundaries? from compiler.scm.
(portable-word fixups-on-boundaries?)
(define (fixups-on-boundaries? fs consumed)
  (or (null? fs)
      (and (memv (cdr (car fs)) consumed)
           (fixups-on-boundaries? (cdr fs) consumed))))

;; The body below is the unmodified entry-map from compiler.scm.
(portable-word entry-map)
(define (entry-map insns deleted)
  ;; Labels on deleted instructions move to the next live instruction.  A
  ;; rewrite may only delete/replace an instruction when no label (including
  ;; one carried over a deleted gap) enters there.
  (let* ((n (vector-length insns))
         (entry (make-vector n #f))
         (pending '()))
    (let loop ((i 0))
      (when (< i n)
        (set! pending (append pending
                              (insn-labels (vector-ref insns i))))
        (unless (vector-ref deleted i)
          (vector-set! entry i (pair? pending))
          (set! pending '()))
        (loop (+ i 1))))
    entry))

(define-abs-word em-insns 0)
(define-abs-word em-deleted 0)
(define-abs-word em-deleted2 0)
(define-abs-word em-entry2 0)
(define-abs-word em-entry 0)
(define-abs-word em-dummy 0)
(define-abs-word fs-good 0)
(define-abs-word fs-bad 0)

(set-word! symbol-table 0)
(set-word! em-insns
           (vector (vector 'RTS 0 0 0)
                   (vector 'RTS 0 (cons 'L1 0) 1)
                   (vector 'RTS 0 (cons 'L2 0) 2)))
(set-word! em-deleted (vector 0 1 0))
(set-word! em-entry (call-word entry-map em-insns em-deleted))
(set-word! em-deleted2 (vector 0 0 0))
(set-word! em-entry2 (call-word entry-map em-insns em-deleted2))
(set-word! fs-good
           (cons (cons 'L1 1) (cons (cons 'L2 3) 0)))
(set-word! fs-bad (cons (cons 'L1 2) 0))

(call make-out-name)
(call open-out)
(set-word! em-dummy (call-word out-byte (wlow (vector-ref em-entry 0))))
(set-word! em-dummy (call-word out-byte (wlow (vector-ref em-entry 1))))
(set-word! em-dummy (call-word out-byte (wlow (vector-ref em-entry 2))))
(set-word! em-dummy (call-word out-byte (wlow (vector-ref em-entry2 0))))
(set-word! em-dummy (call-word out-byte (wlow (vector-ref em-entry2 1))))
(set-word! em-dummy (call-word out-byte (wlow (vector-ref em-entry2 2))))
(set-word! em-dummy
           (call-word out-byte
                      (if (call-word fixups-on-boundaries? fs-good (cons 1 (cons 3 0)))
                          1 0)))
(set-word! em-dummy
           (call-word out-byte
                      (if (call-word fixups-on-boundaries? fs-bad (cons 1 0))
                          1 0)))
(call close-out)
(label DONE) (goto DONE)
