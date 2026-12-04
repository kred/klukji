#!/usr/bin/env python3
"""Compile and execute explicit word let bindings with bcomp."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
SOURCE = os.path.join(SELF, "word-let-test.scm")
OUTPUT = os.path.join(SELF, ".word-let-test.xex")


def main():
    subprocess.run(
        [sys.executable, os.path.join(SELF, "emu-bcomp.py"),
         COMPILER, SOURCE, OUTPUT],
        check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(OUTPUT)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(1000000)
    got = cpu.mem[0x600] | (cpu.mem[0x601] << 8)
    if got != 7:
        raise SystemExit("word-let: want 7, got %d" % got)
    print("word-let: explicit word bindings returned 7")
    return 0


if __name__ == "__main__":
    sys.exit(main())
