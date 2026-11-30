;;; integration-test.scm -- one image with several compiler.scm passes.
(define-abs-word it-r 0)
(define-abs-word it-s 0)
(define-abs-word it-t 0)
(define-abs-word it-box 0)
(define-abs-word it-lst 0)
(define-abs-word it-res 0)

(define-word (it-int c0 c1 c2 c3 len)
  (set-word! it-s (call-word salloc len))
  (call-word sset it-s 0 c0)
  (call-word sset it-s 1 c1)
  (call-word sset it-s 2 c2)
  (call-word sset it-s 3 c3)
  (return-word (call-word mk-sym (call-word string->symbol it-s))))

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

(set-word! sym-table (call-word valloc 32))
(set-word! sym-next 0)
(call ec-init)

;; Build (cond ((= x 1) 10) (else 20)) and expand it.
(set-word! it-s (call-word salloc 1))
(call-word sset it-s 0 61)
(set-word! it-t (call-word mk-sym (call-word string->symbol it-s)))
(set-word! it-s (call-word salloc 1))
(call-word sset it-s 0 120)
(set-word! it-lst (call-word mk-sym (call-word string->symbol it-s)))
(set-word! it-r (cons it-t (cons it-lst (cons (call-word mk-num 1) 0))))
(set-word! it-r (cons it-r (cons (call-word mk-num 10) 0)))
(set-word! it-r (cons it-r (cons (cons ecs0 (cons (call-word mk-num 20) 0)) 0)))
(set-word! it-res (call-word ec-pass it-r))
(poke 1600 (wlow (call-word sym-id (car it-res))))
(set-word! it-t (car (cdr (cdr it-res))))
(poke 1601 (wlow (call-word num-val (car (cdr it-t)))))

;; filter-list with a mutating closure.
(set-word! it-lst (cons (call-word mk-num 1)
                        (cons (call-word mk-num 2)
                              (cons (call-word mk-num 3) 0))))
(set-word! it-box (call-word mk-box 0))
(set-word! it-res (call-word fl-pass (call-word mk-cl1 1 it-box) it-lst))
(poke 1602 (wlow (call-word box-get it-box)))
(poke 1603 (wlow (call-word num-val (car it-res))))

;; Code emitter.
(set-word! ce-code 0)
(set-word! ce-len 0)
(call ce-emit 52)
(call-word ce-emit2 4660)
(poke 1604 (wlow (car ce-code)))
(poke 1605 (wlow (car (cdr ce-code))))
(poke 1606 (wlow (car (cdr (cdr ce-code)))))
(poke 1607 (wlow ce-len))
(label DONE) (goto DONE)
