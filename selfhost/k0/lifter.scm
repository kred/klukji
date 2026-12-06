;;; lifter.scm -- bank-2 token-level lambda lifter.
;;;
;;; Called from the $BA00 token mirror with the current form at
;;; $B600/$B700/$B800 and nt at $B401.  It rewrites every
;;; (lambda (params...) body...) into
;;;
;;;   (closure <id> <hidden> <nparams> <captures...>)
;;;
;;; and queues hidden defuns in bank 2:
;;;
;;;   (defun <hidden> (params... captures...) (begin body...))
;;;
;;; The K0 pending-form queue compiles the hidden defuns before the
;;; current form.  Lambdas are processed right-to-left, so inner
;;; lambdas are rewritten (and queued) before their enclosing lambda.
;;;
;;; Reserved symbol-table slots: 217 = closure, 218.. = hidden defuns.
;;; This is a token-level lifter: let/let* bindings are not analysed,
;;; and the program may use at most the free slots above its symbols.
;;;
;;; Addressing note: the host compiler requires literal aset!/abyte
;;; bases, so all arrays use one literal base plus a computed index.

;; Current form tokens.
(define nt 0)
(define i 0)
(define j 0)
(define d 0)
(define p 0)
(define q 0)
(define c 0)
(define c2 0)
(define pc 0)
(define pclose 0)
(define qc 0)
(define bc 0)
(define b 0)
(define sid 0)
(define np 0)
(define nc 0)
(define ne 0)
(define nn 0)
(define tn 0)
(define k 0)
(define hid 0)
(define cid 0)
(define olen 0)
(define sh 0)
(define found 0)
(define done 0)
(define qn 0)

;; Token accessors for the mirrored current form.
(define (tt x) (abyte 46592 x))       ; $B600
(define (tl x) (abyte 46848 x))       ; $B700
(define (th x) (abyte 47104 x))       ; $B800
(define (put x t l h)
  (begin
    (aset! 46592 x t)
    (aset! 46848 x l)
    (aset! 47104 x h)
    0))

(define (find-close start)
  (begin
    (set! j (+ start 1))
    (set! d 1)
    (while (> d 0)
      (if (= (tt j) 1) (set! d (+ d 1)) 0)
      (if (= (tt j) 2) (set! d (- d 1)) 0)
      (set! j (+ j 1)))
    (- j 1)))

(define (sym-lambda p0)
  (if (= (tt p0) 4)
      (begin
        (set! sid (tl p0))
        (if (= (abyte 40960 sid) 108)
            (if (= (abyte 41184 sid) 97)
                (if (= (abyte 41408 sid) 109)
                    (if (= (abyte 41632 sid) 98)
                        (if (= (abyte 41856 sid) 100)
                            (if (= (abyte 42080 sid) 97)
                                (if (= (abyte 42304 sid) 0) 1 0)
                                0)
                            0)
                        0)
                    0)
                0)
            0))
      0))

;; Array base 31616:
;;   params  + 0 .. 127
;;   captures + 128 .. 255
;;   env     + 256 .. 383
(define (in-params x n)
  (begin
    (set! k 0)
    (set! found 0)
    (while (< k n)
      (if (= (abyte 31616 k) x)
          (begin (set! found 1) (set! k (+ n 1)))
          0)
      (set! k (+ k 1)))
    found))

(define (in-caps x n)
  (begin
    (set! k 0)
    (set! found 0)
    (while (< k n)
      (if (= (abyte 31744 k) x)
          (begin (set! found 1) (set! k (+ n 1)))
          0)
      (set! k (+ k 1)))
    found))

(define (in-env x n)
  (begin
    (set! k 0)
    (set! found 0)
    (while (< k n)
      (if (= (abyte 31872 k) x)
          (begin (set! found 1) (set! k (+ n 1)))
          0)
      (set! k (+ k 1)))
    found))

;; ---- pending-form queue in bank 2 -------------------------------
;; type base $6400 = 25600, entry stride 768
;; entry k: +0 type, +256 lo, +512 hi; length at $7D00 = 32000
(define (qput t l h)
  (begin
    (if (= k 0)
        (begin (aset! 25600 qn t) (aset! 25856 qn l) (aset! 26112 qn h))
        0)
    (if (= k 1)
        (begin (aset! 26368 qn t) (aset! 26624 qn l) (aset! 26880 qn h))
        0)
    (if (= k 2)
        (begin (aset! 27136 qn t) (aset! 27392 qn l) (aset! 27648 qn h))
        0)
    (if (= k 3)
        (begin (aset! 27904 qn t) (aset! 28160 qn l) (aset! 28416 qn h))
        0)
    (set! qn (+ qn 1))
    0))

(define (build-hidden hid np nc bc c)
  (begin
    (set! k (abyte 46128 0))          ; queue count
    (set! qn 0)
    (qput 1 0 0)
    (qput 5 24 0)                     ; defun
    (qput 4 hid 0)
    (qput 1 0 0)                      ; params
    (set! p 0)
    (while (< p np)
      (qput 4 (abyte 31616 p) 0)
      (set! p (+ p 1)))
    (set! p 0)
    (while (< p nc)
      (qput 4 (abyte 31744 p) 0)
      (set! p (+ p 1)))
    (qput 2 0 0)
    (qput 1 0 0)
    (qput 5 22 0)                     ; begin
    (set! p bc)
    (while (< p c)
      (qput (tt p) (tl p) (th p))
      (set! p (+ p 1)))
    (qput 2 0 0)
    (qput 2 0 0)
    (aset! 32000 k qn)
    (aset! 46128 0 (+ k 1))
    0))

;; ---- replacement helpers ---------------------------------------
;; temp tokens at $7A00 = 31232, +128 lo, +256 hi
(define (nput t l h)
  (begin
    (aset! 31232 tn t)
    (aset! 31360 tn l)
    (aset! 31488 tn h)
    (set! tn (+ tn 1))
    0))

(define (replace-range start c nn)
  (begin
    (set! olen (+ (- c start) 1))
    (if (< nn olen)
        (begin
          (set! sh (- olen nn))
          (set! j (+ c 1))
          (while (< j nt)
            (put (- j sh) (tt j) (tl j) (th j))
            (set! j (+ j 1)))
          (set! nt (- nt sh)))
        (if (> nn olen)
            (begin
              (set! sh (- nn olen))
              (set! j (- nt 1))
              (while (> j c)
                (put (+ j sh) (tt j) (tl j) (th j))
                (set! j (- j 1)))
              (set! nt (+ nt sh)))
            0))
    (set! j 0)
    (while (< j nn)
      (put (+ start j) (abyte 31232 j) (abyte 31360 j) (abyte 31488 j))
      (set! j (+ j 1)))
    0))

;; ---- environment / capture analysis ----------------------------
(define (build-env limit)
  (begin
    (set! ne 0)
    (set! p 0)
    (while (< p limit)
      (if (= (tt p) 1)
          (begin
            (if (sym-lambda (+ p 1))
                (begin
                  (set! c2 (find-close p))
                  (if (> c2 limit)
                      (begin
                        (set! q (+ p 2))
                        (if (= (tt q) 1)
                            (begin
                              (set! qc (find-close q))
                              (set! q (+ q 1))
                              (while (< q qc)
                                (if (= (tt q) 4)
                                    (begin
                                      (aset! 31872 ne (tl q))
                                      (set! ne (+ ne 1)))
                                    0)
                                (set! q (+ q 1)))
                              0)
                            0)
                        0)
                      0)
                  0)
                0)
            ;; Enclosing defun parameters are lexical too.
            (if (= (tt (+ p 1)) 5)
                (if (= (tl (+ p 1)) 24)
                    (begin
                      (set! c2 (find-close p))
                      (if (> c2 limit)
                          (begin
                            (set! q (+ p 3))
                            (if (= (tt q) 1)
                                (begin
                                  (set! qc (find-close q))
                                  (set! q (+ q 1))
                                  (while (< q qc)
                                    (if (= (tt q) 4)
                                        (begin
                                          (aset! 31872 ne (tl q))
                                          (set! ne (+ ne 1)))
                                        0)
                                    (set! q (+ q 1)))
                                  0)
                                0)
                            0)
                          0)
                      0)
                    0)
                0)
            0)
          0)
      (set! p (+ p 1)))
    0))

(define (lift-at start)
  (begin
    (set! c (find-close start))
    (if (< c nt)
        (begin
          (set! pc (+ start 2))
          (if (= (tt pc) 1)
              (begin
                (set! pclose (find-close pc))
                (if (< pclose c)
                    (begin
                      ;; parameters
                      (set! np 0)
                      (set! p (+ pc 1))
                      (while (< p pclose)
                        (if (= (tt p) 4)
                            (begin
                              (aset! 31616 np (tl p))
                              (set! np (+ np 1)))
                            0)
                        (set! p (+ p 1)))
                      ;; enclosing lambda parameters
                      (build-env start)
                      ;; free variables that are in the enclosing env
                      (set! nc 0)
                      (set! b (+ pclose 1))
                      (while (< b c)
                        (if (= (tt b) 4)
                            (begin
                              (set! sid (tl b))
                              (if (= (in-params sid np) 0)
                                  (if (= (in-env sid ne) 1)
                                      (if (= (in-caps sid nc) 0)
                                          (begin
                                            (aset! 31744 nc sid)
                                            (set! nc (+ nc 1)))
                                          0)
                                      0)
                                  0)
                              0)
                            0)
                        (set! b (+ b 1)))
                      (if (< np 32)
                          (if (< nc 32)
                              (begin
                                (set! hid (abyte 46130 0))
                                (aset! 46130 0 (+ hid 1))
                                (set! cid (abyte 46131 0))
                                (aset! 46131 0 (+ cid 1))
                                (build-hidden hid np nc (+ pclose 1) c)
                                (set! tn 0)
                                (nput 1 0 0)
                                (nput 4 217 0)
                                (nput 3 cid 0)
                                (nput 4 hid 0)
                                (nput 3 np 0)
                                (set! p 0)
                                (while (< p nc)
                                  (nput 4 (abyte 31744 p) 0)
                                  (set! p (+ p 1)))
                                (nput 2 0 0)
                                (set! nn (+ 6 nc))
                                (replace-range start c nn)
                                0)
                              0)
                          0)
                      0)
                    0)
                0)
              0)
          0)
      0)))

(define (lift-form)
  (begin
    (if (= (abyte 46134 0) 0)
        (begin (relocate) (aset! 46134 0 1))
        0)
    (if (not (= (abyte 53762 0) (abyte 46132 0))) (reset-pass) 0)
    (aset! 46128 0 0)
    (aset! 46129 0 0)
    (aset! 46086 0 0)
    (set! nt (abyte 46081 0))
    (if (< nt 2)
        0
        (begin
          (set! i (- nt 2))
          (set! done 0)
          (while (= done 0)
            (if (= (tt i) 1)
                (if (sym-lambda (+ i 1))
                    (if (< (find-close i) nt) (lift-at i) 0)
                    0)
                0)
            (if (= i 0)
                (set! done 1)
                (set! i (- i 1))))))
    (aset! 46081 0 nt)
    (if (> (abyte 46128 0) 0) (aset! 46086 0 1) 0)
    0))

;; ---- closure name slot -----------------------------------------
(define (write-name)
  (begin
    (aset! 40960 217 99)
    (aset! 41184 217 108)
    (aset! 41408 217 111)
    (aset! 41632 217 115)
    (aset! 41856 217 117)
    (aset! 42080 217 114)
    (aset! 42304 217 101)
    (aset! 42528 217 0)
    0))

(define (reset-pass)
  (begin
    (aset! 46128 0 0)                 ; count
    (aset! 46129 0 0)                 ; index
    (aset! 46130 0 218)               ; next hidden id
    (aset! 46131 0 0)                 ; next closure id
    (aset! 46132 0 (abyte 53762 0))   ; pass
    (aset! 46086 0 0)
    (aset! 46093 0 0)
    (write-name)
    0))

;; ---- queue -> $BC00/$BD00/$BE00 -------------------------------
(define (copy-queue)
  (begin
    (if (< (abyte 46129 0) (abyte 46128 0))
        (begin
          (set! k (abyte 46129 0))
          (set! qn (abyte 32000 k))
          (set! i 0)
          (if (= k 0)
              (while (< i qn)
                (aset! 48128 i (abyte 25600 i))
                (aset! 48384 i (abyte 25856 i))
                (aset! 48640 i (abyte 26112 i))
                (set! i (+ i 1)))
              0)
          (if (= k 1)
              (while (< i qn)
                (aset! 48128 i (abyte 26368 i))
                (aset! 48384 i (abyte 26624 i))
                (aset! 48640 i (abyte 26880 i))
                (set! i (+ i 1)))
              0)
          (if (= k 2)
              (while (< i qn)
                (aset! 48128 i (abyte 27136 i))
                (aset! 48384 i (abyte 27392 i))
                (aset! 48640 i (abyte 27648 i))
                (set! i (+ i 1)))
              0)
          (if (= k 3)
              (while (< i qn)
                (aset! 48128 i (abyte 27904 i))
                (aset! 48384 i (abyte 28160 i))
                (aset! 48640 i (abyte 28416 i))
                (set! i (+ i 1)))
              0)
          (aset! 46088 0 qn)          ; $B408
          (aset! 46129 0 (+ k 1))
          (if (< (+ k 1) (abyte 46128 0)) 0 (aset! 46086 0 0))
          0)
        (begin
          (aset! 46088 0 0)
          (aset! 46086 0 0)
          0))
    0))

;; ---- $BB00/$BF00 drain services -------------------------------
(define (relocate)
  (begin
    (set! i 0)
    (while (< i 137)
      (aset! 47872 i (abyte 32512 i))
      (set! i (+ i 1)))
    (set! i 0)
    (while (< i 65)
      (aset! 48896 i (abyte 32656 i))
      (set! i (+ i 1)))
    0))

(define (dispatch)
  (begin
    (if (= (abyte 46133 0) 1) (copy-queue) (lift-form))
    0))

(dispatch)
