;;; Layer-3a probe: first-class named procedures and funcall.
;;; a=id0, b=id1; f holds 1, so (funcall f) calls b; (funcall a) calls a.
(defun a () (poke 2304 7))
(defun b () (poke 2305 9))
(define f 1)
(funcall f)
(funcall a)
(while (= 1 1) 0)
