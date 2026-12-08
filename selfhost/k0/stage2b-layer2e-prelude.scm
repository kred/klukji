;;; Named let with a begin prelude before the if/unless.
;;; The prelude runs on the final iteration too, so both sums are
;;; 0+1+2+3+4+5 = 15.
(define acc 0)
(let loop ((i 0))
  (begin
    (set! acc (+ acc i))
    (if (< i 5) (loop (1+ i)) 0)))
(poke 2304 acc)
(define acc2 0)
(let loop2 ((i 0))
  (begin
    (set! acc2 (+ acc2 i))
    (unless (> i 4) (loop2 (1+ i)))))
(poke 2305 acc2)
(while (= 1 1) 0)
