#!/usr/bin/env python3
"""Build/run K0 bank-2 token-service proof with wrapped source lines."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

BASE = os.path.join(ROOT, "atari", "tests", "tmp", "selfstage1", "OUT.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "k0banktoken")
SRC = os.path.join(ROOT, "selfhost", "native", "compiler.s0")
TOKEN = bytes([0xAD, 0x01, 0xB4, 0x8D, 0x01, 0x09,
               0xAD, 0x00, 0xB6, 0x8D, 0x02, 0x09, 0x60])
LOADER = [
    0xAD,0x01,0xD3,0x29,0xC3,0x09,0x08,0x8D,0x01,0xD3,0xA9,0x07,0x8D,0x52,0x03,
    0xA9,0x10,0x8D,0x54,0x03,0xA9,0xB1,0x8D,0x55,0x03,0xA9,0x01,0x8D,0x58,0x03,
    0xA9,0x00,0x8D,0x59,0x03,0xA2,0x10,0x20,0x56,0xE4,0xAD,0x58,0x03,0xF0,0x10,
    0xAD,0x10,0xB1,0xA0,0x00,0x91,0xB6,0xE6,0xB6,0xD0,0xD2,0xE6,0xB7,0x4C,0x0A,
    0xB9,0xAD,0x01,0xD3,0x29,0xC3,0x09,0x30,0x8D,0x01,0xD3,0x60,
]
BANKCALL = [0xAD,0x01,0xD3,0x29,0xC3,0x09,0x08,0x8D,0x01,0xD3,0x20,0x00,0x40,
            0xAD,0x01,0xD3,0x29,0xC3,0x09,0x30,0x8D,0x01,0xD3,0x60]
MIRROR = [0xA2,0x00,0xBD,0x00,0x70,0x9D,0x00,0xB6,0xBD,0x00,0x72,0x9D,0x00,0xB7,
          0xBD,0x00,0x74,0x9D,0x00,0xB8,0xE8,0x8A,0xCD,0x01,0xB4,0xD0,0xE7,0x20,
          0x80,0xB9,0xA2,0x00,0xBD,0x00,0xB6,0x9D,0x00,0x70,0xBD,0x00,0xB7,0x9D,
          0x00,0x72,0xBD,0x00,0xB8,0x9D,0x00,0x74,0xE8,0x8A,0xCD,0x01,0xB4,0xD0,
          0xE7,0x60]


def wrap(text):
    out = []
    for line in text.splitlines():
        if len(line) <= 200:
            out.append(line)
            continue
        cur = ''
        for w in line.split(' '):
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= 200:
                cur += ' ' + w
            else:
                out.append(cur)
                cur = w
        if cur:
            out.append(cur)
    return '\n'.join(out)


def main():
    s = open(SRC).read()
    forms = []
    for i, b in enumerate(b"D1:LAYER2.BIN\x9b"):
        forms.append(f"(aset! 45264 {i} {b})")
    forms += ["(openin)", "(aset! 182 0 0)", "(aset! 183 0 64)"]
    for i, b in enumerate(LOADER):
        forms.append(f"(aset! 47360 {i} {b})")
    for i, b in enumerate(BANKCALL):
        forms.append(f"(aset! 47488 {i} {b})")
    for i, b in enumerate(MIRROR):
        forms.append(f"(aset! 47616 {i} {b})")
    forms += ["(jsr 47360)", "(poke 850 12)", "(ldx 16)", "(jsr 58454)",
              "(jsr 47488)"]
    for i, b in enumerate(b"D1:IN.S0\x9b"):
        forms.append(f"(aset! 45264 {i} {b})")
    idx = s.index("(ovl)\n(openin)")
    s = s[:idx] + "(ovl)\n" + "\n".join(forms) + "\n(openin)" + s[idx + len("(ovl)\n(openin)"):]
    s = s.replace("(begin (aset! 46081 0 nt)",
                  "(begin (aset! 46081 0 nt) (jsr 47616) (set! nt (abyte 46081 0))", 1)
    s = wrap(s)
    os.makedirs(WORK, exist_ok=True)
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
    cio.named["D1:LAYER2.BIN"] = TOKEN
    cpu.cio_hook = cio.handle
    cpu.run(250_000_000)
    if cpu.mem[53760] != 42 or not os.path.exists(os.path.join(WORK, "OUT.XEX")):
        print(f"FAIL: bank token K0 build marker {cpu.mem[53760]} error {cpu.mem[53761]}")
        return 1
    bank_k0 = os.path.join(WORK, "K0BANKTOKEN.XEX")
    os.replace(os.path.join(WORK, "OUT.XEX"), bank_k0)

    test = "(poke 2304 7)\n"
    with open(os.path.join(WORK, "IN.S0"), "wb") as f:
        for line in test.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    mem, segs, run, raw = load_xex(bank_k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "IN.S0"), WORK)
    cio.named["D1:LAYER2.BIN"] = TOKEN
    cpu.cio_hook = cio.handle
    cpu.run(100_000_000)
    marker = cpu.mem[0x0900]
    nt = cpu.mem[0x0901]
    tok0 = cpu.mem[0x0902]
    out = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or nt == 0 or tok0 != 1 or not os.path.exists(out):
        print(f"FAIL: token service nt={nt} tok0={tok0} K0={cpu.mem[53760]} error={cpu.mem[53761]}")
        return 1
    omem, oseg, orun, oraw = load_xex(out)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(10000)
    print(f"bank-2 token service: K0 marker 42, nt={nt}, token0={tok0}, target={ocpu.mem[0x0900]}")
    if ocpu.mem[0x0900] != 7:
        return 1
    print("PASS: wrapped runpass token mirror through bank 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
