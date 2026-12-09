#!/usr/bin/env python3
"""Build a bank-2 CIO loader K0 and run it with D1:LAYER2.BIN."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

BASE = os.path.join(ROOT, "atari", "tests", "tmp", "selfstage1", "OUT.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "k0bankload")
BANK = os.path.join(ROOT, "selfhost", "native", "bank-loader.bin")
SRC = os.path.join(ROOT, "selfhost", "native", "compiler.s0")
LOADER = [
    0xAD,0x01,0xD3,0x29,0xC3,0x09,0x08,0x8D,0x01,0xD3,0xA9,0x07,0x8D,0x52,0x03,
    0xA9,0x10,0x8D,0x54,0x03,0xA9,0xB1,0x8D,0x55,0x03,0xA9,0x01,0x8D,0x58,0x03,
    0xA9,0x00,0x8D,0x59,0x03,0xA2,0x10,0x20,0x56,0xE4,0xAD,0x58,0x03,0xF0,0x10,
    0xAD,0x10,0xB1,0xA0,0x00,0x91,0xB6,0xE6,0xB6,0xD0,0xD2,0xE6,0xB7,0x4C,0x0A,
    0xB9,0xAD,0x01,0xD3,0x29,0xC3,0x09,0x30,0x8D,0x01,0xD3,0x60,
]
BANKCALL = [
    0xAD,0x01,0xD3,0x29,0xC3,0x09,0x08,0x8D,0x01,0xD3,0x20,0x00,0x40,
    0xAD,0x01,0xD3,0x29,0xC3,0x09,0x30,0x8D,0x01,0xD3,0x60,
]


def main():
    if not os.path.exists(BASE):
        print(f"missing base K0SELF {BASE}")
        return 1
    os.makedirs(WORK, exist_ok=True)
    s = open(SRC).read()
    name = b"D1:LAYER2.BIN\x9b"
    forms = []
    for i, b in enumerate(name):
        forms.append(f"(aset! 45264 {i} {b})")
    forms.append("(openin)")
    forms.append("(aset! 182 0 0)")
    forms.append("(aset! 183 0 64)")
    for i, b in enumerate(LOADER):
        forms.append(f"(aset! 47360 {i} {b})")
    for i, b in enumerate(BANKCALL):
        forms.append(f"(aset! 47488 {i} {b})")
    forms += ["(jsr 47360)", "(poke 850 12)", "(ldx 16)", "(jsr 58454)",
              "(jsr 47488)"]
    inname = b"D1:IN.S0\x9b"
    for i, b in enumerate(inname):
        forms.append(f"(aset! 45264 {i} {b})")
    idx = s.index("(ovl)\n(openin)")
    ins = "(ovl)\n" + "\n".join(forms) + "\n(openin)"
    s = s[:idx] + ins + s[idx + len("(ovl)\n(openin)"):]
    with open(os.path.join(WORK, "K0BANK.S0"), "wb") as f:
        for line in s.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    try:
        os.remove(os.path.join(WORK, "OUT.XEX"))
    except FileNotFoundError:
        pass
    mem, segs, run, raw = load_xex(BASE)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "K0BANK.S0"), WORK)
    cia = open(BANK, "rb").read()
    cio.named["D1:LAYER2.BIN"] = cia
    cpu.cio_hook = cio.handle
    cpu.run(250_000_000)
    if cpu.mem[53760] != 42 or not os.path.exists(os.path.join(WORK, "OUT.XEX")):
        print(f"FAIL: bank loader K0 build marker {cpu.mem[53760]} error {cpu.mem[53761]}")
        return 1
    bank_k0 = os.path.join(WORK, "K0BANKLOAD.XEX")
    os.replace(os.path.join(WORK, "OUT.XEX"), bank_k0)

    test = "(poke 2304 7)\n(while (= 1 1) 0)\n"
    with open(os.path.join(WORK, "IN.S0"), "wb") as f:
        for line in test.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    mem, segs, run, raw = load_xex(bank_k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "IN.S0"), WORK)
    cio.named["D1:LAYER2.BIN"] = cia
    cpu.cio_hook = cio.handle
    cpu.run(100_000_000)
    marker = cpu.mem[0x0900]
    out = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or marker != 42 or not os.path.exists(out):
        print(f"FAIL: bank loader marker {marker} K0 {cpu.mem[53760]} error {cpu.mem[53761]}")
        return 1
    omem, oseg, orun, oraw = load_xex(out)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(10000)
    print(f"bank-2 CIO loader: K0 marker 42, overlay marker $0900={marker}, "
          f"target $0900={ocpu.mem[0x0900]}")
    if ocpu.mem[0x0900] != 7:
        print("FAIL: target output")
        return 1
    print("PASS: D1:LAYER2.BIN loaded into bank 2 via CIO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
