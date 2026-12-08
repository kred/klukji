;;; Named let with an unless body and no explicit base.
;;; Expected: $0900 = 10 (0+1+2+3+4).
(define acc 0)
(let loop ((i 0))
  (unless (> i 4)
    (begin
      (set! acc (+ acc i))
      (loop (1+ i)))))
(poke 2304 acc)
(while (= 1 1) 0)
