#!/usr/bin/env python3
"""Compile and run the native `case` probe, resident and from bank 2."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
SOURCE = os.path.join(SELF, "case-native.scm")
RESIDENT = os.path.join(SELF, ".case-native.xex")
PARTITIONED = os.path.join(SELF, ".case-native-part.xex")
EXPECTED = bytes([10, 20, 20, 30])


def build(source, output):
    subprocess.run(
        [PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, source, output],
        check=True, stdout=subprocess.DEVNULL)


def run(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(5000000)
    return bytes(cpu.mem[0x600:0x604])


def main():
    build(SOURCE, RESIDENT)
    if run(RESIDENT) != EXPECTED:
        raise SystemExit("resident case probe produced wrong bytes")
    subprocess.run(
        [PY, os.path.join(SELF, "partition.py"), COMPILER, SOURCE, "choose",
         PARTITIONED],
        check=True, stdout=subprocess.DEVNULL)
    if run(PARTITIONED) != EXPECTED:
        raise SystemExit("partitioned case probe produced wrong bytes")
    print("case: 10/20/20/30, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
