#!/usr/bin/env python3
"""Build the reader/expand/serialize/write image with cold code overlaid.

The resident image is too large for $B800, so expand-quote and q-map are moved
to bank 2.  Staging uses the $C000-$CFFF window instead of the compiler-state
area below $B800.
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
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
SOURCE = os.path.join(ROOT, "atari", "compiler.scm")
INPUT = os.path.join(SELF, ".native-front-input.scm")
OUTPUT = os.path.join(SELF, ".native-front.out")
EXPECTED = os.path.join(SELF, ".native-front-expected.scm")
BUILD = os.path.join(SELF, ".native-front-build.scm")
IMAGE = os.path.join(SELF, ".native-front.xex")


def load_lowerer():
    spec = importlib.util.spec_from_file_location(
        "lower_expand_cond", os.path.join(SELF, "lower-expand-cond.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def extract_cond(source, name):
    start = source.index("(define (" + name + " ")
    start = source.index("(cond", start)
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "(":
            depth += 1
        elif source[i] == ")":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise SystemExit("unterminated cond")


def digest(form):
    pairs = symc = symsum = numc = numsum = 0
    pending = [form]
    while pending:
        x = pending.pop()
        if x == []:
            continue
        if isinstance(x, list):
            pairs += 1
            pending.append(x[1:])
            pending.append(x[0])
        elif isinstance(x, str):
            b = x.encode()
            symc += 1
            symsum = (symsum + len(b) + sum(b)) & 0xFFFF
        elif isinstance(x, int):
            numc += 1
            numsum = (numsum + x) & 0xFFFF
        else:
            raise SystemExit("cannot digest %r" % (x,))
    return b"".join(v.to_bytes(2, "little")
                    for v in (pairs, symc, symsum, numc, numsum))


def run(xex):
    spec = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio(INPUT, OUTPUT, xex + ".ovl")
    cpu.cio_hook = cio.handle
    cpu.run(60000000)
    return bytes(cio.output)


def build(lowerer, form, reference, refname):
    with open(INPUT, "w") as f:
        f.write(form + "\n")
    subprocess.run(["csi", "-s", os.path.join(SELF, refname),
                    INPUT, EXPECTED], cwd=os.path.join(ROOT, "atari"),
                   check=True)
    with open(EXPECTED) as f:
        expected = digest(lowerer.parse(f.read())[0])
    if run(IMAGE) != expected:
        raise SystemExit("overlaid front-end wrong for " + reference)


def main():
    lowerer = load_lowerer()
    subprocess.run([PY, os.path.join(SELF, "lower-expand-cond.py"),
                    os.path.join(SELF, ".expand-cond-native.scm")],
                   check=True, stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "lower-expand-quote.py"),
                    os.path.join(SELF, ".expand-quote-native.scm")],
                   check=True, stdout=subprocess.DEVNULL)
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "dos-input.scm", "dos-output.scm",
                 "overlay-load.scm", "expand-runtime.scm",
                 ".expand-cond-native.scm",
                 ".expand-quote-native.scm", "native-front-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "ec-pass,nf-init", IMAGE, "FILE"],
                   check=True, stdout=subprocess.DEVNULL)
    mem, segs, run_addr, raw = load_xex(IMAGE)
    code_start, code_end, code = segs[0]
    if code_end >= 0xB800:
        raise SystemExit("partitioned code still reaches %04X" % code_end)
    with open(SOURCE) as f:
        cond = extract_cond(f.read(), "alist-set!")
    build(lowerer, cond, "cond", "expand-cond-ref.scm")
    build(lowerer, "(quote (1 (2 3) 4))", "quote", "expand-quote-ref.scm")
    print("native-front: reader/cond/quote image overlaid, code ends $%04X"
          % code_end)
    return 0


if __name__ == "__main__":
    sys.exit(main())
