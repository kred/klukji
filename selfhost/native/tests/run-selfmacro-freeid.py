#!/usr/bin/env python3
"""Run a self-hosted define-macro probe through the bank-2 lifter.

The source is fed directly to K0 (no host macro lowerer).  The bank-2
module stores the template and substitutes arguments before K0 sees the
expanded form.
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "native"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles, atari_eol  # noqa: E402

WORK = os.path.join(ROOT, "atari", "tests", "tmp", "selfmacro-freeid")
SRC = os.path.join(ROOT, "selfhost", "native", "tests", "stage7-selfmacro-freeid.scm")
LIFTER = os.path.join(ROOT, "selfhost", "native", "bank-lifter.bin")
WANT = [41, 99]


def load_builder():
    path = os.path.join(ROOT, "selfhost", "native", "tests", "run-bank-lift.py")
    spec = importlib.util.spec_from_file_location("bank_lift", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    builder = load_builder()
    bank_k0 = builder.build_k0()
    if bank_k0 is None:
        return 1
    os.makedirs(WORK, exist_ok=True)
    inp = os.path.join(WORK, "IN.S0")
    atari_eol(inp, open(SRC).read())
    try:
        os.remove(os.path.join(WORK, "OUT.XEX"))
    except FileNotFoundError:
        pass
    mem, segs, run, raw = load_xex(bank_k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(inp, WORK)
    cio.named["D1:LAYER2.BIN"] = open(LIFTER, "rb").read()
    cpu.cio_hook = cio.handle
    cpu.run(150_000_000)
    out = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or not os.path.exists(out):
        print(f"FAIL: self-hosted macro marker {cpu.mem[53760]} "
              f"error {cpu.mem[53761]} pc ${cpu.pc:04X}")
        return 1
    omem, oseg, orun, oraw = load_xex(out)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(500_000)
    got = [ocpu.mem[0x0900 + i] for i in range(len(WANT))]
    print(f"self-hosted macro probe {os.path.getsize(out)} bytes, "
          f"$0900..$0901 = {got} (want {WANT})")
    if got != WANT:
        print("FAIL: self-hosted macro free-identifier hygiene")
        return 1
    print("PASS: bank-2 self-hosted macro free-identifier hygiene")
    return 0


if __name__ == "__main__":
    sys.exit(main())
