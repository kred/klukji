;; Unsigned word less-than in an if condition.
(if (w< 3 5) (poke 1536 1) (poke 1536 0))
(if (w< 5 3) (poke 1537 1) (poke 1537 0))
(label DONE) (goto DONE)
