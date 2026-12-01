#!/usr/bin/env python3
"""Compile compiler.scm's three fixup resolvers with the main compiler."""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
BUILD_GAME = os.path.join(ROOT, "atari", "build-game")
SOURCE = os.path.join(SELF, "fixup-resolvers-hw.scm")
LIB = os.path.join(SELF, "dos-output.scm")
XEX = os.path.join(SELF, ".fixup-resolvers-hw.xex")
OUT = os.path.join(SELF, ".fixup-resolvers-hw.out")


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
    want = bytes.fromhex("090a2014200e0a142020000000")
    if got != want:
        raise SystemExit("fixup-resolvers-hw: want %s got %s"
                         % (want.hex(), got.hex()))
    print("fixup-resolvers-hw: main compiler output "
          "09/0a/20/14/20/0e/0a/14/20/20/00/00/00")
    return 0


if __name__ == "__main__":
    sys.exit(main())
