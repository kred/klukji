;;; Layer-2 overlay probe: let*, letrec, named let, internal define.
;;; Expected bytes: $0900..$0903 = 5, 5, 10, 7.
(define r 0)
(defun main () (begin
(let* ((a 2) (b (+ a 3))) (poke 2304 b))
(letrec ((c 1) (d (+ c 4))) (poke 2305 d))
(let loop ((i 0) (acc 0))
(if (< i 5) (loop (1+ i) (+ acc i)) (poke 2306 acc)))
(define t 7)
(poke 2307 t)
0))
(main)
(while (= 1 1) 0)
