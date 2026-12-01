;; The helper bodies below are unmodified from compiler.scm.
(portable-word alist-ref-default)
(define (alist-ref-default key lst default)
  (let ((entry (assoc key lst)))
    (if entry (cdr entry) default)))

(define-word (assoc key lst)
  (if (null? lst) (return-word 0))
  (if (w= (car (car lst)) key) (return-word (car lst)))
  (return-word (call-word assoc key (cdr lst))))

;; Native symbols.
(define-abs-word symbol-table 0)
(define-word (string->symbol s)
  (let-word ((p symbol-table))
    (label sym-loop)
    (if (null? p)
        (let-word ((sym (%make-symbol s)))
          (set-word! symbol-table (cons sym symbol-table))
          (return-word sym))
        (if (string=? (symbol->string (car p)) s)
            (return-word (car p))
            (begin
              (set-word! p (cdr p))
              (goto sym-loop))))))

;; Target-side list support.
(define-word (reverse lst)
  (let-word ((in lst) (out 0))
    (label rev-loop)
    (if (null? in)
        (return-word out)
        (begin
          (set-word! out (cons (car in) out))
          (set-word! in (cdr in))
          (goto rev-loop)))))

(define-word (fail message)
  (label fail-hang)
  (goto fail-hang))

;; The body below is the unmodified build-label-index from compiler.scm.
(portable-word build-label-index)
(define (build-label-index offset-index old-len)
  (let loop ((ls labels) (out '()))
    (if (null? ls)
        (reverse out)
        (let* ((sym (car (car ls)))
               (off (cdr (car ls)))
               (hit (assoc off offset-index)))
          (cond
           (hit (loop (cdr ls) (cons (cons sym (cdr hit)) out)))
           ((= off old-len)
            (loop (cdr ls) (cons (cons sym 'end) out)))
           (else
            (fail (string-append "optimizer: label not at instruction boundary: "
                                 (symbol->string sym)))
            (loop (cdr ls) out)))))))

(define-abs-word labels 0)
(define-abs-word offset-index 0)
(define-abs-word bl-result 0)
(define-abs-word bl-dummy 0)
(define-abs-word sym-a 0)
(define-abs-word sym-b 0)
(define-abs-word sym-c 0)

(set-word! symbol-table 0)
(set-word! sym-a (call-word string->symbol "alpha"))
(set-word! sym-b (call-word string->symbol "beta"))
(set-word! sym-c (call-word string->symbol "gamma"))
(set-word! labels
           (cons (cons sym-a 0)
                 (cons (cons sym-b 5)
                       (cons (cons sym-c 7) 0))))
(set-word! offset-index (cons (cons 0 10) (cons (cons 5 11) 0)))
(set-word! bl-result (call-word build-label-index offset-index 7))

(call make-out-name)
(call open-out)
(set-word! bl-dummy
           (call-word out-byte
                      (wlow (alist-ref-default sym-a bl-result 0))))
(set-word! bl-dummy
           (call-word out-byte
                      (wlow (alist-ref-default sym-b bl-result 0))))
(set-word! bl-dummy
           (call-word out-byte
                      (if (w= (alist-ref-default sym-c bl-result 0)
                              (call-word string->symbol "end"))
                          1 0)))
(call close-out)
(label DONE) (goto DONE)
