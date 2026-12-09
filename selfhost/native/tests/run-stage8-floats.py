#!/usr/bin/env python3
"""Run the layer 8 software-float lowering probe."""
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
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "layer8floatsprobe")
SRC = os.path.join(ROOT, "selfhost", "native", "tests", "stage8-floats.scm")
LOWER = os.path.join(ROOT, "selfhost", "native", "lowerers", "lower-floats.py")
WANT = [224, 65, 176, 65, 64, 65, 128, 63, 1, 1, 3,
        128, 62, 32, 193, 0, 0, 1, 1, 1, 0, 128, 65]


def main():
    os.makedirs(WORK, exist_ok=True)
    s0 = os.path.join(WORK, "IN.S0")
    generated = subprocess.check_output([sys.executable, LOWER, SRC], text=True)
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
    cpu.run(200_000_000)
    path = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or not os.path.exists(path):
        print(f"FAIL: K0 marker {cpu.mem[53760]} error {cpu.mem[53761]}")
        return 1
    omem, oseg, orun, oraw = load_xex(path)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(200_000)
    got = [ocpu.mem[0x0900 + i] for i in range(len(WANT))]
    print(f"layer8 floats probe {os.path.getsize(path)} bytes, "
          f"$0900..$0919 = {got} (want {WANT})")
    if got != WANT:
        print("FAIL: software floats")
        return 1
    print("PASS: software binary floats through K0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
