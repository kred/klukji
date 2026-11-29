;;; Native `case` probe: numeric dispatch with single and multi-datum clauses.
(define-abs x 0)

(define-abs (choose n)
  (case n
    ((1) (set! x 10))
    ((2 3) (set! x 20))
    (else (set! x 30)))
  (return 0))

(call choose 1)
(poke 1536 x)
(call choose 2)
(poke 1537 x)
(call choose 3)
(poke 1538 x)
(call choose 9)
(poke 1539 x)
(label DONE) (goto DONE)
