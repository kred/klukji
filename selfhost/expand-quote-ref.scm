;;; expand-quote-ref.scm -- host reference for the native expand-quote pass.
;;; Run from atari/: csi -s ../selfhost/expand-quote-ref.scm IN OUT
(load "compiler.scm")

(define (read-one path)
  (with-input-from-file path (lambda () (read))))

(let* ((args (command-line))
       (in (cadr args))
       (out (caddr args))
       (form (read-one in)))
  (with-output-to-file out
    (lambda ()
      (write (expand-quote (cadr form)))
      (newline))))
