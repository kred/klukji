#!/usr/bin/env python3
"""Prove the K0 pending-form queue: bank-2 arms a form, K0 compiles it first.

The bank-2 module at $4000 watches the mirrored tokens.  When it sees the
probe form (token 2 == 2305) it sets the pending flag $B406.  The $BA00
mirror service is the existing token bridge.  A $BB00 machine service saves
the current tokens, loads the queued tokens, and later restores them; the
small K0 `drain` defun calls the overlay and `compf` for the queued form.

Input  : (poke 2305 7)
Queued : (poke 2304 9)
Result : queued store first, current store second -> $0900=9, $0901=7
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

BASE = os.path.join(ROOT, "atari", "tests", "tmp", "selfstage1", "OUT.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "k0bankqueue")
SRC = os.path.join(ROOT, "selfhost", "native", "compiler.s0")
QUEUE = os.path.join(ROOT, "selfhost", "native", "bank-queue.bin")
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
# Tokens for the queued form (poke 2304 9), captured from K0's tokenizer:
# $7000 type, $7200 value low, $7400 value high.
QTOK = ((0x5000, (1, 5, 3, 3, 2)),
        (0x5100, (9, 3, 0, 9, 9)),
        (0x5200, (0, 0, 9, 0, 0)))
DRAIN_DEF = ("(defun drain () (begin (jsr 47872) "
             "(if (= (abyte 46093 0) 1) (begin (jsr 32768) "
             "(set! nt (abyte 46081 0)) (set! tp (abyte 46082 0)) "
             "(compf) (jsr 48000))) 0))\n")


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
    for addr, vals in QTOK:
        for i, b in enumerate(vals):
            forms.append(f"(aset! {addr} {i} {b})")
    forms += ["(aset! 46088 0 5)", "(aset! 46085 0 0)",
              "(aset! 46086 0 0)", "(aset! 46087 0 0)",
              "(aset! 46093 0 0)"]
    forms += ["(jsr 47360)", "(poke 850 12)", "(ldx 16)", "(jsr 58454)",
              "(jsr 47488)"]
    for i, b in enumerate(b"D1:IN.S0\x9b"):
        forms.append(f"(aset! 45264 {i} {b})")
    idx = s.index("(ovl)\n(openin)")
    s = s[:idx] + "(ovl)\n" + "\n".join(forms) + "\n(openin)" + s[idx + len("(ovl)\n(openin)"):]
    # Feed the bank-2 token bridge, then drain queued forms before compf.
    s = s.replace("(begin (aset! 46081 0 nt)",
                  "(begin (aset! 46081 0 nt) (jsr 47616) "
                  "(set! nt (abyte 46081 0)) (jsr 47872) "
                  "(if (= (abyte 46093 0) 1) (begin (jsr 32768) "
                  "(set! nt (abyte 46081 0)) (set! tp (abyte 46082 0)) "
                  "(compf) (jsr 48000)))", 1)
    # Reset the one-shot arm flag for every compiler pass.
    s = s.replace("(begin (set! eof 0)",
                  "(begin (set! eof 0) (aset! 46085 0 0) (aset! 46086 0 0)", 1)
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
    cio.named["D1:LAYER2.BIN"] = open(QUEUE, "rb").read()
    cpu.cio_hook = cio.handle
    cpu.run(250_000_000)
    if cpu.mem[53760] != 42 or not os.path.exists(os.path.join(WORK, "OUT.XEX")):
        print(f"FAIL: bank queue K0 build marker {cpu.mem[53760]} error {cpu.mem[53761]}")
        return 1
    bank_k0 = os.path.join(WORK, "K0BANKQUEUE.XEX")
    os.replace(os.path.join(WORK, "OUT.XEX"), bank_k0)

    test = "(poke 2305 7)\n"
    with open(os.path.join(WORK, "IN.S0"), "wb") as f:
        for line in test.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    mem, segs, run, raw = load_xex(bank_k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "IN.S0"), WORK)
    cio.named["D1:LAYER2.BIN"] = open(QUEUE, "rb").read()
    cpu.cio_hook = cio.handle
    cpu.run(100_000_000)
    drained = cpu.mem[0xB407]
    pending = cpu.mem[0xB406]
    out = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or drained != 1 or pending != 0 or not os.path.exists(out):
        print(f"FAIL: queue service K0={cpu.mem[53760]} error={cpu.mem[53761]} "
              f"drained={drained} pending={pending} out={os.path.exists(out)}")
        return 1
    omem, oseg, orun, oraw = load_xex(out)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(10000)
    qval = ocpu.mem[0x0900]
    cval = ocpu.mem[0x0901]
    print(f"bank-2 pending-form queue: drained={drained}, queued $0900={qval}, "
          f"current $0901={cval}")
    if qval != 9 or cval != 7:
        print("FAIL: queued/current form order")
        return 1
    print("PASS: bank-2 arms a queued form; K0 compiles it before the current form")
    return 0


if __name__ == "__main__":
    sys.exit(main())
