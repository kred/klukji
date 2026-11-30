#!/usr/bin/env python3
"""Verify lifted map/for-each lambdas and read-only captures."""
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
SOURCE = os.path.join(ROOT, "atari", "compiler.scm")
INPUT = os.path.join(SELF, ".higher-order-input.scm")
NATIVE = os.path.join(SELF, ".higher-order-native.scm")
BUILD = os.path.join(SELF, ".higher-order-build.scm")
RESIDENT = os.path.join(SELF, ".higher-order.xex")
PARTITIONED = os.path.join(SELF, ".higher-order-part.xex")
EXPECTED_MAP = [(1, 9), (2, 9), (3, 9)]
EXPECTED_COUNT = 2
EXPECTED_SUM = 4096 + 2 + 8192 + 1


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
    cpu.run(30000000)
    n = cpu.mem[0x61E] | (cpu.mem[0x61F] << 8)
    result = decode(bytes(cpu.mem[0x620:0x620 + n]))
    count = cpu.mem[0x640] | (cpu.mem[0x641] << 8)
    total = cpu.mem[0x642] | (cpu.mem[0x643] << 8)
    return result, count, total


def main():
    spec = importlib.util.spec_from_file_location(
        "lower_expand_cond", os.path.join(SELF, "lower-expand-cond.py"))
    lec = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lec)
    text = open(SOURCE).read()
    with open(INPUT, "w") as f:
        f.write(lec.li.extract(text, "emit-save-frame!") + "\n")
        f.write("(define (map-cons n lst)\n"
                "  (map (lambda (x) (cons x n)) lst))\n")
    subprocess.run([sys.executable, os.path.join(SELF,
                                                 "lower-higher-order.py"),
                    INPUT, NATIVE], check=True, stdout=subprocess.DEVNULL)
    parts = []
    for name in ("native-runtime.scm", "ast-runtime.scm",
                 ".higher-order-native.scm", "higher-order-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD,
                    RESIDENT], check=True, stdout=subprocess.DEVNULL)
    want = (EXPECTED_MAP, EXPECTED_COUNT, EXPECTED_SUM)
    if run(RESIDENT) != want:
        raise SystemExit("resident higher-order result differs")
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "hf1,he1,hf2,hm2", PARTITIONED],
                   check=True, stdout=subprocess.DEVNULL)
    if run(PARTITIONED) != want:
        raise SystemExit("bank-2 higher-order result differs")
    print("higher-order: for-each lifted, map capture, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
