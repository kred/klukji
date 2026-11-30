;;; closure-runtime.scm -- native closure and mutable-capture objects.
;;; closure: tag 6, code id byte, capture count byte, capture words.
;;; box:     tag 7, value word.

(define-abs-word cl-tmp 0)

(define-word (mk-cl0 id)
  (set-word! cl-tmp (call-word alloc 3))
  (mem-write (whigh cl-tmp) (wlow cl-tmp) 6)
  (mem-write (whigh (w+ cl-tmp 1)) (wlow (w+ cl-tmp 1)) (wlow id))
  (mem-write (whigh (w+ cl-tmp 2)) (wlow (w+ cl-tmp 2)) 0)
  (return-word cl-tmp))

(define-word (mk-cl1 id cap)
  (set-word! cl-tmp (call-word alloc 5))
  (mem-write (whigh cl-tmp) (wlow cl-tmp) 6)
  (mem-write (whigh (w+ cl-tmp 1)) (wlow (w+ cl-tmp 1)) (wlow id))
  (mem-write (whigh (w+ cl-tmp 2)) (wlow (w+ cl-tmp 2)) 1)
  (mem-write (whigh (w+ cl-tmp 3)) (wlow (w+ cl-tmp 3)) (wlow cap))
  (mem-write (whigh (w+ cl-tmp 4)) (wlow (w+ cl-tmp 4)) (whigh cap))
  (return-word cl-tmp))

(define-word (mk-cl2 id a b)
  (set-word! cl-tmp (call-word alloc 7))
  (mem-write (whigh cl-tmp) (wlow cl-tmp) 6)
  (mem-write (whigh (w+ cl-tmp 1)) (wlow (w+ cl-tmp 1)) (wlow id))
  (mem-write (whigh (w+ cl-tmp 2)) (wlow (w+ cl-tmp 2)) 2)
  (mem-write (whigh (w+ cl-tmp 3)) (wlow (w+ cl-tmp 3)) (wlow a))
  (mem-write (whigh (w+ cl-tmp 4)) (wlow (w+ cl-tmp 4)) (whigh a))
  (mem-write (whigh (w+ cl-tmp 5)) (wlow (w+ cl-tmp 5)) (wlow b))
  (mem-write (whigh (w+ cl-tmp 6)) (wlow (w+ cl-tmp 6)) (whigh b))
  (return-word cl-tmp))

(define-word (cl-id x)
  (return-word
   (wbytes (mem-read (whigh (w+ x 1)) (wlow (w+ x 1))) 0)))

(define-word (cl-cap0 x)
  (return-word
   (wbytes (mem-read (whigh (w+ x 3)) (wlow (w+ x 3)))
           (mem-read (whigh (w+ x 4)) (wlow (w+ x 4))))))

(define-word (cl-cap1 x)
  (return-word
   (wbytes (mem-read (whigh (w+ x 5)) (wlow (w+ x 5)))
           (mem-read (whigh (w+ x 6)) (wlow (w+ x 6))))))

(define-word (mk-box v)
  (set-word! cl-tmp (call-word alloc 3))
  (mem-write (whigh cl-tmp) (wlow cl-tmp) 7)
  (mem-write (whigh (w+ cl-tmp 1)) (wlow (w+ cl-tmp 1)) (wlow v))
  (mem-write (whigh (w+ cl-tmp 2)) (wlow (w+ cl-tmp 2)) (whigh v))
  (return-word cl-tmp))

(define-word (box-get x)
  (return-word
   (wbytes (mem-read (whigh (w+ x 1)) (wlow (w+ x 1)))
           (mem-read (whigh (w+ x 2)) (wlow (w+ x 2))))))

(define-word (box-set x v)
  (mem-write (whigh (w+ x 1)) (wlow (w+ x 1)) (wlow v))
  (mem-write (whigh (w+ x 2)) (wlow (w+ x 2)) (whigh v))
  (return-word 0))
