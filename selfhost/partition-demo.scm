;;; Partition demo: inc, twice-inc, and branchy move to bank 2.
;;; twice-inc calls inc twice, so the linker relocates an internal JSR.
;;; branchy uses if/while, so its relocated conditional JMPs are exercised.
(define (inc n) (return (+ n 1)))
(define (twice-inc n) (return (call inc (call inc n))))
(define (branchy n)
  (let ((acc 0))
    (while (> n 0)
      (if (= (band n 1) 0)
          (set! acc (+ acc n))
          (set! acc (+ acc 1)))
      (set! n (- n 1)))
    (return acc)))
(define (dummy n) (return n))
(poke 1536 (call twice-inc 40))
(poke 1537 (call branchy 5))
(label DONE) (goto DONE)
