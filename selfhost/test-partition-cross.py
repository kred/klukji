#!/usr/bin/env python3
"""Verify an overlay call into a resident procedure hidden at $4000-$7FFF."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(SELF, ".partition-cross.scm")
OUTPUT = os.path.join(SELF, "partition-cross.xex")
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")


def main():
    lines = ["(define (filler)"]
    lines += [" (poke 0 0)"] * 2300
    lines += [
        " (return 0))",
        "(define (hidden) (return 42))",
        "(define (caller) (return (call hidden)))",
        "(poke 1536 (call caller))",
        "(label DONE) (goto DONE)",
    ]
    with open(SOURCE, "w") as f:
        f.write("\n".join(lines) + "\n")
    subprocess.run(
        [sys.executable, os.path.join(SELF, "partition.py"),
         COMPILER, SOURCE, "caller", OUTPUT],
        check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(OUTPUT)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(2000000)
    assert cpu.mem[0x600] == 42, hex(cpu.mem[0x600])
    print("partition-cross: overlay called hidden resident code and returned 42")
    return 0


if __name__ == "__main__":
    sys.exit(main())
