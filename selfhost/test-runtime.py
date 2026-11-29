#!/usr/bin/env python3
"""Compile and execute the native heap/list/string/vector runtime probe."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
BUILD = os.path.join(SELF, ".native-runtime-build.scm")
OUTPUT = os.path.join(SELF, "native-runtime.xex")


def main():
    with open(BUILD, "w") as out:
        for name in ("native-runtime.scm", "native-runtime-test.scm"):
            with open(os.path.join(SELF, name)) as src:
                out.write(src.read())
    subprocess.run(
        [sys.executable, os.path.join(SELF, "emu-bcomp.py"),
         COMPILER, BUILD, OUTPUT],
        check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(OUTPUT)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(1000000)
    got = cpu.mem[0x600:0x609].hex()
    assert got == "112205450234127856", got
    print("runtime: list/string/vector heap objects OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
