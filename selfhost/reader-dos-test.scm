;;; Read (BPL BMI) through DOS CIO and the native reader.
(define-abs-word d 0)
(define-abs-word e1 0)
(define-abs-word e2 0)

(call make-name)
(set-word! sym-table (call-word valloc 32))
(set-word! sym-next 0)
(call-word read-file)
(set-word! d (call-word rd-datum))
(set-word! e1 (car d))
(set-word! e2 (car (cdr d)))

(poke 1536 (wlow (call-word ast-pair? d)))
(poke 1537 (wlow (call-word sym-id e1)))
(poke 1538 (wlow (call-word sym-id e2)))
(poke 1539 (wlow rd-eof))
(label DONE) (goto DONE)
