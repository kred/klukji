#!/usr/bin/env python3
"""Compile and run the screen showcase through K0SELF + the $8000 overlay."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

K0 = os.path.join(ROOT, "atari", "tests", "tmp", "k0loader", "K0M4_LOADER.XEX")
SRC = os.path.join(ROOT, "selfhost", "native", "tests", "showcase", "screen.s0")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "showcase")


def main():
    if not os.path.exists(K0):
        print(f"missing loader K0 {K0}; run build-k0-loader.py")
        return 1
    if not os.path.exists(os.path.join(ROOT, "selfhost", "native", "expander.bin")):
        print("missing expander.bin; run build-expander.py")
        return 1
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, "IN.S0"), "wb") as f:
        for line in open(SRC).read().splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    try:
        os.remove(os.path.join(WORK, "OUT.XEX"))
    except FileNotFoundError:
        pass
    mem, segs, run, raw = load_xex(K0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "IN.S0"), WORK)
    cpu.cio_hook = cio.handle
    cpu.run(100_000_000)
    path = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or not os.path.exists(path):
        print(f"FAIL: K0 marker {cpu.mem[53760]} error {cpu.mem[53761]}")
        return 1
    omem, oseg, orun, oraw = load_xex(path)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(200_000)
    row0 = list(ocpu.mem[0x8000:0x8028])
    row4 = list(ocpu.mem[0x80A0:0x80C8])
    word = list(ocpu.mem[0x8052:0x8058])
    print(f"showcase {os.path.getsize(path)} bytes")
    print("row0", row0)
    print("row4", row4)
    print("row2", word)
    if not (row0[0] == 1 and row0[-1] == 1
            and all(b == 3 for b in row0[1:-1])):
        print("FAIL: row 0 border")
        return 1
    if not (row4[0] == 1 and row4[-1] == 1
            and all(b == 3 for b in row4[1:-1])):
        print("FAIL: row 4 border")
        return 1
    if word != [19, 3, 8, 5, 13, 5]:
        print("FAIL: SCHEME word")
        return 1
    print("PASS: K0SELF + $8000 overlay drew border and SCHEME")
    return 0


if __name__ == "__main__":
    sys.exit(main())
