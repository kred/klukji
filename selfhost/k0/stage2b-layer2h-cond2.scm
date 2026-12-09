;;; Named let with exit clause first and else loop clause second.
;;; Expected: $0900 = 10, $0901 = 100.
(define acc 0)
(let loop ((i 0))
  (cond ((> i 4) acc)
        (else (begin (set! acc (+ acc i)) (loop (1+ i))))))
(poke 2304 acc)
(define acc2 0)
(let loop2 ((i 0))
  (cond ((> i 4) (begin (set! acc2 (+ acc2 100)) acc2))
        (else (loop2 (1+ i)))))
(poke 2305 acc2)
(while (= 1 1) 0)
