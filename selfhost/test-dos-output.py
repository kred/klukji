#!/usr/bin/env python3
"""Compile and run the native DOS output port under the CIO harness."""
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
BUILD = os.path.join(SELF, ".dos-output-build.scm")
RESIDENT = os.path.join(SELF, ".dos-output.xex")
PARTITIONED = os.path.join(SELF, ".dos-output-part.xex")
INPUT = os.path.join(SELF, ".dos-output.in")
OUTPUT = os.path.join(SELF, ".dos-output.bin")
EXPECTED = b"HELLO"


def run(xex):
    spec = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio(INPUT, OUTPUT)
    cpu.cio_hook = cio.handle
    cpu.run(20000000)
    return bytes(cio.output)


def main():
    with open(INPUT, "w") as f:
        f.write("")
    parts = []
    for name in ("native-runtime.scm", "dos-output.scm",
                 "dos-output-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD,
                    RESIDENT], check=True, stdout=subprocess.DEVNULL)
    if run(RESIDENT) != EXPECTED:
        raise SystemExit("resident DOS output differs")
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "open-out,close-out,put-ch", PARTITIONED],
                   check=True, stdout=subprocess.DEVNULL)
    if run(PARTITIONED) != EXPECTED:
        raise SystemExit("bank-2 DOS output differs")
    print("dos-output: HELLO written, resident and bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
