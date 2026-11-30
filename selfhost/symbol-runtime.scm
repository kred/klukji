;;; symbol-runtime.scm -- interned byte-sized symbols for the native core.
;;; Ids are 1..N; the table maps each id to a string pointer.

(define-abs-word sym-table 0)
(define-abs-word sym-next 0)
(define-abs-word sym-i 0)
(define-abs-word sym-j 0)
(define-abs-word sym-name 0)
(define-abs-word sym-len 0)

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

(define-word (string->symbol s)
  (set-word! sym-len (call-word slen s))
  (set-word! sym-i 0)
  (label SFS)
  (if (< (wlow sym-i) (wlow sym-next))
      (begin
        (set-word! sym-name (call-word vref sym-table sym-i))
        (if (w= sym-name s)
            (return-word (w+ sym-i 1)))
        (if (w= (call-word slen sym-name) sym-len)
            (begin
              (set-word! sym-j 0)
              (label SFC)
              (if (< (wlow sym-j) (wlow sym-len))
                  (begin
                    (if (neq? (wlow (call-word sref sym-name sym-j))
                              (wlow (call-word sref s sym-j)))
                        (goto SFNEXT))
                    (set-word! sym-j (w+ sym-j 1))
                    (goto SFC))
                  (return-word (w+ sym-i 1)))))
        (label SFNEXT)
        (set-word! sym-i (w+ sym-i 1))
        (goto SFS)))
  (set-word! sym-name (call-word vset sym-table sym-next s))
  (set-word! sym-next (w+ sym-next 1))
  (return-word sym-next))
