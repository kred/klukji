;;; overlay-load.scm -- read D:OVERLAY.BIN into 130XE bank 2 at $4000.

(define-abs-word ov-off 0)
(define-abs-word ov-ch 0)
(define-abs-word ov-dst 0)

(define-abs (make-ovl-name)
  (aset! 48960 0 68) (aset! 48960 1 58) (aset! 48960 2 79)
  (aset! 48960 3 86) (aset! 48960 4 69) (aset! 48960 5 82)
  (aset! 48960 6 76) (aset! 48960 7 65) (aset! 48960 8 89)
  (aset! 48960 9 46) (aset! 48960 10 66) (aset! 48960 11 73)
  (aset! 48960 12 78) (aset! 48960 13 155)
  (return 0))

(define-word (load-overlay)
  (call make-ovl-name)
  (call open-in)
  ;; The first bank-2 write after DOS is dropped on hardware.  Prime it so
  ;; the overlay's entry byte at $4000 is the real first byte.
  (poke 54017 (bor (band (peek 54017) 207) 8))
  (mem-write 64 0 0)
  (poke 54017 (bor (band (peek 54017) 195) 48))
  (set-word! ov-off 0)
  (set-word! in-eof 0)
  (label OV-LOOP)
  (if (< (whigh ov-off) 64)
      (begin
        (set-word! ov-ch (call-word get-ch))
        (if (neq? (wlow in-eof) 0) (goto OV-DONE))
        (set-word! ov-dst (w+ 16384 ov-off))
        (poke 54017 (bor (band (peek 54017) 207) 8))
        (mem-write (whigh ov-dst) (wlow ov-dst) (wlow ov-ch))
        (poke 54017 (bor (band (peek 54017) 195) 48))
        (set-word! ov-off (w+ ov-off 1))
        (goto OV-LOOP)))
  (label OV-DONE)
  (call close-in)
  (call make-name)
  (return-word 0))
