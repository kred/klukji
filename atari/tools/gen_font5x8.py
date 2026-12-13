#!/usr/bin/env python3
"""Generate atari/font5x8.scm from a 4x6 BDF font.

The BDF glyphs are 4 pixels wide and 6 rows tall.  Scribe v2 uses a
5x8 cell: the glyph occupies columns 0..3, column 4 is the inter-character
gap, and the six glyph rows sit at rows 1..6 with one blank row above and
below.  Each row is stored as a 5-bit pattern with bit 4 leftmost.

The input is the public-domain 4x6.bdf from the u8g2 font collection:
https://github.com/olikraus/u8g2/blob/master/tools/font/bdf/4x6.bdf

Usage: gen_font5x8.py 4x6.bdf > font5x8.scm
"""
import sys

def parse_bdf(path):
    glyphs = {}
    enc = None
    rows = None
    in_bitmap = False
    for line in open(path, encoding="latin-1"):
        line = line.rstrip("\n")
        if line.startswith("ENCODING "):
            enc = int(line.split()[1])
        elif line.startswith("BITMAP"):
            in_bitmap = True
            rows = []
        elif in_bitmap and line == "ENDCHAR":
            if enc is not None and rows is not None:
                glyphs[enc] = rows
            enc = None
            rows = None
            in_bitmap = False
        elif in_bitmap:
            rows.append(int(line, 16))
    return glyphs

def cell_rows(rows):
    # Six BDF rows, each 4 pixels in the high nibble.
    out = [0]
    for r in rows[:6]:
        out.append((r >> 3) & 0x1E)
    out.extend([0] * (8 - len(out)))
    return out[:8]

def scheme_string(data):
    return '"' + "".join("\\x%02X;" % b for b in data) + '"'

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "4x6.bdf"
    glyphs = parse_bdf(path)
    glyphs_by_code = []
    for code in range(32, 128):
        rows = glyphs.get(code)
        if rows is None:
            rows = [0] * 6
        glyphs_by_code.append(cell_rows(rows))
    # Row-major layout: row 0 for all 96 glyphs, then row 1, and so on.
    # This lets the 6502 index the font with a byte glyph number instead of
    # a 16-bit glyph*8 offset.
    table = []
    for g in range(8):
        for rows in glyphs_by_code:
            table.append(rows[g])
    assert len(table) == 96 * 8
    print(";;; font5x8.scm -- 4x6 public-domain glyphs in 5x8 cells.")
    print(";;; Generated from the public-domain 4x6.bdf (Misc Fixed) in the u8g2")
    print(";;; font collection by atari/tools/gen_font5x8.py.")
    print(";;; Columns 0..3 are glyph pixels, column 4 is the gap; rows 1..6")
    print(";;; hold the six BDF rows.  Each row is a 5-bit pattern, bit 4 left.")
    print(";;; The table is row-major: eight 96-byte rows, two per chunk.")
    print("(")
    for i in range(4):
        chunk = table[i * 192:(i + 1) * 192]
        print("  (define-abs-word font-chunk%d %s)" % (i, scheme_string(chunk)))
    print(")")

if __name__ == "__main__":
    main()
