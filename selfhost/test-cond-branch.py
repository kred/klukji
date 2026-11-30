#!/usr/bin/env python3
"""Lower and run conditional-branch? from atari/compiler.scm."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
SOURCE = os.path.join(SELF, ".cond-branch-native.scm")
MAP = os.path.join(SELF, ".cond-branch-native.map")
BUILD = os.path.join(SELF, ".cond-branch-build.scm")
RESIDENT = os.path.join(SELF, ".cond-branch.xex")
PARTITIONED = os.path.join(SELF, ".cond-branch-part.xex")
EXPECTED = bytes([0, 1, 1, 1, 1, 1, 1, 1, 1, 0])


def run(args):
    subprocess.run([PY] + args, cwd=SELF, check=True, stdout=subprocess.DEVNULL)


def result(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(5000000)
    return bytes(cpu.mem[0x600:0x60A])


def main():
    run([os.path.join(SELF, "lower-cond-branch.py"), SOURCE, MAP])
    with open(os.path.join(SELF, "native-runtime.scm"), "rb") as runtime:
        prefix = runtime.read()
    with open(os.path.join(SELF, "symbol-runtime.scm"), "rb") as symbols:
        syms = symbols.read()
    with open(SOURCE, "rb") as body:
        data = body.read()
    with open(BUILD, "wb") as out:
        out.write(prefix + syms + data)
    run([os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD, RESIDENT])
    if result(RESIDENT) != EXPECTED:
        raise SystemExit("resident conditional-branch? produced wrong result")
    run([os.path.join(SELF, "partition.py"), COMPILER, BUILD,
         "conditio,string->,mk-sym", PARTITIONED])
    if result(PARTITIONED) != EXPECTED:
        raise SystemExit("partitioned conditional-branch? produced wrong result")
    print("conditional-branch: runtime-interned symbol list, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
