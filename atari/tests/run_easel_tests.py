#!/usr/bin/env python3
"""Headless tests for Easel, the four-colour paint program.

The canvas is checked byte by byte through the mode-E bitmap address
calculation, including the 16-byte hole at the $B000 boundary.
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
SRC = os.path.join(ATARI, "easel.scm")
K0APP = os.environ.get("K0APP")
OUT = os.path.abspath(K0APP) if K0APP else os.path.join(ATARI, "easel.com")
K0 = bool(K0APP)
WORK = os.path.join(ROOT, "tmp", "easel")
TEXT_BASE = 0xBA00


def build():
    if K0:
        os.makedirs(WORK, exist_ok=True)
        return "using the K0 build"
    os.makedirs(WORK, exist_ok=True)
    env = dict(os.environ, KLUKJI_ABS_BASE="32256")
    r = subprocess.run(
        [BUILD, "-l", "28672", LIB, TEXT, SRC, OUT],
        cwd=ATARI, capture_output=True, text=True, env=env)
    if r.returncode:
        raise SystemExit("build failed:\n" + r.stdout + r.stderr)
    return r.stdout


def screen_text(cpu):
    rows = []
    for row in range(4):
        chars = []
        for col in range(40):
            c = cpu.mem[TEXT_BASE + row * 40 + col] & 0x7F
            if c < 64:
                a = c + 32
            elif c < 96:
                a = c + 64
            else:
                a = c
            chars.append(chr(a) if 32 <= a < 127 else ".")
        rows.append("".join(chars).rstrip())
    return rows


def pixel_addr(x, y):
    if y < 102:
        return 0xA000 + y * 40 + x // 4
    return 0xB000 + (y - 102) * 40 + x // 4


class Easel:
    def __init__(self):
        mem, segs, run, raw = load_xex(OUT)
        self.cpu = CPU(mem)
        self.cpu.pc = run
        self.cpu.sp = 0xFD
        self.cio = CioFiles("unused", WORK)
        self.cpu.cio_hook = self.cio.handle
        install(self.cpu)
        self.x = 80
        self.y = 80
        self.run(3_000_000)

    def run(self, steps):
        if K0:
            steps *= 2
        self.cpu.run(self.cpu.steps + steps)

    def key(self, code, steps=1_200_000):
        if K0:
            steps *= 8
        self.cpu.mem[764] = raw_key(code)
        self.cpu.mem[763] = 0
        for _ in range(40):
            self.cpu.run(self.cpu.steps + steps // 40)
            if self.cpu.mem[764] == 255:
                break
        self.run(120_000)

    def type(self, text):
        for code in text.encode("ascii"):
            self.key(code)

    def move(self, dx, dy, steps=1_200_000):
        code = 31 if dx > 0 else 30 if dx < 0 else None
        for _ in range(abs(dx)):
            self.key(code, steps)
            self.x = min(159, max(0, self.x + (1 if dx > 0 else -1)))
        code = 29 if dy > 0 else 28 if dy < 0 else None
        for _ in range(abs(dy)):
            self.key(code, steps)
            self.y = min(159, max(0, self.y + (1 if dy > 0 else -1)))

    def space(self, steps=2_000_000):
        self.key(32, steps)

    def wait_for(self, pred, limit=80_000_000):
        if K0:
            limit *= 4
        deadline = self.cpu.steps + limit
        while self.cpu.steps < deadline:
            self.cpu.run(self.cpu.steps + 400_000)
            if pred():
                return True
        return False

    def screen(self):
        return screen_text(self.cpu)

    def pixel(self, x, y):
        b = self.cpu.mem[pixel_addr(x, y)]
        return (b >> (2 * (3 - (x % 4)))) & 3


def main():
    out = build()
    print(f"build: easel.com {os.path.getsize(OUT)} bytes")
    s = Easel()

    rows = s.screen()
    assert "EASEL" in rows[0], rows[0]
    assert "D1:EASEL.MIC" in rows[0], rows[0]
    assert "C2 X 080  Y 080" in rows[1], rows[1]
    assert "SPACE DRAW" in rows[2], rows[2]
    assert "S SAVE" in rows[3], rows[3]

    # PMG cursor: PMBASE $80, SDMCTL $3A, player 0 at x=48+80.
    assert s.cpu.mem[54279] == 128, s.cpu.mem[54279]
    assert s.cpu.mem[559] == 58, s.cpu.mem[559]
    assert s.cpu.mem[53248] == 128, s.cpu.mem[53248]
    assert s.cpu.mem[0x8400 + 56] == 0xC0, s.cpu.mem[0x8400 + 56]

    print("stage: boot", flush=True)
    print("stage: pencil", flush=True)
    # Pencil: colour 3, freehand on, move right three pixels.
    s.key(51)      # colour 3
    s.key(80)      # P
    s.space()      # toggle freehand on
    s.move(3, 0)
    assert [s.pixel(80 + i, 80) for i in range(4)] == [3, 3, 3, 3], \
        [s.pixel(80 + i, 80) for i in range(4)]
    s.space()      # toggle off

    print("stage: line", flush=True)
    # Clear, then a line from the current point.
    s.key(88)
    s.run(2_000_000)
    assert all(s.pixel(x, 80) == 0 for x in range(80, 90))
    s.key(76)      # L
    s.space()      # anchor
    s.move(10, 0)
    s.space()      # draw
    s.run(1_000_000)
    assert all(s.pixel(x, 80) == 3 for x in range(83, 94)), \
        [s.pixel(x, 80) for x in range(83, 94)]

    print("stage: rect", flush=True)
    # Rectangle outline.
    s.key(88)
    s.run(2_000_000)
    s.key(82)      # R
    s.space()
    s.move(10, 10)
    s.space()
    s.run(1_000_000)
    assert s.pixel(93, 80) == 3 and s.pixel(103, 90) == 3
    assert s.pixel(98, 80) == 3 and s.pixel(93, 85) == 3
    assert s.pixel(98, 85) == 0

    print("stage: filled", flush=True)
    # Filled rectangle.
    s.key(88)
    s.run(2_000_000)
    s.key(70)      # F
    s.space()
    s.move(5, 5)
    s.space()
    s.run(1_000_000)
    assert s.pixel(103, 90) == 3 and s.pixel(108, 95) == 3
    assert s.pixel(105, 92) == 3

    print("stage: circle", flush=True)
    # Circle outline: radius is the larger axis distance.
    s.key(88)
    s.run(2_000_000)
    s.key(67)      # C
    s.space()
    s.move(10, 0)
    s.space()
    s.run(2_000_000)
    assert s.pixel(118, 95) == 3 and s.pixel(108, 105) == 3
    assert s.pixel(108, 95) == 0

    print("stage: bucket", flush=True)
    # Bucket inside a box.
    s.key(88)
    s.run(2_000_000)
    s.key(82)
    s.space()
    s.move(10, 10)
    s.space()
    s.run(1_000_000)
    s.move(-5, -5)
    s.key(66)      # B
    s.space()
    s.run(12_000_000)
    assert s.pixel(123, 100) == 3, s.pixel(123, 100)
    assert s.pixel(118, 95) == 3, s.pixel(118, 95)
    assert s.pixel(117, 94) == 0, s.pixel(117, 94)

    print("stage: save", flush=True)
    # Save the picture; check the .MIC size and palette.
    s.key(19)
    assert s.wait_for(lambda: "FILE: D1:EASEL.MIC" in s.screen()[3]), \
        s.screen()[3]
    s.key(155, 4_000_000)
    assert s.wait_for(lambda: "D1:EASEL.MIC" in s.cio.named), s.cio.files
    data = s.cio.named["D1:EASEL.MIC"]
    assert len(data) == 7684, len(data)
    assert list(data[-4:]) == [0, 44, 14, 156], list(data[-4:])
    assert s.wait_for(lambda: "SAVED" in s.screen()[3]), s.screen()[3]

    # Save-as under another name.
    s.key(19)
    assert s.wait_for(lambda: "FILE: D1:EASEL.MIC" in s.screen()[3]), \
        s.screen()[3]
    s.key(21)
    s.type("D1:ALT.MIC")
    s.key(155, 4_000_000)
    assert s.wait_for(lambda: "D1:ALT.MIC" in s.cio.named), s.cio.files
    assert "D1:ALT.MIC" in s.screen()[0], s.screen()[0]

    # Clear, then load the saved picture back.
    s.key(88)
    s.run(2_000_000)
    assert s.pixel(123, 100) == 0
    s.key(15)
    assert s.wait_for(lambda: "FILE: D1:ALT.MIC" in s.screen()[3]), \
        s.screen()[3]
    s.key(155, 8_000_000)
    assert s.wait_for(lambda: "LOADED" in s.screen()[3]), s.screen()[3]
    assert s.pixel(123, 100) == 3, s.pixel(123, 100)
    assert s.pixel(118, 95) == 3, s.pixel(118, 95)

    # ESC cancels a prompt and leaves the picture alone.
    s.key(15)
    assert s.wait_for(lambda: "FILE: D1:ALT.MIC" in s.screen()[3]), \
        s.screen()[3]
    s.key(27)
    assert s.wait_for(lambda: "S SAVE" in s.screen()[3]), s.screen()[3]
    assert s.pixel(123, 100) == 3

    # Help overlay.
    s.key(8)
    assert "EASEL HELP" in s.screen()[0], s.screen()[0]
    s.key(32)
    assert "EASEL" in s.screen()[0], s.screen()[0]

    print("PASS: easel draws dots, lines, boxes, circles, fill, save/load, help")
    return 0


if __name__ == "__main__":
    sys.exit(main())
