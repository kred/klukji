;;; platform.scm -- portable platform API used by the compiler source.
;;;
;;; This host version uses only R7RS procedures.  A native Atari build supplies
;;; the same platform-* names from a DOS-CIO/allocator implementation.

(define (platform-print . xs)
  (for-each display xs)
  (newline))

(define (platform-write-byte byte port)
  (write-u8 byte port))

(define platform-word-modulus (expt 2 32))
(define platform-word-sign (expt 2 31))

(define (platform-to-bits x)
  (modulo x platform-word-modulus))

(define (platform-from-bits x)
  (if (>= x platform-word-sign)
      (- x platform-word-modulus)
      x))

(define (platform-bitwise-and a b)
  (platform-from-bits
   (let loop ((a (platform-to-bits a)) (b (platform-to-bits b))
              (bit 1) (out 0))
     (if (or (zero? a) (zero? b))
         out
         (loop (quotient a 2) (quotient b 2)
               (* bit 2)
               (if (and (odd? a) (odd? b))
                   (+ out bit)
                   out))))))

(define (platform-bitwise-ior a b)
  (platform-from-bits
   (let loop ((a (platform-to-bits a)) (b (platform-to-bits b))
              (bit 1) (out 0))
     (if (and (zero? a) (zero? b))
         out
         (loop (quotient a 2) (quotient b 2)
               (* bit 2)
               (if (or (odd? a) (odd? b))
                   (+ out bit)
                   out))))))

(define (platform-arithmetic-shift a n)
  (if (>= n 0)
      (* a (expt 2 n))
      (floor (/ a (expt 2 (- n))))))

(define platform-eval eval)
(define platform-interaction-environment interaction-environment)

(define (platform-exact-int? x)
  (and (integer? x) (exact? x)))

(define (platform-flonum? x)
  (and (real? x) (inexact? x)))
