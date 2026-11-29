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


def build(name):
    output = os.path.join(SELF, name + ".xex")
    subprocess.run(
        [sys.executable, os.path.join(SELF, "emu-bcomp.py"),
         COMPILER, os.path.join(SELF, name + ".scm"), output],
        check=True, stdout=subprocess.DEVNULL)
    return load_xex(output)


def main():
    mem, segs, run, raw = build("overlay-demo")
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(200000)
    assert cpu.mem[0x600] == 5, hex(cpu.mem[0x600])
    assert cpu.mem[0x601] == 5, hex(cpu.mem[0x601])
    assert bytes(cpu.banks[2][:9]) == bytes.fromhex("a9021869038d000660")
    print("overlay: resident call into bank 2 returned 5")

    mem, segs, run, raw = build("overlay-trampoline")
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(500000)
    assert cpu.mem[0x610] == 11, hex(cpu.mem[0x610])
    assert cpu.mem[0x611] == 11, hex(cpu.mem[0x611])
    assert cpu.mem[0x612] == 11, hex(cpu.mem[0x612])
    print("overlay: bank 2 called back into resident code; result 11")
    return 0


if __name__ == "__main__":
    sys.exit(main())
