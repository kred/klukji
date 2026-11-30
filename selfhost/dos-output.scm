;;; dos-output.scm -- write bytes to D2:OUTPUT.XEX through DOS CIO.

(define-abs-word out-len 0)

(define-abs (make-out-name)
  (aset! 48992 0 68) (aset! 48992 1 50) (aset! 48992 2 58)
  (aset! 48992 3 79) (aset! 48992 4 85) (aset! 48992 5 84)
  (aset! 48992 6 80) (aset! 48992 7 85) (aset! 48992 8 84)
  (aset! 48992 9 46) (aset! 48992 10 88) (aset! 48992 11 69)
  (aset! 48992 12 88) (aset! 48992 13 155)
  (return 0))

(define-abs (open-out)
  (poke 866 3)
  (poke 868 96) (poke 869 191)
  (poke 872 0) (poke 873 0)
  (poke 874 8) (poke 875 0)
  (poke 1538 32) (ldx 1538) (jsr 58454)
  (sty 1537)
  (return 0))

(define-abs (close-out)
  (poke 866 12)
  (poke 1538 32) (ldx 1538) (jsr 58454)
  (return 0))

(define-abs (put-ch v)
  (aset! 48928 0 v)
  (poke 868 32) (poke 869 191)
  (poke 872 1) (poke 873 0)
  (poke 866 11)
  (poke 1538 32) (ldx 1538) (jsr 58454)
  (sty 1537)
  (return 0))

(define-abs-word (out-byte b)
  (call put-ch (wlow b))
  (set-word! out-len (w+ out-len 1))
  (return-word 0))
