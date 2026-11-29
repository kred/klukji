#!/usr/bin/env python3
"""Lower and run fixup-position-map's named let, resident and in bank 2."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
SOURCE = os.path.join(SELF, ".named-let-native.scm")
BUILD = os.path.join(SELF, ".named-let-build.scm")
RESIDENT = os.path.join(SELF, ".named-let.xex")
PARTITIONED = os.path.join(SELF, ".named-let-part.xex")
EXPECTED = bytes([5, 2, 0, 1])


def run(args):
    subprocess.run([PY] + args, cwd=SELF, check=True, stdout=subprocess.DEVNULL)


def result(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(10000000)
    return bytes(cpu.mem[0x600:0x604])


def main():
    run([os.path.join(SELF, "lower-named-let.py"), SOURCE])
    with open(os.path.join(SELF, "native-runtime.scm"), "rb") as runtime:
        prefix = runtime.read()
    with open(SOURCE, "rb") as body:
        data = body.read()
    with open(BUILD, "wb") as out:
        out.write(prefix + data)
    run([os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD, RESIDENT])
    if result(RESIDENT) != EXPECTED:
        raise SystemExit("resident named-let helper produced wrong bytes")
    run([os.path.join(SELF, "partition.py"), COMPILER, BUILD, "fixup-po",
         PARTITIONED])
    if result(PARTITIONED) != EXPECTED:
        raise SystemExit("partitioned named-let helper produced wrong bytes")
    print("named-let: fixup-position-map reversed pairs, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
