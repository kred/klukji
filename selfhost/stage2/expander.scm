;;; expander.scm -- token expander loaded at $8000 by K0.
;;;
;;; K0 calls this module before code generation with the current form in
;;; the token arrays.  The module rewrites `when`, `unless`, `cond`, and
;;; `case` into K0's existing `if`/`begin`/`and`/`or`/`=` primitives.
;;; The interface is:
;;;
;;;   $B401  nt   number of tokens in the current form (in/out)
;;;   $7000  token type
;;;   $7200  token value low
;;;   $7400  token value high
;;;
;;; Token types: 1 '('  2 ')'  3 number  4 symbol  5 keyword.
;;; Keyword ids: = 10, or 12, if 20, begin 22.
;;; A scratch token area at $B600/$B700/$B800 holds the rewritten form.

(define nt 0)
(define i 0)
(define j 0)
(define d 0)
(define sid 0)
(define close 0)
(define q 0)
(define cclose 0)
(define dclose 0)
(define keyend 0)
(define testend 0)
(define bodystart 0)
(define bl 0)
(define bclose 0)
(define bend 0)
(define from 0)
(define ae 0)
(define as 0)
(define ai 0)
(define an 0)
(define go 0)
(define fo 0)
(define nok 0)
(define teststart 0)
(define thenstart 0)
(define thenclose 0)
(define basestart 0)
(define prestart 0)
(define preend 0)
(define found 0)
(define mend 0)
(define body 0)
(define ifclose 0)
(define fnstart 0)
(define fnend 0)
(define pkind 0)
(define psid 0)
(define cid 0)
(define cbase 0)
(define ccap 0)
(define ifcount 0)
(define elseflag 0)
(define on 0)
(define k 0)
(define oldlen 0)

(define (tt p) (abyte 28672 p))
(define (copy-token dst src)
  (begin
    (aset! 28672 dst (abyte 28672 src))
    (aset! 29184 dst (abyte 29184 src))
    (aset! 29696 dst (abyte 29696 src))))

(define (put-token p t l h)
  (begin
    (aset! 28672 p t)
    (aset! 29184 p l)
    (aset! 29696 p h)))


(define (shift-up pos)
  (begin
    (set! j nt)
    (while (> j pos)
      (dec! j)
      (copy-token (+ j 1) j))
    (inc! nt)))


(define (insert-token pos t l h)
  (begin
    (shift-up pos)
    (put-token pos t l h)
    ))
(define (delete-token pos)
  (begin
    (set! j pos)
    (while (< j (- nt 1))
      (copy-token j (+ j 1))
      (inc! j))
    (dec! nt)))


(define (find-close start)
  (begin
    (set! j (+ start 1))
    (set! d 1)
    (while (> d 0)
      (if (= (abyte 28672 j) 1) (inc! d))
      (if (= (abyte 28672 j) 2) (dec! d))
      (inc! j))
    (- j 1)))


(define (find-open end start)
  (begin
    (set! from end)
    (if (= (abyte 28672 end) 2)
        (begin
          (set! d 0)
          (set! j end)
          (set! fo 1)
          (while (and (>= j start) (= fo 1))
            (if (= (abyte 28672 j) 2) (inc! d))
            (if (= (abyte 28672 j) 1)
                (begin
                  (dec! d)
                  (if (= d 0) (begin (set! from j) (set! fo 0)))))
            (dec! j))))
    from))



(define (sym-match p a b c d e f g h)
  (if (= (abyte 28672 p) 4)
      (begin
        (set! sid (abyte 29184 p))
        (if (= (abyte 40960 sid) a)
            (if (= (abyte 41184 sid) b)
                (if (= (abyte 41408 sid) c)
                    (if (= (abyte 41632 sid) d)
                        (if (= (abyte 41856 sid) e)
                            (if (= (abyte 42080 sid) f)
                                (if (= (abyte 42304 sid) g)
                                    (if (= (abyte 42528 sid) h) 1 0)
                                    0)
                                0)
                            0)
                        0)
                    0)
                0)
            0))
      0))



(define (sym-when p) (sym-match p 119 104 101 110 0 0 0 0))


(define (sym-unless p) (sym-match p 117 110 108 101 115 115 0 0))


(define (sym-cond p) (sym-match p 99 111 110 100 0 0 0 0))


(define (sym-case p) (sym-match p 99 97 115 101 0 0 0 0))


(define (sym-else p) (sym-match p 101 108 115 101 0 0 0 0))


(define (sym-letstar p) (sym-match p 108 101 116 42 0 0 0 0))


(define (sym-letrec p) (sym-match p 108 101 116 114 101 99 0 0))


(define (sym-let p) (sym-match p 108 101 116 0 0 0 0 0))



(define (sym-funcall p) (sym-match p 102 117 110 99 97 108 108 0))


(define (sym-lambda p) (sym-match p 108 97 109 98 100 97 0 0))


(define (sym-proc p)
  (if (= (abyte 28672 p) 4)
      (begin
        (set! sid (abyte 29184 p))
        (if (= (abyte 40960 sid) 112)
            (if (= (abyte 41184 sid) 114)
                (if (= (abyte 41408 sid) 111)
                    (if (= (abyte 41632 sid) 99)
                        (if (= (abyte 41856 sid) 45)
                            (if (= (abyte 42528 sid) 0) 1 0)
                            0)
                        0)
                    0)
                0)
            0))
      0))

(define (expand-proc p)
  (begin
    (set! close (find-close p))
    (set! psid (abyte 29184 (+ p 2)))
    (set! pkind 0)
    (set! j 0)
    (while (< j 4)
      (if (and (= (abyte 42080 sid) (if (= j 0) 108 (if (= j 1) 104 (if (= j 2) 112 97))))
               (= (abyte 42304 sid) (if (= j 0) 111 (if (= j 1) 105 (if (= j 2) 98 114)))))
          (set! pkind (+ j 1))
          0)
      (inc! j))
    (set! on 0)
    (if (> pkind 0)
        (begin
          (o-emit 3 (if (= pkind 1) (abyte 42976 psid) (if (= pkind 2) (abyte 43200 psid) (if (= pkind 3) (abyte 43648 psid) (abyte 43424 psid)))) 0)
          (replace-range p (+ close 1)))
        0)))



(define (o-emit t l h)
  (begin
    (aset! 46592 on t)
    (aset! 46848 on l)
    (aset! 47104 on h)
    (inc! on)))


(define (copy-range from to)
  (begin
    (set! k from)
    (while (< k to)
      (o-emit (abyte 28672 k) (abyte 29184 k) (abyte 29696 k))
      (inc! k))))


(define (emit-begin-body from to)
  (begin
    (emit-open 22)
    (copy-range from to)
    (emit-close)))


(define (replace-range start end)
  (begin
    (set! oldlen (- end start))
    (if (> on oldlen)
        (begin
          (set! k nt)
          (while (> k end)
            (dec! k)
            (copy-token (+ k (- on oldlen)) k)))
        (if (< on oldlen)
            (begin
              (set! k end)
              (while (< k nt)
                (copy-token (- k (- oldlen on)) k)
                (inc! k)))))
    (set! k 0)
    (while (< k on)
      (aset! 28672 (+ start k) (abyte 46592 k))
      (aset! 29184 (+ start k) (abyte 46848 k))
      (aset! 29696 (+ start k) (abyte 47104 k))
      (inc! k))
    (set! nt (- (+ nt on) oldlen))))

;; (when c b ...) => (if c (begin b ...) 0)
(define (form-body-start p0)
  (begin
    (set! bodystart (+ p0 3))
    (if (= (abyte 28672 (+ p0 2)) 1)
        (set! bodystart (+ (find-close (+ p0 2)) 1)))))


(define (expand-whenunless p)
  (begin
    (set! close (find-close p))
    (form-body-start p)
    (put-token (+ p 1) 5 20 0)
    (if (= go 1)
        (begin
          (insert-token bodystart 3 0 0)
          (insert-token (+ bodystart 1) 1 0 0)
          (insert-token (+ bodystart 2) 5 22 0)
          (insert-token (+ close 3) 2 0 0))
        (begin
          (insert-token bodystart 1 0 0)
          (insert-token (+ bodystart 1) 5 22 0)
          (insert-token (+ close 2) 2 0 0)
          (insert-token (+ close 3) 3 0 0)))))

(define (expand-when p)
  (begin (set! go 0) (expand-whenunless p)))



;; (unless c b ...) => (if c 0 (begin b ...))
(define (expand-unless p)
  (begin (set! go 1) (expand-whenunless p)))



(define (emit-cond-test p)
  (begin
    (set! testend (+ q 2))
    (if (= (abyte 28672 (+ q 1)) 1)
        (set! testend (+ (find-close (+ q 1)) 1)))
    (copy-range (+ q 1) testend)
    (emit-begin-body testend cclose)))


(define (emit-open kw)
  (begin (o-emit 1 0 0) (o-emit 5 kw 0)))

(define (emit-close) (o-emit 2 0 0))

(define (emit-if-open)
  (begin (emit-open 20)))

(define (emit-eq1 p dpos)
  (begin
    (emit-open 10)
    (copy-range (+ p 2) keyend)
    (copy-range dpos (+ dpos 1))
    (emit-close)))

(define (emit-case-test p)
  (begin
    (if (= (abyte 28672 (+ q 1)) 1)
        (begin
          (set! dclose (find-close (+ q 1)))
          (set! d (+ q 2))
          (if (= (- dclose d) 1)
              (emit-eq1 p d)
              (begin
                (emit-open 12)
                (while (< d dclose)
                  (emit-eq1 p d)
                  (inc! d))
                (emit-close)))
          (emit-begin-body (+ dclose 1) cclose))
        (begin
          (emit-eq1 p (+ q 1))
          (emit-begin-body (+ q 2) cclose)))))



(define (emit-closes)
  (begin
    (set! k 0)
    (while (< k found)
      (emit-close)
      (inc! k))))

(define (expand-clauses p)
  (begin
    (set! on 0)
    (set! ifcount 0)
    (set! elseflag 0)
    (while (< q close)
      (set! cclose (find-close q))
      (if (sym-else (+ q 1))
          (begin
            (emit-begin-body (+ q 2) cclose)
            (set! elseflag 1))
          (begin
            (emit-if-open)
            (if (= pkind 1) (emit-cond-test p) (emit-case-test p))
            (inc! ifcount)))
      (set! q (+ cclose 1)))
    (if (= elseflag 0)
        (o-emit 3 0 0))
    (set! found ifcount)
    (emit-closes)
    (replace-range p (+ close 1))))

;; (cond (t b ...) ... (else b ...)) => nested (if t (begin b ...) rest)
(define (expand-cond p)
  (begin
    (set! close (find-close p))
    (set! q (+ p 2))
    (set! pkind 1)
    (expand-clauses p)))


;; (case key ((d ...) b ...) ... (else b ...))
(define (expand-case p)
  (begin
    (set! close (find-close p))
    (set! keyend (+ p 3))
    (if (= (abyte 28672 (+ p 2)) 1)
        (set! keyend (+ (find-close (+ p 2)) 1)))
    (set! q keyend)
    (set! pkind 2)
    (expand-clauses p)))


;; (let* ((a 1) (b 2)) body) => (begin (set! a 1) (set! b 2) body)
;; (letrec ...) additionally zeroes every binding first.
(define (emit-bindings)
  (begin
    (set! q (+ bl 1))
    (while (< q bclose)
      (set! bend (find-close q))
      (emit-open 2)
      (o-emit (abyte 28672 (+ q 1)) (abyte 29184 (+ q 1)) (abyte 29696 (+ q 1)))
      (if (= go 1) (o-emit 3 0 0) (copy-range (+ q 2) bend))
      (emit-close)
      (set! q (+ bend 1)))))


(define (expand-letstar p rec)
  (begin
    (set! close (find-close p))
    (set! bl (+ p 2))
    (set! bclose (find-close bl))
    (set! on 0)
    (emit-open 22)
    (set! go rec)
    (if (= rec 1) (emit-bindings))
    (set! go 0)
    (emit-bindings)
    (copy-range (+ bclose 1) close)
    (emit-close)
    (replace-range p (+ close 1))))



;; (let loop ((i 0) (acc 0))
;;   (if test (loop new-i new-acc) base))
;; => (begin (set! i 0) (set! acc 0)
;;          (while test (set! acc new-acc) (set! i new-i))
;;          base)
;; Reverse-order updates preserve dependencies in the common case.
(define (compute-then)
  (begin
    (set! teststart (+ body 2))
    (set! testend (+ teststart 1))
    (if (= (abyte 28672 teststart) 1)
        (set! testend (+ (find-close teststart) 1)))
    (set! thenstart testend)
    (if (= (abyte 28672 thenstart) 1)
        (set! thenclose (find-close thenstart))
        (set! thenclose thenstart))
    (set! basestart (+ thenclose 1))
    (set! preend 0)
    (set! fnstart thenstart)
    (set! fnend (+ thenclose 1))))

(define (clause-test)
  (begin
    (set! bodystart (+ ae 1))
    (set! keyend (+ bodystart 1))
    (if (= (abyte 28672 bodystart) 1)
        (set! keyend (+ (find-close bodystart) 1)))))

(define (transform-cond)
  (begin
    (set! q (+ dclose 1))
    (set! found 0)
    (while (and (< q ifclose) (= found 0))
      (set! cclose (find-close q))
      (set! ae q)
      (clause-test)
      (set! ae keyend)
      (branch-loop)
      (if (= found 0) (set! q (+ cclose 1)) 0))
    (if (= found 0)
        (set! go 0)
        (begin
          (set! mend q)
          (set! fnstart bodystart)
          (set! fnend keyend)
          (set! psid ae)
          (set! on 0)
          (emit-if-open)
          (emit-open 11)
          (set! ae (+ body 2))
          (while (< ae mend)
            (set! cclose (find-close ae))
            (emit-open 13)
            (clause-test)
            (copy-range bodystart keyend)
            (emit-close)
            (set! ae (+ cclose 1)))
          (if (= (sym-else fnstart) 0) (copy-range fnstart fnend) 0)
          (emit-close)
          (set! cclose psid)
          (if (= (abyte 28672 cclose) 1)
              (set! cclose (+ (find-close cclose) 1))
              (inc! cclose))
          (copy-range psid cclose)
          (set! ae (+ body 2))
          (set! an 0)
          (set! found 0)
          (while (< ae ifclose)
            (set! cclose (find-close ae))
            (if (not (= ae mend))
                (if (= (sym-else (+ ae 1)) 1)
                    (begin
                      (emit-begin-body (+ ae 2) cclose)
                      (set! found 1))
                    (begin
                      (emit-if-open)
                      (clause-test)
                      (copy-range bodystart keyend)
                      (emit-begin-body keyend cclose)
                      (inc! an)))
                0)
            (set! ae (+ cclose 1)))
          (if (= found 0) (o-emit 3 0 0) 0)
          (set! found an)
          (emit-closes)
          (emit-close)
          (replace-range body (+ ifclose 1))
          (set! elseflag 0)
          (set! ifclose (find-close body))
          (compute-then)))))

(define (emit-acc-add from to)
  (begin
    (emit-open 2) (o-emit 4 cid 0)
    (emit-open 4) (o-emit 4 cid 0)
    (copy-range from to)
    (emit-close) (emit-close)))

(define (try-accum)
  (begin
    (set! found 0)
    (if (and (not (= elseflag 3))
             (= (abyte 28672 thenstart) 1)
             (= (abyte 28672 (+ thenstart 1)) 5)
             (= (abyte 29184 (+ thenstart 1)) 4))
        (begin
          (set! as (find-open (- thenclose 1) (+ thenstart 2)))
          (if (and (= (abyte 28672 as) 1)
                   (= (abyte 29184 (+ as 1)) psid)
                   (= (find-close as) (- thenclose 1)))
              (begin
                (set! bodystart (+ thenstart 2))
                (set! keyend as)
                (set! thenstart as)
                (set! thenclose (find-close as))
                (set! cid (abyte 46083 0))
                (if (< cid 221)
                    (begin
                      (aset! 42752 cid 0)
                      (aset! 42976 cid cid)
                      (aset! 43200 cid 5)
                      (aset! 43424 cid 0)
                      (aset! 43648 cid 0)
                      (aset! 43872 cid 0)
                      (aset! 46083 0 (+ cid 1))
                      (set! elseflag 7)
                      (set! found 1))
                    0))
              0))
        0)
    (if (= found 0) (set! go 0) 0)))

(define (branch-loop)
  (begin
    (set! found 0)
    (set! as ae)
    (if (and (= (abyte 28672 (+ as 1)) 5) (= (abyte 29184 (+ as 1)) 22))
        (set! as (find-open (- (find-close ae) 1) (+ ae 2)))
        0)
    (if (and (= (abyte 28672 as) 1)
             (= (abyte 28672 (+ as 1)) 4)
             (= (abyte 29184 (+ as 1)) psid))
        (set! found 1)
        0)
    found))




(define (detect-begin)
  (begin
    (if (= (abyte 28672 (+ thenstart 1)) 5)
        (if (= (abyte 29184 (+ thenstart 1)) 22)
            (begin
              (set! prestart (+ thenstart 2))
              (set! preend (find-open (- thenclose 1) prestart))
              (set! thenstart preend)
              (set! thenclose (find-close thenstart)))
            0)
        0)))



(define (expand-named-let p)
  (begin
    (set! nok 0)
    (set! close (find-close p))
    (set! bl (+ p 3))
    (set! bclose (find-close bl))
    (set! body (+ bclose 1))
    (set! ifclose (find-close body))
    (set! go 1)
    (if (not (= (abyte 28672 body) 1)) (set! go 0))
    (set! elseflag 0)
    (if (= (abyte 28672 (+ body 1)) 5)
        (if (not (= (abyte 29184 (+ body 1)) 20)) (set! go 0))
        (if (= (sym-when (+ body 1)) 1)
            0
            (if (= (sym-unless (+ body 1)) 1)
                (set! elseflag 2)
                (if (= (sym-cond (+ body 1)) 1)
                    (set! elseflag 3)
                    (set! go 0)))))
    (if (= elseflag 3)
        (begin
          (set! teststart (+ body 3))
          (set! testend (+ teststart 1))
          (if (= (abyte 28672 teststart) 1)
              (set! testend (+ (find-close teststart) 1)))
          (set! thenstart testend)
          (if (= (abyte 28672 thenstart) 1)
              (set! thenclose (find-close thenstart))
              (set! thenclose thenstart))
          (set! basestart ifclose)
          (set! fnstart ifclose)
          (set! fnend ifclose)
          (set! dclose (find-close (+ body 2)))
          (set! psid (abyte 29184 (+ p 2)))
          (set! ae thenstart)
          (branch-loop)
          (if (= found 1)
              (begin
                (set! q (+ body 2))
                (while (< q ifclose)
                  (set! cclose (find-close q))
                  (if (= (sym-else (+ q 1)) 1)
                      (begin (set! fnstart (+ q 2)) (set! fnend cclose))
                      0)
                  (set! q (+ cclose 1)))
                (if (= (sym-else teststart) 1) (set! go 0) 0))
              (transform-cond)))
        (begin (compute-then)))
    (detect-begin)
    (if (not (= (abyte 29184 (+ thenstart 1)) (abyte 29184 (+ p 2))))
        (begin
          (set! psid (abyte 29184 (+ p 2)))
          (try-accum)
          (if (not (= elseflag 7))
              (begin
                (set! go 1)
                (if (and (= (abyte 28672 (+ body 1)) 5)
                         (= (abyte 29184 (+ body 1)) 20)
                         (< basestart ifclose))
                    (begin
                      (set! thenstart basestart)
                      (set! thenclose (find-close thenstart))
                      (set! preend 0)
                      (detect-begin)
                      (if (= (abyte 29184 (+ thenstart 1)) (abyte 29184 (+ p 2)))
                          (set! elseflag 1)
                          (set! go 0)))
                    (set! go 0)))
              0))
        0)
    (if (= go 0)
        0
        (begin
          (set! on 0)
          (emit-open 22)
          (set! q (+ bl 1))
          (set! an 0)
          (while (< q bclose)
            (set! bend (find-close q))
            (emit-open 2)
            (o-emit (abyte 28672 (+ q 1)) (abyte 29184 (+ q 1)) (abyte 29696 (+ q 1)))
            (copy-range (+ q 2) bend)
            (emit-close)
            (aset! 47360 an (abyte 29184 (+ q 1)))
            (inc! an)
            (set! q (+ bend 1)))
          (if (= elseflag 7)
              (begin (emit-open 2) (o-emit 4 cid 0) (o-emit 3 0 0) (emit-close))
              0)
          (emit-open 21)
          (if (or (= elseflag 1) (= elseflag 2))
              (begin (emit-open 13))
              0)
          (copy-range teststart testend)
          (if (or (= elseflag 1) (= elseflag 2)) (emit-close) 0)
          (copy-range prestart preend)
          (if (= elseflag 7) (emit-acc-add bodystart keyend) 0)
          (set! ae (- thenclose 1))
          (set! ai (- an 1))
          (while (and (>= ai 0) (>= ae (+ thenstart 2)))
            (set! as (find-open ae (+ thenstart 2)))
            (emit-open 2)
            (o-emit 4 (abyte 47360 ai) 0)
            (copy-range as (+ ae 1))
            (emit-close)
            (set! ae (- as 1))
            (dec! ai))
          (emit-close)
          (if (= elseflag 7)
              (begin
                (if (< basestart ifclose) (emit-acc-add basestart ifclose) 0)
                (o-emit 4 cid 0))
              (if (or (= elseflag 1) (= elseflag 3))
                  (copy-range fnstart fnend)
                  (copy-range basestart ifclose)))
          (emit-close)
          (replace-range p (+ close 1))
          (set! nok 1)))))

;; (funcall f) where f is a procedure symbol => (f)
;; (funcall v) where v holds a procedure id => dispatch over all defuns.
;; Arguments are not handled in this first slice.
(define (expand-funcall p)
  (begin
    (set! close (find-close p))
    (set! fnstart (+ p 2))
    (set! fnend (+ fnstart 1))
    (if (= (abyte 28672 fnstart) 1)
        (set! fnend (+ (find-close fnstart) 1)))
    (set! on 0)
    (set! go 0)
    (if (and (= (abyte 28672 fnstart) 4)
             (> (abyte 42752 (abyte 29184 fnstart)) 0))
        (begin
          (put-token (+ p 1) 4 (abyte 29184 fnstart) 0)
          (delete-token (+ p 2))
          (set! go 1))
        (if (= (abyte 28672 fnstart) 4)
            (begin
              (set! j 0)
              (set! an 0)
              (while (< j (abyte 46083 0))
                (if (> (abyte 42752 j) 0)
                    (begin
                      (emit-if-open)
                      (emit-open 10)
                      (o-emit 4 (abyte 29184 fnstart) 0)
                      (o-emit 3 j 0)
                      (emit-close)
                      (o-emit 1 0 0) (o-emit 4 j 0) (copy-range fnend close) (emit-close)
                      (inc! an)))
                (inc! j))
              (o-emit 3 0 0)
              (set! found an)
              (emit-closes)
              (set! go 2))))
    (if (= go 2)
        (replace-range p (+ close 1)))))

;; (define name (lambda (params) body...)) => (defun name (params) body...)
;; First lambda slice: named, no lexical captures.
(define (expand-define-lambda p)
  (begin
    (if (and (= p 0)
             (= (abyte 28672 (+ p 1)) 5)
             (= (abyte 29184 (+ p 1)) 1)
             (= (abyte 28672 (+ p 3)) 1)
             (sym-lambda (+ p 4)))
        (begin
          (aset! 29184 (+ p 1) 24)
          (delete-token (+ p 3))
          (delete-token (+ p 3))
          (delete-token (- nt 1))
          0)
        0)))

(define (sym-closure p) (sym-match p 99 108 111 115 117 114 101 0))


(define (shl4 x) (* x 16))
(define (shr4 x) (quotient x 16))

(define (emit-aset bl bh off val)
  (begin
    (emit-open 15)
    (o-emit 3 bl bh)
    (o-emit 3 off 0)
    (o-emit 3 val 0)
    (emit-close)))


;; (closure id proc arity cap...) => entry at $0B00 + id*16, result id.
(define (expand-closure p)
  (begin
    (set! close (find-close p))
    (set! psid (abyte 29184 (+ p 3)))
    (set! ccap (- close (+ p 5)))
    (set! cbase (* (abyte 29184 (+ p 2)) 16))
    (set! cid (+ 11 (quotient (abyte 29184 (+ p 2)) 16)))
    (set! on 0)
    (emit-open 22)
    (emit-aset cbase cid 0 (abyte 42976 psid))
    (emit-aset cbase cid 1 (abyte 43200 psid))
    (emit-aset cbase cid 2 (abyte 43648 psid))
    (emit-aset cbase cid 3 (abyte 29184 (+ p 4)))
    (emit-aset cbase cid 4 ccap)
    (set! j 0)
    (while (< j ccap)
      (emit-open 15)
      (o-emit 3 cbase cid)
      (o-emit 3 (+ 5 j) 0)
      (copy-range (+ (+ p 5) j) (+ (+ p 6) j))
      (emit-close)
      (inc! j))
    (o-emit 3 (abyte 29184 (+ p 2)) 0)
    (emit-close)
    (replace-range p (+ close 1))))


(define (expand-all)
  (begin
    (set! nt (abyte 46081 0))
    (set! i 0)
    (while (< i nt)
      (if (and (= (abyte 28672 i) 1) (< (+ i 1) nt))
          (begin
            (cond
             ((expand-define-lambda i) (set! found 1))
             ((and (> i 0) (= (abyte 28672 (+ i 1)) 5)
                   (= (abyte 29184 (+ i 1)) 1))
              (aset! 29184 (+ i 1) 2))
             ((sym-when (+ i 1)) (expand-when i))
             ((sym-unless (+ i 1)) (expand-unless i))
             ((sym-cond (+ i 1)) (expand-cond i))
             ((sym-case (+ i 1)) (expand-case i))
             ((sym-letstar (+ i 1)) (expand-letstar i 0))
             ((sym-letrec (+ i 1)) (expand-letstar i 1))
             ((sym-let (+ i 1))
              (if (= (abyte 28672 (+ i 2)) 1)
                  (expand-letstar i 0)
                  (begin
                    (expand-named-let i)
                    (if (= nok 0)
                        (begin (delete-token (+ i 2))
                               (expand-letstar i 0))
                        0))))
             ((sym-closure (+ i 1)) (expand-closure i))
             ((sym-proc (+ i 1)) (expand-proc i))
             ((sym-funcall (+ i 1)) (expand-funcall i))
             (else (set! found 0)))
            (set! i (+ i 2)))
          (inc! i)))
    (aset! 46081 0 nt)))


(expand-all)
