(define make-adder2
  (lambda (n m)
    (lambda (a b) (+ (+ n m) (+ a b)))))
(define f (funcall make-adder2 5 10))
(poke 2304 (funcall f 1 2))
(while (= 1 1) 0)
