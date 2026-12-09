;;; Named let with a non-final recursive call: (+ EXPR (loop ...)).
;;; Expected: $0900 = 5, $0901 = 507.
(defun count5 () (begin (let loop ((i 0)) (if (< i 5) (+ 1 (loop (1+ i))) 0))))
(poke 2304 (count5))
(defun count5b () (begin (let loop ((i 0) (a 10)) (if (< i 5) (begin (set! a (+ a 1)) (+ 10 (loop (1+ i) a))) 7))))
(poke 2305 (count5b))
(while (= 1 1) 0)
