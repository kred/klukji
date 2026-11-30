#!/usr/bin/env python3
"""Run the extended native reader, resident and from bank 2."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
BUILD = os.path.join(SELF, ".reader-ext-build.scm")
RESIDENT = os.path.join(SELF, ".reader-ext.xex")
PARTITIONED = os.path.join(SELF, ".reader-ext-part.xex")
EXPECTED = bytes([1, 1, 1, 2, 72, 73, 2, 2, 3, 1, 2, 5, 65, 3, 31])


def run(args):
    subprocess.run([PY] + args, cwd=SELF, check=True, stdout=subprocess.DEVNULL)


def result(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(30000000)
    return bytes(cpu.mem[0x600:0x60F])


def main():
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "dos-input.scm",
                 "reader-ext-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    run([os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD, RESIDENT])
    if result(RESIDENT) != EXPECTED:
        raise SystemExit("resident extended reader produced wrong bytes")
    run([os.path.join(SELF, "partition.py"), COMPILER, BUILD,
         "rd-datum,rd-list,rd-rvec", PARTITIONED])
    if result(PARTITIONED) != EXPECTED:
        raise SystemExit("partitioned extended reader produced wrong bytes")
    print("reader-ext: symbol/string/vector/char/hex, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
