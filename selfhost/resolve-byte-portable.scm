;; The two helper bodies below are unmodified from compiler.scm.
(portable-word alist-ref-default)
(define (alist-ref-default key lst default)
  (let ((entry (assoc key lst)))
    (if entry (cdr entry) default)))

(define-word (assoc key lst)
  (if (null? lst) (return-word 0))
  (if (w= (car (car lst)) key) (return-word (car lst)))
  (return-word (call-word assoc key (cdr lst))))

;; Native symbols: %make-symbol, symbol->string and string-append are
;; compiler builtins; interning is ordinary target code.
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

;; The body below is the unmodified resolve-byte-fixups! from compiler.scm.
(portable-word resolve-byte-fixups!)
(define (resolve-byte-fixups!)
  (for-each
   (lambda (f)
     (let ((target (alist-ref-default (car f) labels #f)))
       (if target
           (vector-set! (code-vector) (cdr f)
                        (platform-bitwise-and (+ ORG target) #xFF))
           (fail (string-append "unknown label: "
                                (symbol->string (car f)))))))
   low-fixups)
  (for-each
   (lambda (f)
     (let ((target (alist-ref-default (car f) labels #f)))
       (if target
           (vector-set! (code-vector) (cdr f)
                        (platform-arithmetic-shift (+ ORG target) -8))
           (fail (string-append "unknown label: "
                                (symbol->string (car f)))))))
   high-fixups))

;; Target-side support for the pass.
(portable-word code-vector)
(define (code-vector) code-vec)

(define-word (fail message)
  (label fail-hang)
  (goto fail-hang))

(define-abs-word code-vec 0)
(define-abs-word low-fixups 0)
(define-abs-word high-fixups 0)
(define-abs-word labels 0)
(define-abs-word ORG 0)
(define-abs-word rb-result 0)
(define-abs-word rb-dummy 0)
(define-abs-word sym-alpha 0)
(define-abs-word sym-beta 0)

(set-word! symbol-table 0)
(set-word! sym-alpha (call-word string->symbol "alpha"))
(set-word! sym-beta (call-word string->symbol "beta"))
(set-word! ORG #x2000)
(set-word! code-vec (make-vector 400 0))
(set-word! labels (cons (cons sym-alpha 5) (cons (cons sym-beta 9) 0)))
(set-word! low-fixups (cons (cons sym-alpha 300) 0))
(set-word! high-fixups (cons (cons sym-beta 301) 0))
(set-word! rb-result (call-word resolve-byte-fixups!))
(call make-out-name)
(call open-out)
(set-word! rb-dummy (call-word out-byte (wlow (vector-ref code-vec 300))))
(set-word! rb-dummy (call-word out-byte (wlow (vector-ref code-vec 301))))
(set-word! rb-dummy (call-word out-byte (whigh code-vec)))
(set-word! rb-dummy (call-word out-byte (wlow (vector-length code-vec))))
(call close-out)
(label DONE) (goto DONE)
