;;; expand-runtime.scm -- list mapping for the native expand-quote pass.
;;; q-map iterates with an explicit frame stack so recursive expansion of a
;;; nested list cannot overwrite the outer list's remaining input or output.

(define-abs-word xq-err 0)
(define-abs-word qm-stack 0)
(define-abs-word qm-depth 0)
(define-abs-word qm-l 0)
(define-abs-word qm-v 0)
(define-abs-word qm-r 0)
(define-abs-word qm-cell 0)
(define-abs-word qm-tail 0)

(define-word (xq-fail)
  (set-word! xq-err 1)
  (return-word 0))

(define-word (qm-init)
  (if (zero? (wlow qm-stack))
      (if (zero? (whigh qm-stack))
          (begin
            (set-word! qm-stack (call-word valloc 96))
            (set-word! qm-depth 0))))
  (return-word 0))

(define-word (qm-push w)
  (call-word vset qm-stack qm-depth w)
  (call-word vset qm-stack (w+ qm-depth 1) 0)
  (call-word vset qm-stack (w+ qm-depth 2) 0)
  (set-word! qm-depth (w+ qm-depth 3))
  (return-word 0))

(define-word (qm-pop)
  (set-word! qm-depth (w- qm-depth 3))
  (return-word 0))

(define-word (q-map lst)
  (call-word qm-init)
  (call-word qm-push lst)
  (label QML)
  (set-word! qm-l (call-word vref qm-stack (w- qm-depth 3)))
  (if (neq? (wlow (call-word ast-null? qm-l)) 0)
      (begin
        (set-word! qm-r (call-word vref qm-stack (w- qm-depth 2)))
        (call-word qm-pop)
        (return-word qm-r)))
  (set-word! qm-v (call-word xq-quote (car qm-l)))
  (set-word! qm-l (call-word vref qm-stack (w- qm-depth 3)))
  (set-word! qm-cell (cons qm-v 0))
  (set-word! qm-tail (call-word vref qm-stack (w- qm-depth 1)))
  (if (or (neq? (wlow qm-tail) 0) (neq? (whigh qm-tail) 0))
      (begin
        (mem-write (whigh (w+ qm-tail 3)) (wlow (w+ qm-tail 3))
                   (wlow qm-cell))
        (mem-write (whigh (w+ qm-tail 4)) (wlow (w+ qm-tail 4))
                   (whigh qm-cell)))
      (call-word vset qm-stack (w- qm-depth 2) qm-cell))
  (call-word vset qm-stack (w- qm-depth 1) qm-cell)
  (call-word vset qm-stack (w- qm-depth 3) (cdr qm-l))
  (goto QML))
