;;; platform-native.scm -- native subset of the compiler's platform-* API.
;;; Names are short because the bootstrap compiler stores eight characters.

(define-word (pf-int? x)
  (return-word (call-word num? x)))

(define-word (pf-float? x)
  (return-word 0))

(define-word (pf-and a b)
  (return-word
   (wbytes (band (wlow a) (wlow b))
           (band (whigh a) (whigh b)))))

(define-word (pf-ior a b)
  (return-word
   (wbytes (bor (wlow a) (wlow b))
           (bor (whigh a) (whigh b)))))

(define-word (pf-shift v n)
  (if (zero? (wlow n)) (return-word v))
  (if (= (wlow n) 248) (return-word (wbytes (whigh v) 0)))
  (return-word 0))
