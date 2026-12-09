#!/usr/bin/env python3
"""Build the layer-1 token expander at $8000 and extract its raw image."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
K0 = os.path.join(ROOT, "selfhost", "stage2")
sys.path.insert(0, os.path.join(ATARI, "tests"))
from emu6502 import load_xex  # noqa: E402

XEX = os.path.join(K0, "expander.xex")
BIN = os.path.join(ROOT, "selfhost", "stage2", "expander.bin")


def main():
    subprocess.run(["make", "-C", ATARI, "build-game"], check=True)
    subprocess.run([
        os.path.join(ATARI, "build-game"), "-l", "40960", "-o", "32768",
        os.path.join(ROOT, "selfhost", "stage1", "empty.scm"), os.path.join(ROOT, "selfhost", "stage2", "expander.scm"), XEX,
    ], check=True, cwd=ATARI)
    mem, segs, run, raw = load_xex(XEX)
    seg = [(a, d) for a, b, d in segs if a == 0x8000]
    if not seg:
        print("FAIL: expander.xex has no $8000 segment")
        return 1
    data = seg[0][1]
    if len(data) > 8192:
        print(f"FAIL: overlay is {len(data)} bytes, over 8 KB")
        return 1
    with open(BIN, "wb") as f:
        f.write(data)
    print(f"expander.bin {len(data)} bytes (origin $8000, limit $A000)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
