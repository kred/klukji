#!/usr/bin/env python3
"""Build and run the bank-2 overlay trampoline proof."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

BASE = os.path.join(ROOT, "atari", "tests", "tmp", "selfstage1", "OUT.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "k0bank")
BANK = os.path.join(ROOT, "selfhost", "native", "bank-loader.bin")
SRC = os.path.join(ROOT, "selfhost", "native", "compiler.s0")


def main():
    if not os.path.exists(BASE):
        print(f"missing base K0SELF {BASE}")
        return 1
    os.makedirs(WORK, exist_ok=True)
    s = open(SRC).read()
    routine = [0xA9, 0x08, 0x8D, 0x01, 0xD3, 0x20, 0x00, 0x40,
               0xA9, 0x10, 0x8D, 0x01, 0xD3, 0x60]
    insert = "\n".join(
        f"(aset! 47360 {i} {b})" for i, b in enumerate(routine)) + "\n(jsr 47360)\n"
    idx = s.index("(ovl)\n(openin)")
    s = s[:idx] + "(ovl)\n" + insert + "(openin)" + s[idx + len("(ovl)\n(openin)"):]
    with open(os.path.join(WORK, "K0BANK.S0"), "wb") as f:
        for line in s.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    for n in ("OUT.XEX",):
        try:
            os.remove(os.path.join(WORK, n))
        except FileNotFoundError:
            pass
    mem, segs, run, raw = load_xex(BASE)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "K0BANK.S0"), WORK)
    cpu.cio_hook = cio.handle
    cpu.run(250_000_000)
    if cpu.mem[53760] != 42 or not os.path.exists(os.path.join(WORK, "OUT.XEX")):
        print(f"FAIL: bank K0 build marker {cpu.mem[53760]} error {cpu.mem[53761]}")
        return 1
    bank_k0 = os.path.join(WORK, "K0BANK.XEX")
    os.replace(os.path.join(WORK, "OUT.XEX"), bank_k0)

    test = "(poke 2304 7)\n(while (= 1 1) 0)\n"
    with open(os.path.join(WORK, "IN.S0"), "wb") as f:
        for line in test.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    mem, segs, run, raw = load_xex(bank_k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cpu.banks[2][0:len(open(BANK, "rb").read())] = open(BANK, "rb").read()
    cio = CioFiles(os.path.join(WORK, "IN.S0"), WORK)
    cpu.cio_hook = cio.handle
    cpu.run(100_000_000)
    marker = cpu.mem[0x0900]
    out = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or marker != 42 or not os.path.exists(out):
        print(f"FAIL: bank trampoline marker {marker} K0 {cpu.mem[53760]}")
        return 1
    omem, oseg, orun, oraw = load_xex(out)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(10000)
    print(f"bank-2 trampoline: K0 marker 42, overlay marker $0900={marker}, "
          f"target $0900={ocpu.mem[0x0900]}")
    if ocpu.mem[0x0900] != 7:
        print("FAIL: target output")
        return 1
    print("PASS: PORTB bank-2 call/restore trampoline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
