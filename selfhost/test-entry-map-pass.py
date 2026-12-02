#!/usr/bin/env python3
"""Compile the unmodified entry-map and fixups-on-boundaries? helpers."""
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


def main():
    source = os.path.join(SELF, "entry-map-portable.scm")
    xex = os.path.join(SELF, ".entry-map-portable.xex")
    out = os.path.join(SELF, ".entry-map-portable.out")
    subprocess.run([BUILD_GAME, LIB, source, xex], check=True,
                   cwd=os.path.join(ROOT, "atari"),
                   stdout=subprocess.DEVNULL)
    emu = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(emu)
    emu.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio("/dev/null", out)
    cpu.cio_hook = cio.handle
    cpu.run(6000000)
    got = bytes(cio.output)
    want = bytes([0x00, 0x00, 0x01, 0x00,
                  0x01, 0x01, 0x01, 0x00])
    if got != want:
        raise SystemExit("entry-map: want %s got %s"
                         % (want.hex(), got.hex()))
    print("entry-map-pass: carry 0/0/1, live 0/1/1, boundaries 1/0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
