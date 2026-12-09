#!/usr/bin/env python3
"""Stage 2b layer 1: cond/case/when/unless, multi-form begin, and/or.

Lowers the checked-in probe, compiles it with K0SELF, runs the target in
the 6502 emulator, and checks the poked results.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
K0 = os.path.join(ROOT, "selfhost", "stage2")
WORK = os.path.join(ATARI, "tests", "tmp", "stage2b")

sys.path.insert(0, os.path.join(ATARI, "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "stage1"))
from emu6502 import CPU, load_xex  # noqa: E402


def main():
    k0self = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ATARI, "tests", "tmp", "selfstage1", "OUT.XEX")
    os.makedirs(WORK, exist_ok=True)
    s0 = os.path.join(WORK, "layer1.s0")
    os.system(f'{sys.executable} "{os.path.join(ROOT, "selfhost", "stage2", "lowerers", "lower-to-s0.py")}" '
              f'"{os.path.join(ROOT, "selfhost", "tests", "tests", "stage2b-layer1.scm")}" "{s0}"')
    rc = os.system(f'{sys.executable} "{os.path.join(ROOT, "selfhost", "stage1", "self-compile.py")}" '
                   f'"{k0self}" "{s0}" "{WORK}" 600000000')
    if rc:
        print("FAIL: K0SELF did not compile the layer-1 probe")
        return 1
    xex = os.path.join(WORK, "OUT.XEX")
    mem, segs, run, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cpu.run(2_000_000)
    got = [cpu.mem[0x900 + i] for i in range(4)]
    want = [20, 7, 9, 1]
    print(f"layer1 probe {len(raw)} bytes, $0900..$0903 = {got}")
    if got != want:
        print(f"FAIL: want {want}")
        return 1
    print("PASS: cond/when/unless/case + multi-form begin + and/or")
    return 0


if __name__ == "__main__":
    sys.exit(main())
