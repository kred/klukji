#!/usr/bin/env python3
"""Headless tests for Scribe v2, the 64-column mode-15 editor.

The program is executed in the project's 6502 interpreter with the CIO
harness.  Keys are injected as raw Atari key codes in CH.  The screen is decoded from
the 320x192 bitmap and the row-major 5x8 font at $9000.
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
HW = os.path.join(ATARI, "hw-lib.scm")
TEXT = os.path.join(ATARI, "text-lib.scm")
FONT = os.path.join(ATARI, "font5x8.scm")
SRC = os.path.join(ATARI, "scribe2.scm")
K0APP = os.environ.get("K0APP")
OUT = os.path.abspath(K0APP) if K0APP else os.path.join(ATARI, "scribe2.com")
K0 = bool(K0APP)
WORK = os.path.join(ROOT, "tmp", "scribe2")
BUFFER = 0x6600
LINE_MAP = 0x9300
SLOT_LO = 0x93C0
SLOT_HI = 0x9480
FONT_BASE = 0x9000
ROW_LO = 0x9700
ROW_HI = 0x97C0


def build():
    if K0:
        os.makedirs(WORK, exist_ok=True)
        return "using the K0 build"
    os.makedirs(WORK, exist_ok=True)
    env = dict(os.environ, KLUKJI_ABS_BASE="39168")
    r = subprocess.run(
        [BUILD, "-l", "23936", "-a", "40448", HW, TEXT, FONT, SRC, OUT],
        cwd=ATARI, capture_output=True, text=True, env=env)
    if r.returncode:
        raise SystemExit("build failed:\n" + r.stdout + r.stderr)
    return r.stdout


class Scribe2:
    def __init__(self):
        mem, segs, run, raw = load_xex(OUT)
        self.cpu = CPU(mem)
        self.cpu.pc = run
        self.cpu.sp = 0xFD
        self.cio = CioFiles("unused", WORK)
        self.cpu.cio_hook = self.cio.handle
        install(self.cpu)
        self.run(3_000_000)
        self.normal = {}
        self.inverse = {}
        for ch in range(32, 127):
            pats = bytes(self.cpu.mem[FONT_BASE + g * 96 + ch - 32]
                         for g in range(8))
            self.normal[pats] = chr(ch)
            self.inverse[bytes(31 - p for p in pats)] = chr(ch)
        self.normal[bytes(8)] = " "
        self.inverse[bytes([31] * 8)] = " "

    def run(self, steps):
        if K0:
            steps *= 2
        self.cpu.run(self.cpu.steps + steps)

    def key(self, code, steps=8_000_000):
        if K0:
            steps *= 8
        self.cpu.mem[764] = raw_key(code)
        self.cpu.mem[763] = 0
        for _ in range(80):
            self.cpu.run(self.cpu.steps + steps // 80)
            if self.cpu.mem[764] == 255:
                break
        self.run(500_000)
        if K0:
            self.run(1_500_000)

    def type(self, text, steps=8_000_000):
        for code in text.encode("latin-1"):
            self.key(code, steps)

    def wait_for(self, pred, limit=120_000_000, chunk=1_000_000):
        if K0:
            limit *= 2
        deadline = self.cpu.steps + limit
        while self.cpu.steps < deadline:
            self.cpu.run(self.cpu.steps + chunk)
            if pred():
                return True
        return False

    def rowbase(self, y):
        return self.cpu.mem[ROW_LO + y] | (self.cpu.mem[ROW_HI + y] << 8)

    def cell(self, row, col):
        off = (col * 5) & 7
        boff = (col * 5) >> 3
        pats = []
        for yy in range(8):
            base = self.rowbase(row * 8 + yy)
            w = self.cpu.mem[base + boff] << 8
            if boff + 1 < 40:
                w |= self.cpu.mem[base + boff + 1]
            pats.append((w >> (11 - off)) & 31)
        p = bytes(pats)
        if p in self.normal:
            return self.normal[p]
        if p in self.inverse:
            return self.inverse[p]
        return "?"

    def screen_row(self, row):
        return "".join(self.cell(row, c) for c in range(64)).rstrip()

    def screen(self):
        return [self.screen_row(r) for r in range(24)]

    def line(self, n):
        slot = self.cpu.mem[LINE_MAP + n]
        base = BUFFER + slot * 64
        return bytes(self.cpu.mem[base:base + 64]).rstrip()

    def status(self):
        return self.screen_row(22)

    def bottom(self):
        return self.screen_row(23)


def main():
    out = build()
    print(f"build: scribe2.com {os.path.getsize(OUT)} bytes")
    s = Scribe2()

    # The mode-15 list, color pair, row table, font, and shift tables are
    # deterministic; check them before driving the UI.
    assert s.cpu.mem[560] == 0x10 and s.cpu.mem[561] == 0xBE
    dl = 0xBE10
    assert list(s.cpu.mem[dl:dl + 3]) == [0x70, 0x70, 0x70]
    assert list(s.cpu.mem[dl + 3:dl + 6]) == [0x4F, 0x00, 0xA0]
    assert list(s.cpu.mem[dl + 107:dl + 110]) == [0x4F, 0x00, 0xB0]
    assert list(s.cpu.mem[dl + 199:dl + 202]) == [0x41, 0x10, 0xBE]
    assert s.cpu.mem[709] == 14 and s.cpu.mem[712] == 0
    assert s.rowbase(0) == 0xA000 and s.rowbase(101) == 0xAFC8
    assert s.rowbase(102) == 0xB000 and s.rowbase(191) == 0xBDE8
    glyph_a = [s.cpu.mem[FONT_BASE + g * 96 + 33] for g in range(8)]
    assert glyph_a == [0x00, 0x08, 0x14, 0x1C, 0x14, 0x14, 0x00, 0x00], glyph_a
    assert s.cpu.mem[0x9F00 + 1] == 0x08 and s.cpu.mem[0x9600 + 1] == 0x00
    assert s.cpu.mem[0x9F00 + 4 * 32 + 1] == 0x00
    assert s.cpu.mem[0x9600 + 4 * 32 + 1] == 0x80
    assert s.cpu.mem[0x9880] == 0xF8 and s.cpu.mem[0x9880 + 4] == 0x0F
    assert s.cpu.mem[0x9888 + 4] == 0x80

    rows = s.screen()
    assert "SCRIBE V2" in rows[0], rows[0]
    assert "D1:NOTES.TXT" in rows[0], rows[0]
    assert "LINE 001 COL 001 INS" in rows[22], rows[22]
    assert "DARK" in rows[22], rows[22]
    assert "^S SAVE" in rows[23], rows[23]
    assert s.line(0) == b"", s.line(0)

    # Type a short document.  Each character redraws the 64-column line.
    s.type("HI!")
    s.key(155)             # RETURN
    s.type("THERE")
    assert s.line(0) == b"HI!", s.line(0)
    assert s.line(1) == b"THERE", s.line(1)
    assert s.wait_for(lambda: "COL 006" in s.status()), s.status()
    assert s.screen_row(1).startswith("HI!"), s.screen_row(1)
    assert s.screen_row(2).startswith("THERE"), s.screen_row(2)

    s.key(126)             # BACKSPACE
    assert s.line(1) == b"THER", s.line(1)
    s.key(69)              # E
    assert s.line(1) == b"THERE", s.line(1)

    # Save the current name.
    s.key(19)              # CTRL+S
    assert s.wait_for(lambda: s.bottom().startswith("FILE: D1:NOTES.TXT")), \
        s.bottom()
    s.key(155)
    assert s.wait_for(lambda: "D1:NOTES.TXT" in s.cio.named), s.cio.files
    assert s.cio.named["D1:NOTES.TXT"] == b"HI!\x9bTHERE\x9b", \
        s.cio.named["D1:NOTES.TXT"]
    assert s.wait_for(lambda: "SAVED" in s.bottom()), s.bottom()

    # Save-as: clear the prompt, type a new name, accept it.
    s.key(19)
    assert s.wait_for(lambda: s.bottom().startswith("FILE: D1:NOTES.TXT")), \
        s.bottom()
    s.key(21)              # CTRL+U clears the name
    s.type("D1:ALT.TXT")
    s.key(155)
    assert s.wait_for(lambda: "D1:ALT.TXT" in s.cio.named), s.cio.files
    assert s.cio.named["D1:ALT.TXT"] == b"HI!\x9bTHERE\x9b", \
        s.cio.named["D1:ALT.TXT"]
    assert s.wait_for(lambda: "D1:ALT.TXT" in s.screen_row(0)), s.screen_row(0)

    # ESC cancels the prompt without touching the document.
    s.key(19)
    assert s.wait_for(lambda: s.bottom().startswith("FILE: D1:ALT.TXT")), \
        s.bottom()
    s.key(27)
    assert s.wait_for(lambda: "^S SAVE" in s.bottom()), s.bottom()
    assert s.line(0) == b"HI!", s.line(0)

    # New document, then load the saved file.
    s.key(14)              # CTRL+N
    assert s.wait_for(lambda: "LINE 001" in s.status()), s.status()
    assert s.line(0) == b"" and s.line(1) == b"", (s.line(0), s.line(1))

    s.key(15)              # CTRL+O
    assert s.wait_for(lambda: s.bottom().startswith("FILE: D1:ALT.TXT")), \
        s.bottom()
    s.key(155)
    assert s.wait_for(lambda: s.line(0) == b"HI!"), s.line(0)
    assert s.line(1) == b"THERE", s.line(1)
    assert "D1:ALT.TXT" in s.screen_row(0), s.screen_row(0)

    # A missing file reports NO FILE and leaves the current document alone.
    s.key(15)
    assert s.wait_for(lambda: s.bottom().startswith("FILE:")), s.bottom()
    s.key(21)
    s.type("D1:NOPE.TXT")
    s.key(155)
    assert s.wait_for(lambda: "NO FILE" in s.bottom()), s.bottom()
    assert s.line(0) == b"HI!", s.line(0)

    # Light/dark theme changes the mode-15 foreground/background pair.
    s.key(20)              # CTRL+T
    assert s.cpu.mem[709] == 0 and s.cpu.mem[712] == 14, \
        (s.cpu.mem[709], s.cpu.mem[712])
    assert s.wait_for(lambda: "LIGHT" in s.status()), s.status()
    s.run(3_000_000)
    s.key(20)
    assert s.cpu.mem[709] == 14 and s.cpu.mem[712] == 0, \
        (s.cpu.mem[709], s.cpu.mem[712])
    assert s.wait_for(lambda: "DARK" in s.status()), s.status()

    # Load 25 lines, move to the last one, and check the 21-row window.
    lines = b"".join(("L%02d" % i).encode() + b"\x9b" for i in range(1, 26))
    s.cio.named["D1:LINES.TXT"] = lines
    s.key(15)
    assert s.wait_for(lambda: s.bottom().startswith("FILE:")), s.bottom()
    s.key(21)
    s.type("D1:LINES.TXT")
    s.key(155)
    assert s.wait_for(lambda: s.line(0) == b"L01"), s.line(0)
    for _ in range(24):
        s.key(29)          # DOWN
    assert s.wait_for(lambda: "LINE 025" in s.status()), s.status()
    assert s.screen_row(1).startswith("L05"), s.screen_row(1)
    assert s.screen_row(21).startswith("L25"), s.screen_row(21)

    # Help overlay.
    s.key(8)
    assert s.wait_for(lambda: "SCRIBE V2 HELP" in s.screen_row(0)), \
        s.screen_row(0)
    s.key(32)
    assert s.wait_for(lambda: "SCRIBE V2" in s.screen_row(0)), s.screen_row(0)

    # A full 64-column line exercises the 65-byte CIO record and the
    # save/load split at the end of the line.
    s.key(14)
    s.type("ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 2 + "ABCDEFGHIJKL")
    assert len(s.line(0)) == 64, len(s.line(0))
    s.key(19)
    assert s.wait_for(lambda: s.bottom().startswith("FILE:")), s.bottom()
    s.key(21)
    s.type("D1:LONG.TXT")
    s.key(155)
    assert s.wait_for(lambda: "D1:LONG.TXT" in s.cio.named), s.cio.files
    long_data = s.cio.named["D1:LONG.TXT"]
    assert len(long_data) == 65 and long_data[-1] == 0x9B, len(long_data)
    s.key(14)
    s.key(15)
    assert s.wait_for(lambda: s.bottom().startswith("FILE:")), s.bottom()
    s.key(21)
    s.type("D1:LONG.TXT")
    s.key(155)
    assert s.wait_for(lambda: len(s.line(0)) == 64), len(s.line(0))
    assert s.line(0) == long_data[:-1], (s.line(0), long_data[:-1])

    print("PASS: scribe2 boots, edits, saves, loads, themes, scrolls, help")
    return 0


if __name__ == "__main__":
    sys.exit(main())
