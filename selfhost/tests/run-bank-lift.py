#!/usr/bin/env python3
"""Compile and run a nested/capture lambda probe through the bank-2 lifter."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "stage1"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

BASE = os.path.join(ROOT, "selfhost", "stage1", "K0SELF.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "k0banklift")
SRC = os.path.join(ROOT, "selfhost", "stage1", "compiler.s0")
LIFTER = os.path.join(ROOT, "selfhost", "stage2", "bank-lifter.bin")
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
OLD_RUNPASS = ("(begin (aset! 46081 0 nt) (aset!\n46082 0 tp) "
               "(aset! 46083 0 sn) (jsr 32768) "
               "(set! nt (abyte 46081 0)) (set! tp (abyte 46082 0)) "
               "(compf))")
NEW_RUNPASS = (
    "(begin (aset! 46081 0 nt) (aset! 46082 0 tp) "
    "(aset! 46083 0 sn) (jsr 47616) (set! nt (abyte 46081 0)) "
    "(jsr 47872) "
    "(while (= (abyte 46093 0) 1) "
    "(begin (set! nt (abyte 46081 0)) (jsr 32768) "
    "(set! nt (abyte 46081 0)) (set! tp (abyte 46082 0)) (compf) "
    "(jsr 48896) (jsr 47872))) "
    "(set! nt (abyte 46081 0)) (set! tp (abyte 46082 0)) "
    "(set! sn (abyte 46083 0)) (jsr 32768) "
    "(set! nt (abyte 46081 0)) (set! tp (abyte 46082 0)) (compf))")

RUNPASS_RE = re.compile(r"\(begin \(aset! 46081 0 nt\).*?\(compf\)\)", re.S)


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


def build_k0():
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
    forms += ["(jsr 47360)", "(poke 850 12)", "(ldx 16)", "(jsr 58454)"]
    for addr, val in ((46128, 0), (46129, 0), (46130, 0), (46131, 0),
                      (46132, 0), (46133, 0), (46134, 0), (46135, 0),
                      (46136, 218), (46137, 0),
                      (46086, 0), (46093, 0)):
        forms.append(f"(aset! {addr} 0 {val})")
    for i, b in enumerate(b"D1:IN.S0\x9b"):
        forms.append(f"(aset! 45264 {i} {b})")
    idx = s.index("(ovl)\n(openin)")
    s = s[:idx] + "(ovl)\n" + "\n".join(forms) + "\n(openin)" + s[idx + len("(ovl)\n(openin)"):]
    s, n = RUNPASS_RE.subn(NEW_RUNPASS, s, count=1)
    assert n == 1, "runpass patch target not found"
    s = wrap(s)
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, "K0BANK.S0"), "wb") as f:
        for line in s.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    try:
        os.remove(os.path.join(WORK, "OUT.COM"))
    except FileNotFoundError:
        pass
    mem, segs, run, raw = load_xex(BASE)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "K0BANK.S0"), WORK)
    cio.named["D1:LAYER2.BIN"] = open(LIFTER, "rb").read()
    cpu.cio_hook = cio.handle
    cpu.run(250_000_000)
    if cpu.mem[53760] != 42 or not os.path.exists(os.path.join(WORK, "OUT.COM")):
        print(f"FAIL: bank lift K0 build marker {cpu.mem[53760]} error {cpu.mem[53761]}")
        return None
    bank_k0 = os.path.join(WORK, "K0BANKLIFT.XEX")
    os.replace(os.path.join(WORK, "OUT.COM"), bank_k0)
    return bank_k0


def run_case(bank_k0, name, lines, want):
    path = os.path.join(WORK, name + ".S0")
    with open(path, "wb") as f:
        for line in lines:
            f.write(line.encode("latin-1") + b"\x9b")
    mem, segs, run, raw = load_xex(bank_k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(path, WORK)
    cio.named["D1:LAYER2.BIN"] = open(LIFTER, "rb").read()
    cpu.cio_hook = cio.handle
    cpu.run(150_000_000)
    out = os.path.join(WORK, "OUT.COM")
    if cpu.mem[53760] != 42 or not os.path.exists(out):
        print(f"FAIL {name}: lifter marker {cpu.mem[53760]} "
              f"error {cpu.mem[53761]} pc ${cpu.pc:04X}")
        return False
    omem, oseg, orun, oraw = load_xex(out)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(2_000_000)
    got = ocpu.mem[0x0900]
    print(f"{name}: OUT.COM {len(oraw)} bytes, $0900 = {got} (want {want})")
    try:
        os.remove(out)
    except FileNotFoundError:
        pass
    if got != want:
        print(f"FAIL: {name}")
        return False
    return True


def main():
    bank_k0 = build_k0()
    if bank_k0 is None:
        return 1
    nested = [
        "(defun make (n) (begin (lambda (m) (lambda (x) (+ (+ n m) x)))))",
        "(define f 0)",
        "(define g 0)",
        "(set! f (make 5))",
        "(set! g (call1 f 3))",
        "(poke 2304 (call1 g 4))",
        "(while (= 1 1) 0)",
    ]
    letstar = [
        "(defun make (n)",
        "  (begin (let* ((m (+ n 1)) (k (+ m 1)))",
        "    (lambda (x) (+ (+ n m) (+ k x))))))",
        "(define f 0)",
        "(set! f (make 5))",
        "(poke 2304 (call1 f 4))",
        "(while (= 1 1) 0)",
    ]
    letplain = [
        "(defun make (n)",
        "  (begin (let ((m (+ n 1)))",
        "    (lambda (x) (+ (+ n m) x)))))",
        "(define f 0)",
        "(set! f (make 5))",
        "(poke 2304 (call1 f 4))",
        "(while (= 1 1) 0)",
    ]
    named = [
        "(defun make (n)",
        "  (begin (let loop ((m n))",
        "    (lambda (x) (+ (+ n m) x)))))",
        "(define f 0)",
        "(set! f (make 5))",
        "(poke 2304 (call1 f 4))",
        "(while (= 1 1) 0)",
    ]
    ok = run_case(bank_k0, "NESTED", nested, 12)
    ok = run_case(bank_k0, "LETSTAR", letstar, 22) and ok
    ok = run_case(bank_k0, "LET", letplain, 15) and ok
    ok = run_case(bank_k0, "NAMED", named, 14) and ok
    if not ok:
        return 1
    print("PASS: bank-2 lifter injects runtime, handles let, let*, named let")
    return 0


if __name__ == "__main__":
    sys.exit(main())
