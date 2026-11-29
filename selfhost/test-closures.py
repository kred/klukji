#!/usr/bin/env python3
"""Compile and run the full compiler's closure/recursion probe."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.join(ROOT, "atari")
SOURCE = os.path.join(SELF, "closures-native-test.scm")
OUTPUT = os.path.join(SELF, ".closures-native.xex")


def main():
    subprocess.run(
        [os.path.join(ATARI, "build-game"), "tests/empty.scm", SOURCE, OUTPUT],
        cwd=ATARI, check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(OUTPUT)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(3000000)
    got = bytes(cpu.mem[0x600:0x604])
    if got != bytes([0, 1, 0, 1]):
        raise SystemExit("closure probe produced " + got.hex())
    print("closures: captured/static predicates through recursive all?/any?")
    return 0


if __name__ == "__main__":
    sys.exit(main())
