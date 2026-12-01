#!/usr/bin/env python3
"""Build a target with one procedure in bank 2 and one in bank 1."""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BUILD = os.path.join(SELF, ".two-bank-build.scm")
IMAGE = os.path.join(SELF, ".two-bank.xex")


def run():
    spec = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(IMAGE)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio("/dev/null", os.path.join(SELF, ".two-bank.out"),
                  IMAGE + ".ovl2", IMAGE + ".ovl1")
    cpu.cio_hook = cio.handle
    cpu.run(30000000)
    return bytes(cio.output)


def main():
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "expand-runtime.scm", "dos-input.scm",
                 "dos-output.scm", "overlay-load.scm", "overlay-load1.scm",
                 "two-bank-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"),
                    os.path.join(SELF, "bcomp-stage1.xex"), BUILD, IMAGE],
                   check=True, stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "partition2.py"),
                    os.path.join(SELF, "bcomp-stage1.xex"), BUILD,
                    "b2fn", "b1fn", IMAGE],
                   check=True, stdout=subprocess.DEVNULL)
    got = run()
    if got != bytes([0x0B, 0x16]):
        raise SystemExit("two-bank result " + got.hex())
    print("two-bank: bank-2 and bank-1 calls, emulator")
    return 0


if __name__ == "__main__":
    sys.exit(main())
