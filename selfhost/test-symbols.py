#!/usr/bin/env python3
"""Run the native static symbol table, resident and from bank 2."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
BUILD = os.path.join(SELF, ".symbol-build.scm")
RESIDENT = os.path.join(SELF, ".symbol.xex")
PARTITIONED = os.path.join(SELF, ".symbol-part.xex")
EXPECTED = bytes([1, 2, 0, 1, 1, 0, 3, 66, 80, 76, 3, 66, 77, 73])


def run(args):
    subprocess.run([PY] + args, cwd=SELF, check=True, stdout=subprocess.DEVNULL)


def result(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(10000000)
    return bytes(cpu.mem[0x600:0x60E])


def main():
    with open(os.path.join(SELF, "native-runtime.scm"), "rb") as a:
        runtime = a.read()
    with open(os.path.join(SELF, "symbol-runtime.scm"), "rb") as b:
        symbols = b.read()
    with open(os.path.join(SELF, "symbol-native-test.scm"), "rb") as c:
        test = c.read()
    with open(BUILD, "wb") as out:
        out.write(runtime + symbols + test)
    run([os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD, RESIDENT])
    if result(RESIDENT) != EXPECTED:
        raise SystemExit("resident symbol table produced wrong bytes")
    run([os.path.join(SELF, "partition.py"), COMPILER, BUILD, "sym-add",
         PARTITIONED])
    if result(PARTITIONED) != EXPECTED:
        raise SystemExit("partitioned symbol table produced wrong bytes")
    print("symbols: BPL/BMI interned ids and names, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
