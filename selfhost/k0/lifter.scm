;;; lifter.scm -- bank-2 token-level lambda lifter.
;;;
;;; Interface: current form at $B600/$B700/$B800, nt at $B401.
;;; Rewrites (lambda (params...) body...) to
;;;   (closure <id> <hidden> <arity> <captures...>)
;;; and queues, in bank 2:
;;;   - call1..call4 definitions for names present in the symbol table
;;;   - the $0AD0 trampoline and the $1B40 dispatcher bytes
;;;   - hidden defuns (defun <hidden> (params captures) (begin body))
;;;
;;; The bank-0 pending queue compiles each queued form before the
;;; current form.  Runtime forms are queued once per pass, on the first
;;; lifted lambda.
;;;
;;; Bank-2 layout:
;;;   $6000/$6800/$7000  queue token type/lo/hi (2048 tokens)
;;;   $7E00              dispatcher bytes (141)
;;;   $7F00/$7F90        bank-0 prep/finish sources
;;;
;;; Reserved symbol slots: 211..215 callN params, 217 closure,
;;; 218.. hidden defuns.  Queued forms are length-prefixed:
;;; [nt][token triples...], with a 16-bit read/write cursor at $B430.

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
(define nlet 0)
(define nn 0)
(define tn 0)
(define k 0)
(define hid 0)
(define cid 0)
(define olen 0)
(define sh 0)
(define found 0)
(define done 0)
(define qcount 0)
(define hdrlo 0)
(define hdrhi 0)
(define wl 0)
(define wh 0)
(define rl 0)
(define rh 0)
(define il 0)
(define ih 0)
(define cnt 0)
(define rt 0)
(define skip 0)
(define rounds 0)
(define changed 0)
(define mtlen 0)
(define mstart 0)
(define mend 0)
(define marg 0)
(define mact 0)

;; Current form tokens.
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

;; Array base 31616: params +0, captures +128, env +256.
(define (in-params x n)
  (begin
    (set! k 0) (set! found 0)
    (while (< k n)
      (if (= (abyte 31616 k) x)
          (begin (set! found 1) (set! k (+ n 1))) 0)
      (set! k (+ k 1)))
    found))
(define (in-caps x n)
  (begin
    (set! k 0) (set! found 0)
    (while (< k n)
      (if (= (abyte 31744 k) x)
          (begin (set! found 1) (set! k (+ n 1))) 0)
      (set! k (+ k 1)))
    found))
(define (in-env x n)
  (begin
    (set! k 0) (set! found 0)
    (while (< k n)
      (if (= (abyte 31872 k) x)
          (begin (set! found 1) (set! k (+ n 1))) 0)
      (set! k (+ k 1)))
    found))

(define (in-let x n)
  (begin
    (set! k 0) (set! found 0)
    (while (< k n)
      (if (= (abyte 32000 k) x)
          (begin (set! found 1) (set! k (+ n 1))) 0)
      (set! k (+ k 1)))
    found))

(define (sym-let p0)
  (if (= (tt p0) 4)
      (begin
        (set! sid (tl p0))
        (if (= (abyte 40960 sid) 108)
            (if (= (abyte 41184 sid) 101)
                (if (= (abyte 41408 sid) 116)
                    (if (= (abyte 41632 sid) 0) 1
                        (if (= (abyte 41632 sid) 42) 2 0))
                    0)
                0)
            0))
      0))

;; Add the bindings of the let/let* form at p to env (which=1) or
;; to the let-bound list (which=0).
(define (add-let p which)
  (begin
    (set! q (+ p 2))
    (if (= (tt q) 4)
        (begin
          (if (= which 1)
              (begin (aset! 31872 ne (tl q)) (set! ne (+ ne 1)))
              (begin (aset! 32000 nlet (tl q)) (set! nlet (+ nlet 1))))
          (set! q (+ q 1)))
        0)
    (if (= (tt q) 1)
        (begin
          (set! qc (find-close q))
          (set! q (+ q 1))
          (while (< q qc)
            (if (= (tt q) 1)
                (begin
                  (if (= (tt (+ q 1)) 4)
                      (if (= which 1)
                          (begin (aset! 31872 ne (tl (+ q 1))) (set! ne (+ ne 1)))
                          (begin (aset! 32000 nlet (tl (+ q 1))) (set! nlet (+ nlet 1))))
                      0)
                  (set! q (+ (find-close q) 1)))
                (set! q (+ q 1))))
          0)
        0)
    0))

(define (collect-lets bc c)
  (begin
    (set! p bc)
    (while (< p c)
      (if (= (tt p) 1)
          (if (> (sym-let (+ p 1)) 0)
              (begin (add-let p 0) (set! p (find-close p)))
              0)
          0)
      (set! p (+ p 1)))
    0))

;; ---- packed queue in bank 2 ------------------------------------
(define (qtype-at hi lo) (mem-read (+ 96 hi) lo))
(define (qlo-at hi lo) (mem-read (+ 104 hi) lo))
(define (qhi-at hi lo) (mem-read (+ 112 hi) lo))
(define (qtype! hi lo v) (mem-write (+ 96 hi) lo v))
(define (qlo! hi lo v) (mem-write (+ 104 hi) lo v))
(define (qhi! hi lo v) (mem-write (+ 112 hi) lo v))

(define (winc)
  (begin
    (set! wl (+ (abyte 46130 0) 1))
    (aset! 46130 0 wl)
    (if (= wl 0)
        (begin (aset! 46131 0 (+ (abyte 46131 0) 1)))
        0)
    0))

(define (qput t l h)
  (begin
    (set! wl (abyte 46130 0))
    (set! wh (abyte 46131 0))
    (qtype! wh wl t)
    (qlo! wh wl l)
    (qhi! wh wl h)
    (winc)
    (set! qcount (+ qcount 1))
    0))

(define (qstart)
  (begin
    (set! hdrlo (abyte 46130 0))
    (set! hdrhi (abyte 46131 0))
    (qtype! hdrhi hdrlo 0)
    (winc)
    (set! qcount 0)
    0))

(define (qend)
  (begin (qtype! hdrhi hdrlo qcount) 0))

(define (queue-aset blo bhi idx val)
  (begin
    (qstart)
    (qput 1 0 0)
    (qput 5 15 0)                     ; aset!
    (qput 3 blo bhi)
    (qput 3 idx 0)
    (qput 3 val 0)
    (qput 2 0 0)
    (qend)
    0))

;; ---- runtime header -------------------------------------------
(define (call-number sid)
  (begin
    (set! k 0)
    (if (= (abyte 40960 sid) 99)
        (if (= (abyte 41184 sid) 97)
            (if (= (abyte 41408 sid) 108)
                (if (= (abyte 41632 sid) 108)
                    (begin
                      (if (= (abyte 41856 sid) 49) (set! k 1) 0)
                      (if (= (abyte 41856 sid) 50) (set! k 2) 0)
                      (if (= (abyte 41856 sid) 51) (set! k 3) 0)
                      (if (= (abyte 41856 sid) 52) (set! k 4) 0))
                    0)
                0)
            0)
        0)
    k))

;; call<n> takes f plus n arguments.  Parameter slots: 211=f,
;; 212..=arguments.  Body writes $0AE0/$0AE1.. then jsr $1B40.
(define (queue-call n sid)
  (begin
    (qstart)
    (qput 1 0 0)
    (qput 5 24 0)                     ; defun
    (qput 4 sid 0)
    (qput 1 0 0)
    (qput 4 211 0)                    ; f
    (set! i 0)
    (while (< i n)
      (qput 4 (+ 212 i) 0)
      (set! i (+ i 1)))
    (qput 2 0 0)
    (qput 1 0 0)
    (qput 5 22 0)                     ; begin
    (qput 1 0 0) (qput 5 15 0)        ; (aset! 2784 0 f)
    (qput 3 224 10) (qput 3 0 0) (qput 4 211 0) (qput 2 0 0)
    (set! i 0)
    (while (< i n)
      (qput 1 0 0) (qput 5 15 0)
      (qput 3 (+ 225 i) 10) (qput 3 0 0)
      (qput 4 (+ 212 i) 0)
      (qput 2 0 0)
      (set! i (+ i 1)))
    (qput 1 0 0) (qput 5 23 0)        ; (jsr 6976)
    (qput 3 64 27) (qput 2 0 0)
    (qput 2 0 0)                      ; close begin
    (qput 2 0 0)                      ; close defun
    (qend)
    0))

(define (queue-runtime)
  (begin
    (aset! 46132 0 1)                 ; runtime done
    (queue-call 1 206)
    (queue-call 2 207)
    (queue-call 3 208)
    (queue-call 4 209)
    (queue-aset 208 10 0 108)         ; $0AD0: JMP ($00D2)
    (queue-aset 208 10 1 210)
    (queue-aset 208 10 2 0)
    (set! i 0)
    (while (< i 141)
      (queue-aset 64 27 i (mem-read 126 i))
      (set! i (+ i 1)))
    0))

;; ---- hidden defuns --------------------------------------------
(define (build-hidden hid np nc bc c)
  (begin
    (qstart)
    (qput 1 0 0)
    (qput 5 24 0)                     ; defun
    (qput 4 hid 0)
    (qput 1 0 0)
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
    (qend)
    0))

;; ---- replacement helpers ---------------------------------------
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
            ;; Enclosing let/let* bindings are lexical too.
            (if (> (sym-let (+ p 1)) 0)
                (begin
                  (set! c2 (find-close p))
                  (if (> c2 limit) (add-let p 1) 0)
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
                      (set! np 0)
                      (set! p (+ pc 1))
                      (while (< p pclose)
                        (if (= (tt p) 4)
                            (begin
                              (aset! 31616 np (tl p))
                              (set! np (+ np 1)))
                            0)
                        (set! p (+ p 1)))
                      (build-env start)
                      (set! nlet 0)
                      (collect-lets (+ pclose 1) c)
                      (set! nc 0)
                      (set! b (+ pclose 1))
                      (while (< b c)
                        (if (= (tt b) 4)
                            (begin
                              (set! sid (tl b))
                              (if (= (in-params sid np) 0)
                                  (if (= (in-let sid nlet) 0)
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
                            0)
                        (set! b (+ b 1)))
                      (if (< np 32)
                          (if (< nc 32)
                              (begin
                                (set! hid (abyte 46136 0))
                                (aset! 46136 0 (+ hid 1))
                                (set! cid (abyte 46137 0))
                                (aset! 46137 0 (+ cid 1))
                                (if (= (abyte 46132 0) 0) (queue-runtime) 0)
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

;; ---- self-hosted template macro ---------------------------------
;; One active macro.  Storage:
;;   $0F00 active, $0F01 name sid, $0F02 np, $0F03.. params,
;;   $0F0B template length, template tokens at $1000/$1100/$1200,
;;   argument ranges at $0F20/$0F28.
(define (define-macro-form)
  (begin
    (set! found 0)
    (if (> nt 1)
        (if (= (tt 0) 1)
            (if (= (tt 1) 4)
                (begin
                  (set! mact (tl 1))
                  (if (= (abyte 40960 mact) 100)
                      (if (= (abyte 41184 mact) 101)
                          (if (= (abyte 41408 mact) 102)
                              (if (= (abyte 41632 mact) 105)
                                  (if (= (abyte 41856 mact) 110)
                                      (if (= (abyte 42080 mact) 101)
                                          (if (= (abyte 42304 mact) 45)
                                              (if (= (abyte 42528 mact) 109)
                                                  (set! found 1)
                                                  0)
                                              0)
                                          0)
                                      0)
                                  0)
                              0)
                          0)
                      0)
                  0)
                0)
            0)
        0)
    found))

(define (store-macro)
  (begin
    (set! c (find-close 0))
    (set! pclose (find-close 3))
    (set! np 0)
    (set! q 4)
    (while (< q pclose)
      (if (= (tt q) 4)
          (begin (aset! 3843 np (tl q)) (set! np (+ np 1)))
          0)
      (set! q (+ q 1)))
    (set! mtlen (- c (+ pclose 1)))
    (set! q 0)
    (while (< q mtlen)
      (aset! 4096 q (tt (+ (+ pclose 1) q)))
      (aset! 4352 q (tl (+ (+ pclose 1) q)))
      (aset! 4608 q (th (+ (+ pclose 1) q)))
      (set! q (+ q 1)))
    (aset! 3841 0 (tl 2))
    (aset! 3842 0 np)
    (aset! 3851 0 mtlen)
    (aset! 3840 0 1)
    (put 0 3 0 0)
    (set! nt 1)
    0))

(define (param-index x)
  (begin
    (set! k 0)
    (set! mact 255)
    (while (< k (abyte 3842 0))
      (if (= (abyte 3843 k) x)
          (begin (set! mact k) (set! k 8))
          0)
      (set! k (+ k 1)))
    mact))

(define (copy-arg a b)
  (begin
    (while (not (> a b))
      (aset! 31232 tn (tt a))
      (aset! 31360 tn (tl a))
      (aset! 31488 tn (th a))
      (set! tn (+ tn 1))
      (set! a (+ a 1)))
    0))

(define (expand-at start)
  (begin
    (set! c (find-close start))
    (set! p (+ start 2))
    (set! marg 0)
    (while (< p c)
      (set! mstart p)
      (if (= (tt p) 1)
          (set! mend (find-close p))
          (set! mend p))
      (aset! 3872 marg mstart)
      (aset! 3880 marg mend)
      (set! marg (+ marg 1))
      (set! p (+ mend 1)))
    (set! tn 0)
    (set! q 0)
    (set! mtlen (abyte 3851 0))
    (while (< q mtlen)
      (set! mact 0)
      (if (= (abyte 4096 q) 4)
          (begin
            (set! k (param-index (abyte 4352 q)))
            (if (= k 255)
                0
                (begin
                  (set! mact 1)
                  (copy-arg (abyte 3872 k) (abyte 3880 k))))
            0)
          0)
      (if (= mact 0)
          (begin
            (aset! 31232 tn (abyte 4096 q))
            (aset! 31360 tn (abyte 4352 q))
            (aset! 31488 tn (abyte 4608 q))
            (set! tn (+ tn 1)))
          0)
      (set! q (+ q 1)))
    (replace-range start c tn)
    1))

(define (expand-once)
  (begin
    (set! i 0)
    (set! found 0)
    (if (= (abyte 3840 0) 0)
        0
        (begin
          (while (and (< i nt) (= found 0))
            (if (= (tt i) 1)
                (if (= (tt (+ i 1)) 4)
                    (if (= (tl (+ i 1)) (abyte 3841 0))
                        (begin (set! found 1) (expand-at i))
                        0)
                    0)
                0)
            (set! i (+ i 1)))
          found))))

(define (lift-form)
  (begin
    (if (= (abyte 46135 0) 0)
        (begin (relocate) (aset! 46135 0 1))
        0)
    (if (not (= (abyte 53762 0) (abyte 46133 0))) (reset-pass) 0)
    (aset! 46128 0 0)
    (aset! 46129 0 0)
    (aset! 46130 0 0)
    (aset! 46131 0 0)
    (aset! 46086 0 0)
    (set! nt (abyte 46081 0))
    (set! skip 0)
    (if (define-macro-form)
        (begin (store-macro) (set! skip 1))
        0)
    (if (= skip 0)
        (begin
          (set! rounds 0)
          (set! changed 1)
          (while (and (< rounds 8) (= changed 1))
            (set! changed (expand-once))
            (set! rounds (+ rounds 1)))
          (set! i 0)
          (while (< i nt)
            (if (= (tt i) 4)
                (begin
                  (set! k (call-number (tl i)))
                  (if (= k 0) 0 (aset! 46848 i (+ 205 k)))
                  0)
                0)
            (set! i (+ i 1)))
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
                      (set! i (- i 1)))))))
        0)
    (aset! 46081 0 nt)
    (if (= (abyte 46130 0) 0)
        (if (= (abyte 46131 0) 0) 0 (aset! 46086 0 1))
        (aset! 46086 0 1))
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
    (aset! 46128 0 0)
    (aset! 46129 0 0)
    (aset! 46130 0 0)
    (aset! 46131 0 0)
    (aset! 46132 0 0)                 ; runtime not queued
    (aset! 46133 0 (abyte 53762 0))   ; pass
    (aset! 46136 0 218)               ; next hidden id
    (aset! 46137 0 0)                 ; next closure id
    (aset! 3840 0 0)
    (aset! 46086 0 0)
    (aset! 46093 0 0)
    (write-name)
    0))

;; ---- queue -> $BC00/$BD00/$BE00 -------------------------------
(define (copy-queue)
  (begin
    (set! rl (abyte 46128 0))
    (set! rh (abyte 46129 0))
    (set! wl (abyte 46130 0))
    (set! wh (abyte 46131 0))
    (if (and (= rl wl) (= rh wh))
        (begin (aset! 46088 0 0) (aset! 46086 0 0))
        (begin
          (set! cnt (qtype-at rh rl))
          (set! il rl)
          (set! ih rh)
          (set! il (+ il 1))
          (if (= il 0) (set! ih (+ ih 1)) 0)
          (set! i 0)
          (while (< i cnt)
            (aset! 48128 i (qtype-at ih il))
            (aset! 48384 i (qlo-at ih il))
            (aset! 48640 i (qhi-at ih il))
            (set! il (+ il 1))
            (if (= il 0) (set! ih (+ ih 1)) 0)
            (set! i (+ i 1)))
          (aset! 46128 0 il)
          (aset! 46129 0 ih)
          (aset! 46088 0 cnt)
          (if (and (= il wl) (= ih wh))
              (aset! 46086 0 0)
              (aset! 46086 0 1))))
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
    (if (= (abyte 46134 0) 1) (copy-queue) (lift-form))
    0))

(dispatch)
