#!/usr/bin/env python3
"""Compile, partition, and execute the bank-2 procedure demo."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(SELF, "partition-demo.scm")
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
OUTPUT = os.path.join(SELF, "partition-demo.xex")


def main():
    subprocess.run(
        [sys.executable, os.path.join(SELF, "partition.py"),
         COMPILER, SOURCE, "plus1", OUTPUT],
        check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(OUTPUT)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(500000)
    assert cpu.mem[0x600] == 42, hex(cpu.mem[0x600])
    assert bytes(cpu.banks[2][:14]).hex() == "ad00a748a9018581681865816060"
    print("partition: plus1 ran from bank 2 and returned 42")
    return 0


if __name__ == "__main__":
    sys.exit(main())
