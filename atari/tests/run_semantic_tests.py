#!/usr/bin/env python3
"""Compile Scheme programs and execute the emitted 6502 code.

Each program writes its results to $0600.. and ends in a self-loop. The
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
 (poke 1536 (+ 200 57))
 (poke 1537 (- 1 2))
 (poke 1538 (* 7 9))
 (poke 1539 (band 246 15))
 (poke 1540 (bor 16 3))
 (label DONE) (goto DONE))
''', {0x600: [1, 255, 63, 6, 19]}),
    ("comparisons", None, '''
(
 (define a 5) (define b 5) (define c 2) (define d 5)
 (label START)
 (poke 1536 (= a b))
 (poke 1537 (< a b))
 (poke 1538 (> a b))
 (poke 1539 (<= c d))
 (poke 1540 (>= d c))
 (poke 1541 (neq? c d))
 (label DONE) (goto DONE))
''', {0x600: [1, 0, 0, 1, 1, 1]}),
    ("constant-operands", None, '''
(
 (define x 200) (define y 7)
 (label START)
 (poke 1536 (+ x 100))
 (poke 1537 (- y 10))
 (poke 1538 (< y 10))
 (poke 1539 (> y 10))
 (poke 1540 (= y 7))
 (poke 1541 (* y 4))
 (poke 1542 (band x 15))
 (poke 1543 (bor y 16))
 (poke 1544 (+ 5 y))
 (poke 1545 (< 5 y))
 (poke 1546 (> 5 y))
 (poke 1547 (* 2 y))
 (poke 1548 (* y 0))
 (poke 1549 (quotient y 2))
 (poke 1550 (modulo y 4))
 (poke 1551 (remainder y 8))
 (poke 1552 (quotient y 0))
 (poke 1553 (modulo y 0))
 (label DONE) (goto DONE))
''', {0x600: [44, 253, 1, 0, 1, 28, 8, 23, 12, 1, 0, 14, 0,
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
 (poke 1536 (funcall add5 3))
 (poke 1537 (funcall add7 3))
 (poke 1538 (funcall d 4))
 (poke 1539 (call twice inc 5))
 (label DONE) (goto DONE))
''', {0x600: [8, 10, 8, 7]}),
    ("lambda-let-capture", None, '''
(
 (define f (let ((n 4)) (lambda (x) (+ x n))))
 (label START)
 (poke 1536 (funcall f 3))
 (label DONE) (goto DONE))
''', {0x600: [7]}),
    ("tail-recursion", None, '''
(
 (define (count n acc)
   (if (zero? n)
       (return acc)
       (return (call count (- n 1) (+ acc 1)))))
 (label START)
 (poke 1536 (call count 200 0))
 (label DONE) (goto DONE))
''', {0x600: [200]}),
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
 (poke 1536 (funcall c1))
 (poke 1537 (funcall c2))
 (poke 1538 (funcall c1))
 (poke 1539 (funcall c2))
 (label DONE) (goto DONE))
''', {0x600: [1, 1, 2, 2]}),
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
 (poke 1536 (call even 200))
 (label DONE) (goto DONE))
''', {0x600: [1]}),
    ("runtime-memory", None, '''
(
 (define page 3) (define off 32)
 (label START)
 (mem-write page off 77)
 (poke 1536 (mem-read page off))
 (poke 1537 (peek 800))
 (label DONE) (goto DONE))
''', {0x600: [77, 77]}),
    ("while-sum", None, '''
(
 (define i 1) (define sum 0)
 (label START)
 (while (<= i 10)
   (set! sum (+ sum i))
   (set! i (1+ i)))
 (poke 1536 sum)
 (label DONE) (goto DONE))
''', {0x600: [55]}),
    ("conditionals", None, '''
(
 (define x 4)
 (label START)
 (poke 1536 (if (= x 4) 7 9))
 (poke 1537 (cond ((= x 1) 1) ((= x 4) 2) (else 3)))
 (poke 1538 (when 1 8))
 (poke 1539 (unless 0 9))
 (label DONE) (goto DONE))
''', {0x600: [7, 2, 8, 9]}),
    ("let-shadow", None, '''
(
 (define x 1)
 (label START)
 (poke 1536 x)
 (let ((x 2))
   (poke 1537 x)
   (let ((y (+ x 1)))
     (poke 1538 y))
   (poke 1539 x))
 (poke 1540 x)
 (label DONE) (goto DONE))
''', {0x600: [1, 2, 3, 2, 1]}),
    ("procedures", None, '''
(
 (define (g a b) (return (+ (* a 10) b)))
 (define (f a b) (return (+ (* a 10) b)))
 (label START)
 (poke 1536 (call g 2 3))
 (poke 1537 (call f 1 (call g 2 3)))
 (label DONE) (goto DONE))
''', {0x600: [23, 33]}),
    ("logic", None, '''
(
 (label START)
 (poke 1536 (or 0 0 7))
 (poke 1537 (or 0 9 7))
 (poke 1538 (and 1 2 3))
 (poke 1539 (not 0))
 (label DONE) (goto DONE))
''', {0x600: [7, 9, 3, 1]}),
    ("division", None, '''
(
 (label START)
 (poke 1536 (quotient 17 5))
 (poke 1537 (modulo 17 5))
 (poke 1538 (remainder 17 5))
 (poke 1539 (quotient 9 0))
 (poke 1540 (modulo 9 0))
 (label DONE) (goto DONE))
''', {0x600: [3, 2, 2, 0, 9]}),
    ("memory", None, '''
(
 (label START)
 (aset! 1536 5 77)
 (poke 1537 (abyte 1536 5))
 (screen! 10 5 77)
 (poke 1538 (abyte 33024 149))
 (screen! 24 0 88)
 (poke 1539 (abyte 33792 0))
 (label DONE) (goto DONE))
''', {0x600: [0, 77, 77, 0]}),
    ("init-before-start", None, '''
(
 (define x 10)
 (label START)
 (poke 1536 x)
 (label DONE) (goto DONE))
''', {0x600: [10]}),
    ("screen-row-expression", None, '''
(
 (label START)
 (aset! 1536 3 0)
 (screen! (abyte 1536 3) 5 66)
 (poke 1537 (abyte 32768 5))
 (poke 1538 (abyte 32768 3))
 (label DONE) (goto DONE))
''', {0x600: [0, 66, 0]}),
    ("forward-call", None, '''
(
 (label START)
 (poke 1536 (call later 5))
 (define (later n) (return (+ n 1)))
 (label DONE) (goto DONE))
''', {0x600: [6]}),
    ("caller-param-live", None, '''
(
 (define (g n) (set! n (+ n 1)) (return n))
 (define (f n) (return (+ (call g n) n)))
 (label START)
 (poke 1536 (call f 5))
 (label DONE) (goto DONE))
''', {0x600: [11]}),
    ("global-param-separation", None, '''
(
 (define x 99)
 (define (f x) (return x))
 (label START)
 (call f 5)
 (poke 1536 x)
 (label DONE) (goto DONE))
''', {0x600: [99]}),
    ("literal-234", None, '''
(
 (label START)
 (poke 1536 234)
 (label DONE) (goto DONE))
''', {0x600: [234]}),
    ("end-label-jump", None, '''
(
 (label START)
 (goto END)
 (poke 1536 99)
 (label END)
 (poke 1536 42)
 (label DONE) (goto DONE))
''', {0x600: [42]}),
    ("or-four", None, '''
(
 (label START)
 (poke 1536 (or 0 0 0 7))
 (poke 1537 (or 0 8 0 7))
 (label DONE) (goto DONE))
''', {0x600: [7, 8]}),
    ("let-init-nested", None, '''
(
 (label START)
 (poke 1536 (let ((a 1) (b (let ((c 2)) c))) (+ a b)))
 (label DONE) (goto DONE))
''', {0x600: [3]}),
    ("let-expression", None, '''
(
 (label START)
 (poke 1536 (let ((x 3)) (+ x 4)))
 (poke 1537 (let ((x 1)) (let ((y 2)) (+ x y))))
 (label DONE) (goto DONE))
''', {0x600: [7, 3]}),
    ("bank-xe", "xe", '''
(
 (label START)
 (bank! 1)
 (poke 1536 (peek 54017))
 (bank-base!)
 (poke 1537 (peek 54017))
 (label DONE) (goto DONE))
''', {0x600: [0xC7, 0xF3]}),
    ("bank-rambo", "rambo", '''
(
 (label START)
 (bank! 1)
 (poke 1536 (peek 54017))
 (bank-base!)
 (poke 1537 (peek 54017))
 (label DONE) (goto DONE))
''', {0x600: [0x87, 0x93]}),
    ("bank-320xe", "320xe", '''
(
 (label START)
 (bank! 1)
 (poke 1536 (peek 54017))
 (bank-base!)
 (poke 1537 (peek 54017))
 (label DONE) (goto DONE))
''', {0x600: [0x07, 0x33]}),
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
 (poke 1536 (call read-key))
 (poke 1537 (call key-repeat?))
 (poke 1538 (call read-key))
 (poke 1539 (call key-repeat?))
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
    got = list(cpu.mem[0x600:0x604])
    expected = [65, 1, 65, 0]
    return got == expected, f"expected {expected}, got {got}"

def main():
    os.makedirs(TMP, exist_ok=True)
    failures = 0
    cases = list(PROGRAMS)
    # A normal multi-form file must be accepted by build-game.
    multi = "(poke 1536 1)\n(poke 1537 2)\n(label DONE)\n(goto DONE)\n"
    cases.append(("multi-form", None, multi, {0x600: [1, 2]}))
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
