;;; Layer-3c: argument-carrying dynamic funcall on named procedures.
(defun add1 (x) (poke 2304 (+ x 1)))
(defun add2 (x) (poke 2304 (+ x 2)))
(define f 2)
(funcall f 5)
(while (= 1 1) 0)
