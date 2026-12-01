#!/usr/bin/env python3
"""One native front-end image: reader, cond/quote, closures, emit, digest.

Cold procedures run from a file-backed bank-2 overlay, so the combined image
stays below the compiler state area.  The emitted digest covers the expanded
form, the dynamic closure pass, and the native emitter.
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
INPUT = os.path.join(SELF, ".full-front-input.scm")
OUTPUT = os.path.join(SELF, ".full-front.out")
EXPECTED = os.path.join(SELF, ".full-front-expected.scm")
BUILD = os.path.join(SELF, ".full-front-build.scm")
IMAGE = os.path.join(SELF, ".full-front.xex")
OVERLAY = IMAGE + ".ovl"
COLD = ("ec-init,ec-pass,string->,rd-atom,nf-walk,nf-init,"
        "xq-init,xq-quote,q-map,fl-pass,funcall1,cb1,cb2,"
        "ce-emit,ce-emit2,mk-cl1,box-get,pf-and,pf-shift")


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
    return [pairs, symc, symsum, numc, numsum]


def top_level(form):
    return list(form) if isinstance(form, list) else []


def expected(form, lowerer):
    pairs, symc, symsum, numc, numsum = digest(form)
    top = top_level(form)
    nums = [x for x in top if isinstance(x, int)]
    out = bytearray()
    out += (pairs & 0xFFFF).to_bytes(2, "little")
    out += (symc & 0xFFFF).to_bytes(2, "little")
    out += (symsum & 0xFFFF).to_bytes(2, "little")
    out += (numc & 0xFFFF).to_bytes(2, "little")
    out += (numsum & 0xFFFF).to_bytes(2, "little")
    out += bytes([len(top) & 0xFF, 1 if nums else 0,
                  nums[0] & 0xFF if nums else 0])
    out += bytes([0x12, 0x34, 0x34])
    return bytes(out)


def run(xex, source):
    with open(INPUT, "w") as f:
        f.write(source + "\n")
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


def build(lowerer, form, reference, refname, image=IMAGE):
    with open(INPUT, "w") as f:
        f.write(form + "\n")
    subprocess.run(["csi", "-s", os.path.join(SELF, refname),
                    INPUT, EXPECTED], cwd=os.path.join(ROOT, "atari"),
                   check=True)
    with open(EXPECTED) as f:
        want = expected(lowerer.parse(f.read())[0], lowerer)
    got = run(image, form)
    if got != want:
        raise SystemExit("image wrong for " + reference +
                         ": want %s got %s" % (want.hex(), got.hex()))


def main():
    lowerer = load_lowerer()
    for script, out in (
            ("lower-expand-cond.py", ".expand-cond-native.scm"),
            ("lower-expand-quote.py", ".expand-quote-native.scm"),
            ("lower-filter-list.py", ".filter-list-native.scm"),
            ("lower-emit.py", ".emit-native.scm")):
        subprocess.run([PY, os.path.join(SELF, script),
                        os.path.join(SELF, out)],
                       check=True, stdout=subprocess.DEVNULL)
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "dos-input.scm", "dos-output.scm",
                 "expand-runtime.scm", "closure-runtime.scm",
                 "platform-native.scm", ".expand-cond-native.scm",
                 ".expand-quote-native.scm", ".filter-list-native.scm",
                 ".emit-native.scm", "full-front-test.scm",
                 "overlay-load.scm", "full-front-driver.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    COLD, IMAGE, "FILE"],
                   check=True, stdout=subprocess.DEVNULL)
    mem, segs, run_addr, raw = load_xex(IMAGE)
    code_start, code_end, code = segs[0]
    if code_end >= 0xB800:
        raise SystemExit("partitioned code still reaches %04X" % code_end)
    with open(OVERLAY, "rb") as f:
        ovl = f.read()
    if len(ovl) > 16384:
        raise SystemExit("overlay is %d bytes, over the 16 KB window" % len(ovl))
    with open(os.path.join(ROOT, "atari", "compiler.scm")) as f:
        cond = extract_cond(f.read(), "alist-set!")
    build(lowerer, cond, "cond", "expand-cond-ref.scm")
    build(lowerer, "(quote (1 (2 3) 4))", "quote", "expand-quote-ref.scm")
    print("full-front: reader/cond/quote/closures/emit overlaid, "
          "code ends $%04X, overlay %d bytes" % (code_end, len(ovl)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
