;; Native alist helpers (explicit dialect).
(define-word (alist-ref-default key lst default)
  (if (null? lst) (return-word default))
  (if (w= (car (car lst)) key) (return-word (cdr (car lst))))
  (return-word (call-word alist-ref-default key (cdr lst) default)))

(define-word (alist-set! key value lst)
  (if (null? lst)
      (return-word (cons (cons key value) 0)))
  (if (w= (car (car lst)) key)
      (return-word (cons (cons key value) (cdr lst))))
  (return-word
   (cons (car lst) (call-word alist-set! key value (cdr lst)))))

;; The body below is the unmodified label-position-map from compiler.scm.
(define-word (label-position-map)
  (let loop ((ls labels) (out '()))
    (if (null? ls)
        out
        (let* ((sym (car (car ls)))
               (off (cdr (car ls)))
               (old (alist-ref-default off out '())))
          (loop (cdr ls) (alist-set! off (cons sym old) out))))))

(define-abs-word labels 0)
(define-abs-word lp-map 0)
(define-abs-word lp-v 0)
(define-abs-word lp-dummy 0)
(set-word! labels
           (cons (cons 1 10)
                 (cons (cons 2 20)
                       (cons (cons 3 10) 0))))
(set-word! lp-map (call-word label-position-map))
(set-word! lp-v (call-word alist-ref-default 10 lp-map 0))
(call make-out-name)
(call open-out)
(set-word! lp-dummy (call-word out-byte (wlow (car lp-v))))
(set-word! lp-dummy (call-word out-byte (wlow (car (cdr lp-v)))))
(set-word! lp-v (call-word alist-ref-default 20 lp-map 0))
(set-word! lp-dummy (call-word out-byte (wlow (car lp-v))))
(call close-out)
(label DONE) (goto DONE)
