#!/usr/bin/env python3
"""Run the relative-fixup pass from atari/compiler.scm in native form.

The pass is lowered to the bootstrap dialect with explicit word/byte values.
It is first compiled resident, then its `resolve` procedure is moved into
bank 2.  Both builds must write relative displacements 9 and 14.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
BUILD = os.path.join(SELF, ".relative-pass-build.scm")
RESIDENT = os.path.join(SELF, ".relative-pass.xex")
PARTITIONED = os.path.join(SELF, ".relative-pass-part.xex")


def build(source, output):
    subprocess.run(
        [PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, source, output],
        check=True, stdout=subprocess.DEVNULL)


def run(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(10000000)
    return bytes(cpu.mem[0x600:0x603])


def main():
    with open(os.path.join(SELF, "native-runtime.scm"), "rb") as runtime:
        prefix = runtime.read()
    with open(os.path.join(SELF, "relative-pass-native.scm"), "rb") as pass_src:
        body = pass_src.read()
    with open(BUILD, "wb") as out:
        out.write(prefix + body)

    build(BUILD, RESIDENT)
    if run(RESIDENT) != bytes([9, 14, 0]):
        raise SystemExit("resident relative-fixup pass produced wrong bytes")

    subprocess.run(
        [PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD, "resolve-",
         PARTITIONED],
        check=True, stdout=subprocess.DEVNULL)
    if run(PARTITIONED) != bytes([9, 14, 0]):
        raise SystemExit("partitioned relative-fixup pass produced wrong bytes")

    print("relative-pass: compiler pass resolved 9/14, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
