;;; build-game.scm -- compile library sources plus a program into one binary load file.
;;; Usage: ./build-game [-m MODEL] [-l LIMIT] [-a ABS-LIMIT] [-o ORG] lib.scm [lib2.scm ...] program.scm output.xex
;;;
;;; A source file may contain either one list of top-level forms (the original
;;; convention) or a normal sequence of top-level forms.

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
  (let* ((args (cdr (command-line)))
         (model 'xl)
         (rest args))
    (when (and (pair? rest) (string=? (car rest) "-m"))
      (unless (pair? (cdr rest))
        (platform-print "build-game: -m requires a model")
        (exit 2))
      (set! model (string->symbol (cadr rest)))
      (set! rest (cddr rest)))
    (when (and (pair? rest) (string=? (car rest) "-l"))
      (unless (pair? (cdr rest))
        (platform-print "build-game: -l requires an address")
        (exit 2))
      (let ((limit (string->number (cadr rest))))
        (unless (and limit (> limit 0))
          (platform-print "build-game: bad code limit")
          (exit 2))
        (set! CODE-LIMIT limit))
      (set! rest (cddr rest)))
    (when (and (pair? rest) (string=? (car rest) "-o"))
      (unless (pair? (cdr rest))
        (platform-print "build-game: -o requires an address")
        (exit 2))
      (let ((org (string->number (cadr rest))))
        (unless (and org (>= org 0) (< org #x10000))
          (platform-print "build-game: bad origin")
          (exit 2))
        (set! ORG org))
      (set! rest (cddr rest)))
    (when (and (pair? rest) (string=? (car rest) "-a"))
      (unless (pair? (cdr rest))
        (platform-print "build-game: -a requires an address")
        (exit 2))
      (let ((limit (string->number (cadr rest))))
        (unless (and limit (> limit ABS-BASE) (<= limit #x10000))
          (platform-print "build-game: bad static-arena limit")
          (exit 2))
        (set! ABS-LIMIT limit))
      (set! rest (cddr rest)))
    (unless (and (pair? rest) (pair? (cdr rest)))
      (platform-print "usage: build-game [-m MODEL] [-l LIMIT] [-a ABS-LIMIT] [-o ORG] lib.scm [lib2.scm ...] program.scm output.xex")
      (exit 2))
    (set! memory-model model)
    (let* ((rev (reverse rest))
           (out (car rev))
           (game (cadr rev))
           (libs (reverse (cddr rev))))
      (unless (pair? libs)
        (platform-print "build-game: at least one library source is required")
        (exit 2))
      (let ((forms (append (apply append (map read-source libs))
                           (read-source game))))
        (platform-print "Memory model: " memory-model)
        (if (compile-program forms out)
            (begin
              (platform-print "Zero page: " (- zp-next ZP-START) " of "
                     (+ 1 (- ZP-LIMIT ZP-START)) " bytes used (last "
                     (- zp-next 1) ", limit " ZP-LIMIT "), "
                     (+ 1 (- ZP-LIMIT zp-next)) " free")
              (platform-print "Static arena: " (- abs-next ABS-BASE) " of "
                     (- ABS-LIMIT ABS-BASE) " bytes used (last "
                     (- abs-next 1) ", limit " (- ABS-LIMIT 1) "), "
                     (- ABS-LIMIT abs-next) " free")
              (exit 0))
            (begin
              (platform-print "BUILD FAILED")
              (exit 1)))))))

(main)
