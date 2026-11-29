#!/usr/bin/env python3
"""Run the compiler fixup passes in native form.

The relative, absolute, and low/high-byte resolvers from
atari/compiler.scm are lowered to the bootstrap dialect.  They are compiled
resident, then moved into bank 2.  Both builds must produce the same code
vector.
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
BUILD = os.path.join(SELF, ".fixup-passes-build.scm")
RESIDENT = os.path.join(SELF, ".fixup-passes.xex")
PARTITIONED = os.path.join(SELF, ".fixup-passes-part.xex")
EXPECTED = bytes([9, 10, 32, 20, 32, 14, 10, 20, 32, 32, 0, 0])


def build(source, output):
    subprocess.run(
        [PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, source, output],
        check=True, stdout=subprocess.DEVNULL)


def run(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(10000000)
    return bytes(cpu.mem[0x600:0x60C]), cpu.mem[0x618]


def main():
    with open(os.path.join(SELF, "native-runtime.scm"), "rb") as runtime:
        prefix = runtime.read()
    with open(os.path.join(SELF, "fixup-passes-native.scm"), "rb") as pass_src:
        body = pass_src.read()
    with open(BUILD, "wb") as out:
        out.write(prefix + body)

    build(BUILD, RESIDENT)
    if run(RESIDENT) != (EXPECTED, 0):
        raise SystemExit("resident fixup passes produced wrong bytes")

    subprocess.run(
        [PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
         "resolve-,abs-fix,byte-fix", PARTITIONED],
        check=True, stdout=subprocess.DEVNULL)
    if run(PARTITIONED) != (EXPECTED, 0):
        raise SystemExit("partitioned fixup passes produced wrong bytes")

    print("fixup-passes: relative/absolute/byte, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
