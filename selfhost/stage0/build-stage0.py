#!/usr/bin/env python3
"""Build the first Stage-1 compiler with the BASIC Stage-0 compiler.

Stage 0 compiles selfhost/stage0/stage0.s0 (K0M1, a fixed poke compiler).
The result is run on hello.s0 to prove that the generated compiler is alive.
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "k0")
SRC = os.path.join(ROOT, "selfhost", "stage0", "stage0.s0")
sys.path.insert(0, os.path.join(ROOT, "selfhost", "stage0"))
from basic_build import compile_with_basic  # noqa: E402


def main():
    status, out = compile_with_basic(SRC, WORK)
    if status != 42 or not out:
        print(f"Stage 0 failed to build K0M1: status {status}")
        return 1
    k0 = os.path.join(WORK, "K0BASIC.XEX")
    shutil.copyfile(out, k0)
    print(f"K0BASIC.XEX: {os.path.getsize(k0)} bytes")
    return subprocess.call([sys.executable,
                            os.path.join(ROOT, "selfhost", "tests", "run-k0.py"),
                            k0])


if __name__ == "__main__":
    sys.exit(main())
