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
    run = subprocess.run(
        [sys.executable, os.path.join(SELF, "partition.py"),
         COMPILER, SOURCE, "inc,twice-inc,branchy", OUTPUT],
        check=True, capture_output=True, text=True)
    assert "branchy" in run.stdout, run.stdout
    assert "resident bytes saved" in run.stdout, run.stdout
    assert "0 resident bytes saved" not in run.stdout, run.stdout
    mem, segs, run, raw = load_xex(OUTPUT)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(500000)
    assert cpu.mem[0x600] == 42, hex(cpu.mem[0x600])
    assert cpu.mem[0x601] == 9, hex(cpu.mem[0x601])
    assert bytes(cpu.banks[2][:4]) != b"\0\0\0\0"
    print("partition: inc/twice-inc/branchy ran from bank 2 and returned 42/9")
    return 0


if __name__ == "__main__":
    sys.exit(main())
