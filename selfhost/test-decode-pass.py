#!/usr/bin/env python3
"""Compile the unmodified decode-instructions pass in stripped mode."""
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
SOURCE = os.path.join(SELF, "decode-stripped-portable.scm")
XEX = os.path.join(SELF, ".decode-stripped-portable.xex")
OUT = os.path.join(SELF, ".decode-stripped-portable.out")


def main():
    env = os.environ.copy()
    # Decode's stripped image ends at $75EB; put the heap above it.
    env["KLUKJI_HEAP_BASE"] = "30208"       # $7600
    subprocess.run([BUILD_GAME, LIB, SOURCE, XEX], check=True,
                   cwd=os.path.join(ROOT, "atari"), env=env,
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
    want = bytes([0x03, 0x05, 0x34, 0x12, 0x03])
    if got != want:
        raise SystemExit("decode-pass: want %s got %s"
                         % (want.hex(), got.hex()))
    print("decode-pass: 3 insns, LDA arg 5, JMP $1234, 3 offsets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
