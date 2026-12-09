(define (classify n)
  (cond ((= n 1) 10)
        ((= n 2) 20)
        (else 30)))

(define (main)
  ;; multi-form body plus and/or short-circuit
  (when (and (= 1 1) (or (= 2 2) (= 3 4)))
    (poke 2304 (call classify 2))
    (poke 2307 1))
  (unless (= 1 0) (poke 2305 7))
  ;; case with a repeated key expression
  (case (abyte 2304 0)
    ((19 20) (poke 2306 9))
    (else (poke 2306 0))))

(main)
(while (= 1 1) 0)
