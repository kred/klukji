#!/usr/bin/env python3
"""Lower and run invert-branch-op from atari/compiler.scm.

The lowering maps quoted opcode symbols to numeric ids.  The pass is tested
resident and with its procedure moved into bank 2.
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
SOURCE = os.path.join(SELF, ".invert-native.scm")
MAP = os.path.join(SELF, ".invert-native.map")
RESIDENT = os.path.join(SELF, ".invert-native.xex")
PARTITIONED = os.path.join(SELF, ".invert-native-part.xex")
EXPECTED = bytes([2, 1, 4, 3, 6, 5, 8, 7, 0])


def run(args):
    subprocess.run([PY] + args, cwd=SELF, check=True, stdout=subprocess.DEVNULL)


def result(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(5000000)
    return bytes(cpu.mem[0x600:0x609]), cpu.mem[0x609]


def main():
    run([os.path.join(SELF, "lower-invert.py"), SOURCE, MAP])
    run([os.path.join(SELF, "emu-bcomp.py"), COMPILER, SOURCE, RESIDENT])
    if result(RESIDENT) != (EXPECTED, 1):
        raise SystemExit("resident invert-branch-op produced wrong result")
    run([os.path.join(SELF, "partition.py"), COMPILER, SOURCE, "invert-b",
         PARTITIONED])
    if result(PARTITIONED) != (EXPECTED, 1):
        raise SystemExit("partitioned invert-branch-op produced wrong result")
    print("invert-branch: BPL..BEQ inverted, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
