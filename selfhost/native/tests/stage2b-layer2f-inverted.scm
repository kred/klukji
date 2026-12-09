;;; Named let with inverted if branches: base first, loop second.
;;; Expected: $0900 = 10, $0901 = 110 (10 + 100 from the begin base).
(define acc 0)
(let loop ((i 0))
  (if (> i 4)
      acc
      (begin (set! acc (+ acc i)) (loop (1+ i)))))
(poke 2304 acc)
(define acc2 0)
(let loop2 ((i 0))
  (if (> i 4)
      (begin (set! acc2 (+ acc2 100)) acc2)
      (begin (set! acc2 (+ acc2 i)) (loop2 (1+ i)))))
(poke 2305 acc2)
(while (= 1 1) 0)
