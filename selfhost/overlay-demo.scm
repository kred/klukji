;;; overlay-demo.scm -- resident code calls a routine in 130XE bank 2.
;;;
;;; The overlay is six bytes at $4000:
;;;   LDA #2; CLC; ADC #3; STA $0600; RTS
;;; Resident code copies it into bank 2, selects bank 2, calls it, and
;;; returns to base memory.  This is the same call path the segmented
;;; compiler will use for cold feature code.

(define (bank2-on)
  (poke 54017 (bor (band (peek 54017) 207) 8))
  (return 0))

(define (bank2-off)
  (poke 54017 (bor (band (peek 54017) 195) 48))
  (return 0))

(call bank2-on)
(poke 16384 169) (poke 16385 2)
(poke 16386 24)
(poke 16387 105) (poke 16388 3)
(poke 16389 141) (poke 16390 0) (poke 16391 6)
(poke 16392 96)
(call bank2-off)

(call bank2-on)
(jsr 16384)
(call bank2-off)

(poke 1537 (peek 1536))
(label DONE) (goto DONE)
