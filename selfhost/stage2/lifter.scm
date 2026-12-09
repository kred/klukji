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
(define b 0)
(define pclose 0)
(define qc 0)
(define bc 0)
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
(define sh 0)
(define found 0)
(define changed 0)
(define qcount 0)
(define rl 0)
(define rh 0)
(define wl 0)
(define wh 0)
(define il 0)
(define ih 0)
(define rounds 0)
(define mtlen 0)
(define mstart 0)
(define mend 0)
(define marg 0)
(define mact 0)
(define off 0)
(define ptype 0)
(define consume 0)
(define nef 0)
(define nca 0)
(define ncb 0)
(define ntl 0)
(define nth 0)
(define cc 0)

;; Current form tokens.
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
      (if (= (abyte 46592 j) 1)
          (inc! d)
          (if (= (abyte 46592 j) 2) (dec! d) 0))
      (inc! j))
    (- j 1)))

(define (sym-match7 sid a b c d e f g)
  (if (and (= (abyte 40960 sid) a) (= (abyte 41184 sid) b)
           (= (abyte 41408 sid) c) (= (abyte 41632 sid) d)
           (= (abyte 41856 sid) e) (= (abyte 42080 sid) f)
           (= (abyte 42304 sid) g)) 1 0))

(define (sym-lambda p0)
  (if (= (abyte 46592 p0) 4) (sym-match7 (abyte 46848 p0) 108 97 109 98 100 97 0) 0))



;; Array base 31616: params +0, captures +128, env +256.
(define (in-arr hi lo x n)
  (begin
    (set! k 0) (set! found 0)
    (while (< k n)
      (if (= (mem-read hi (+ lo k)) x)
          (begin (set! found 1) (set! k (+ n 1))) 0)
      (inc! k))
    found))







(define (sym-let p0)
  (if (= (abyte 46592 p0) 4)
      (if (= (sym-match7 (abyte 46848 p0) 108 101 116 0 0 0 0) 1) 1
          (if (= (sym-match7 (abyte 46848 p0) 108 101 116 42 0 0 0) 1) 2 0))
      0))



;; Add the bindings of the let/let* form at p to env (which=1) or
;; to the let-bound list (which=0).
(define (add-name x which)
  (if (= which 1)
      (begin (aset! 31872 ne x) (inc! ne))
      (begin (aset! 32000 nlet x) (inc! nlet))))

(define (add-let p which)
  (begin
    (set! q (+ p 2))
    (if (= (abyte 46592 q) 4)
        (begin
          (add-name (abyte 46848 q) which)
          (inc! q))
        0)
    (if (= (abyte 46592 q) 1)
        (begin
          (set! qc (find-close q))
          (inc! q)
          (while (< q qc)
            (if (= (abyte 46592 q) 1)
                (begin
                  (if (= (abyte 46592 (+ q 1)) 4) (add-name (abyte 46848 (+ q 1)) which) 0)
                  (set! q (+ (find-close q) 1)))
                (inc! q)))
          0)
        0)
    0))


(define (collect-lets bc c)
  (begin
    (set! p bc)
    (while (< p c)
      (if (= (abyte 46592 p) 1)
          (if (> (sym-let (+ p 1)) 0)
              (begin (add-let p 0) (set! p (find-close p)))
              0)
          0)
      (inc! p))
    0))

;; ---- packed queue in bank 2 ------------------------------------


(define (winc)
  (begin
    (set! wl (+ (abyte 46130 0) 1))
    (aset! 46130 0 wl)
    (if (= wl 0)
        (aset! 46131 0 (+ (abyte 46131 0) 1))
        0)
    0))

(define (qput t l h)
  (begin
    (set! wl (abyte 46130 0))
    (set! wh (abyte 46131 0))
    (mem-write (+ 96 wh) wl t)
    (mem-write (+ 104 wh) wl l)
    (mem-write (+ 112 wh) wl h)
    (winc)
    (inc! qcount)
    0))

(define (qstart)
  (begin
    (set! rl (abyte 46130 0))
    (set! rh (abyte 46131 0))
    (mem-write (+ 96 rh) rl 0)
    (winc)
    (set! qcount 0)
    0))


(define (queue-aset blo bhi idx val)
  (begin
    (qstart)
    (qput 1 0 0)
    (qput 5 15 0)                     ; aset!
    (qput 3 blo bhi)
    (qput 3 idx 0)
    (qput 3 val 0)
    (qput 2 0 0)
    (mem-write (+ 96 rh) rl qcount)
    0))

;; ---- runtime header -------------------------------------------
(define (call-number sid)
  (begin
    (set! k 0)
    (if (and (= (nchar sid 0) 99) (= (nchar sid 1) 97)
             (= (nchar sid 2) 108) (= (nchar sid 3) 108))
        (begin
          (set! k (- (nchar sid 4) 48))
          (if (or (< k 1) (> k 4)) (set! k 0) 0))
        0)
    k))



;; call<n> takes f plus n arguments.  Parameter slots: 211=f,
;; 212..=arguments.  Body writes $0AE0/$0AE1.. then jsr $1B40.
(define (qdefun hid)
  (begin
    (qstart)
    (qput 1 0 0)
    (qput 5 24 0)
    (qput 4 hid 0)
    (qput 1 0 0)
    0))

(define (qbegin)
  (begin (qput 1 0 0) (qput 5 22 0) 0))

(define (qclose2)
  (begin (qput 2 0 0) (qput 2 0 0) (mem-write (+ 96 rh) rl qcount) 0))

(define (queue-call n sid)
  (begin
    (qdefun sid)
    (qput 4 211 0)                    ; f
    (set! i 0)
    (while (< i n)
      (qput 4 (+ 212 i) 0)
      (inc! i))
    (qput 2 0 0)
    (qbegin)
                            (set! i 0)
    (while (< i (+ n 1))
      (qput 1 0 0) (qput 5 15 0)
      (qput 3 (+ 224 i) 10) (qput 3 0 0)
      (qput 4 (+ 211 i) 0)
      (qput 2 0 0)
      (inc! i))
    (qput 1 0 0) (qput 5 23 0)        ; (jsr 6976)
    (qput 3 64 27) (qput 2 0 0)
    (qclose2)
    0))

(define (queue-runtime)
  (begin
    (aset! 46132 0 1)                 ; runtime changed
    (queue-call 1 206)
    (queue-call 2 207)
    (queue-call 3 208)
    (queue-call 4 209)
    (set! i 0)
    (while (< i 3)
      (queue-aset 208 10 i (if (= i 0) 108 (if (= i 1) 210 0)))
      (inc! i))
    (set! i 0)
    (while (< i 141)
      (queue-aset 64 27 i (mem-read 126 i))
      (inc! i))
    0))

;; ---- hidden defuns --------------------------------------------
(define (build-hidden hid np nc bc c)
  (begin
    (qdefun hid)
    (set! p 0)
    (while (< p (+ np nc))
      (if (< p np)
          (qput 4 (abyte 31616 p) 0)
          (qput 4 (abyte 31744 (- p np)) 0))
      (inc! p))
    (qput 2 0 0)
    (qbegin)
        (set! p bc)
    (while (< p c)
      (qput (abyte 46592 p) (abyte 46848 p) (abyte 47104 p))
      (inc! p))
    (qclose2)
    0))

;; ---- replacement helpers ---------------------------------------
(define (nput t l h)
  (begin
    (aset! 31232 tn t)
    (aset! 31360 tn l)
    (aset! 31488 tn h)
    (inc! tn)
    0))

(define (replace-range start c nn)
  (begin
    (set! cid (+ (- c start) 1))
    (if (< nn cid)
        (begin
          (set! sh (- cid nn))
          (set! j (+ c 1))
          (while (< j nt)
            (put (- j sh) (abyte 46592 j) (abyte 46848 j) (abyte 47104 j))
            (inc! j))
          (set! nt (- nt sh)))
        (if (> nn cid)
            (begin
              (set! sh (- nn cid))
              (set! j (- nt 1))
              (while (> j c)
                (put (+ j sh) (abyte 46592 j) (abyte 46848 j) (abyte 47104 j))
                (dec! j))
              (set! nt (+ nt sh)))
            0))
    (set! j 0)
    (while (< j nn)
      (put (+ start j) (abyte 31232 j) (abyte 31360 j) (abyte 31488 j))
      (inc! j))
    0))

;; ---- environment / capture analysis ----------------------------
(define (collect4)
  (begin
    (while (< b qc)
      (if (= (abyte 46592 b) 4)
          (begin
            (mem-write wh wl (abyte 46848 b))
            (inc! wl)
            (inc! found))
          0)
      (inc! b))
    0))

(define (add-params off lim)
  (begin
    (set! c2 (find-close p))
    (if (> c2 lim)
        (begin
          (set! q (+ p off))
          (if (= (abyte 46592 q) 1)
              (begin
                (set! qc (find-close q))
                (set! b (+ q 1))
                (set! wh 124) (set! wl (+ 128 ne)) (set! found ne)
                (collect4)
                (set! ne found)
                0)
              0))
        0)
    0))

(define (build-env limit)
  (begin
    (set! ne 0)
    (set! p 0)
    (while (< p limit)
      (if (= (abyte 46592 p) 1)
          (begin
            (if (sym-lambda (+ p 1)) (add-params 2 limit) 0)
            ;; Enclosing defun parameters are lexical too.
            (if (and (= (abyte 46592 (+ p 1)) 5) (= (abyte 46848 (+ p 1)) 24)) (add-params 3 limit) 0)
            ;; Enclosing let/let* bindings are lexical too.
            (if (> (sym-let (+ p 1)) 0)
                (begin
                  (set! c2 (find-close p))
                  (if (> c2 limit) (add-let p 1) 0)
                  0)
                0)
            0)
          0)
      (inc! p))
    0))

(define (lift-at start)
  (begin
    (set! c (find-close start))
    (if (< c nt)
        (begin
          (set! b (+ start 2))
          (if (= (abyte 46592 b) 1)
              (begin
                (set! pclose (find-close b))
                (if (< pclose c)
                    (begin
                      (inc! b)
                      (set! qc pclose)
                      (set! wh 123) (set! wl 128) (set! found 0)
                      (collect4)
                      (set! np found)
                      (build-env start)
                      (set! nlet 0)
                      (collect-lets (+ pclose 1) c)
                      (set! nc 0)
                      (set! b (+ pclose 1))
                      (while (< b c)
                        (if (= (abyte 46592 b) 4)
                            (begin
                              (set! sid (abyte 46848 b))
                              (if (and (= (in-arr 123 128 sid np) 0)
                                       (= (in-arr 125 0 sid nlet) 0)
                                       (= (in-arr 124 128 sid ne) 1)
                                       (= (in-arr 124 0 sid nc) 0))
                                  (begin
                                    (aset! 31744 nc sid)
                                    (inc! nc))
                                  0)
                              0)
                            0)
                        (inc! b))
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
                                  (inc! p))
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
    (if (and (> nt 1) (= (abyte 46592 0) 1) (= (abyte 46592 1) 4))
        (if (and (= (sym-match7 (abyte 46848 1) 100 101 102 105 110 101 45) 1)
                 (= (abyte 42528 (abyte 46848 1)) 109)) (set! found 1) 0)
        0)
    found))


(define (pput t l h)
  (begin
    (aset! 4096 (+ mstart tn) t)
    (aset! 4352 (+ mstart tn) l)
    (aset! 4608 (+ mstart tn) h)
    0))

;; Free template identifiers (not params, not template-bound, not
;; let/lambda heads) are renamed to fresh alias symbols copying the
;; original symbol-table entries (kind/address/arity).  The alias
;; resolves like the definition-site global/procedure but cannot be
;; captured by a same-named parameter at the use site.  Map arrays:
;; originals at $0FC0 (4016), aliases at $0FE0 (4048), count in bc.
(define (alias-free)
  (begin
    (set! bc 0)
    (set! q sh)
    (while (< q c)
      (if (= (abyte 46592 q) 4)
          (begin
            (set! sid (abyte 46848 q))
            (set! k 255)
            (if (not (= (nchar sid 0) 44))
                (set! k (param-match sid 0 mact))
                0)
            (if (and (= k 255)
                     (not (= (nchar sid 0) 44))
                     (not (= (nchar sid 5) 35))
                     (= (sym-let q) 0) (= (sym-lambda q) 0))
                (begin
                  (set! j 0)
                  (set! found 0)
                  (set! c2 sid)
                  (while (< j bc)
                    (if (= (abyte 4016 j) sid)
                        (begin (set! c2 (abyte 4048 j)) (set! found 1) (set! j bc))
                        (inc! j)))
                  (if (= found 1)
                      (aset! 46848 q c2)
                      (if (< bc 32)
                          (begin
                            (fresh-sid)
                            (aset! 42752 c2 (abyte 42752 sid))
                            (aset! 42976 c2 (abyte 42976 sid))
                            (aset! 43200 c2 (abyte 43200 sid))
                            (aset! 43424 c2 (abyte 43424 sid))
                            (aset! 4016 bc sid)
                            (aset! 4048 bc c2)
                            (inc! bc)
                            (aset! 46848 q c2))
                          0))
                  0)
                0))
          0)
      (inc! q))
    0))

(define (store-macro)
  (begin
    (set! mact (abyte 3840 0))
    (if (> mact 7) (set! mact 7) 0)
    (set! c (find-close 0))
    (set! pclose (find-close 3))
    (set! b 4)
    (set! qc pclose)
    (set! wh 15) (set! wl (+ 32 (* mact 8))) (set! found 0)
    (collect4)
    (set! np found)
    (set! q 4)
    (aset! 3864 mact np)
    (set! q (+ pclose 1))
    (if (= (abyte 40960 (abyte 46848 q)) 96)
        (inc! q)
        0)
    (set! sh q)
    (while (< q c)
      (if (= (abyte 46592 q) 1)
          (begin
            (set! p q)
            (set! mend (find-close q))
            (set! found (sym-let (+ q 1)))
            (if (> found 0)
                (rename-let-form)
                (if (sym-lambda (+ q 1)) (rename-lambda-form) 0)))
          0)
      (inc! q))
    (alias-free)
    (set! q sh)
    (set! mstart (abyte 3841 0))
    (set! tn 0)
    (while (< q c)
      (set! ptype 0)
      (set! consume 1)
      (if (= (abyte 46592 q) 4)
          (begin
            (set! sid (abyte 46848 q))
            (if (= (abyte 40960 sid) 44)
                (begin
                  (set! off 1)
                  (if (= (abyte 41184 sid) 64) (set! off 2) 0)
                  (set! k 255)
                  (if (= (nchar sid off) 0)
                      (if (< (+ q 1) c) (set! k (param-match (abyte 46848 (+ q 1)) 0 mact)) 0)
                      (set! k (param-match sid off mact)))
                  (if (= k 255)
                      0
                      (begin
                        (set! ptype (+ 5 off))
                        (if (= (nchar sid off) 0) (set! consume 2) 0))))
                0))
          0)
      (if (= ptype 0)
          (pput (abyte 46592 q) (abyte 46848 q) (abyte 47104 q))
          (pput ptype k 0))
      (inc! tn)
      (set! q (+ q consume)))
    (aset! 3856 mact (abyte 46848 2))
    (aset! 3936 mact mstart)
    (aset! 3944 mact tn)
    (aset! 3841 0 (+ mstart tn))
    (if (< (abyte 3840 0) 8)
        (aset! 3840 0 (+ (abyte 3840 0) 1))
        0)
    (put 0 3 0 0)
    (set! nt 1)
    0))

(define (fresh-sid)
  (begin
    (set! b sid)
    (set! il (abyte 46083 0))
    (if (> il 220)
        (set! c2 b)
        (begin
          (set! ih (abyte 3856 8))
          (set! nca ih)
          (set! ncb 0)
          (while (> ih 9) (set! ih (- ih 10)) (inc! ncb))
          (aset! 40960 il (abyte 40960 b))
          (aset! 41184 il (abyte 41184 b))
          (aset! 41408 il (abyte 41408 b))
          (aset! 41632 il (abyte 41632 b))
          (aset! 41856 il (abyte 41856 b))
          (aset! 42080 il 35)
          (aset! 42304 il (+ 48 ncb))
          (aset! 42528 il (+ 48 ih))
          (aset! 42752 il 0)
          (aset! 43424 il 0)
          (aset! 43648 il 0)
          (aset! 43872 il 0)
          (aset! 42976 il nca)
          (aset! 43200 il 5)
          (aset! 3856 8 (+ nca 1))
          (aset! 46083 0 (+ il 1))
          (set! c2 il)))
    c2))



(define (rename-scan)
  (begin
    (set! b pclose)
    (while (< b mend)
      (if (and (= (abyte 46592 b) 4) (= (abyte 46848 b) sid)) (aset! 46848 b c2) 0)
      (inc! b))
    0))

(define (rename-let-form)
  (begin
    (set! j (+ p 2))
    (set! bc (find-close j))
    (set! j (+ p 3))
    (while (< j bc)
      (if (= (abyte 46592 j) 1)
          (begin
            (set! qc j)
            (set! sid (abyte 46848 (+ j 1)))
            (set! pclose (+ (find-close qc) 1))
            (fresh-sid)
            (aset! 46848 (+ qc 1) c2)
            (if (= found 1) (set! pclose (+ bc 1)) 0)
            (rename-scan)
            (set! j pclose))
          (inc! j)))))


(define (rename-lambda-form)
  (begin
    (set! j (+ p 2))
    (set! bc (find-close j))
    (set! j (+ p 3))
    (while (< j bc)
      (if (= (abyte 46592 j) 4)
          (begin
            (set! sid (abyte 46848 j))
            (fresh-sid)
            (aset! 46848 j c2)
            (set! pclose (+ bc 1))
            (rename-scan))
          0)
      (inc! j))))






(define (nchar sid c)
  (begin
    (set! ntl (abyte 30720 c))
    (set! nth (abyte 30728 c))
    (set! ntl (+ ntl sid))
    (if (< ntl sid) (inc! nth) 0)
    (mem-read (+ 160 nth) ntl)))

(define (param-match sid off m)
  (begin
    (set! k 0)
    (set! found 255)
    (while (< k (abyte 3864 m))
      (set! cc 0)
      (set! nef 1)
      (while (and (< cc 8) (= nef 1))
        (set! nca (nchar sid (+ off cc)))
        (set! ncb (nchar (abyte 3872 (+ (* m 8) k)) cc))
        (if (not (= nca ncb)) (set! nef 0) 0)
        (if (= nca 0) (set! cc 8) (inc! cc)))
      (if (= nef 1)
          (begin (set! found k) (set! k 8))
          0)
      (inc! k))
    found))

(define (copy-arg a b)
  (begin
    (while (not (> a b))
      (nput (abyte 46592 a) (abyte 46848 a) (abyte 47104 a))
      (inc! a))
    0))


(define (expand-at start m)
  (begin
    (set! c (find-close start))
    (set! p (+ start 2))
    (set! marg 0)
    (while (< p c)
      (set! mstart p)
      (if (= (abyte 46592 p) 1)
          (set! mend (find-close p))
          (set! mend p))
      (aset! 4000 marg mstart)
      (aset! 4008 marg mend)
      (inc! marg)
      (set! p (+ mend 1)))
    (set! tn 0)
    (set! mstart (abyte 3936 m))
    (set! mtlen (abyte 3944 m))
    (set! q 0)
    (while (< q mtlen)
      (set! ptype (abyte 4096 (+ mstart q)))
      (set! mact 0)
      (if (>= ptype 6)
          (begin
            (set! k (abyte 4352 (+ mstart q)))
            (set! p (abyte 4000 k))
            (set! c2 (abyte 4008 k))
            (if (= ptype 7)
                (if (= (abyte 46592 p) 1)
                    (if (= (find-close p) c2)
                        (begin (inc! p) (dec! c2))
                        0)
                    0)
                0)
            (copy-arg p c2)
            (set! mact 1))
          0)
      (if (= mact 0)
          (nput ptype (abyte 4352 (+ mstart q)) (abyte 4608 (+ mstart q)))
          0)
      (inc! q))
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
            (if (and (= (abyte 46592 i) 1) (< (+ i 1) nt) (= (abyte 46592 (+ i 1)) 4))
                (begin
                  (set! mact 255)
                  (set! k 0)
                  (while (< k (abyte 3840 0))
                    (if (= (abyte 3856 k) (abyte 46848 (+ i 1)))
                        (begin (set! mact k) (set! k 8))
                        0)
                    (inc! k))
                  (if (= mact 255)
                      0
                      (begin (set! found 1) (expand-at i mact))))
                0)
            (inc! i))
          found))))

(define (lift-form)
  (begin
    (if (= (abyte 46135 0) 0)
        (begin (relocate) (aset! 46135 0 1))
        0)
    (if (not (= (abyte 53762 0) (abyte 46133 0))) (reset-pass) 0)
    (clear4)
    (aset! 46086 0 0)
    (set! nt (abyte 46081 0))
    (set! changed 0)
    (if (define-macro-form)
        (begin (store-macro) (set! changed 1))
        0)
    (if (= changed 0)
        (begin
          (set! rounds 0)
          (set! changed 1)
          (while (and (< rounds 8) (= changed 1))
            (set! changed (expand-once))
            (inc! rounds))
          (if (< nt 2)
              0
              (begin
                (set! i (- nt 1))
                (set! changed 0)
                (while (= changed 0)
                  (if (= (abyte 46592 i) 4)
                      (begin
                        (set! k (call-number (abyte 46848 i)))
                        (if (= k 0) 0 (aset! 46848 i (+ 205 k))))
                      (if (and (< i (- nt 1)) (sym-lambda (+ i 1)) (< (find-close i) nt))
                          (lift-at i)
                          0))
                  (if (= i 0)
                      (set! changed 1)
                      (dec! i))))))
        0)
    (aset! 46081 0 nt)
    (if (or (> (abyte 46130 0) 0) (> (abyte 46131 0) 0)) (aset! 46086 0 1) 0)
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




(define (clear4)
  (begin
    (set! i 0)
    (while (< i 4)
      (aset! 46128 i 0)
      (inc! i))
    0))

(define (reset-pass)
  (begin
    (clear4)
    (aset! 46132 0 0)
    (aset! 46133 0 (abyte 53762 0))
    (aset! 46136 0 218)
    (aset! 46137 0 0)
    (aset! 3840 0 0)
    (aset! 3841 0 0)
    (aset! 46086 0 0)
    (aset! 46093 0 0)
    (write-name)
    0))



;; ---- queue -> $BC00/$BD00/$BE00 -------------------------------
(define (inc16)
  (begin
    (inc! il)
    (if (= il 0) (inc! ih) 0)
    0))

(define (copy-queue)
  (begin
    (set! rl (abyte 46128 0))
    (set! rh (abyte 46129 0))
    (set! wl (abyte 46130 0))
    (set! wh (abyte 46131 0))
    (if (and (= rl wl) (= rh wh))
        (begin (aset! 46088 0 0) (aset! 46086 0 0))
        (begin
          (set! found (mem-read (+ 96 rh) rl))
          (set! il rl)
          (set! ih rh)
          (inc16)
          (set! i 0)
          (while (< i found)
            (aset! 48128 i (mem-read (+ 96 ih) il))
            (aset! 48384 i (mem-read (+ 104 ih) il))
            (aset! 48640 i (mem-read (+ 112 ih) il))
            (inc16)
            (inc! i))
          (aset! 46128 0 il)
          (aset! 46129 0 ih)
          (aset! 46088 0 found)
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
      (inc! i))
    (set! i 0)
    (while (< i 65)
      (aset! 48896 i (abyte 32656 i))
      (inc! i))
    0))




(if (= (abyte 46134 0) 1) (copy-queue) (lift-form))
