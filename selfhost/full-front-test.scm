;;; full-front-test.scm -- reader + cond/quote + closures + emit in one image.
;;; The digest stays iterative.  After it, a dynamic predicate closure filters
;;; the expansion and the native emitter lays down three bytes.
(define-abs-word nf-d 0)
(define-abs-word nf-r 0)
(define-abs-word nf-head 0)
(define-abs-word nf-cond 0)
(define-abs-word nf-quote 0)
(define-abs-word nf-pairs 0)
(define-abs-word nf-symc 0)
(define-abs-word nf-symsum 0)
(define-abs-word nf-numc 0)
(define-abs-word nf-numsum 0)
(define-abs-word nf-pending 0)
(define-abs-word nf-x 0)
(define-abs-word nf-s 0)
(define-abs-word nf-i 0)
(define-abs-word nf-tmp 0)

(define-abs-word ff-box 0)
(define-abs-word ff-filt 0)
(define-abs-word ff-cnt 0)
(define-abs-word ff-ne 0)
(define-abs-word ff-head 0)
(define-abs-word ff-tmp 0)

(define-word (nf-walk x)
  (set-word! nf-pending (cons x 0))
  (label NF-LOOP)
  (if (neq? (wlow (call-word ast-null? nf-pending)) 0) (return-word 0))
  (set-word! nf-x (car nf-pending))
  (set-word! nf-pending (cdr nf-pending))
  (if (neq? (wlow (call-word ast-pair? nf-x)) 0)
      (begin
        (set-word! nf-pairs (w+ nf-pairs 1))
        (set-word! nf-pending
                   (cons (cdr nf-x) (cons (car nf-x) nf-pending)))
        (goto NF-LOOP)))
  (if (neq? (wlow (call-word sym? nf-x)) 0)
      (begin
        (set-word! nf-symc (w+ nf-symc 1))
        (set-word! nf-s (call-word symbol->string (call-word sym-id nf-x)))
        (set-word! nf-symsum (w+ nf-symsum (wlow (call-word slen nf-s))))
        (set-word! nf-i 0)
        (label NF-SYM)
        (if (< (wlow nf-i) (wlow (call-word slen nf-s)))
            (begin
              (set-word! nf-symsum
                         (w+ nf-symsum (wlow (call-word sref nf-s nf-i))))
              (set-word! nf-i (w+ nf-i 1))
              (goto NF-SYM)))
        (goto NF-LOOP)))
  (if (neq? (wlow (call-word num? nf-x)) 0)
      (begin
        (set-word! nf-numc (w+ nf-numc 1))
        (set-word! nf-numsum (w+ nf-numsum (call-word num-val nf-x)))
        (goto NF-LOOP)))
  (goto NF-LOOP))

(define-word (nf-init)
  (set-word! nf-tmp (call-word salloc 4))
  (call-word sset nf-tmp 0 99) (call-word sset nf-tmp 1 111)
  (call-word sset nf-tmp 2 110) (call-word sset nf-tmp 3 100)
  (set-word! nf-cond (call-word mk-sym (call-word string->symbol nf-tmp)))
  (set-word! nf-tmp (call-word salloc 5))
  (call-word sset nf-tmp 0 113) (call-word sset nf-tmp 1 117)
  (call-word sset nf-tmp 2 111) (call-word sset nf-tmp 3 116)
  (call-word sset nf-tmp 4 101)
  (set-word! nf-quote (call-word mk-sym (call-word string->symbol nf-tmp)))
  (return-word 0))

;; Closure bodies for filter-list.
(define-word (cb1 x c0)
  (call-word box-set c0 (w+ (call-word box-get c0) 1))
  (return-word (call-word num? x)))

(define-word (cb2 x c0)
  (return-word (call-word ast-eq? x c0)))

(define-word (funcall1 fn arg)
  (if (= (wlow (call-word cl-id fn)) 1)
      (return-word (call-word cb1 arg (call-word cl-cap0 fn))))
  (if (= (wlow (call-word cl-id fn)) 2)
      (return-word (call-word cb2 arg (call-word cl-cap0 fn))))
  (return-word 0))

