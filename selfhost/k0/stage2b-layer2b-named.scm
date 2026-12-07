;;; Named let with a begin-wrapped recursive branch.
;;; Expected: $0900 = 10 (0+1+2+3+4).
(define acc 0)
(let loop ((i 0))
  (if (< i 5)
      (begin
        (set! acc (+ acc i))
        (loop (1+ i)))
      0))
(poke 2304 acc)
(while (= 1 1) 0)
