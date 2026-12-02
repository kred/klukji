;; Native symbol/interning runtime (compiler builtins do the string work).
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

;; Target versions of the optimizer's instruction helpers.
(define-abs-word (assv key lst)
  (if (null? lst) (return-word 0))
  (if (w= (car (car lst)) key) (return-word (car lst)))
  (return-word (call-word assv key (cdr lst))))

(portable-word opcode-length)
(define (opcode-length name)
  (let ((hit (assv name opcode-table)))
    (and hit (caddr hit))))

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
(portable-word insn-length)
(define (insn-length insn)
  (if (eq? (insn-op insn) 'data)
      (vector-length (insn-arg insn))
      (opcode-length (insn-op insn))))

;; The body below is the unmodified compute-code-offsets from compiler.scm.
(portable-word compute-code-offsets)
(define (compute-code-offsets insns deleted)
  ;; offset[i] is the address (relative to ORG) of instruction i in the new
  ;; layout.  Instructions marked deleted map to the next live instruction;
  ;; offset[n] is the total live length.
  (let* ((n (vector-length insns))
         (prefix (make-vector (+ n 1) 0))
         (next-live (make-vector (+ n 1) n))
         (offsets (make-vector (+ n 1) 0)))
    (let ((total
           (let loop ((i 0) (acc 0))
             (if (= i n)
                 acc
                 (begin
                   (vector-set! prefix i acc)
                   (loop (+ i 1)
                         (+ acc (if (vector-ref deleted i)
                                    0
                                    (insn-length (vector-ref insns i))))))))))
      (vector-set! prefix n total)
      (vector-set! next-live n n)
      (let loop ((i (- n 1)))
        (when (>= i 0)
          (vector-set! next-live i
                       (if (vector-ref deleted i)
                           (vector-ref next-live (+ i 1))
                           i))
          (loop (- i 1))))
      (let loop ((i 0))
        (when (< i n)
          (vector-set! offsets i
                       (vector-ref prefix (vector-ref next-live i)))
          (loop (+ i 1))))
      (vector-set! offsets n total)
      offsets)))

(define-abs-word opcode-table 0)
(define-abs-word bigvec 0)
(define-abs-word insns 0)
(define-abs-word deleted 0)
(define-abs-word offsets 0)
(define-abs-word co-dummy 0)

(set-word! symbol-table 0)
(set-word! opcode-table
           (cons (cons 'LDA-IMM (cons 169 (cons 2 0)))
                 (cons (cons 'RTS (cons 96 (cons 1 0))) 0)))
(set-word! bigvec (make-vector 300 0))
(set-word! insns
           (vector (vector 'data bigvec 0 0)
                   (vector 'RTS 0 0 300)
                   (vector 'LDA-IMM 5 0 301)))
(set-word! deleted (vector 0 0 0))
(set-word! offsets (call-word compute-code-offsets insns deleted))

(call make-out-name)
(call open-out)
(set-word! co-dummy (call-word out-byte (wlow (vector-ref offsets 0))))
(set-word! co-dummy (call-word out-byte (wlow (vector-ref offsets 1))))
(set-word! co-dummy (call-word out-byte (wlow (vector-ref offsets 2))))
(set-word! co-dummy (call-word out-byte (wlow (vector-ref offsets 3))))
(set-word! co-dummy (call-word out-byte (whigh (vector-ref offsets 0))))
(set-word! co-dummy (call-word out-byte (whigh (vector-ref offsets 1))))
(set-word! co-dummy (call-word out-byte (whigh (vector-ref offsets 2))))
(set-word! co-dummy (call-word out-byte (whigh (vector-ref offsets 3))))
(call close-out)
(label DONE) (goto DONE)
