(define-macro inc (x) ` (+ , x 1))
(define-macro dbl (x) ` (+ , x , x))
(poke 2304 (dbl (inc 20)))
(while (= 1 1) 0)
