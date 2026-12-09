#!/usr/bin/env python3
"""Run the layer-3a first-class named-procedure funcall probe."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

K0 = os.path.join(ROOT, "atari", "tests", "tmp", "k0loader", "K0M4_LOADER.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "layer3probe")
SRC = os.path.join(ROOT, "selfhost", "native", "tests", "stage3-funcall-overlay.scm")
OVERLAY = os.path.join(ROOT, "selfhost", "native", "expander.bin")
WANT = [7, 9]


def main():
    if not os.path.exists(OVERLAY):
        print(f"missing overlay {OVERLAY}; run build-expander.py")
        return 1
    if not os.path.exists(K0):
        print(f"missing loader K0 {K0}; run build-k0-loader.py")
        return 1
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, "IN.S0"), "wb") as f:
        for line in open(SRC).read().splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    try:
        os.remove(os.path.join(WORK, "OUT.XEX"))
    except FileNotFoundError:
        pass
    mem, segs, run, raw = load_xex(K0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "IN.S0"), WORK)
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
    got = [ocpu.mem[0x0900 + i] for i in range(2)]
    print(f"layer3a funcall probe {os.path.getsize(path)} bytes, "
          f"$0900..$0901 = {got} (want {WANT})")
    if got != WANT:
        print("FAIL: named-procedure funcall")
        return 1
    print("PASS: dynamic named-procedure funcall through the overlay")
    return 0


if __name__ == "__main__":
    sys.exit(main())
