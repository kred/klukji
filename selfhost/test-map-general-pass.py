#!/usr/bin/env python3
"""Compile named-procedure and multi-list map/for-each lowering."""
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
SOURCE = os.path.join(SELF, "map-general-portable.scm")
XEX = os.path.join(SELF, ".map-general-portable.xex")
OUT = os.path.join(SELF, ".map-general-portable.out")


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
    cpu.run(10000000)
    got = bytes(cio.output)
    want = bytes([0x01, 0x03, 0x0B, 0x16, 0x21])
    if got != want:
        raise SystemExit("map-general: want %s got %s"
                         % (want.hex(), got.hex()))
    print("map-general: named 1/3, two-list 11/22, for-each 33")
    return 0


if __name__ == "__main__":
    sys.exit(main())
