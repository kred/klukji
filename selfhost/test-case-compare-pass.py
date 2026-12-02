#!/usr/bin/env python3
"""Compile target case and chained comparison support."""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
BUILD_GAME = os.path.join(ROOT, "atari", "build-game")
LIB = os.path.join(SELF, "dos-output.scm")
SOURCE = os.path.join(SELF, "case-compare-portable.scm")
XEX = os.path.join(SELF, ".case-compare-portable.xex")
OUT = os.path.join(SELF, ".case-compare-portable.out")


def main():
    subprocess.run([BUILD_GAME, LIB, SOURCE, XEX], check=True,
                   cwd=os.path.join(ROOT, "atari"),
                   stdout=subprocess.DEVNULL)
    emu = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(emu)
    emu.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(XEX)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio("/dev/null", OUT)
    cpu.cio_hook = cio.handle
    cpu.run(4000000)
    got = bytes(cio.output)
    want = bytes([0x14, 0x1E, 0x01, 0x00, 0x01, 0x01, 0x01, 0x01])
    if got != want:
        raise SystemExit("case-compare: want %s got %s"
                         % (want.hex(), got.hex()))
    print("case-compare: case 20/30, chains true/false, eq? true")
    return 0


if __name__ == "__main__":
    sys.exit(main())
