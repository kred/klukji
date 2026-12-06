(define make-adder
  (lambda (n)
    (lambda (x) (+ n x))))
(define add5 (funcall make-adder 5))
(poke 2304 (funcall add5 3))
(while (= 1 1) 0)
