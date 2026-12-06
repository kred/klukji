(define-macro add (a b) (+ a b))
(poke 2304 (add 20 (add 10 12)))
(while (= 1 1) 0)
