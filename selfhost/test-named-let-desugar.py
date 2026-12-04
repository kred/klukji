#!/usr/bin/env python3
"""Compile a host-desugared named let with the compact compiler."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BUILD_GAME = os.path.join(ROOT, "atari", "build-game")
STAGE0 = os.path.join(SELF, ".desugar-stage0.xex")
SRC = os.path.join(SELF, "named-let-host-test.scm")
DESUGARED = os.path.join(SELF, ".named-desugared.scm")
OUT = os.path.join(SELF, ".named-desugared.xex")


def main():
    subprocess.run(
        [BUILD_GAME, "-l", "40960", "tests/empty.scm",
         os.path.join(SELF, "bcomp-overlay2.scm"), STAGE0],
        cwd=os.path.join(ROOT, "atari"), check=True,
        stdout=subprocess.DEVNULL)
    cases = [
        ("named-let-host-test.scm", "explicit return", 10),
        ("named-let-expr-test.scm", "value return", 10),
        ("local-define-test.scm", "local define", 7),
    ]
    for name, label, want in cases:
        src = os.path.join(SELF, name)
        desugared = os.path.join(SELF, ".named-desugared-" + name)
        out = os.path.join(SELF, ".named-desugared-" + name + ".xex")
        subprocess.run(
            ["csi", "-s", os.path.join(SELF, "desugar-named-let.scm"),
             src, desugared], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(
            [PY, os.path.join(SELF, "emu-bcomp.py"), STAGE0, desugared, out],
            check=True, stdout=subprocess.DEVNULL)
        mem, segs, run, raw = load_xex(out)
        cpu = CPU(mem)
        cpu.pc = run
        cpu.run(2000000)
        got = cpu.mem[0x600] | (cpu.mem[0x601] << 8)
        if got != want:
            raise SystemExit("%s (%s) output %d, want %d"
                             % (name, label, got, want))
        print("named-let-desugar: %s -> %d" % (label, want))
    print("named-let-desugar: host lowering cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
