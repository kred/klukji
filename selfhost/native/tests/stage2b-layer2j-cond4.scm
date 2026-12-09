;;; Named let with TWO exit clauses before the else loop clause.
;;; Form 1: accumulate 0+1+2=3, exit clause 2 (= i 3) fires: acc=103.
;;; Form 2: tested loop clause second, else clause last (unreached): 10.
(define acc 0)
(let loop ((i 0))
  (cond ((> i 4) acc)
        ((= i 3) (begin (set! acc (+ acc 100)) acc))
        (else (begin (set! acc (+ acc i)) (loop (1+ i))))))
(poke 2304 acc)
(define acc2 0)
(let loop2 ((i 0))
  (cond ((> i 4) acc2)
        ((< i 5) (begin (set! acc2 (+ acc2 i)) (loop2 (1+ i))))
        (else 99)))
(poke 2305 acc2)
(while (= 1 1) 0)
