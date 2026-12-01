#!/usr/bin/env python3
"""Verify fixed-size 8 KB bank-2 page loading."""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
PAGE = os.path.join(SELF, ".page-fixed.bin")
BUILD = os.path.join(SELF, ".page-fixed-build.scm")
IMAGE = os.path.join(SELF, ".page-fixed.xex")


def main():
    data = bytes([0x5A]) + bytes([0x33]) * 8190 + bytes([0xC7])
    with open(PAGE, "wb") as f:
        f.write(data)
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "expand-runtime.scm", "dos-input.scm",
                 "dos-output.scm", "page-load-fixed.scm",
                 "page-fixed-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"),
                    os.path.join(SELF, "bcomp-stage1.xex"), BUILD, IMAGE],
                   check=True, stdout=subprocess.DEVNULL)
    spec = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(IMAGE)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio(PAGE, os.path.join(SELF, ".page-fixed.out"))
    cpu.cio_hook = cio.handle
    cpu.run(40000000)
    if bytes(cio.output) != bytes([0x5A, 0xC7]):
        raise SystemExit("page bytes " + bytes(cio.output).hex())
    print("page-fixed: 8 KB copied to bank 2, first/last bytes 5A C7")
    return 0


if __name__ == "__main__":
    sys.exit(main())
