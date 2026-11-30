;;; expand-cond-test.scm -- run native expand-cond over a compiler cond form.
;;; The host test script generates ec-init/ec-pass from atari/compiler.scm,
;;; writes a real cond form to D:INPUT.SCM, and decodes the dump below.

(define-abs-word ec-d 0)
(define-abs-word ec-r 0)
(define-abs-word ds-ptr 0)
(define-abs-word ds-len 0)
(define-abs-word ds-s 0)
(define-abs-word ds-tmp 0)
(define-abs-word ds-i 0)
(define-abs-word ds-stack 0)
(define-abs-word ds-depth 0)
(define-abs-word ds-sv 0)

;; Binary dump: 0 nil, 1 symbol + 2-byte length + name, 2 number + 2 bytes,
;; 3 pair + car + cdr, 255 unknown.
(define-word (ds-b b)
  (set-word! ds-tmp (w+ ds-ptr ds-len))
  (mem-write (whigh ds-tmp) (wlow ds-tmp) (wlow b))
  (set-word! ds-len (w+ ds-len 1))
  (return-word 0))

(define-word (ds-stack-init)
  (if (zero? (wlow ds-stack))
      (if (zero? (whigh ds-stack))
          (begin
            (set-word! ds-stack (call-word valloc 64))
            (set-word! ds-depth 0))))
  (return-word 0))

(define-word (ds-push w)
  (call-word vset ds-stack ds-depth w)
  (set-word! ds-depth (w+ ds-depth 1))
  (return-word 0))

(define-word (ds-pop)
  (set-word! ds-depth (w- ds-depth 1))
  (set-word! ds-sv (call-word vref ds-stack ds-depth))
  (return-word 0))

(define-word (ds-ast x)
  (call-word ds-stack-init)
  (if (neq? (wlow (call-word ast-null? x)) 0)
      (begin (call-word ds-b 0) (return-word 0)))
  (if (neq? (wlow (call-word ast-pair? x)) 0)
      (begin
        (call-word ds-b 3)
        (call-word ds-push (cdr x))
        (call-word ds-ast (car x))
        (call-word ds-pop)
        (call-word ds-ast ds-sv)
        (return-word 0)))
  (if (neq? (wlow (call-word sym? x)) 0)
      (begin
        (set-word! ds-s (call-word symbol->string (call-word sym-id x)))
        (call-word ds-b 1)
        (call-word ds-b (wlow (call-word slen ds-s)))
        (call-word ds-b (whigh (call-word slen ds-s)))
        (set-word! ds-i 0)
        (label DSL)
        (if (< (wlow ds-i) (wlow (call-word slen ds-s)))
            (begin
              (call-word ds-b (wlow (call-word sref ds-s ds-i)))
              (set-word! ds-i (w+ ds-i 1))
              (goto DSL)))
        (return-word 0)))
  (if (neq? (wlow (call-word num? x)) 0)
      (begin
        (call-word ds-b 2)
        (call-word ds-b (wlow (call-word num-val x)))
        (call-word ds-b (whigh (call-word num-val x)))
        (return-word 0)))
  (call-word ds-b 255)
  (return-word 0))

(set-word! sym-table (call-word valloc 32))
(set-word! sym-next 0)
(call ec-init)
(call make-name)
(call-word read-file)
(set-word! ec-d (call-word rd-datum))
(set-word! ec-r (call-word ec-pass (cdr ec-d)))
(set-word! ds-ptr 1568)
(set-word! ds-len 0)
(call-word ds-ast ec-r)
(poke 1566 (wlow ds-len))
(poke 1567 (whigh ds-len))
(label DONE) (goto DONE)
