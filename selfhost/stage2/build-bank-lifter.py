#!/usr/bin/env python3
"""Compile the bank-2 token lifter and build its loadable bank image.

The compiled Scheme program is linked at $4000.  The $BB00 prep and
$BF00 finish services are appended at $7F00/$7F90 in bank-2 memory;
the module relocates them to bank 0 on its first call.
"""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
K0 = os.path.join(ROOT, "selfhost", "stage2")
sys.path.insert(0, os.path.join(ATARI, "tests"))
from emu6502 import load_xex  # noqa: E402

XEX = os.path.join(ROOT, "selfhost", "stage2", "lifter.xex")
BIN = os.path.join(ROOT, "selfhost", "stage2", "bank-lifter.bin")
ORG = 0x4000
QUEUE_BASE = 0x6000
DISPATCHER_ADDR = 0x7E00
PREP_ADDR = 0x7F00
FINISH_ADDR = 0x7F90
PREP_SRC = os.path.join(ROOT, "selfhost", "stage2", "bank-lift-prep.bin")
FINISH_SRC = os.path.join(ROOT, "selfhost", "stage2", "bank-lift-finish.bin")
FINISH_LEN = 65
NAME_TABLE = 0x7800


def main():
    subprocess.run(["make", "-C", ATARI, "build-game"], check=True)
    subprocess.run([
        os.path.join(ATARI, "build-game"), "-l", "32768", "-o", str(ORG),
        os.path.join(ROOT, "selfhost", "stage1", "empty.scm"), os.path.join(ROOT, "selfhost", "stage2", "lifter.scm"), XEX,
    ], check=True, cwd=ATARI)
    mem, segs, run, raw = load_xex(XEX)
    seg = [d for a, b, d in segs if a == ORG]
    if not seg:
        print("FAIL: lifter.xex has no $4000 segment")
        return 1
    prog = seg[0]
    if len(prog) > QUEUE_BASE - ORG:
        print(f"FAIL: lifter code {len(prog)} bytes overlaps queue at $6000")
        return 1
    spec = importlib.util.spec_from_file_location(
        "closure_runtime", os.path.join(ROOT, "selfhost", "stage2", "closure_runtime.py"))
    cr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cr)
    dispatcher = bytes(cr.DISPATCHER)
    prep = open(PREP_SRC, "rb").read()
    finish = open(FINISH_SRC, "rb").read()
    if len(finish) > FINISH_LEN:
        print(f"FAIL: finish service {len(finish)} bytes > {FINISH_LEN}")
        return 1
    data = bytearray(prog)
    data.extend(b"\x00" * (DISPATCHER_ADDR - ORG - len(data)))
    data.extend(dispatcher)
    # Symbol-name column table for the macro matcher at $7800.
    lows = [0, 224, 192, 160, 128, 96, 64, 32]
    highs = [0, 0, 1, 2, 3, 4, 5, 6]
    for i in range(8):
        data[NAME_TABLE - ORG + i] = lows[i]
        data[NAME_TABLE - ORG + 8 + i] = highs[i]
    data.extend(b"\x00" * (PREP_ADDR - ORG - len(data)))
    data.extend(prep)
    data.extend(b"\x00" * (FINISH_ADDR - ORG - len(data)))
    data.extend(finish)
    data.extend(b"\x00" * (FINISH_LEN - len(finish)))
    with open(BIN, "wb") as f:
        f.write(data)
    print(f"lifter program {len(prog)} bytes (${ORG:04X}-${ORG+len(prog)-1:04X})")
    print(f"bank-lifter.bin {len(data)} bytes; dispatcher $7E00/"
          f"{len(dispatcher)}, prep $7F00/{len(prep)}, "
          f"finish $7F90/{len(finish)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
