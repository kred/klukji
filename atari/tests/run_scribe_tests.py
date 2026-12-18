#!/usr/bin/env python3
"""Headless tests for Scribe, the 40-column editor.

The program is executed in the small 6502 interpreter with the same CIO
hook used by the self-hosted compiler probes.  Keys are injected through
CH/ATACHR ($02FC/$02FB), exactly where the OS keyboard handler puts them.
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
SRC = os.path.join(ATARI, "scribe.scm")
K0APP = os.environ.get("K0APP")
OUT = os.path.abspath(K0APP) if K0APP else os.path.join(ATARI, "scribe.com")
K0 = bool(K0APP)
WORK = os.path.join(ROOT, "tmp", "scribe")
BUFFER = 0x6000
SCREEN = 0x8000


def build():
    if K0:
        os.makedirs(WORK, exist_ok=True)
        return "using the K0 build"
    os.makedirs(WORK, exist_ok=True)
    r = subprocess.run(
        [BUILD, "-l", "23936", LIB, os.path.join(ATARI, "text-lib.scm"), SRC, OUT],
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


def line_bytes(cpu, line):
    slot = cpu.mem[24064 + line]
    base = BUFFER + slot * 40
    return bytes(cpu.mem[base:base + 40]).rstrip()


class Scribe:
    def __init__(self):
        mem, segs, run, raw = load_xex(OUT)
        self.cpu = CPU(mem)
        self.cpu.pc = run
        self.cpu.sp = 0xFD
        self.cio = CioFiles("unused", WORK)
        self.cpu.cio_hook = self.cio.handle
        install(self.cpu)
        self.run(2_000_000)  # init-video, clear buffer, first redraw

    def run(self, steps):
        if K0:
            steps *= 2
        self.cpu.run(self.cpu.steps + steps)

    def key(self, code, steps=1_000_000):
        if K0:
            steps *= 8
        self.cpu.mem[764] = raw_key(code)
        self.cpu.mem[763] = 0
        for _ in range(20):
            self.cpu.run(self.cpu.steps + steps // 20)
            if self.cpu.mem[764] == 255:
                break
        self.run(100_000)
        if K0:
            self.run(1_500_000)

    def wait_for(self, pred, limit=30_000_000):
        if K0:
            limit *= 4
        deadline = self.cpu.steps + limit
        while self.cpu.steps < deadline:
            self.cpu.run(self.cpu.steps + 200_000)
            if pred():
                return True
        return False

    def screen(self):
        return screen_text(self.cpu)

    def line(self, n):
        return line_bytes(self.cpu, n)


def main():
    out = build()
    print(f"build: scribe.com {os.path.getsize(OUT)} bytes")
    s = Scribe()

    rows = s.screen()
    assert "SCRIBE" in rows[0], rows[0]
    assert "D1:NOTES.TXT" in rows[0], rows[0]
    assert "LINE 001 COL 001 INS" in rows[22], rows[22]
    assert "^S SAVE" in rows[23], rows[23]
    assert s.line(0) == b"", s.line(0)

    for code in (72, 73, 33, 155, 84, 72, 69, 82, 69):
        s.key(code)
    assert s.line(0) == b"HI!", s.line(0)
    assert s.line(1) == b"THERE", s.line(1)
    assert "LINE 002" in s.screen()[22], s.screen()[22]
    assert s.cpu.mem[SCREEN + 40 + 0] == 40  # H
    assert s.cpu.mem[SCREEN + 40 + 1] == 41  # I
    assert s.cpu.mem[SCREEN + 40 + 2] == 1  # ! (ATASCII 33 -> screen code 1)

    s.key(88)      # X
    s.key(126)     # backspace
    assert s.line(1) == b"THERE", s.line(1)

    s.key(19)      # CTRL+S asks for a name
    assert s.wait_for(lambda: "FILE: D1:NOTES.TXT" in s.screen()[23]), \
        s.screen()[23]
    s.key(155)     # RETURN accepts the current name
    assert s.wait_for(lambda: "D1:NOTES.TXT" in s.cio.named), s.cio.files
    assert s.cio.named["D1:NOTES.TXT"] == b"HI!\x9bTHERE\x9b", \
        s.cio.named["D1:NOTES.TXT"]
    assert s.wait_for(lambda: "SAVED" in s.screen()[23]), s.screen()[23]
    s.run(200_000)

    # SAVE AS: clear the prompt, type a different disk file, accept it.
    s.key(19)
    assert s.wait_for(lambda: "FILE: D1:NOTES.TXT" in s.screen()[23]), \
        s.screen()[23]
    s.key(21)      # CTRL+U clears the filename
    for code in b"D1:ALT.TXT":
        s.key(code)
    s.key(155)
    assert s.wait_for(lambda: "D1:ALT.TXT" in s.cio.named), s.cio.files
    assert s.cio.named["D1:ALT.TXT"] == b"HI!\x9bTHERE\x9b", \
        s.cio.named["D1:ALT.TXT"]
    assert "D1:ALT.TXT" in s.screen()[0], s.screen()[0]

    # ESC cancels a prompt without touching the document.
    s.key(19)
    assert s.wait_for(lambda: "FILE: D1:ALT.TXT" in s.screen()[23]), \
        s.screen()[23]
    s.key(27)
    assert s.wait_for(lambda: "^S SAVE" in s.screen()[23]), s.screen()[23]
    assert s.line(0) == b"HI!", s.line(0)

    s.key(14)      # CTRL+N
    assert s.wait_for(lambda: "LINE 001" in s.screen()[22]), s.screen()[22]
    assert s.line(0) == b"" and s.line(1) == b"", (s.line(0), s.line(1))
    assert "LINE 001" in s.screen()[22], s.screen()[22]

    s.key(15)      # CTRL+O, then choose the file saved above
    assert s.wait_for(lambda: "FILE: D1:ALT.TXT" in s.screen()[23]), \
        s.screen()[23]
    s.key(155)
    assert s.wait_for(lambda: s.line(0) == b"HI!"), s.line(0)
    s.run(200_000)
    assert s.line(1) == b"THERE", s.line(1)
    assert "D1:ALT.TXT" in s.screen()[0], s.screen()[0]

    # A missing file reports NO FILE and leaves the current document alone.
    s.key(15)
    assert s.wait_for(lambda: "FILE:" in s.screen()[23]), s.screen()[23]
    s.key(21)
    for code in b"D1:NOPE.TXT":
        s.key(code)
    s.key(155)
    assert s.wait_for(lambda: "NO FILE" in s.screen()[23]), s.screen()[23]
    assert s.line(0) == b"HI!", s.line(0)

    s.key(8)       # CTRL+H
    assert "SCRIBE HELP" in s.screen()[0], s.screen()[0]
    s.key(32)
    assert "LINE 001" in s.screen()[22], s.screen()[22]

    s.key(29)      # down
    s.key(31)      # right
    assert "LINE 002 COL 002" in s.screen()[22], s.screen()[22]

    print("PASS: scribe boots, edits, saves, loads, help, cursor")
    return 0


if __name__ == "__main__":
    sys.exit(main())
