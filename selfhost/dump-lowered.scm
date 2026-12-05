;;; dump-lowered.scm -- dump the main compiler's typed, lowered forms.
;;; Run from the atari directory:
;;;   csi -s ../selfhost/dump-lowered.scm LIB PROGRAM OUT
(import (scheme base) (scheme file) (scheme read) (scheme write)
        (scheme process-context))

(load "compiler.scm")

(define (read-all path)
  (call-with-input-file path
    (lambda (in)
      (let loop ((acc '()))
        (let ((x (read in)))
          (if (eof-object? x)
              (reverse acc)
              (loop (cons x acc))))))))

(define (flatten-forms data)
  (cond ((null? data) '())
        ((and (pair? data) (null? (cdr data)) (null? (car data))) '())
        ((and (pair? data)
              (null? (cdr data))
              (pair? (car data))
              (pair? (car (car data))))
         (car data))
        (else data)))

(define (main)
  (let* ((args (cdr (command-line)))
         (lib (car args))
         (program (cadr args))
         (out (caddr args))
         (forms (append (flatten-forms (read-all lib))
                        (flatten-forms (read-all program))))
         (forms (if (get-environment-variable "KLUKJI_ROOT_COMPILE")
                    (append forms (list '(compile-program 0 0)))
                    forms)))
    (compile-program forms out)
    (display "LOWERED-BEGIN") (newline)
    (for-each (lambda (f) (write f) (newline))
              last-lowered-forms)
    (display "LIVE-BEGIN") (newline)
    (for-each (lambda (f) (write f) (newline))
              last-live-forms)))

(main)
