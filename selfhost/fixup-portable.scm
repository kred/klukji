;; The body below is the unmodified fixup-position-map from compiler.scm,
;; with only the define/define-word annotation changed.
(define-word (fixup-position-map fs)
  ;; (label . byte-position) -> (byte-position . label)
  (let loop ((fs fs) (out '()))
    (if (null? fs)
        out
        (loop (cdr fs) (cons (cons (cdr (car fs)) (car (car fs))) out)))))

(define-abs-word fx-in 0)
(define-abs-word fx-out 0)
(define-abs-word fx-dummy 0)
(set-word! fx-in (cons (cons 1 10) (cons (cons 2 20) 0)))
(set-word! fx-out (call-word fixup-position-map fx-in))
(call make-out-name)
(call open-out)
(set-word! fx-dummy (call-word out-byte (wlow (cdr (car fx-out)))))
(set-word! fx-dummy (call-word out-byte (wlow (car (car fx-out)))))
(set-word! fx-dummy (call-word out-byte (wlow (cdr (car (cdr fx-out))))))
(set-word! fx-dummy (call-word out-byte (wlow (car (car (cdr fx-out))))))
(call close-out)
(label DONE) (goto DONE)
