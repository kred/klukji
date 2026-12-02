#!/usr/bin/env python3
"""Compile the full un-stripped decode-instructions pass."""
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
SOURCE = os.path.join(SELF, "decode-full-portable.scm")
XEX = os.path.join(SELF, ".decode-full-portable.xex")
OUT = os.path.join(SELF, ".decode-full-portable.out")


def main():
    env = os.environ.copy()
    # Code ends at $8BDE.  Use $8C00-$9500 for the heap; this is a
    # compiler-only layout and intentionally uses the screen region.
    env["KLUKJI_HEAP_BASE"] = "35840"       # $8C00
    env["KLUKJI_HEAP_LIMIT"] = "38144"      # $9500
    subprocess.run([BUILD_GAME, "-l", "36864", LIB, SOURCE, XEX],
                   check=True, cwd=os.path.join(ROOT, "atari"), env=env,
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
    cpu.run(12000000)
    got = bytes(cio.output)
    want = bytes([0x03, 0x01, 0x05, 0x01, 0x34, 0x12,
                  0x01, 0x03, 0x05, 0x02, 0x01])
    if got != want:
        raise SystemExit("decode-full-pass: want %s got %s"
                         % (want.hex(), got.hex()))
    print("decode-full-pass: symbols, messages, 3 insns, offsets 5/2, 3/1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
