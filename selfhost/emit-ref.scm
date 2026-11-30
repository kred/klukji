;;; emit-ref.scm -- host reference for the native byte emitter.
;;; Run from atari/: csi -s ../selfhost/emit-ref.scm OUT
(load "compiler.scm")

(set! code '())
(set! code-len 0)
(emit! 52)
(emit2! 4660)

(let ((out (cadr (command-line))))
  (with-output-to-file out
    (lambda ()
      (write (list code-len code))
      (newline))))
