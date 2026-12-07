(define f
  (case-lambda
    ((x) (+ x 1))
    ((x y) (+ x y))
    ((x . rest) (+ x (length rest)))))
(poke 2304 (f 41))
(poke 2305 (f 20 22))
(poke 2306 (f 40 1 2))
(while (= 1 1) 0)
