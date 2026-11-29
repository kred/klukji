;;; Partition demo: inc and twice-inc move to bank 2.  twice-inc calls inc
;;; twice, so the linker relocates an internal JSR.  dummy bounds twice-inc.
(define (inc n) (return (+ n 1)))
(define (twice-inc n) (return (call inc (call inc n))))
(define (dummy n) (return n))
(poke 1536 (call twice-inc 40))
(label DONE) (goto DONE)
