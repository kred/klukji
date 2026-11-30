#!/usr/bin/env python3
"""Compile and run the DOS-input reader probe."""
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
BUILD = os.path.join(SELF, ".reader-dos-build.scm")
XEX = os.path.join(SELF, ".reader-dos.xex")
SAMPLE = os.path.join(SELF, "reader-dos-sample.scm")


def main():
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "dos-input.scm", "reader-dos-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD, XEX],
                   check=True, stdout=subprocess.DEVNULL)
    spec = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mem, segs, run, raw = load_xex(XEX)
    cpu = CPU(mem)
    cpu.pc = run
    cio = mod.Cio(SAMPLE, os.path.join(SELF, ".reader-dos.out"))
    cpu.cio_hook = cio.handle
    cpu.run(30000000)
    got = bytes(cpu.mem[0x600:0x60F])
    if got != bytes([1, 1, 1, 2, 72, 73, 2, 2, 3, 1, 2, 5, 65, 3, 31]):
        raise SystemExit("DOS reader produced " + got.hex())
    print("reader-dos: extended form read through D:INPUT.SCM")
    return 0


if __name__ == "__main__":
    sys.exit(main())
