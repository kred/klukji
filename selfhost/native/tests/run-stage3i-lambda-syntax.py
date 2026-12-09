#!/usr/bin/env python3
"""Lift a Scheme lambda probe and run it through K0 + $0B00 closures."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles, atari_eol  # noqa: E402

K0 = os.path.join(ROOT, "atari", "tests", "tmp", "k0loader", "K0M4_LOADER.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "layer3iprobe")
SRC = os.path.join(ROOT, "selfhost", "native", "tests", "stage3i-lambda-syntax.scm")
LIFT = os.path.join(ROOT, "selfhost", "native", "lift-closures.py")
WANT = 8


def main():
    if not os.path.exists(K0):
        print(f"missing loader K0 {K0}; run build-k0-loader.py")
        return 1
    os.makedirs(WORK, exist_ok=True)
    s0 = os.path.join(WORK, "IN.S0")
    generated = subprocess.check_output([sys.executable, LIFT, SRC], text=True)
    atari_eol(s0, generated)
    try:
        os.remove(os.path.join(WORK, "OUT.XEX"))
    except FileNotFoundError:
        pass
    mem, segs, run, raw = load_xex(K0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(s0, WORK)
    cpu.cio_hook = cio.handle
    cpu.run(100_000_000)
    path = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or not os.path.exists(path):
        print(f"FAIL: K0 marker {cpu.mem[53760]} error {cpu.mem[53761]}")
        return 1
    omem, oseg, orun, oraw = load_xex(path)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(100_000)
    got = ocpu.mem[0x0900]
    print(f"layer3i lambda-syntax probe {os.path.getsize(path)} bytes, "
          f"$0900 = {got} (want {WANT})")
    if got != WANT:
        print("FAIL: anonymous lambda lifting")
        return 1
    print("PASS: anonymous lambda + nested capture through K0 closures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
