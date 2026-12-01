#!/usr/bin/env python3
"""Compile real compiler.scm list passes with the Scheme front-end prototype.

bcomp-scheme.scm adds a small word-Scheme mode to bcomp: plain `let`, `if`,
`cond`, and implicit word calls.  A `(word-scheme NAME)` declaration marks the
next procedure.  The extracted functions below are unchanged source text from
../atari/compiler.scm.
"""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BUILD_GAME = os.path.join(ROOT, "atari", "build-game")
COMPILER_SRC = os.path.join(SELF, "bcomp-scheme.scm")
COMPILER = os.path.join(SELF, ".word-scheme-compiler.xex")
BUILD = os.path.join(SELF, ".word-scheme-build.scm")
OUTPUT = os.path.join(SELF, ".word-scheme.out")

PRELUDE = """;; Native helpers used by the real compiler.scm passes.
(define-word (null? x)
  (if (w= x 0) (return-word 1))
  (return-word 0))

(define-word (eq? a b)
  (if (w= a b) (return-word 1))
  (return-word 0))

(define-word (caar x)
  (return-word (car (car x))))

(define-word (assoc key lst)
  (if (w= lst 0) (return-word 0))
  (if (w= (car (car lst)) key) (return-word (car lst)))
  (return-word (call-word assoc key (cdr lst))))

(define-word (mk-lis1 x)
  (return-word (cons x 0)))

"""


def extract(source, name):
    start = source.index("(define (" + name + " ")
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "(":
            depth += 1
        elif source[i] == ")":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise SystemExit("unterminated " + name)


def build_compiler():
    subprocess.run([BUILD_GAME, "-l", "40960", "tests/empty.scm",
                    os.path.join("..", "selfhost", "bcomp-scheme.scm"),
                    os.path.join("..", "selfhost", ".word-scheme-compiler.xex")],
                   cwd=os.path.join(ROOT, "atari"), check=True,
                   stdout=subprocess.DEVNULL)


def compile_source(source):
    parts = []
    for name in ("native-runtime.scm", "dos-output.scm"):
        with open(os.path.join(SELF, name)) as f:
            parts.append(f.read())
    parts.append(PRELUDE)
    parts.append(source)
    with open(BUILD, "w") as f:
        f.write("".join(parts))
    xex = os.path.join(SELF, ".word-scheme-test.xex")
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER,
                    BUILD, xex], check=True, stdout=subprocess.DEVNULL)
    return xex


def run(xex):
    spec = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio("/dev/null", OUTPUT)
    cpu.cio_hook = cio.handle
    cpu.run(30000000)
    return bytes(cio.output)


def main():
    build_compiler()
    with open(os.path.join(ROOT, "atari", "compiler.scm")) as f:
        compiler = f.read()

    ref = extract(compiler, "alist-ref-default")
    src = ("(word-scheme alist-ref-default)\n" + ref + """
(define-abs-word wr-l 0)
(define-abs-word wr-r 0)
(define-abs-word wr-m 0)
(set-word! wr-l (cons (cons 7 99) 0))
(set-word! wr-r (call-word alist-ref-default 7 wr-l 42))
(set-word! wr-m (call-word alist-ref-default 8 wr-l 42))
(call make-out-name)
(call open-out)
(call out-byte (wlow wr-r)) (call out-byte (whigh wr-r))
(call out-byte (wlow wr-m)) (call out-byte (whigh wr-m))
(call close-out)
(label DONE) (goto DONE)
""")
    got = run(compile_source(src))
    want = bytes([99, 0, 42, 0])
    if got != want:
        raise SystemExit("alist-ref-default: want %s got %s"
                         % (want.hex(), got.hex()))
    print("word-scheme: alist-ref-default 99/42")

    setf = extract(compiler, "alist-set!")
    src = ("(word-scheme alist-set!)\n" + setf + """
(define-abs-word ws-l 0)
(define-abs-word ws-r 0)
(define-abs-word ws-m 0)
(set-word! ws-l (cons (cons 1 10) (cons (cons 2 20) 0)))
(set-word! ws-r (call-word alist-set! 1 11 ws-l))
(set-word! ws-m (call-word alist-set! 3 30 ws-l))
(call make-out-name)
(call open-out)
(call out-byte (wlow (cdr (car ws-r))))
(call out-byte (wlow (cdr (car (cdr ws-r)))))
(call out-byte (wlow (cdr (car (cdr (cdr ws-m))))))
(call out-byte (wlow (car (car ws-r))))
(call close-out)
(label DONE) (goto DONE)
""")
    got = run(compile_source(src))
    want = bytes([11, 20, 30, 1])
    if got != want:
        raise SystemExit("alist-set!: want %s got %s"
                         % (want.hex(), got.hex()))
    print("word-scheme: alist-set! 11/20/30/1")
    print("word-scheme: real compiler.scm passes compiled unmodified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
