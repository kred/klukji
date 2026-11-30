#!/usr/bin/env python3
"""Run the real compiler.scm expand-quote pass on a quoted datum.

The pass is extracted and lowered from atari/compiler.scm.  The datum is read
through D:INPUT.SCM and expanded resident and from bank 2; both results are
compared with the host compiler.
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
INPUT = os.path.join(SELF, ".expand-quote-input.scm")
EXPECTED = os.path.join(SELF, ".expand-quote-expected.scm")
NATIVE = os.path.join(SELF, ".expand-quote-native.scm")
BUILD = os.path.join(SELF, ".expand-quote-build.scm")
RESIDENT = os.path.join(SELF, ".expand-quote.xex")
PARTITIONED = os.path.join(SELF, ".expand-quote-part.xex")
OUTPUT = os.path.join(SELF, ".expand-quote.out")
DATUM = "(quote (1 (2 3) 4))"


def load_lowerer():
    spec = importlib.util.spec_from_file_location(
        "lower_expand_cond", os.path.join(SELF, "lower-expand-cond.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


def main():
    lowerer = load_lowerer()
    with open(INPUT, "w") as f:
        f.write(DATUM + "\n")
    subprocess.run([sys.executable, os.path.join(SELF, "lower-expand-quote.py"),
                    NATIVE], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["csi", "-s", os.path.join(SELF, "expand-quote-ref.scm"),
                    INPUT, EXPECTED], cwd=os.path.join(ROOT, "atari"),
                   check=True)
    with open(EXPECTED) as f:
        expected = lowerer.parse(f.read())[0]
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "dos-input.scm", "expand-runtime.scm",
                 ".expand-quote-native.scm", "expand-quote-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD,
                    RESIDENT], check=True, stdout=subprocess.DEVNULL)
    if run_native(RESIDENT) != expected:
        raise SystemExit("resident expand-quote differs from host")
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "xq-quote,q-map,rd-datum,rd-list", PARTITIONED],
                   check=True, stdout=subprocess.DEVNULL)
    if run_native(PARTITIONED) != expected:
        raise SystemExit("bank-2 expand-quote differs from host")
    print("expand-quote: nested quoted list, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
