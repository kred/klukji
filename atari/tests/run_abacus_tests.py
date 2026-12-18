#!/usr/bin/env python3
"""Headless tests for Abacus, the 40-column spreadsheet.

The program runs in the small 6502 interpreter with the same CIO hook used by
the selfhost probes.  Keys are injected as raw Atari key codes in CH ($02FC),
with the OS KEYDEF translation table installed.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.dirname(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ATARI, "..", "selfhost", "stage1"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402
from app_keys import install, raw_key  # noqa: E402

BUILD = os.path.join(ATARI, "build-game")
LIB = os.path.join(ATARI, "hw-lib.scm")
TEXT = os.path.join(ATARI, "text-lib.scm")
SRC = os.path.join(ATARI, "abacus.scm")
K0APP = os.environ.get("K0APP")
OUT = os.path.abspath(K0APP) if K0APP else os.path.join(ATARI, "abacus.com")
K0 = bool(K0APP)
WORK = os.path.join(ROOT, "tmp", "abacus")
SCREEN = 0x9E00
VAL_LO = 0xAA00
VAL_HI = 0xAA80
FLAGS = 0xAB00


def build():
    if K0:
        os.makedirs(WORK, exist_ok=True)
        return "using the K0 build"
    os.makedirs(WORK, exist_ok=True)
    r = subprocess.run(
        [BUILD, "-l", "28928", LIB, TEXT, SRC, OUT],
        cwd=ATARI, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("build failed:\n" + r.stdout + r.stderr)
    return r.stdout


def screen_text(cpu):
    rows = []
    for row in range(24):
        chars = []
        for col in range(40):
            c = cpu.mem[SCREEN + row * 40 + col] & 0x7F
            if c < 64:
                a = c + 32
            elif c < 96:
                a = c + 64
            else:
                a = c
            chars.append(chr(a) if 32 <= a < 127 else ".")
        rows.append("".join(chars).rstrip())
    return rows


class Abacus:
    def __init__(self):
        mem, segs, run, raw = load_xex(OUT)
        self.cpu = CPU(mem)
        self.cpu.pc = run
        self.cpu.sp = 0xFD
        self.cio = CioFiles("unused", WORK)
        self.cpu.cio_hook = self.cio.handle
        install(self.cpu)
        self.run(3_000_000)

    def run(self, steps):
        if K0:
            steps *= 2
        self.cpu.run(self.cpu.steps + steps)

    def key(self, code, steps=600_000):
        if K0:
            steps *= 8
        self.cpu.mem[764] = raw_key(code)
        self.cpu.mem[763] = 0
        for _ in range(30):
            self.cpu.run(self.cpu.steps + steps // 30)
            if self.cpu.mem[764] == 255:
                break
        self.run(100_000)
        if K0:
            self.run(1_500_000)

    def type(self, text):
        for code in text.encode("ascii"):
            self.key(code)

    def enter(self, text):
        self.type(text)
        self.key(155, 3_000_000)

    def wait_for(self, pred, limit=40_000_000):
        if K0:
            limit *= 4
        deadline = self.cpu.steps + limit
        while self.cpu.steps < deadline:
            self.cpu.run(self.cpu.steps + 300_000)
            if pred():
                return True
        return False

    def screen(self):
        return screen_text(self.cpu)

    def value(self, idx):
        return self.cpu.mem[VAL_LO + idx] | (self.cpu.mem[VAL_HI + idx] << 8)

    def flag(self, idx):
        return self.cpu.mem[FLAGS + idx]



def main():
    out = build()
    print(f"build: abacus.com {os.path.getsize(OUT)} bytes")
    s = Abacus()

    rows = s.screen()
    assert "ABACUS" in rows[0], rows[0]
    assert "D1:SHEET.SHT" in rows[0], rows[0]
    assert "A" in rows[1] and "F" in rows[1], rows[1]
    assert "VALUE" in rows[21], rows[21]
    assert "^S SAVE" in rows[22], rows[22]
    assert "RETURN EDIT" in rows[23], rows[23]

    # A1 = 100, A2 = 20, A3 = 3
    s.enter("100")
    assert s.value(0) == 100 and s.flag(0) == 2, (s.value(0), s.flag(0))
    assert "VALUE     100" in s.screen()[21], s.screen()[21]
    s.key(29)  # down
    s.enter("20")
    s.key(29)
    s.enter("3")
    assert s.value(6) == 20 and s.value(12) == 3, (s.value(6), s.value(12))

    # B1 = A1+A2, B2 = A1-A2*3, B3 = AVG(A1:A3)
    s.key(31)  # right, back up to row 1
    s.key(28)
    s.key(28)
    assert s.screen()[20].startswith("B 1:"), s.screen()[20]
    s.enter("=A1+A2")
    assert s.value(1) == 120, s.value(1)
    assert "VALUE     120" in s.screen()[21], s.screen()[21]
    s.key(29)
    s.enter("=A1-A2*3")
    assert s.value(7) == 40, s.value(7)
    s.key(29)
    s.enter("=AVG(A1:A3)")
    assert s.value(13) == 41, s.value(13)

    # C1 = MIN, C2 = MAX, C3 = ABS(B2-100)
    s.key(31)
    s.key(28)
    s.key(28)
    s.enter("=MIN(A1:A3)")
    assert s.value(2) == 3, s.value(2)
    s.key(29)
    s.enter("=MAX(A1:A3)")
    assert s.value(8) == 100, s.value(8)
    s.key(29)
    s.enter("=ABS(B2-100)")
    assert s.value(14) == 60, s.value(14)

    # D1 = (A1+A2)/3, D2 = -A1+5, D3 = SUM(A1:A3)*2
    s.key(31)
    s.key(28)
    s.key(28)
    s.enter("=(A1+A2)/3")
    assert s.value(3) == 40, s.value(3)
    s.key(29)
    s.enter("=-A1+5")
    assert s.value(9) == 65441, s.value(9)  # -95 in two's complement
    s.key(29)
    s.enter("=SUM(A1:A3)")
    assert s.value(15) == 123, s.value(15)

    # Errors: self-reference, division by zero, unknown function.
    s.key(31)
    s.key(28)
    s.key(28)
    s.enter("=E1")
    assert s.flag(4) == 3, s.flag(4)
    s.key(29)
    s.enter("=1/0")
    assert s.flag(10) == 3, s.flag(10)
    s.key(29)
    s.enter("=NOPE(A1)")
    assert s.flag(16) == 3, s.flag(16)
    assert "ERR" in s.screen()[21], s.screen()[21]

    # Direct errors are shown in the grid, and the status bar agrees.
    assert "ERR" in s.screen()[2], s.screen()[2]

    # Save the sheet, then save-as under another name.
    s.key(19)
    assert s.wait_for(lambda: "FILE: D1:SHEET.SHT" in s.screen()[23]), \
        s.screen()[23]
    s.key(155, 2_000_000)
    assert s.wait_for(lambda: "D1:SHEET.SHT" in s.cio.named), s.cio.files
    data = s.cio.named["D1:SHEET.SHT"]
    assert b"A1,100\x9b" in data, data
    assert b"B1,=A1+A2\x9b" in data, data
    assert s.wait_for(lambda: "SAVED" in s.screen()[23]), s.screen()[23]

    s.key(19)
    assert s.wait_for(lambda: "FILE: D1:SHEET.SHT" in s.screen()[23]), \
        s.screen()[23]
    s.key(21)  # CTRL+U
    s.type("D1:ALT.SHT")
    s.key(155, 2_000_000)
    assert s.wait_for(lambda: "D1:ALT.SHT" in s.cio.named), s.cio.files
    assert "D1:ALT.SHT" in s.screen()[0], s.screen()[0]

    # New sheet, then load the saved alternate file.
    s.key(14)
    assert s.wait_for(lambda: s.value(0) == 0), s.value(0)
    assert s.screen()[2].strip() == "", s.screen()[2]

    s.key(15)
    assert s.wait_for(lambda: "FILE: D1:ALT.SHT" in s.screen()[23]), \
        s.screen()[23]
    s.key(155, 3_000_000)
    assert s.wait_for(lambda: s.value(0) == 100), s.value(0)
    assert s.value(1) == 120 and s.value(13) == 41, (s.value(1), s.value(13))
    assert s.value(15) == 123, s.value(15)
    assert s.flag(4) == 3, s.flag(4)
    assert "LOADED" in s.screen()[23], s.screen()[23]

    # ESC at the prompt keeps the current sheet and name.
    s.key(15)
    assert s.wait_for(lambda: "FILE: D1:ALT.SHT" in s.screen()[23]), \
        s.screen()[23]
    s.key(27)
    assert s.wait_for(lambda: "RETURN EDIT" in s.screen()[23]), s.screen()[23]
    assert s.value(0) == 100, s.value(0)

    # Recalculate command leaves the same values.
    s.key(18, 2_000_000)
    assert s.value(0) == 100 and s.value(15) == 123, (s.value(0), s.value(15))

    # Help overlay.
    s.key(8)
    assert "=SUM/AVG" in s.screen()[23], s.screen()[23]
    s.key(32)
    assert "ABACUS" in s.screen()[0], s.screen()[0]

    # Text labels: a label occupies a cell, displays left-aligned, and reads
    # as zero when another formula refers to it.
    s.key(14)
    assert s.wait_for(lambda: s.value(0) == 0), s.value(0)
    s.enter("ITEM")
    assert s.flag(0) == 4, s.flag(0)
    assert "ITEM" in s.screen()[2], s.screen()[2]
    assert "LABEL" in s.screen()[21], s.screen()[21]
    s.key(31)
    s.enter("42")
    s.key(31)
    s.enter("=A1+B1")
    assert s.value(2) == 42, s.value(2)
    assert s.flag(0) == 4 and s.value(0) == 0, (s.flag(0), s.value(0))

    print("PASS: abacus edits, evaluates, labels, errors, saves, loads, help")
    return 0


if __name__ == "__main__":
    sys.exit(main())
