#!/usr/bin/env python3
"""Run a real compiler.scm pass over real compiler.scm cond forms.

The pass body is extracted from atari/compiler.scm and lowered mechanically.
The inputs are the unchanged cond forms from alist-set! and compile-value,
read through D:INPUT.SCM.  Native dumps are compared with the host compiler's
expand-cond result.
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
INPUT = os.path.join(SELF, ".expand-cond-input.scm")
EXPECTED = os.path.join(SELF, ".expand-cond-expected.scm")
NATIVE = os.path.join(SELF, ".expand-cond-native.scm")
BUILD = os.path.join(SELF, ".expand-cond-build.scm")
RESIDENT = os.path.join(SELF, ".expand-cond.xex")
PARTITIONED = os.path.join(SELF, ".expand-cond-part.xex")
OUTPUT = os.path.join(SELF, ".expand-cond.out")
CASES = ("alist-set!", "compile-value")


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
    raise SystemExit("unterminated cond in " + name)


def decode(data):
    i = 0

    def read():
        nonlocal i
        tag = data[i]
        i += 1
        if tag == 0:
            return []
        if tag == 1:
            n = data[i] | (data[i + 1] << 8)
            i += 2
            s = data[i:i + n].decode()
            i += n
            return s
        if tag == 2:
            v = data[i] | (data[i + 1] << 8)
            i += 2
            return v
        if tag == 3:
            head = read()
            tail = read()
            return [head] + tail if isinstance(tail, list) else (head, tail)
        raise SystemExit("bad dump tag %d at %d" % (tag, i - 1))

    value = read()
    if i != len(data):
        raise SystemExit("dump has %d trailing bytes" % (len(data) - i))
    return value


def run_native(xex):
    spec = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio(INPUT, OUTPUT)
    cpu.cio_hook = cio.handle
    cpu.run(50000000)
    n = cpu.mem[0x61E] | (cpu.mem[0x61F] << 8)
    return decode(bytes(cpu.mem[0x620:0x620 + n]))


def prepare(lowerer):
    subprocess.run([sys.executable, os.path.join(SELF, "lower-expand-cond.py"),
                    NATIVE], check=True, stdout=subprocess.DEVNULL)
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "dos-input.scm",
                 ".expand-cond-native.scm", "expand-cond-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD,
                    RESIDENT], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "ec-pass,rd-datum,rd-list,rd-atom", PARTITIONED],
                   check=True, stdout=subprocess.DEVNULL)


def check_case(lowerer, name):
    with open(SOURCE) as f:
        form = extract_cond(f.read(), name)
    with open(INPUT, "w") as f:
        f.write(form + "\n")
    subprocess.run(["csi", "-s", os.path.join(SELF, "expand-cond-ref.scm"),
                    INPUT, EXPECTED], cwd=os.path.join(ROOT, "atari"),
                   check=True)
    with open(EXPECTED) as f:
        expected = lowerer.parse(f.read())[0]
    if run_native(RESIDENT) != expected:
        raise SystemExit("resident expand-cond differs for " + name)
    if run_native(PARTITIONED) != expected:
        raise SystemExit("bank-2 expand-cond differs for " + name)
    return name


def main():
    lowerer = load_lowerer()
    prepare(lowerer)
    for name in CASES:
        check_case(lowerer, name)
    print("expand-cond: compiler.scm %s forms, resident and bank 2"
          % " and ".join(CASES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
