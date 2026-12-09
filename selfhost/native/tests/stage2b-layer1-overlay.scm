;;; stage2b-layer1-overlay.scm -- S0-source probe for the $8000 expander.
;;; Exercises when/unless/cond/case, multi-form bodies, false branches,
;;; nesting, a complex case key, and a cond without else.
;;; Expected: $0900 = 42.
(define r 0)
(defun main () (begin
(when 1 (set! r 3) (set! r (+ r 4)))
(when 0 (set! r 99))
(unless 0 (set! r (+ r 10)))
(unless 1 (set! r 99))
(cond ((= r 17) (set! r (+ r 5))) (else (set! r 99)))
(case (+ 1 2) ((1 2) (set! r 99)) ((3 4) (set! r (+ r 10))) (else (set! r 99)))
(cond ((= 1 2) (set! r 99)))
(cond ((= 1 2) (set! r 99)) (else (set! r (+ r 10))))
(poke 2304 r) 0))
(main)
