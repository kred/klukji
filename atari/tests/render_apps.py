#!/usr/bin/env python3
"""Render documentation screenshots from the headless application runs.

Abacus is captured from its mode-2 screen.  Easel is captured from its
mode-E bitmap plus the four text rows, with the PMG cursor drawn as a
white bar.  Text needs a 1 KB OS font dump; set ATARI_OSFONT to its path,
or place one at atari/tests/tmp/osfont.bin.  Run from the repository root
or from atari/.
"""
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.dirname(ROOT)
REPO = os.path.dirname(ATARI)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ATARI, "..", "selfhost", "stage1"))

import run_abacus_tests as abacus_test  # noqa: E402
import run_easel_tests as easel_test  # noqa: E402
import run_scribe2_tests as scribe2_test  # noqa: E402

FONT = 0xE000
FONT_FILE = os.environ.get("ATARI_OSFONT",
                           os.path.join(ROOT, "tmp", "osfont.bin"))
TEXT_BG = (10, 10, 40)
TEXT_FG = (190, 220, 255)
PAINT = {
    0: (0, 0, 0),
    1: (224, 96, 32),
    2: (240, 240, 240),
    3: (64, 192, 224),
}


def text_cell(cpu, base, row, col):
    code = cpu.mem[base + row * 40 + col]
    glyph = code & 0x7F
    inverse = bool(code & 0x80)
    return glyph, inverse


def draw_text_rows(draw, cpu, base, rows, scale, ox=0, oy=0, xscale=None):
    if os.path.exists(FONT_FILE):
        font = open(FONT_FILE, "rb").read()
    else:
        font = bytes(cpu.mem[FONT + i] for i in range(0x400))
        if not any(font):
            raise SystemExit("no OS font: set ATARI_OSFONT to a 1K font dump")
    if xscale is None:
        xscale = scale
    for row in range(rows):
        for col in range(40):
            glyph, inverse = text_cell(cpu, base, row, col)
            for y in range(8):
                bits = font[glyph * 8 + y]
                for x in range(8):
                    on = bool(bits & (0x80 >> x))
                    if inverse:
                        color = TEXT_BG if on else TEXT_FG
                    else:
                        color = TEXT_FG if on else TEXT_BG
                    x0 = ox + (col * 8 + x) * xscale
                    y0 = oy + (row * 8 + y) * scale
                    draw.rectangle([x0, y0, x0 + xscale - 1, y0 + scale - 1],
                                   fill=color)


def save_abacus():
    out = os.path.join(REPO, "docs", "images", "abacus.png")
    abacus_test.build()
    s = abacus_test.Abacus()
    x = y = 0

    def move_to(row, col):
        nonlocal x, y
        while y < row:
            s.key(29)
            y += 1
        while y > row:
            s.key(28)
            y -= 1
        while x < col:
            s.key(31)
            x += 1
        while x > col:
            s.key(30)
            x -= 1

    def put(row, col, text):
        move_to(row, col)
        s.enter(text)

    grid = [
        ("ITEM", "QTY", "PRICE", "TOTAL"),
        ("PENS", "12", "3", "=B2*C2"),
        ("PAPER", "5", "8", "=B3*C3"),
        ("TOTAL", "=SUM(B2:B3)", "=SUM(C2:C3)", "=SUM(D2:D3)"),
    ]
    for r, row in enumerate(grid):
        for c, text in enumerate(row):
            put(r, c, text)
    move_to(1, 3)
    s.run(1_000_000)

    scale = 4
    img = Image.new("RGB", (40 * 8 * scale, 24 * 8 * scale), TEXT_BG)
    draw = ImageDraw.Draw(img)
    draw_text_rows(draw, s.cpu, 0x8000, 24, scale)
    img.save(out)
    print("wrote", out, img.size)
    print("\n".join(s.screen()))


def make_demo_picture(path):
    w, h = 160, 160
    px = [[3 for _ in range(w)] for _ in range(h)]  # cyan sky

    def put(x, y, c):
        if 0 <= x < w and 0 <= y < h:
            px[y][x] = c

    def circle(cx, cy, r, c):
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - r, cx + r + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                    put(x, y, c)

    def rect(x0, y0, x1, y1, c):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                put(x, y, c)

    # Water and horizon.
    rect(0, 106, 159, 159, 0)
    rect(0, 109, 159, 109, 2)
    for y in range(114, 160, 8):
        for x in range(4 + (y % 16), 156, 22):
            rect(x, y, min(159, x + 9), y, 3)
    # Sun.
    circle(122, 36, 20, 2)
    circle(122, 36, 17, 3)
    # Boat: orange hull, white sail.
    for y in range(92, 104):
        half = (104 - y) // 2 + 8
        rect(70 - half, y, 70 + half, y, 1)
    rect(69, 48, 71, 96, 1)
    for y in range(50, 97):
        rect(72, y, 72 + (96 - y) // 2, y, 2)
    # A few clouds.
    for cx, cy in ((28, 24), (48, 18), (80, 28)):
        rect(cx, cy, cx + 14, cy + 4, 2)
        rect(cx + 4, cy - 4, cx + 10, cy - 1, 2)

    data = bytearray()
    for y in range(160):
        for bx in range(40):
            b = 0
            for p in range(4):
                b = (b << 2) | px[y][bx * 4 + p]
            data.append(b)
    data.extend(b"\x00" * (32 * 40))
    data.extend(bytes([0, 44, 14, 156]))
    open(path, "wb").write(data)


def save_easel():
    out = os.path.join(REPO, "docs", "images", "easel.png")
    demo = os.path.join(ROOT, "tmp", "DEMO.MIC")
    os.makedirs(os.path.dirname(demo), exist_ok=True)
    make_demo_picture(demo)
    easel_test.build()
    s = easel_test.Easel()
    s.cio.named["D1:DEMO.MIC"] = open(demo, "rb").read()
    s.key(15)
    s.wait_for(lambda: "FILE:" in s.screen()[3])
    s.key(21)
    s.type("D1:DEMO.MIC")
    s.key(155, 8_000_000)
    s.wait_for(lambda: "LOADED" in s.screen()[3])
    s.move(40, -20)
    s.run(1_000_000)

    scale = 4
    img = Image.new("RGB", (160 * scale, 192 * scale), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    for y in range(160):
        for x in range(160):
            b = s.cpu.mem[easel_test.pixel_addr(x, y)]
            c = (b >> (2 * (3 - (x % 4)))) & 3
            x0, y0 = x * scale, y * scale
            draw.rectangle([x0, y0, x0 + scale - 1, y0 + scale - 1],
                           fill=PAINT[c])
    draw_text_rows(draw, s.cpu, easel_test.TEXT_BASE, 4, scale,
                   oy=160 * scale, xscale=scale // 2)
    # PMG cursor is a two-pixel white bar in the canvas.
    x0 = s.x * scale
    draw.rectangle([x0, 0, x0 + scale - 1, 160 * scale - 1],
                   fill=(255, 255, 255))
    img.save(out)
    print("wrote", out, img.size)
    print("\n".join(s.screen()))


def render_bitmap(cpu, rowbase, scale, bg, fg, path):
    img = Image.new("RGB", (320, 192), bg)
    px = img.load()
    for y in range(192):
        base = rowbase(y)
        for bx in range(40):
            b = cpu.mem[base + bx]
            for bit in range(8):
                if b & (0x80 >> bit):
                    px[bx * 8 + bit, y] = fg
    img = img.resize((320 * scale, 192 * scale), Image.NEAREST)
    img.save(path)
    print("wrote", path, img.size)


def save_scribe2():
    demo = (
        "SCRIBE V2 -- 64 COLUMNS\n"
        "A 320X192 MODE-15 SCREEN WITH A 5X8 CELL.\n"
        "THE GLYPH IS 4X6 WITH A ONE-PIXEL GAP.\n"
        "\n"
        "CTRL+T SWITCHES BETWEEN DARK AND LIGHT.\n"
        "CTRL+S SAVES ANY DOS 2.5 FILE.\n"
        "CTRL+O OPENS ONE; CTRL+N STARTS A NEW PAGE.\n"
        "\n"
        "THE BUFFER HOLDS 192 LINES OF 64 COLUMNS,\n"
        "AND THE WINDOW SCROLLS ONE LINE AT A TIME.\n"
    ).encode("latin-1").replace(b"\n", b"\x9b")
    scribe2_test.build()
    s = scribe2_test.Scribe2()
    s.cio.named["D1:DEMO.TXT"] = demo
    s.key(15)
    assert s.wait_for(lambda: s.bottom().startswith("FILE:")), s.bottom()
    s.key(21)
    s.type("D1:DEMO.TXT")
    s.key(155)
    assert s.wait_for(lambda: s.line(0).startswith(b"SCRIBE V2")), s.line(0)
    s.run(3_000_000)

    out = os.path.join(REPO, "docs", "images", "scribe2.png")
    render_bitmap(s.cpu, s.rowbase, 2, (8, 8, 12), (235, 235, 245), out)
    s.key(20)
    assert s.wait_for(lambda: "LIGHT" in s.status()), s.status()
    s.run(3_000_000)
    out = os.path.join(REPO, "docs", "images", "scribe2-light.png")
    render_bitmap(s.cpu, s.rowbase, 2, (245, 245, 240), (16, 16, 20), out)
    print("\n".join(s.screen()))


def main():
    save_abacus()
    save_easel()
    save_scribe2()
    return 0


if __name__ == "__main__":
    sys.exit(main())
