;;; Layer-3b slice: named no-capture lambda and argument-carrying funcall.
;;; (define add5 (lambda (x) ...)) becomes (defun add5 ...).
(define add5 (lambda (x) (+ x 5)))
(poke 2304 (funcall add5 2))
(while (= 1 1) 0)
