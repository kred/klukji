#!/usr/bin/env python3
"""Compile the unmodified alist helpers with the main compiler."""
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
    cpu.run(3000000)
    got = bytes(cio.output)
    if got != want:
        raise SystemExit("%s: want %s got %s" % (name, want.hex(), got.hex()))


def main():
    build_run("alist-set-portable", bytes([11, 20, 1]))
    build_run("alist-ref-portable", bytes([10, 99]))
    print("alist-portable: set 0B/14/01, ref 0A/63")
    return 0


if __name__ == "__main__":
    sys.exit(main())
