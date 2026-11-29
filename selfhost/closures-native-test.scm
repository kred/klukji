;;; Native probe for first-class closures in the full compiler.
;;; all?/any? are word procedures because their list argument is a pointer;
;;; the predicate is a word holding an 8-bit closure id.  The non-tail
;;; funcall must preserve the caller's live frame across the dynamic call.

(define-word (all? pred lst)
  (if (null? lst) (return-word 1))
  (if (zero? (funcall (wlow pred) (wlow (car lst)))) (return-word 0))
  (return-word (call-word all? pred (cdr lst))))

(define-word (any? pred lst)
  (if (null? lst) (return-word 0))
  (if (funcall (wlow pred) (wlow (car lst))) (return-word 1))
  (return-word (call-word any? pred (cdr lst))))

(define (make-pred n)
  (return (lambda (x) (= x n))))

(define-word items (cons 1 (cons 2 (cons 3 0))))
(define pred (lambda (x) (= x 2)))
(define pred2 (call make-pred 2))
(define-word all-result (call-word all? (wbytes pred 0) items))
(define-word any-result (call-word any? (wbytes pred 0) items))
(define-word all-result2 (call-word all? (wbytes pred2 0) items))
(define-word any-result2 (call-word any? (wbytes pred2 0) items))
(poke 1536 (wlow all-result))
(poke 1537 (wlow any-result))
(poke 1538 (wlow all-result2))
(poke 1539 (wlow any-result2))
(label DONE) (goto DONE)
