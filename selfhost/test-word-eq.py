#!/usr/bin/env python3
"""Verify bcomp word equality codegen."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
SOURCE = os.path.join(SELF, "word-eq-test.scm")
OUTPUT = os.path.join(SELF, ".word-eq-test.xex")


def main():
    subprocess.run(
        [PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, SOURCE, OUTPUT],
        check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(OUTPUT)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(2000000)
    got = bytes(cpu.mem[0x600:0x603])
    if got != bytes([1, 0, 3]):
        raise SystemExit("word equality produced " + got.hex())
    print("word-eq: equal, unequal, and constructed-word comparisons")
    return 0


if __name__ == "__main__":
    sys.exit(main())
