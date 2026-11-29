;;; Native prototype of atari/compiler.scm's relative-fixup pass.
;;;
;;; The portable function walks `fixups` and writes each relative branch
;;; displacement into the code vector.  This native form makes the word/byte
;;; split explicit: list and vector pointers are words, label ids, offsets,
;;; and displacements are bytes.

(define-abs err 0)
(define-abs-word labels 0)
(define-abs-word fixups 0)
(define-abs-word code-vec 0)
(define-abs-word fs 0)
(define-abs-word f 0)
(define-abs-word af 0)
(define-abs-word target 0)
(define-abs name 0)
(define-abs lo-position 0)
(define-abs rel 0)
(define-abs i 0)

(define-abs-word (code-vector)
  (return-word code-vec))

(define-abs (clear-code)
  (let* ((i 0) (n 8))
    (while (< i n)
      (vector-set! code-vec (wbytes i 0) 0)
      (set! i (+ i 1))))
  (return 0))

;; (alist-ref-default name labels #f) with byte keys and byte values.
(define-abs-word (alist-ref-default key lst default)
  (label AL)
  (if (or (neq? (wlow lst) 0) (neq? (whigh lst) 0))
      (begin
        (set-word! af (car lst))
        (if (= (wlow (car af)) (wlow key))
            (return-word (cdr af)))
        (set-word! lst (cdr lst))
        (goto AL)))
  (return-word default))

;; Lowered resolve-relative-fixups!:
;;   for-each lambda is a while loop over fs,
;;   let* bindings become the globals name/lo-position/target/rel.
(define-abs (resolve-relative-fixups)
  (set-word! fs fixups)
  (label RL)
  (if (or (neq? (wlow fs) 0) (neq? (whigh fs) 0))
      (begin
        (set-word! f (car fs))
        (set! name (wlow (car f)))
        (set! lo-position (wlow (cdr f)))
        (set-word! target (call-word alist-ref-default name labels 0))
        (if (or (neq? (wlow target) 0) (neq? (whigh target) 0))
            (begin
              (set! rel
                    (wlow (w- target (w+ (wbytes lo-position 0) 1))))
              (vector-set! (call-word code-vector)
                           (wbytes lo-position 0) rel))
            (set! err 1))
        (set-word! fs (cdr fs))
        (goto RL)))
  (return 0))

;; Test data: labels 1 -> 10, 2 -> 20; fixups at 0 and 5.
;; Relative displacements are 10-(0+1)=9 and 20-(5+1)=14.
(set-word! code-vec (vector-alloc 8))
(call clear-code)
(set-word! labels
  (cons (cons (wbytes 1 0) (wbytes 10 0))
        (cons (cons (wbytes 2 0) (wbytes 20 0)) 0)))
(set-word! fixups
  (cons (cons (wbytes 1 0) (wbytes 0 0))
        (cons (cons (wbytes 2 0) (wbytes 5 0)) 0)))
(call resolve-relative-fixups)
(poke 1536 (wlow (vector-ref code-vec (wbytes 0 0))))
(poke 1537 (wlow (vector-ref code-vec (wbytes 5 0))))
(poke 1538 err)
(label DONE) (goto DONE)
