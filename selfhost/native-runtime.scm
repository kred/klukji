;;; native-runtime.scm -- compact heap/list/string/vector runtime in the
;;; portable core subset.  Objects use the host compiler's layout:
;;;   list:   tag 0, car word, cdr word
;;;   string: tag 1, length word, bytes
;;;   vector: tag 2, length word, element words
;;; The heap is a bump arena at $AD00.  Allocation returns 0 when full.

(define-word hptr 44288)
(define-word hlimit 44800)
(define-word hobj 0)
(define-word hret 0)
(define-word hword 0)
(define-word hval 0)
(define-word hlen 0)
(define i 0)

(define-word (alloc n)
  (set-word! hret hptr)
  (set-word! hptr (w+ hptr n))
  (return-word hret))

(define-word (cons a b)
  (set-word! hobj (call-word alloc 5))
  (mem-write (whigh hobj) (wlow hobj) 0)
  (mem-write (whigh (w+ hobj 1)) (wlow (w+ hobj 1)) (wlow a))
  (mem-write (whigh (w+ hobj 2)) (wlow (w+ hobj 2)) (whigh a))
  (mem-write (whigh (w+ hobj 3)) (wlow (w+ hobj 3)) (wlow b))
  (mem-write (whigh (w+ hobj 4)) (wlow (w+ hobj 4)) (whigh b))
  (return-word hobj))

(define-word (car p)
  (return-word
   (wbytes (mem-read (whigh (w+ p 1)) (wlow (w+ p 1)))
           (mem-read (whigh (w+ p 2)) (wlow (w+ p 2))))))

(define-word (cdr p)
  (return-word
   (wbytes (mem-read (whigh (w+ p 3)) (wlow (w+ p 3)))
           (mem-read (whigh (w+ p 4)) (wlow (w+ p 4))))))

(define-word (assoc key lst)
  (label assoc-loop)
  (if (w= lst 0)
      (return-word 0)
      (if (w= (car (car lst)) key)
          (return-word (car lst))
          (begin
            (set-word! lst (cdr lst))
            (goto assoc-loop)))))

(define-word (reverse lst)
  (let-word ((out 0))
    (label rev-loop)
    (if (w= lst 0)
        (return-word out)
        (begin
          (set-word! out (cons (car lst) out))
          (set-word! lst (cdr lst))
          (goto rev-loop)))))

(define-word (memv x lst)
  (label MEMV)
  (if (or (neq? (wlow lst) 0) (neq? (whigh lst) 0))
      (begin
        (if (= (wlow x) (wlow (car lst))) (return-word lst))
        (set-word! lst (cdr lst))
        (goto MEMV)))
  (return-word 0))

(define-word (salloc n)
  (set-word! hobj (call-word alloc (w+ n 3)))
  (mem-write (whigh hobj) (wlow hobj) 1)
  (mem-write (whigh (w+ hobj 1)) (wlow (w+ hobj 1)) (wlow n))
  (mem-write (whigh (w+ hobj 2)) (wlow (w+ hobj 2)) (whigh n))
  (return-word hobj))

(define-word (slen s)
  (return-word
   (wbytes (mem-read (whigh (w+ s 1)) (wlow (w+ s 1)))
           (mem-read (whigh (w+ s 2)) (wlow (w+ s 2))))))

(define-word (sset s n v)
  (set-word! hobj (w+ s (w+ n 3)))
  (mem-write (whigh hobj) (wlow hobj) (wlow v))
  (return-word 0))

(define-word (sref s n)
  (set-word! hobj (w+ s (w+ n 3)))
  (return-word (wbytes (mem-read (whigh hobj) (wlow hobj)) 0)))

(define-word (valloc n)
  (set-word! hobj (call-word alloc (w+ 3 (wshl n 1))))
  (mem-write (whigh hobj) (wlow hobj) 2)
  (mem-write (whigh (w+ hobj 1)) (wlow (w+ hobj 1)) (wlow n))
  (mem-write (whigh (w+ hobj 2)) (wlow (w+ hobj 2)) (whigh n))
  (return-word hobj))

(define-word (vlen v)
  (return-word
   (wbytes (mem-read (whigh (w+ v 1)) (wlow (w+ v 1)))
           (mem-read (whigh (w+ v 2)) (wlow (w+ v 2))))))

(define-word (vref v n)
  (set-word! hobj (w+ v (w+ 3 (wshl n 1))))
  (return-word
   (wbytes (mem-read (whigh hobj) (wlow hobj))
           (mem-read (whigh (w+ hobj 1)) (wlow (w+ hobj 1))))))

(define-word (vset v n x)
  (set-word! hobj (w+ v (w+ 3 (wshl n 1))))
  (mem-write (whigh hobj) (wlow hobj) (wlow x))
  (mem-write (whigh (w+ hobj 1)) (wlow (w+ hobj 1)) (whigh x))
  (return-word 0))

;; Direct-form aliases.  bcomp stores eight-character names, so these are
;; exactly the names the compiler's expression dispatcher looks up.
(define-word (string-length s) (return-word (call-word slen s)))
(define-word (string-ref s n) (return-word (call-word sref s n)))
(define-word (string-set! s n v) (return-word (call-word sset s n v)))
(define-word (string-alloc n) (return-word (call-word salloc n)))
(define-word (vector-length v) (return-word (call-word vlen v)))
(define-word (vector-ref v n) (return-word (call-word vref v n)))
(define-word (vector-set! v n x) (return-word (call-word vset v n x)))
(define-word (vector-alloc n) (return-word (call-word valloc n)))
