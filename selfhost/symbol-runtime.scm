;;; symbol-runtime.scm -- static symbol ids and names for the native core.
;;; The front end assigns ids; the table maps them to string pointers.

(define-abs-word sym-table 0)
(define-abs-word sym-next 0)
(define-abs-word sym-name 0)

(define-word (symbol? id)
  (if (and (> (wlow id) 0) (<= (wlow id) (wlow sym-next)))
      (return-word 1)
      (return-word 0)))

(define-word (symbol->string id)
  (return-word (call-word vref sym-table (w- id 1))))

(define-word (sym-add s)
  (set-word! sym-name (call-word vset sym-table sym-next s))
  (set-word! sym-next (w+ sym-next 1))
  (return-word sym-next))
