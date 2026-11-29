;;; Partition demo: plus1 is moved to bank 2 by partition.py, while dummy
;;; keeps it bounded in the compiler's procedure map.
(define (plus1 n) (return (+ n 1)))
(define (dummy n) (return n))
(poke 1536 (call plus1 41))
(label DONE) (goto DONE)
