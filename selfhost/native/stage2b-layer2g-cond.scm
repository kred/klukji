;;; Named let with a cond body: first clause loops, else is the base.
;;; Expected: $0900 = 10, $0901 = 110 (5*2 + 100 from the else base).
(define acc 0)
(let loop ((i 0))
  (cond ((< i 5) (begin (set! acc (+ acc i)) (loop (1+ i))))
        (else acc)))
(poke 2304 acc)
(define acc2 0)
(let loop2 ((i 0))
  (cond ((< i 5) (begin (set! acc2 (+ acc2 2)) (loop2 (1+ i))))
        (else (set! acc2 (+ acc2 100)))))
(poke 2305 acc2)
(while (= 1 1) 0)
