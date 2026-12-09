#!/usr/bin/env python3
"""Run the layer 6e runtime-length quasiquote splicing probe."""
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
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "layer6eprobe")
SRC = os.path.join(ROOT, "selfhost", "native", "tests", "stage6e-runtime-splice.scm")
LOWER = os.path.join(ROOT, "selfhost", "native", "lowerers", "lower-quasi.py")
WANT = [7, 1, 4, 5, 6, 7, 8, 9]


def main():
    if not os.path.exists(K0):
        print(f"missing loader K0 {K0}; run build-k0-loader.py")
        return 1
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
    got = [ocpu.mem[0x0900 + i] for i in range(len(WANT))]
    print(f"layer6e runtime-splice probe {os.path.getsize(path)} bytes, "
          f"$0900..${0x0900 + len(WANT) - 1:04X} = {got} (want {WANT})")
    if got != WANT:
        print("FAIL: runtime-length quasiquote splicing")
        return 1
    print("PASS: runtime-length quasiquote splicing through K0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
