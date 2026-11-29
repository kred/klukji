;;; Native prototypes of atari/compiler.scm's fixup passes.
;;;
;;; The relative, absolute, and low/high-byte resolvers walk their fixup
;;; alists and write into the code vector.  This native form makes the
;;; word/byte split explicit: list and vector pointers are words; label ids,
;;; offsets, addresses, and byte fields are bytes.

(define-abs err 0)
(define-abs-word labels 0)
(define-abs-word fixups 0)
(define-abs-word code-vec 0)
(define-abs-word fs 0)
(define-abs-word afs 0)
(define-abs-word abs-fixups 0)
(define-abs-word low-fixups 0)
(define-abs-word high-fixups 0)
(define-abs a-name 0)
(define-abs-word a-pos 0)
(define-abs-word a-addr 0)
(define-abs-word a-target 0)
(define-abs-word a-f 0)
(define-abs b-name 0)
(define-abs b-pos 0)
(define-abs-word b-list 0)
(define-abs-word b-f 0)
(define-abs-word b-target 0)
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
  (let* ((i 0) (n 12))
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

;; Lowered resolve-absolute-fixups!.
(define-abs (abs-fix)
  (set-word! afs abs-fixups)
  (label AFL)
  (if (or (neq? (wlow afs) 0) (neq? (whigh afs) 0))
      (begin
        (set-word! a-f (car afs))
        (set! a-name (wlow (car a-f)))
        (set-word! a-pos (cdr a-f))
        (set-word! a-target (call-word alist-ref-default a-name labels 0))
        (if (or (neq? (wlow a-target) 0) (neq? (whigh a-target) 0))
            (begin
              (set-word! a-addr (w+ (wbytes 0 32) a-target))
              (vector-set! code-vec a-pos (wlow a-addr))
              (vector-set! code-vec (w+ a-pos 1) (whigh a-addr)))
            (set! err 1))
        (set-word! afs (cdr afs))
        (goto AFL)))
  (return 0))

;; Lowered resolve-byte-fixups!: low bytes, then high bytes.
(define-abs (byte-fix)
  (set-word! b-list low-fixups)
  (label BFL)
  (if (or (neq? (wlow b-list) 0) (neq? (whigh b-list) 0))
      (begin
        (set-word! b-f (car b-list))
        (set! b-name (wlow (car b-f)))
        (set! b-pos (wlow (cdr b-f)))
        (set-word! b-target (call-word alist-ref-default b-name labels 0))
        (if (or (neq? (wlow b-target) 0) (neq? (whigh b-target) 0))
            (vector-set! code-vec (wbytes b-pos 0)
                         (wlow (w+ (wbytes 0 32) b-target)))
            (set! err 1))
        (set-word! b-list (cdr b-list))
        (goto BFL)))
  (set-word! b-list high-fixups)
  (label BFH)
  (if (or (neq? (wlow b-list) 0) (neq? (whigh b-list) 0))
      (begin
        (set-word! b-f (car b-list))
        (set! b-name (wlow (car b-f)))
        (set! b-pos (wlow (cdr b-f)))
        (set-word! b-target (call-word alist-ref-default b-name labels 0))
        (if (or (neq? (wlow b-target) 0) (neq? (whigh b-target) 0))
            (vector-set! code-vec (wbytes b-pos 0)
                         (whigh (w+ (wbytes 0 32) b-target)))
            (set! err 1))
        (set-word! b-list (cdr b-list))
        (goto BFH)))
  (return 0))

;; Test data: labels 1 -> 10, 2 -> 20.
;; relative: positions 0,5 -> 9,14
;; absolute: 1,2 -> low/high of $200A; 3,4 -> low/high of $2014
;; low/high: 6,7 -> $0A,$14; 8,9 -> $20,$20
(set-word! code-vec (vector-alloc 12))
(call clear-code)
(set-word! labels
  (cons (cons (wbytes 1 0) (wbytes 10 0))
        (cons (cons (wbytes 2 0) (wbytes 20 0)) 0)))
(set-word! fixups
  (cons (cons (wbytes 1 0) (wbytes 0 0))
        (cons (cons (wbytes 2 0) (wbytes 5 0)) 0)))
(set-word! abs-fixups
  (cons (cons (wbytes 1 0) (wbytes 1 0))
        (cons (cons (wbytes 2 0) (wbytes 3 0)) 0)))
(set-word! low-fixups
  (cons (cons (wbytes 1 0) (wbytes 6 0))
        (cons (cons (wbytes 2 0) (wbytes 7 0)) 0)))
(set-word! high-fixups
  (cons (cons (wbytes 1 0) (wbytes 8 0))
        (cons (cons (wbytes 2 0) (wbytes 9 0)) 0)))
(call resolve-relative-fixups)
(call abs-fix)
(call byte-fix)
(poke 1536 (wlow (vector-ref code-vec 0)))
(poke 1537 (wlow (vector-ref code-vec 1)))
(poke 1538 (wlow (vector-ref code-vec 2)))
(poke 1539 (wlow (vector-ref code-vec 3)))
(poke 1540 (wlow (vector-ref code-vec 4)))
(poke 1541 (wlow (vector-ref code-vec 5)))
(poke 1542 (wlow (vector-ref code-vec 6)))
(poke 1543 (wlow (vector-ref code-vec 7)))
(poke 1544 (wlow (vector-ref code-vec 8)))
(poke 1545 (wlow (vector-ref code-vec 9)))
(poke 1546 (wlow (vector-ref code-vec 10)))
(poke 1547 (wlow (vector-ref code-vec 11)))
(poke 1560 err)
(label DONE) (goto DONE)
