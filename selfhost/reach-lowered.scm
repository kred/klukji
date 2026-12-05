;;; reach-lowered.scm -- count procedures reachable from a compiler driver.
;;; Usage: csi -s reach-lowered.scm LOWERED.scm
(import (scheme base) (scheme file) (scheme read) (scheme write)
        (scheme process-context))

(define defs '())
(define top-calls '())

(define (definition? f)
  (and (pair? f) (memv (car f) '(define define-word define-abs define-abs-word))))

(define (def-name f)
  (and (definition? f) (pair? (cdr f))
       (let ((s (cadr f))) (if (pair? s) (car s) s))))

(define (calls x acc)
  (cond ((not (pair? x)) acc)
        ((memv (car x) '(quote quasiquote)) acc)
        ((and (memv (car x) '(call call-word return-t))
              (pair? (cdr x)) (symbol? (cadr x)))
         (calls (cddr x) (cons (cadr x) acc)))
        (else (let loop ((xs x) (acc acc))
                (if (null? xs) acc
                    (loop (cdr xs) (calls (car xs) acc)))))))

(call-with-input-file (cadr (command-line))
  (lambda (in)
    (let loop ()
      (let ((f (read in)))
        (unless (eof-object? f)
          (if (definition? f)
              (set! defs (cons (cons (def-name f) (calls (cddr f) '()))
                               defs))
              (set! top-calls (append (calls f '()) top-calls)))
          (loop))))))

(define roots (cons 'compile-program top-calls))
(let bfs ((todo roots) (seen '()))
  (cond ((null? todo)
         (display "total-defs ") (display (length defs)) (newline)
         (display "reachable ") (display (length seen)) (newline)
         (display "top-calls ") (display (length top-calls)) (newline))
        ((memv (car todo) seen) (bfs (cdr todo) seen))
        (else
         (let ((d (assoc (car todo) defs)))
           (bfs (append (if d (cdr d) '()) (cdr todo))
                (cons (car todo) seen))))))
