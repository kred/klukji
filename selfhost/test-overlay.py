#!/usr/bin/env python3
"""Compile and execute the bank-2 overlay call demo."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
SOURCE = os.path.join(SELF, "overlay-demo.scm")
OUTPUT = os.path.join(SELF, "overlay-demo.xex")


def main():
    subprocess.run(
        [sys.executable, os.path.join(SELF, "emu-bcomp.py"),
         COMPILER, SOURCE, OUTPUT],
        check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(OUTPUT)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(200000)
    assert cpu.mem[0x600] == 5, hex(cpu.mem[0x600])
    assert cpu.mem[0x601] == 5, hex(cpu.mem[0x601])
    assert bytes(cpu.banks[2][:9]) == bytes.fromhex("a9021869038d000660")
    print("overlay: resident call into bank 2 returned 5")
    return 0


if __name__ == "__main__":
    sys.exit(main())
