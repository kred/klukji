;;; dump-native.scm -- write the host compiler's expanded form stream.
;;;
;;; Usage: csi -s dump-native.scm OUT.scm LIB.scm [LIB2.scm ...] PROGRAM.scm
;;;
;;; This is the host side of the K0 lowering pipeline: it runs the same
;;; reader, macro expansion, built-in expansion, lambda lifting, and
;;; validation passes as a normal build, then writes the resulting forms
;;; instead of generating 6502 code.  The output is still host Scheme; the
;;; Python lowerers turn it into K0's S0 subset.

(import (scheme base) (scheme file) (scheme read) (scheme write)
        (scheme process-context))

(load "compiler.scm")

(define (read-all-forms path)
  (with-input-from-file
      path
    (lambda ()
      (let loop ((acc '()))
        (let ((datum (read)))
          (if (eof-object? datum)
              (reverse acc)
              (loop (cons datum acc))))))))

(define (flatten-forms data)
  (cond ((null? data) '())
        ((and (pair? data) (null? (cdr data)) (null? (car data))) '())
        ((and (pair? data)
              (null? (cdr data))
              (pair? (car data))
              (pair? (car (car data))))
         (car data))
        (else data)))

(define (read-source path)
  (flatten-forms (read-all-forms path)))

(define (main)
  (let* ((args (cdr (command-line)))
         (out (car args))
         (sources (cdr args))
         (forms (apply append (map read-source sources))))
    (compile-program forms "native-dump.xex")
    (with-output-to-file out
      (lambda ()
        (for-each (lambda (form) (write form) (newline))
                  last-live-forms)))
    (platform-print "Wrote native forms to " out)))

(main)
