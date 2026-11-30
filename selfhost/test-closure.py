#!/usr/bin/env python3
"""Exercise dynamic funcall, closure values, and mutable capture boxes."""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
NATIVE = os.path.join(SELF, ".filter-list-native.scm")
BUILD = os.path.join(SELF, ".closure-build.scm")
RESIDENT = os.path.join(SELF, ".closure.xex")
PARTITIONED = os.path.join(SELF, ".closure-part.xex")


def decode(data):
    i = 0

    def read():
        nonlocal i
        tag = data[i]
        i += 1
        if tag == 0:
            return []
        if tag == 2:
            v = data[i] | (data[i + 1] << 8)
            i += 2
            return v
        if tag == 3:
            head = read()
            tail = read()
            return [head] + tail if isinstance(tail, list) else (head, tail)
        raise SystemExit("bad dump tag %d" % tag)

    value = read()
    if i != len(data):
        raise SystemExit("dump has trailing bytes")
    return value


def run(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(40000000)
    n1 = cpu.mem[0x61E] | (cpu.mem[0x61F] << 8)
    n2 = cpu.mem[0x67E] | (cpu.mem[0x67F] << 8)
    return (decode(bytes(cpu.mem[0x620:0x620 + n1])),
            decode(bytes(cpu.mem[0x680:0x680 + n2])),
            cpu.mem[0x640], cpu.mem[0x641])


def main():
    subprocess.run([sys.executable, os.path.join(SELF, "lower-filter-list.py"),
                    NATIVE], check=True, stdout=subprocess.DEVNULL)
    parts = []
    for name in ("native-runtime.scm", "ast-runtime.scm", "closure-runtime.scm",
                 ".filter-list-native.scm", "closure-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD,
                    RESIDENT], check=True, stdout=subprocess.DEVNULL)
    want = ([1, 2, 3], [2], 3, 3)
    if run(RESIDENT) != want:
        raise SystemExit("resident closure result differs")
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "fl-pass,funcall1,cb1,cb2", PARTITIONED],
                   check=True, stdout=subprocess.DEVNULL)
    if run(PARTITIONED) != want:
        raise SystemExit("bank-2 closure result differs")
    print("closure: filter-list, dynamic funcall, mutable capture, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
