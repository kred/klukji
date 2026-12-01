#!/usr/bin/env python3
"""Compile real vector/string passes with the main compiler."""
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


def build_run(name, want):
    source = os.path.join(SELF, name + ".scm")
    xex = os.path.join(SELF, "." + name + ".xex")
    out = os.path.join(SELF, "." + name + ".out")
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
    cpu.run(4000000)
    got = bytes(cio.output)
    if got != want:
        raise SystemExit("%s: want %s got %s" % (name, want.hex(), got.hex()))


def main():
    build_run("resolve-byte-portable", bytes([0x05, 0x20, 0x70, 0x90]))
    build_run("vecstr-portable",
              bytes([0x0A, 0x4D, 0x03, 0x03, 0x42, 0x01]))
    print("vector-pass: resolve-byte 05/20 at word offsets 300/301, heap 70, len 90")
    print("vector-pass: string/vector probe 0A/4D/03/03/42/01")
    return 0


if __name__ == "__main__":
    sys.exit(main())
