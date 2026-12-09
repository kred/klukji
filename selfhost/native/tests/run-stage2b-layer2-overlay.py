#!/usr/bin/env python3
"""Run the layer-2 S0 probe through the real $8000 overlay."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

K0 = os.path.join(ROOT, "atari", "tests", "tmp", "k0loader", "K0M4_LOADER.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "layer2probe")
SRC = os.path.join(ROOT, "selfhost", "native", "tests", "stage2b-layer2-overlay.scm")
OVERLAY = os.path.join(ROOT, "selfhost", "native", "expander.bin")
WANT = [5, 5, 10, 7]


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
    got = [ocpu.mem[0x0900 + i] for i in range(4)]
    print(f"layer2 overlay probe {os.path.getsize(path)} bytes, "
          f"$0900..$0903 = {got} (want {WANT})")
    if got != WANT:
        print("FAIL: let*/letrec/named let/internal define")
        return 1
    print("PASS: let* + letrec + named let + internal define through $8000")
    return 0


if __name__ == "__main__":
    sys.exit(main())
