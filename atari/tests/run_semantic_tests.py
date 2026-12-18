#!/usr/bin/env python3
"""Compile Scheme programs and execute the emitted 6502 code.

Each program writes its results to $0640.. and ends in a self-loop. The
6502 interpreter is a small subset emulator adequate for compiler output.
"""
import os, subprocess, sys
from emu6502 import CPU, load_xex

ROOT = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.dirname(ROOT)
BUILD = os.path.join(ATARI, "build-game")
EMPTY = os.path.join(ROOT, "empty.scm")
HW = os.path.join(ATARI, "hw-lib.scm")
TMP = os.path.join(ROOT, "tmp", "semantic")

PROGRAMS = [
    ("arithmetic", None, '''
(
 (label START)
 (poke 1600 (+ 200 57))
 (poke 1601 (- 1 2))
 (poke 1602 (* 7 9))
 (poke 1603 (band 246 15))
 (poke 1604 (bor 16 3))
 (label DONE) (goto DONE))
''', {0x640: [1, 255, 63, 6, 19]}),
    ("comparisons", None, '''
(
 (define a 5) (define b 5) (define c 2) (define d 5)
 (label START)
 (poke 1600 (= a b))
 (poke 1601 (< a b))
 (poke 1602 (> a b))
 (poke 1603 (<= c d))
 (poke 1604 (>= d c))
 (poke 1605 (neq? c d))
 (label DONE) (goto DONE))
''', {0x640: [1, 0, 0, 1, 1, 1]}),
    ("constant-operands", None, '''
(
 (define x 200) (define y 7)
 (label START)
 (poke 1600 (+ x 100))
 (poke 1601 (- y 10))
 (poke 1602 (< y 10))
 (poke 1603 (> y 10))
 (poke 1604 (= y 7))
 (poke 1605 (* y 4))
 (poke 1606 (band x 15))
 (poke 1607 (bor y 16))
 (poke 1608 (+ 5 y))
 (poke 1609 (< 5 y))
 (poke 1610 (> 5 y))
 (poke 1611 (* 2 y))
 (poke 1612 (* y 0))
 (poke 1613 (quotient y 2))
 (poke 1614 (modulo y 4))
 (poke 1615 (remainder y 8))
 (poke 1616 (quotient y 0))
 (poke 1617 (modulo y 0))
 (label DONE) (goto DONE))
''', {0x640: [44, 253, 1, 0, 1, 28, 8, 23, 12, 1, 0, 14, 0,
             3, 3, 7, 0, 7]}),
    ("lambda-closures", None, '''
(
 (define (make-adder n) (lambda (x) (+ x n)))
 (define add5 (call make-adder 5))
 (define add7 (call make-adder 7))
 (define (double x) (+ x x))
 (define d double)
 (define (twice f x) (funcall f (funcall f x)))
 (define inc (lambda (x) (+ x 1)))
 (label START)
 (poke 1600 (funcall add5 3))
 (poke 1601 (funcall add7 3))
 (poke 1602 (funcall d 4))
 (poke 1603 (call twice inc 5))
 (label DONE) (goto DONE))
''', {0x640: [8, 10, 8, 7]}),
    ("lambda-let-capture", None, '''
(
 (define f (let ((n 4)) (lambda (x) (+ x n))))
 (label START)
 (poke 1600 (funcall f 3))
 (label DONE) (goto DONE))
''', {0x640: [7]}),
    ("tail-recursion", None, '''
(
 (define (count n acc)
   (if (zero? n)
       (return acc)
       (return (call count (- n 1) (+ acc 1)))))
 (label START)
 (poke 1600 (call count 200 0))
 (label DONE) (goto DONE))
''', {0x640: [200]}),
    ("return-t", None, '''
(
 (define n 0)
 (define (spin)
   (set! n (1+ n))
   (if (= n 255)
       (return n)
       (return-t spin)))
 (label START)
 (poke 1600 (call spin))
 (label DONE) (goto DONE))
''', {0x640: [255]}),
    ("static-abs", None, '''
(
 (define-abs-word w 0)
 (define-abs x 0)
 (label START)
 (set! x 42)
 (set-word! w 4660)
 (poke 1600 x)
 (poke 1601 (whigh w))
 (poke 1602 (wlow w))
 (label DONE) (goto DONE))
''', {0x640: [42, 18, 52]}),
    ("lambda-counter", None, '''
(
 (define (make-counter)
   (let ((n 0))
     (lambda ()
       (set! n (+ n 1))
       n)))
 (define c1 (call make-counter))
 (define c2 (call make-counter))
 (label START)
 (poke 1600 (funcall c1))
 (poke 1601 (funcall c2))
 (poke 1602 (funcall c1))
 (poke 1603 (funcall c2))
 (label DONE) (goto DONE))
''', {0x640: [1, 1, 2, 2]}),
    ("mutual-tail", None, '''
(
 (define (even n)
   (if (zero? n)
       (return 1)
       (return (call odd (- n 1)))))
 (define (odd n)
   (if (zero? n)
       (return 0)
       (return (call even (- n 1)))))
 (label START)
 (poke 1600 (call even 200))
 (label DONE) (goto DONE))
''', {0x640: [1]}),
    ("runtime-memory", None, '''
(
 (define page 3) (define off 32)
 (label START)
 (mem-write page off 77)
 (poke 1600 (mem-read page off))
 (poke 1601 (peek 800))
 (label DONE) (goto DONE))
''', {0x640: [77, 77]}),
    ("while-sum", None, '''
(
 (define i 1) (define sum 0)
 (label START)
 (while (<= i 10)
   (set! sum (+ sum i))
   (set! i (1+ i)))
 (poke 1600 sum)
 (label DONE) (goto DONE))
''', {0x640: [55]}),
    ("conditionals", None, '''
(
 (define x 4)
 (label START)
 (poke 1600 (if (= x 4) 7 9))
 (poke 1601 (cond ((= x 1) 1) ((= x 4) 2) (else 3)))
 (poke 1602 (when 1 8))
 (poke 1603 (unless 0 9))
 (label DONE) (goto DONE))
''', {0x640: [7, 2, 8, 9]}),
    ("let-shadow", None, '''
(
 (define x 1)
 (label START)
 (poke 1600 x)
 (let ((x 2))
   (poke 1601 x)
   (let ((y (+ x 1)))
     (poke 1602 y))
   (poke 1603 x))
 (poke 1604 x)
 (label DONE) (goto DONE))
''', {0x640: [1, 2, 3, 2, 1]}),
    ("procedures", None, '''
(
 (define (g a b) (return (+ (* a 10) b)))
 (define (f a b) (return (+ (* a 10) b)))
 (label START)
 (poke 1600 (call g 2 3))
 (poke 1601 (call f 1 (call g 2 3)))
 (label DONE) (goto DONE))
''', {0x640: [23, 33]}),
    ("logic", None, '''
(
 (label START)
 (poke 1600 (or 0 0 7))
 (poke 1601 (or 0 9 7))
 (poke 1602 (and 1 2 3))
 (poke 1603 (not 0))
 (label DONE) (goto DONE))
''', {0x640: [7, 9, 3, 1]}),
    ("division", None, '''
(
 (label START)
 (poke 1600 (quotient 17 5))
 (poke 1601 (modulo 17 5))
 (poke 1602 (remainder 17 5))
 (poke 1603 (quotient 9 0))
 (poke 1604 (modulo 9 0))
 (label DONE) (goto DONE))
''', {0x640: [3, 2, 2, 0, 9]}),
    ("memory", None, '''
(
 (label START)
 (aset! 1600 5 77)
 (poke 1601 (abyte 1600 5))
 (screen! 10 5 77)
 (poke 1602 (abyte 33024 149))
 (screen! 24 0 88)
 (poke 1603 (abyte 33792 0))
 (label DONE) (goto DONE))
''', {0x640: [0, 77, 77, 0]}),
    ("init-before-start", None, '''
(
 (define x 10)
 (label START)
 (poke 1600 x)
 (label DONE) (goto DONE))
''', {0x640: [10]}),
    ("screen-row-expression", None, '''
(
 (label START)
 (aset! 1600 3 0)
 (screen! (abyte 1600 3) 5 66)
 (poke 1601 (abyte 32768 5))
 (poke 1602 (abyte 32768 3))
 (label DONE) (goto DONE))
''', {0x640: [0, 66, 0]}),
    ("forward-call", None, '''
(
 (label START)
 (poke 1600 (call later 5))
 (define (later n) (return (+ n 1)))
 (label DONE) (goto DONE))
''', {0x640: [6]}),
    ("caller-param-live", None, '''
(
 (define (g n) (set! n (+ n 1)) (return n))
 (define (f n) (return (+ (call g n) n)))
 (label START)
 (poke 1600 (call f 5))
 (label DONE) (goto DONE))
''', {0x640: [11]}),
    ("global-param-separation", None, '''
(
 (define x 99)
 (define (f x) (return x))
 (label START)
 (call f 5)
 (poke 1600 x)
 (label DONE) (goto DONE))
''', {0x640: [99]}),
    ("literal-234", None, '''
(
 (label START)
 (poke 1600 234)
 (label DONE) (goto DONE))
''', {0x640: [234]}),
    ("end-label-jump", None, '''
(
 (label START)
 (goto END)
 (poke 1600 99)
 (label END)
 (poke 1600 42)
 (label DONE) (goto DONE))
''', {0x640: [42]}),
    ("or-four", None, '''
(
 (label START)
 (poke 1600 (or 0 0 0 7))
 (poke 1601 (or 0 8 0 7))
 (label DONE) (goto DONE))
''', {0x640: [7, 8]}),
    ("let-init-nested", None, '''
(
 (label START)
 (poke 1600 (let ((a 1) (b (let ((c 2)) c))) (+ a b)))
 (label DONE) (goto DONE))
''', {0x640: [3]}),
    ("let-expression", None, '''
(
 (label START)
 (poke 1600 (let ((x 3)) (+ x 4)))
 (poke 1601 (let ((x 1)) (let ((y 2)) (+ x y))))
 (label DONE) (goto DONE))
''', {0x640: [7, 3]}),
    ("bank-xe", "xe", '''
(
 (label START)
 (bank! 1)
 (poke 1600 (peek 54017))
 (bank-base!)
 (poke 1601 (peek 54017))
 (label DONE) (goto DONE))
''', {0x640: [0xC7, 0xF3]}),
    ("bank-rambo", "rambo", '''
(
 (label START)
 (bank! 1)
 (poke 1600 (peek 54017))
 (bank-base!)
 (poke 1601 (peek 54017))
 (label DONE) (goto DONE))
''', {0x640: [0x87, 0x93]}),
    ("bank-320xe", "320xe", '''
(
 (label START)
 (bank! 1)
 (poke 1600 (peek 54017))
 (bank-base!)
 (poke 1601 (peek 54017))
 (label DONE) (goto DONE))
''', {0x640: [0x07, 0x33]}),
    ("non-tail-factorial", None, '''
(
 (define (fact n)
   (if (zero? n)
       (return 1)
       (return (* n (call fact (- n 1))))))
 (label START)
 (poke 1600 (call fact 5))
 (label DONE) (goto DONE))
''', {0x640: [120]}),
    ("non-tail-fib", None, '''
(
 (define (fib n)
   (if (< n 2)
       (return n)
       (return (+ (call fib (- n 1))
                  (call fib (- n 2))))))
 (label START)
 (poke 1600 (call fib 8))
 (label DONE) (goto DONE))
''', {0x640: [21]}),
    ("mutual-non-tail", None, '''
(
 (define (even n)
   (if (zero? n)
       (return 1)
       (return (+ 0 (call odd (- n 1))))))
 (define (odd n)
   (if (zero? n)
       (return 0)
       (return (+ 0 (call even (- n 1))))))
 (label START)
 (poke 1600 (call even 10))
 (label DONE) (goto DONE))
''', {0x640: [1]}),
    ("reentrant-let", None, '''
(
 (define (sum n)
   (let ((m n))
     (if (zero? m)
         (return 0)
         (return (+ m (call sum (- m 1)))))))
 (label START)
 (poke 1600 (call sum 10))
 (label DONE) (goto DONE))
''', {0x640: [55]}),
    ("reentrant-two-params", None, '''
(
 (define (accum n acc)
   (if (zero? n)
       (return acc)
       (return (+ acc (call accum (- n 1) (+ acc n))))))
 (label START)
 (poke 1600 (call accum 5 0))
 (label DONE) (goto DONE))
''', {0x640: [55]}),
    ("user-macros", None, '''
(
 (define-macro (twice x) `(+ ,x ,x))
 (define-macro (my-when test . body)
   `(if ,test (begin ,@body)))
 (define-macro (define-pair a b) `(define ,a ,b))
 (define-pair x 9)
 (label START)
 (poke 1600 (twice 5))
 (my-when 1 (poke 1601 7))
 (poke 1602 x)
 (label DONE) (goto DONE))
''', {0x640: [10, 7, 9]}),
    ("characters", None, '''
(
 (label START)
 (poke 1600 #\\A)
 (poke 1601 (char->integer #\\A))
 (poke 1602 (integer->char 66))
 (poke 1603 (char=? #\\A #\\A))
 (poke 1604 (char<? #\\A #\\B))
 (poke 1605 (char-alphabetic? #\\z))
 (poke 1606 (char-numeric? #\\7))
 (poke 1607 (char-upper-case? #\\Q))
 (poke 1608 (char-lower-case? #\\q))
 (label DONE) (goto DONE))
''', {0x640: [65, 65, 66, 1, 1, 1, 1, 1, 1]}),
    ("word-arithmetic", None, '''
(
 (define-word a 1000)
 (define-word b 234)
 (define-word c 0)
 (label START)
 (set-word! c (w+ a b))
 (poke 1600 (wlow c))
 (poke 1601 (whigh c))
 (set-word! c (w- a b))
 (poke 1602 (wlow c))
 (poke 1603 (whigh c))
 (set-word! c (w* b 10))
 (poke 1604 (wlow c))
 (poke 1605 (whigh c))
 (set-word! c (w/ a b))
 (poke 1606 (wlow c))
 (set-word! c (wmod a b))
 (poke 1607 (wlow c))
 (poke 1608 (w= a 1000))
 (poke 1609 (w< b a))
 (poke 1610 (w> a b))
 (poke 1611 (w<= a 1000))
 (poke 1612 (w>= a 1000))
 (set-word! c (w/ a 0))
 (poke 1613 (wlow c))
 (poke 1614 (whigh c))
 (set-word! c (wmod a 0))
 (poke 1615 (wlow c))
 (poke 1616 (whigh c))
 (set-word! c (w/ 65535 32768))
 (poke 1617 (wlow c))
 (poke 1618 (whigh c))
 (set-word! c (wmod 65535 32768))
 (poke 1619 (wlow c))
 (poke 1620 (whigh c))
 (set-word! c (w/ 32767 32768))
 (poke 1621 (wlow c))
 (set-word! c (wmod 32767 32768))
 (poke 1622 (wlow c))
 (poke 1623 (whigh c))
 (label DONE) (goto DONE))
''', {0x640: [210, 4, 254, 2, 36, 9, 4, 64, 1, 1, 1, 1, 1, 0, 0, 232, 3,
             1, 0, 255, 127, 0, 255, 127]}),
    ("word-let-and-bits", None, '''
(
 (define-word a 1000)
 (define-word c 0)
 (label START)
 (let-word ((x 300) (y 7))
   (let-word ((z (w+ x y)))
     (poke 1600 (wlow z))
     (poke 1601 (whigh z))))
 (set-word! c (wbytes 210 4))
 (poke 1602 (w= c 1234))
 (set-word! c (wshl 1 4))
 (poke 1603 (wlow c))
 (set-word! c (wshr a 3))
 (poke 1604 (wlow c))
 (set-word! c (wband (wbytes 255 15) (wbytes 15 255)))
 (poke 1605 (wlow c))
 (poke 1606 (whigh c))
 (set-word! c (wbor (wbytes 0 1) (wbytes 2 0)))
 (poke 1607 (wlow c))
 (poke 1608 (whigh c))
 (set-word! c (wxor (wbytes 255 255) (wbytes 15 240)))
 (poke 1609 (wlow c))
 (poke 1610 (whigh c))
 (set-word! c (w* 300 300))
 (poke 1611 (wlow c))
 (poke 1612 (whigh c))
 (set-word! c (w/ 65535 256))
 (poke 1613 (wlow c))
 (set-word! c (wmod 65535 256))
 (poke 1614 (wlow c))
 (poke 1615 (whigh c))
 (label DONE) (goto DONE))
''', {0x640: [51, 1, 1, 16, 125, 15, 15, 2, 1, 240, 15, 144, 95, 255, 255, 0]}),
    ("lists", None, '''
(
 (define-word p 0)
 (label START)
 (set-word! p (cons 1 (cons 2 0)))
 (poke 1600 (wlow (car p)))
 (set-word! p (cdr p))
 (poke 1601 (wlow (car p)))
 (poke 1602 (null? (cdr p)))
 (poke 1603 (pair? p))
 (set-car! p 9)
 (poke 1604 (wlow (car p)))
 (set-cdr! p (cons 7 0))
 (poke 1605 (wlow (car (cdr p))))
 (set-word! p (list 3 4 5))
 (poke 1606 (wlow (car p)))
 (poke 1607 (wlow (car (cdr p))))
 (poke 1608 (wlow (car (cdr (cdr p)))))
 (define-word wi 0)
 (while (w< wi 1000)
   (set-word! p (cons 1 0))
   (set-word! wi (w+ wi 1)))
 (poke 1609 (null? p))
 (label DONE) (goto DONE))
''', {0x640: [1, 2, 1, 1, 9, 7, 3, 4, 5, 1]}),
    ("strings", None, '''
(
 (define-word s "hello")
 (define-word t "hello")
 (define-word u "world")
 (label START)
 (poke 1600 (string-length s))
 (poke 1601 (string-ref s 1))
 (poke 1602 (string? s))
 (poke 1603 (string=? s t))
 (poke 1604 (string=? s u))
 (label DONE) (goto DONE))
''', {0x640: [5, 101, 1, 1, 0]}),
    ("vectors", None, '''
(
 (define-word v (vector 10 20 30))
 (define-word w #(1 2 3))
 (label START)
 (poke 1600 (vector-length v))
 (poke 1601 (wlow (vector-ref v 1)))
 (poke 1602 (vector? v))
 (vector-set! v 1 99)
 (poke 1603 (wlow (vector-ref v 1)))
 (poke 1604 (wlow (vector-ref w 2)))
 (label DONE) (goto DONE))
''', {0x640: [3, 20, 1, 99, 3]}),
    ("recursive-first-class", None, '''
(
 (define (fact n)
   (if (zero? n)
       (return 1)
       (return (* n (call fact (- n 1))))))
 (define f fact)
 (label START)
 (poke 1600 (funcall f 5))
 (poke 1601 (call fact 4))
 (label DONE) (goto DONE))
''', {0x640: [120, 24]}),
    ("word-procedures", None, '''
(
 (define-word (wsum a b)
   (return-word (w+ a b)))
 (define-word (wfact n)
   (if (w= n 0)
       (return-word 1)
       (return-word (w* n (call-word wfact (w- n 1))))))
 (define-word (wsum-to n)
   (let-word ((m n))
     (if (w= m 0)
         (return-word 0)
         (return-word (w+ (call-word wsum-to (w- m 1)) m)))))
 (label START)
 (poke 1600 (wlow (call-word wsum 300 400)))
 (poke 1601 (whigh (call-word wsum 300 400)))
 (poke 1602 (wlow (call-word wfact 5)))
 (poke 1603 (whigh (call-word wfact 5)))
 (poke 1604 (wlow (call-word wsum-to 5)))
 (poke 1605 (whigh (call-word wsum-to 5)))
 (label DONE) (goto DONE))
''', {0x640: [188, 2, 120, 0, 15, 0]}),
    ("quoted-data", None, '''
(
 (define-word q (quote (1 2 (3 4))))
 (label START)
 (poke 1600 (wlow (car q)))
 (poke 1601 (wlow (car (cdr q))))
 (poke 1602 (wlow (car (car (cdr (cdr q))))))
 (poke 1603 (null? (quote ())))
 (poke 1604 (string? (quote "x")))
 (label DONE) (goto DONE))
''', {0x640: [1, 2, 3, 1, 1]}),
    ("tail-capture-writeback", None, '''
(
 (define (make-counter)
   (let ((n 0))
     (lambda ()
       (set! n (+ n 1))
       (return (call identity n)))))
 (define (identity x) (return x))
 (define c (call make-counter))
 (label START)
 (poke 1600 (funcall c))
 (poke 1601 (funcall c))
 (label DONE) (goto DONE))
''', {0x640: [1, 2]}),
    ("funcall-param-alias", None, '''
(
 (define (bump y) (set! y (+ y 1)) (return y))
 (define (apply-one f x) (return (funcall f x)))
 (define (outer z) (call apply-one bump z) (return z))
 (label START)
 (poke 1600 (call outer 5))
 (label DONE) (goto DONE))
''', {0x640: [5]}),
    ("funcall-frame-save", None, '''
(
 (define (b y) (return (call a b y)))
 (define (a f x)
   (if (= x 0) (return 42))
   (funcall f (- x 1))
   (return x))
 (label START)
 (poke 1600 (call b 3))
 (label DONE) (goto DONE))
''', {0x640: [3]}),
    ("recursive-closure", None, '''
(
 (define f 0)
 (set! f (lambda (n)
           (let ((m n))
             (if (zero? m)
                 (return 0)
                 (return (+ (funcall f (- m 1)) m))))))
 (label START)
 (poke 1600 (funcall f 5))
 (label DONE) (goto DONE))
''', {0x640: [15]}),
]

def build_and_run(name, model, source, expected):
    src = os.path.join(TMP, name + ".scm")
    xex = os.path.join(TMP, name + ".xex")
    with open(src, "w") as f:
        f.write(source)
    cmd = [BUILD]
    if model:
        cmd += ["-m", model]
    cmd += [EMPTY, src, xex]
    r = subprocess.run(cmd, cwd=ATARI, capture_output=True, text=True)
    if r.returncode != 0:
        return False, "build failed: " + (r.stdout + r.stderr).strip()
    mem, segs, run, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run
    if model:
        # Bank programs set PORTB before reading; start from a known value.
        cpu.mem[0xD301] = 0xFF
    cpu.run(500000)
    for addr, values in expected.items():
        got = list(cpu.mem[addr:addr + len(values)])
        if got != values:
            return False, f"${addr:04X}: expected {values}, got {got}"
    if cpu.reason not in ("JMP self-loop",):
        return False, f"unexpected stop: {cpu.reason}"
    return True, "ok"



def run_keyboard_case():
    source = '''(
 (label START)
 (poke 1600 (call read-key))
 (poke 1601 (call key-repeat?))
 (poke 1602 (call read-key))
 (poke 1603 (call key-repeat?))
 (poke 1604 (call decode-scan 37))
 (label DONE) (goto DONE))
'''
    src = os.path.join(TMP, "keyboard.scm")
    xex = os.path.join(TMP, "keyboard.xex")
    open(src, "w").write(source)
    r = subprocess.run([BUILD, "-m", "xl", HW, src, xex], cwd=ATARI,
                       capture_output=True, text=True)
    if r.returncode:
        return False, "build: " + r.stdout + r.stderr
    mem, segs, run, raw = load_xex(xex)
    mem[53769] = 63       # KBCODE = A
    mem[53775] = 0        # SKSTAT bit 2 = key down
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(300000)
    got = list(cpu.mem[0x640:0x645])
    expected = [65, 1, 65, 0, 77]
    return got == expected, f"expected {expected}, got {got}"

def main():
    os.makedirs(TMP, exist_ok=True)
    failures = 0
    cases = list(PROGRAMS)
    # A normal multi-form file must be accepted by build-game.
    multi = "(poke 1600 1)\n(poke 1601 2)\n(label DONE)\n(goto DONE)\n"
    cases.append(("multi-form", None, multi, {0x640: [1, 2]}))
    ok, detail = run_keyboard_case()
    print(("PASS " if ok else "FAIL ") + "keyboard-api" + (": " + detail if not ok else ""))
    if not ok:
        failures += 1
    for name, model, source, expected in cases:
        ok, detail = build_and_run(name, model, source, expected)
        print(("PASS " if ok else "FAIL ") + name + (": " + detail if not ok else ""))
        if not ok:
            failures += 1
    # Remove generated binaries/recordings; keep sources only if debugging.
    for f in os.listdir(TMP):
        os.remove(os.path.join(TMP, f))
    print(f"---\\nsemantic: {len(cases)+1-failures} passed, {failures} failed")
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())
