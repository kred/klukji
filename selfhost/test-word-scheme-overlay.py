#!/usr/bin/env python3
"""Partition the word-Scheme front end into bank 2 and run the compiler.

The resident compiler keeps only a loader and stubs; the six word-Scheme
helpers and the expression/statement cores execute from D:OVERLAY.BIN.  The
test then compiles the real alist-set! from ../atari/compiler.scm and runs
the result.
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
SOURCE = os.path.join(SELF, "bcomp-overlay.scm")
STAGE0 = os.path.join(SELF, ".word-scheme-overlay-stage0.xex")
SELF_SOURCE = os.path.join(SELF, ".word-scheme-overlay-self.scm")
SELF_MIN = os.path.join(SELF, ".word-scheme-overlay-self.min.scm")
IMAGE = os.path.join(SELF, ".word-scheme-overlay.xex")
INPUT = os.path.join(SELF, ".word-scheme-overlay-input.scm")
PROGRAM = os.path.join(SELF, ".word-scheme-overlay-program.xex")
RESULT = os.path.join(SELF, ".word-scheme-overlay-result.out")
COLD = ("c-expr,c-word,c-stmt,c-wstmt,w-let,w-if,w-cond,w-test,w-lst1")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    test = load_module("test_word_scheme",
                       os.path.join(SELF, "test-word-scheme.py"))
    env = dict(os.environ, KLUKJI_ABS_BASE="40960")
    subprocess.run([BUILD_GAME, "-l", "40960", "tests/empty.scm",
                    SOURCE, STAGE0], cwd=os.path.join(ROOT, "atari"),
                   env=env, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "rename_long.py"),
                    SOURCE, SELF_SOURCE], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "minify.py"),
                    SELF_SOURCE, SELF_MIN], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "partition.py"), STAGE0, SELF_MIN,
                    COLD, IMAGE, "FILE"], check=True,
                   stdout=subprocess.DEVNULL)
    mem, segs, run_addr, raw = load_xex(IMAGE)
    code_start, code_end, code = segs[0]
    if code_end >= 0xB800:
        raise SystemExit("partitioned compiler still reaches $%04X" % code_end)
    overlay = IMAGE + ".ovl"
    ovl = os.path.getsize(overlay)
    if ovl > 16384:
        raise SystemExit("overlay is %d bytes" % ovl)

    compiler = open(os.path.join(ROOT, "atari", "compiler.scm")).read()
    fn = test.extract(compiler, "alist-set!")
    parts = []
    for name in ("native-runtime.scm", "dos-output.scm"):
        parts.append(open(os.path.join(SELF, name)).read())
    parts.append(test.PRELUDE)
    parts.append("(word-scheme alist-set!)\n" + fn + """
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
    with open(INPUT, "w") as f:
        f.write("".join(parts))

    emu = load_module("emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mem, segs, run_addr, raw = load_xex(IMAGE)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = emu.Cio(INPUT, PROGRAM, overlay)
    cpu.cio_hook = cio.handle
    cpu.run(200000000)
    if not cio.output:
        raise SystemExit("partitioned compiler produced no output")
    with open(PROGRAM, "wb") as f:
        f.write(bytes(cio.output))

    mem, segs, run_addr, raw = load_xex(PROGRAM)
    cpu = CPU(mem)
    cpu.pc = run_addr
    out = emu.Cio("/dev/null", RESULT)
    cpu.cio_hook = out.handle
    cpu.run(30000000)
    got = bytes(out.output)
    want = bytes([11, 20, 30, 1])
    if got != want:
        raise SystemExit("overlay compiler result: want %s got %s"
                         % (want.hex(), got.hex()))
    print("word-scheme-overlay: code ends $%04X, overlay %d bytes"
          % (code_end, ovl))
    print("word-scheme-overlay: alist-set! 11/20/30/1 from bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
