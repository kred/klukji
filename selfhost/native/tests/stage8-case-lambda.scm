(define f
  (case-lambda
    ((x) (+ x 1))
    ((x y) (+ x y))))
(poke 2304 (f 41))
(poke 2305 (f 20 22))
(while (= 1 1) 0)
