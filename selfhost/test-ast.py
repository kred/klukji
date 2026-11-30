#!/usr/bin/env python3
"""Run the tagged source-value layer, resident and from bank 2."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
BUILD = os.path.join(SELF, ".ast-build.scm")
RESIDENT = os.path.join(SELF, ".ast.xex")
PARTITIONED = os.path.join(SELF, ".ast-part.xex")
EXPECTED = bytes([1, 0x34, 0x12, 1, 7, 1, 0, 1, 1, 0, 1, 0])


def run(args):
    subprocess.run([PY] + args, cwd=SELF, check=True, stdout=subprocess.DEVNULL)


def result(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(10000000)
    return bytes(cpu.mem[0x600:0x60C])


def main():
    parts = []
    for name in ("native-runtime.scm", "ast-runtime.scm", "ast-native-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    run([os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD, RESIDENT])
    if result(RESIDENT) != EXPECTED:
        raise SystemExit("resident tagged values produced wrong bytes")
    run([os.path.join(SELF, "partition.py"), COMPILER, BUILD,
         "ast-tag,ast-pair,mk-num", PARTITIONED])
    if result(PARTITIONED) != EXPECTED:
        raise SystemExit("partitioned tagged values produced wrong bytes")
    print("ast: tagged number/symbol/pair/string/vector, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
