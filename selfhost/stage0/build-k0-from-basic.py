#!/usr/bin/env python3
"""Build K0 from source with the BASIC compiler, then close the fixpoint.

This is the long path, kept as the reproducibility proof:

  S0BAS.LST + compiler.s0  -> K0STAGE0.XEX
  K0STAGE0.XEX + compiler.s0 -> K0M4_LOADER.XEX
  K0M4_LOADER.XEX + compiler.s0 -> same K0M4_LOADER.XEX

The checked-in K0SELF.XEX is the short path used by the normal build. Both
paths must agree on the loader.
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "frombasic")
SRC = os.path.join(ROOT, "selfhost", "stage1", "compiler.s0")
sys.path.insert(0, os.path.join(ROOT, "selfhost", "stage0"))
from basic_build import compile_with_basic  # noqa: E402


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def run(args):
    print("+", " ".join(args), flush=True)
    return subprocess.call(args)


def main():
    os.makedirs(WORK, exist_ok=True)
    status, out = compile_with_basic(SRC, os.path.join(WORK, "basic"))
    if status != 42 or not out:
        print(f"FAIL: BASIC compile status {status}")
        return 1
    seed = os.path.join(WORK, "K0STAGE0.XEX")
    os.replace(out, seed)
    print(f"K0STAGE0.XEX: {os.path.getsize(seed)} bytes {sha(seed)[:16]}")

    loader = os.path.join(WORK, "K0M4_LOADER.XEX")
    if run([sys.executable,
            os.path.join(ROOT, "selfhost", "stage1", "build-k0-loader.py"),
            seed, loader]):
        print("FAIL: K0STAGE0 could not compile compiler.s0")
        return 1
    print(f"K0M4_LOADER.XEX: {os.path.getsize(loader)} bytes {sha(loader)[:16]}")

    checkdir = os.path.join(WORK, "selfcheck")
    if run([sys.executable,
            os.path.join(ROOT, "selfhost", "stage1", "self-compile.py"),
            loader, SRC, checkdir]):
        print("FAIL: loader did not self-compile")
        return 1
    again = os.path.join(checkdir, "OUT.XEX")
    if open(loader, "rb").read() != open(again, "rb").read():
        print("FAIL: self-compiled loader differs")
        return 1
    print(f"fixpoint: IDENTICAL {sha(loader)[:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
