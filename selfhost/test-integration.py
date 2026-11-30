#!/usr/bin/env python3
"""Build one native image with expand-cond, filter-list, and emit!.

This is the multi-pass integration step: the image contains several extracted
compiler.scm functions and runs them in one executable.  The DOS/serializer
front end is deliberately separate because it exceeds the base-memory
compiler-state boundary without overlays.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
BUILD = os.path.join(SELF, ".integration-build.scm")
RESIDENT = os.path.join(SELF, ".integration.xex")
PARTITIONED = os.path.join(SELF, ".integration-part.xex")
EXPECTED = bytes([3, 10, 3, 1, 0x12, 0x34, 0x34, 3])


def run(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(30000000)
    return bytes(cpu.mem[0x640:0x648]), max(end for _, end, _ in segs)


def main():
    for script, out in (("lower-expand-cond.py", ".expand-cond-native.scm"),
                        ("lower-filter-list.py", ".filter-list-native.scm"),
                        ("lower-emit.py", ".emit-native.scm")):
        subprocess.run([sys.executable, os.path.join(SELF, script),
                        os.path.join(SELF, out)], check=True,
                       stdout=subprocess.DEVNULL)
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "closure-runtime.scm", "platform-native.scm",
                 ".expand-cond-native.scm", ".filter-list-native.scm",
                 ".emit-native.scm", "integration-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD,
                    RESIDENT], check=True, stdout=subprocess.DEVNULL)
    got, end = run(RESIDENT)
    if got != EXPECTED:
        raise SystemExit("resident integration image differs")
    if end >= 0xB000:
        raise SystemExit("integration image overlaps the native heap at $B000")
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "ec-pass,fl-pass,funcall1,cb1", PARTITIONED],
                   check=True, stdout=subprocess.DEVNULL)
    got, _ = run(PARTITIONED)
    if got != EXPECTED:
        raise SystemExit("bank-2 integration image differs")
    print("integration: cond + closures + emit in one image, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
