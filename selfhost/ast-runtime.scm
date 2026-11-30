;;; ast-runtime.scm -- tagged source values for the native compiler.
;;; Tags: 0 pair, 1 string, 2 vector, 3 number, 4 symbol.

(define-abs-word a-obj 0)
(define-abs-word a-val 0)
(define-abs a-tag 0)

(define-word (ast-tag x)
  (if (and (zero? (wlow x)) (zero? (whigh x)))
      (return-word 255))
  (set! a-tag (mem-read (whigh x) (wlow x)))
  (return-word (wbytes a-tag 0)))

(define-word (mk-num n)
  (set-word! a-obj (call-word alloc 3))
  (mem-write (whigh a-obj) (wlow a-obj) 3)
  (mem-write (whigh (w+ a-obj 1)) (wlow (w+ a-obj 1)) (wlow n))
  (mem-write (whigh (w+ a-obj 2)) (wlow (w+ a-obj 2)) (whigh n))
  (return-word a-obj))

(define-word (num? x)
  (if (= (wlow (call-word ast-tag x)) 3) (return-word 1))
  (return-word 0))

(define-word (num-val x)
  (return-word
   (wbytes (mem-read (whigh (w+ x 1)) (wlow (w+ x 1)))
           (mem-read (whigh (w+ x 2)) (wlow (w+ x 2))))))

(define-word (mk-sym id)
  (set-word! a-obj (call-word alloc 2))
  (mem-write (whigh a-obj) (wlow a-obj) 4)
  (mem-write (whigh (w+ a-obj 1)) (wlow (w+ a-obj 1)) (wlow id))
  (return-word a-obj))

(define-word (sym? x)
  (if (= (wlow (call-word ast-tag x)) 4) (return-word 1))
  (return-word 0))

(define-word (sym-id x)
  (return-word
   (wbytes (mem-read (whigh (w+ x 1)) (wlow (w+ x 1))) 0)))

(define-word (ast-pair? x)
  (if (and (or (neq? (wlow x) 0) (neq? (whigh x) 0))
           (= (wlow (call-word ast-tag x)) 0))
      (return-word 1))
  (return-word 0))

(define-word (ast-string? x)
  (if (= (wlow (call-word ast-tag x)) 1) (return-word 1))
  (return-word 0))

(define-word (ast-vector? x)
  (if (= (wlow (call-word ast-tag x)) 2) (return-word 1))
  (return-word 0))

(define-word (ast-null? x)
  (if (and (zero? (wlow x)) (zero? (whigh x)))
      (return-word 1)
      (return-word 0)))

(define-word (ast-list? x)
  (label ALIST)
  (if (neq? (wlow (call-word ast-null? x)) 0) (return-word 1))
  (if (zero? (wlow (call-word ast-pair? x))) (return-word 0))
  (set-word! x (cdr x))
  (goto ALIST))

;; Character objects use tag 5 with a byte code.
(define-word (mk-char c)
  (set-word! a-obj (call-word alloc 2))
  (mem-write (whigh a-obj) (wlow a-obj) 5)
  (mem-write (whigh (w+ a-obj 1)) (wlow (w+ a-obj 1)) (wlow c))
  (return-word a-obj))

(define-word (char? x)
  (if (= (wlow (call-word ast-tag x)) 5) (return-word 1))
  (return-word 0))

(define-word (char-code x)
  (return-word
   (wbytes (mem-read (whigh (w+ x 1)) (wlow (w+ x 1))) 0)))

;; Tagged equality: object identity, then symbol ids or numeric values.
(define-abs-word a-eqta 0)
(define-abs-word a-eqtb 0)

(define-word (ast-eq? a b)
  (if (w= a b) (return-word 1))
  (set-word! a-eqta (call-word ast-tag a))
  (set-word! a-eqtb (call-word ast-tag b))
  (if (neq? (wlow a-eqta) (wlow a-eqtb)) (return-word 0))
  (if (= (wlow a-eqta) 4)
      (if (w= (call-word sym-id a) (call-word sym-id b))
          (return-word 1)))
  (if (= (wlow a-eqta) 3)
      (if (w= (call-word num-val a) (call-word num-val b))
          (return-word 1)))
  (return-word 0))
