;;; build-game.scm -- compile a hardware library plus a program into one XEX.
;;; Usage: ./build-game [-m MODEL] lib.scm program.scm output.xex
;;;
;;; A source file may contain either one list of top-level forms (the original
;;; convention) or a normal sequence of top-level forms.

(import (chicken base) (chicken io) (chicken process-context) scheme)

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
  ;; One datum whose first element is itself a list is the legacy
  ;; "one big list of forms" file. Anything else is a normal sequence.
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
  (let* ((args (command-line-arguments))
         (model 'xl)
         (rest args))
    (when (and (pair? rest) (string=? (car rest) "-m"))
      (unless (pair? (cdr rest))
        (print "build-game: -m requires a model")
        (exit 2))
      (set! model (string->symbol (cadr rest)))
      (set! rest (cddr rest)))
    (unless (and (pair? rest) (pair? (cdr rest)))
      (print "usage: build-game [-m MODEL] lib.scm program.scm output.xex")
      (exit 2))
    (set! memory-model model)
    (let ((lib (car rest))
          (game (cadr rest))
          (out (if (pair? (cddr rest)) (caddr rest) "game.xex")))
      (let ((forms (append (read-source lib) (read-source game))))
        (print "Memory model: " memory-model)
        (if (compile-program forms out)
            (begin
              (print "Zero page: " (- zp-next ZP-START) " of "
                     (+ 1 (- ZP-LIMIT ZP-START)) " bytes used (last "
                     (- zp-next 1) ", limit " ZP-LIMIT "), "
                     (+ 1 (- ZP-LIMIT zp-next)) " free")
              (exit 0))
            (begin
              (print "BUILD FAILED")
              (exit 1)))))))

(main)
