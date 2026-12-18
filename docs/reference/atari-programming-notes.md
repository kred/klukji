# Atari 8-bit programming notes

These notes collect the hardware and systems material used by the native
applications in this repository, starting with Scribe. They are deliberately
more detailed than the quick reference: the point is to preserve the concrete
register values, memory constraints, and techniques that make an Atari program
feel like it belongs on the machine.

Primary sources are linked at the end. The most useful single documents are
the Altirra Hardware Reference Manual, *Mapping the Atari*, *De Re Atari*, the
SpeedScript source, and the Last Word manual.

## What the real applications did

| Program | Screen and structure | Lesson |
| --- | --- | --- |
| SpeedScript | ANTIC mode 3, one command line, 18 text lines; direct screen writes; contiguous text buffer; DLI-colored command line | Re-render the visible page, clear only line tails, and keep CIO out of the drawing loop |
| AtariWriter | Full-screen menu; message window; line/column indicator; inverse prompts; beeps | Native feedback is a message line, a short beep, and a plain Y/N confirmation |
| PaperClip | Status line with `Free:`, `Paste:`, `Col:`, `Line:`; command line; two windows; auto-save | A persistent status line and a command/help line carry most of the UI |
| Atari Program-Text Editor | 20-line text window, inverse error row, 3-line command window; logical lines vs physical rows | Twenty text rows plus status/help is a proven 24-row layout |
| The Last Word | 20-line edit window, two status lines, gap buffer, horizontal window, PMG/inverse cursor | The gap buffer is the proven way to avoid insert slowdown near the top of a large file |

The common pattern is a character-cell UI, not a window system: an inverse
top or bottom bar, a stable message row, one-line help, and keyboard-first
commands. Destructive actions get a small centered confirmation, not a
graphical dialog.

## Display and memory layout

A practical 130XE layout for a 40-column editor:

```text
$2000-$3FFF   code and tables
$4000-$7FFF   130XE bank window, or a plain 16K text buffer on 48K machines
$8000-$83BF   mode-2 screen (960 bytes)
$8400-$87BF   optional second screen/buffer
$8800-$8BFF   1K character set
$8C00-$8CFF   display list
$9000-$97FF   player/missile memory
$A000-$BFFF   extra RAM if BASIC ROM is disabled
```

### ANTIC modes

| Mode | Grid | Scanlines | Colors | Use |
| --- | --- | --- | --- | --- |
| 2 | 40x24 | 8 | 2 | Standard text; inverse via character bit 7 |
| 3 | 40x24 effective 40x19 | 10 | 2 | True descenders; SpeedScript's choice |
| 4 | 40x24 | 8 | 4 playfields + background | Color/tile UI; inverse is not free |
| 5 | 40x12 | 16 | 4 playfields + background | Double-height mode 4 |

Mode 2 is the cheapest native text mode: 8x8 glyphs, 960 bytes of screen,
and inverse video controlled by the high bit of the character name. Mode 3
uses 10 scan lines per row, so 24 rows plus blank lines exceed the 240-line
display budget; SpeedScript uses one command row plus 18 text rows.

A mode-2 display list for screen `$8000`, list `$8C00`:

```text
70 70 70          three blank instructions (24 scan lines)
42 00 80          mode 2 + LMS to $8000
02 x 23           remaining mode-2 rows
41 00 8C          JVB back to $8C00
```

A mode-3 list with 19 rows:

```text
70 70 70
C3 00 80          mode 3 + LMS + DLI
03 x 18
41 00 8C
```

Important constraints:

- The display list must not cross a 1K boundary.
- A playfield line must not cross a 4K boundary; LMS resets the screen
  pointer only at the start of a line, not in the middle.
- The display list can address at most 240 scan lines; adding a JVB can push
  it over and cause alternate blank frames unless the list pointer is
  rewritten every VBI.
- Screen memory for 40x24 is 960 bytes, so `$8000`, `$8400`, `$8800`, and
  `$8C00` are safe page-aligned bases. `$8E00` would cross `$9000`.

### Character codes

Atari has three different code spaces:

- **ATASCII** is the interchange/file code. Printable text is 32..127;
  return is 155 (`$9B`).
- **Internal/screen codes** select a glyph. ATASCII 32..95 map to screen
  codes 0..63; ATASCII 96..127 map to screen codes 96..127; adding 128
  inverts the glyph in modes 2 and 3.
- **Keyboard codes** are raw scan codes in `CH` and `KBCODE`; the OS `K:`
  handler translates an accepted key into ATASCII in `ATACHR` (763) when the
  application asks via CIO GETCH.

Scribe stores ATASCII in its line buffer and translates to screen codes only
when drawing. Saving is then a direct copy, and loading does not have to
reverse a screen-code table.

## Display-list interrupts, VBI, and shadows

- `VDSLST` is `$0200/$0201`. A DLI handler saves registers, optionally waits
  for `WSYNC`, changes one or two color/scroll registers, and ends with
  `RTI`.
- `NMIEN` `$D40E` bit 7 enables the VBI and bit 6 enables DLIs. The usual
  editor setup is `NMIEN=$40` for VBI only, or `$C0` when a DLI is used.
- The OS stage-2 VBI copies shadows to hardware every frame: `SDLSTL` to
  `DLISTL`, `SDMCTL` to `DMACTL`, `CHBAS` to `CHBASE`, `CHACT` to `CHACTL`,
  `GPRIOR` to `PRIOR`, `COLOR0..4` to `COLPF0..3/COLBK`, and the player
  colors. Direct hardware writes are overwritten unless the shadow is also
  updated.
- Write-only registers include `DLISTL/H`, `HSCROL`, `VSCROL`, `PMBASE`, and
  `CHBASE`; keep software copies.
- A DLI on the first text line has very little time left after playfield DMA.
  Put a status-line split on a blank line or the last text line, and keep the
  handler short.
- The OS keyboard click uses `STA WSYNC` and can jitter DLI timing. Disable
  `NOCLIK` if that matters, or accept the native click.

## Player/missile cursor

A PMG block cursor is the native alternative to inverting a screen cell:

- `PMBASE=$90`, `SDMCTL=$3A` (display-list + normal playfield + player DMA +
  single-line resolution), `GRACTL=2`, `PRIOR=1` for players in front.
- Player 0 data starts at `PMBASE+$400`; visible scanline data starts at
  `+$420` (the first 32 bytes are above the display).
- For a 40-column mode-2 screen, one character is 4 color clocks. A cursor at
  column `c` uses `HPOSP0 = 48 + 4*c`; a character cell is 8 player bits, so
  write 8 bytes of `$F0` at the row's data offset to show the left 4 bits.
- Hide the cursor by moving it off-screen or clearing the data; disabling PMG
  DMA alone leaves the last `GRAF` latch visible as stripes.
- Reads at `$D000-$D00F` are collision registers, not positions; keep
  shadows.

Scribe uses the simpler inverse-cell cursor because it costs one read and one
write and needs no PMG DMA. A PMG cursor is the next upgrade when selection or
a non-destructive cursor is needed.

## POKEY keyboard

- `CH` is `$02FC` (764); it holds the raw keyboard code and `$FF` when no key
  is pending. `ATACHR` is `$02FB` (763); the OS `K:` handler puts the
  translated ATASCII there.
- Polling `CH` alone and reading `ATACHR` directly does not work on a real
  Atari: the keyboard IRQ only writes the raw code to `CH`. Open `K:` once on
  IOCB #6, call GETCH only while `CH` is non-empty, and read `ATACHR`. That
  keeps the call non-blocking and gets Shift, Ctrl, arrows, Caps Lock, the OS
  repeat, and the click for free. `read-ch` in `text-lib.scm` does exactly
  this.
- `KBCODE` is `$D209` (53769); bits 0-5 are the scan code and bits 6-7 are
  Shift/Ctrl. `SKSTAT` is `$D20F` (53775); bit 2 is low while a non-modifier
  key is held.
- There is no hardware auto-repeat. The OS uses `KRPDEL` (`$02D9`, default
  48 frames) and `KEYREP` (`$02DA`, default 6) in the VBI. `NOCLIK` is
  `$02DB`.
- The matrix has no diodes; three simultaneous keys can produce a phantom
  fourth. Avoid Ctrl+Shift+letter for critical commands.
- A short feedback beep is a POKEY tone: `AUDC=$A8` for pure tone/volume 8,
  `AUDF` for pitch, then clear `AUDC` after a few frames.

## DOS 2.5 CIO file I/O

IOCB #1 starts at `$0340`; select it by setting `X=$10` and calling `CIOV`
at `$E456`. The fields:

| Field | Offset | Purpose |
| --- | --- | --- |
| `ICCOM` | +2 | 3 open, 5 get record, 7 get bytes, 9 put record, 11 put bytes, 12 close |
| `ICSTA` | +3 | status; bit 7 set on error |
| `ICBAL/H` | +4/+5 | buffer or filename address |
| `ICBLL/H` | +8/+9 | buffer length |
| `ICAX1` | +10 | 4 read, 8 write (truncates), 12 update, 9 append |
| `ICAX2` | +11 | device-specific, normally 0 |

Successful calls return `N=0`, `Y=1`; errors return `N=1` with the DOS error
in `Y`. `ICSTA` also carries the status. A filename must be 8.3 uppercase,
start with a letter, and end with ATASCII EOL (155) or zero. `.COM` is an
executable; use `.TXT` or `.ASC` for documents.

Use block operations, not per-character CIO:

- Open read (mode 4), then `ICCOM=5` repeatedly to read one EOL-terminated
  record into a buffer.
- Open write (mode 8), then `ICCOM=11` with a buffer and length. Mode 8
  truncates an existing file.
- Close (`ICCOM=12`) on every path, including errors. DOS updates the
  directory on close.
- For crash-safe saves, write a `.TMP` file, close it, rename the old file to
  `.BAK`, then rename the `.TMP` to the real name (XIO 32 rename, XIO 33
  delete).

Scribe uses IOCB #7 (base `$03B0`, `X=$70`): filename at `$1D00`,
one-record buffer at `$1D40`, and scratch bytes at `$1DC0/$1DC1`. The `K:`
input name used by `read-ch` shares the text-lib scratch at `$1DC2-$1DC4`.
That range sits between DOS 2.5's resident area (`$0700-$1CFB`) and the
program at `$2000`. Scribe v2's record buffer is 65 bytes, so a 64-column line
and its `$9B` terminator fit without touching the scratch.

## 6502 techniques that matter

| Technique | Use |
| --- | --- |
| Row pointer table or `row*32 + row*8` | Never call a general 16-bit multiply in the redraw loop |
| 256-byte translation table | ATASCII to screen code in one indexed load; avoid per-character branches |
| Direction-aware block move | Copy upward for insert, downward for delete; self-modify the absolute addresses in the inner loop |
| Gap buffer | Free space stays in front of the cursor; insert is O(1) and the cursor can move through a large file without moving the tail on every key |
| Line pointer table | Insert/delete a logical line by shifting 1-byte slot numbers, not 40-byte records |
| RTS trick / jump table | Command and key dispatch without a long `CMP/BNE` chain; store target-1 because `RTS` increments |
| Zero-page state | Pointers, gap bounds, cursor, flags; the 6502 has fast addressing there |
| Unrolled/self-modifying fill | Fast screen clear or row copy; measure before committing |
| DLI status split | Color the message/status row without redrawing it |
| PMG cursor | Move a block cursor without touching screen memory |
| VBI blink | Toggle one cursor cell/PMG position; never redraw the screen in an interrupt |

The important negative lessons:

- A full-screen clear on every key causes flicker. Clear line tails or redraw
  only changed rows.
- A per-character CIO call is much too slow and can disturb the screen. Use
  block I/O.
- A contiguous buffer with a tail move on every insert gets slower as the
  document grows; SpeedScript admits this limitation. A gap buffer or line
  pointer table avoids it.
- The OS `E:` device clears the screen when opened; a full-screen editor owns
  its screen memory directly.
- ATASCII is not a screen code. Storing ATASCII directly in screen memory
  displays the wrong glyphs.
- A 40-column line is 40 bytes, but a file length or buffer offset is a
  16-bit value; byte-only arithmetic will wrap at 255.

## Scribe's current design

Scribe is the first native application built with this material:

- ANTIC mode 2, 40x24, OS ROM font at `$E000`, white text on black.
- Inverse top bar and status/help bars; the cursor is an inverted cell.
- 21 visible text rows, a 128-line document, and a 1-byte-per-line pointer
  table mapping logical lines to 40-byte physical slots. Insert/delete moves
  only 128 slot bytes, not 5 KB of text.
- A 128-entry row-address table at `$5E80` avoids a 16-bit multiply per
  character.
- ATASCII line buffer; `$9B` line endings; CIO block I/O for load/save.
- `Ctrl+S` save and `Ctrl+O` open through a filename prompt that edits the
  CIO name buffer in place; Return accepts, Esc cancels, and `Ctrl+U` clears.
  `Ctrl+N` new, `Ctrl+H` help, `Ctrl+Q` stop; arrows move, Return splits a
  line, Backspace deletes left, `Ctrl+D` deletes a line.

Known limits: 40 columns only, uppercase/lowercase from the OS font, 128
lines, no undo/selection/find, and no gap buffer yet. The next natural steps
are a gap buffer, a proper message/confirmation row, a PMG cursor, and a
mode-3 option for descenders.

## Scribe v2: mode 15 and a 5x8 font

Scribe v2 keeps the same document model but replaces the text screen with a
320x192 one-bit bitmap:

- **ANTIC mode 15 is the 320x192 one-bit map mode.** It uses 40 bytes per
  scanline and one scanline per mode line, so a full screen is 192 mode lines
  and 7,680 bytes. The list has three blank 8-scanline lines, then 192 mode-15
  lines, then JVB. Two LMS instructions are needed: one at `$A000` and one at
  `$B000`, because a 40-byte scanline cannot cross a 4K boundary. The 16 bytes
  at `$AFF0-$AFFF` are unused.
- **A 5x8 cell gives 64x24 characters.** The glyph is 4x6 with one blank
  column and one blank row on each side. The public-domain `4x6.bdf` fixed
  font is stored row-major (eight 96-byte rows), so a glyph lookup is
  `base + glyph` rather than a 16-bit `glyph * 8`.
- **Five-pixel cells start at eight different bit offsets.** Precompute the
  two bytes that place each five-bit pattern at each offset, plus masks that
  preserve neighbouring cells. A glyph row is then a table lookup and two
  AND/OR writes. This is much faster than shifting a 16-bit word seven times
  per pixel row.
- **The theme is a color-register swap.** Mode 15 uses COLPF1 for the 1 bits
  and COLBK for the 0 bits. Dark mode is COLPF1 `$0E` on COLBK `$00`; light
  mode swaps them. The bitmap is unchanged, so the toggle is two register
  writes and a status redraw.
- **The record buffer grows to 65 bytes.** A 64-column line plus `$9B` no
  longer fits the old 64-byte buffer. The CIO scratch moves to `$1DC0/$1DC1`.
- **The document is 168 lines of 64 columns.** The line-pointer table still
  moves one-byte slot numbers, not 10.5 KB of text. The visible window is 21
  lines because the title and status/help rows are part of the 24-row grid.
  The document starts at `$6600`; Scribe v2 redraws only affected rows: the
  bitmap line routine clears a row and plots only characters through the last
  non-space cell, while static title/help bars and unchanged status fields are
  cached.

The memory map, display list, and tests are in the
[Scribe v2 guide](../apps/scribe2.md).

## Spreadsheet and paint notes

The two later applications add a few hardware and design facts worth keeping:

- **ANTIC mode E is a bitmap, not a text mode.** It is 160x192 pixels at four
  colours, one scanline per mode line and 40 bytes per line (7,680 bytes).
  Modes 4 and 5 look similar but are character modes: 960 or 480 bytes of
  screen codes plus a 1 KB font.
- **Mode E cannot cross a 4K boundary in the middle of a line.** A 40-byte
  line does not divide 4096, so a full-screen picture needs a second LMS at
  the first line that starts on the far side of the boundary. Standard
  GRAPHICS 15 lists put that LMS about 102 lines down; the screen data has a
  small hole there, not a continuous 7,680-byte run.
- **MicroPainter `.MIC` is the simple interchange format.** It is the 7,680
  bytes of mode-E screen data followed by four colour bytes in the order
  background, PF0, PF1, PF2. Koala/Micro Illustrator `.PIC` files add a
  header and run-length compression, which is a much larger decoder. Easel
  writes `.MIC` and reads the top 160 lines of a 192-line picture.
- **A PMG player is a good paint cursor.** A two-pixel-wide player at
  `HPOSP0 = 48 + X`, with player DMA at `SDMCTL=$3A`, overlays the bitmap
  without saving or restoring picture bytes. Keep the OS shadow at 559 in
  step or the VBI turns DMA off.
- **Spreadsheet values do not need floating point to be useful.** A signed
  16-bit integer cell, a recursive-descent parser, and a visiting flag give
  arithmetic, ranges, labels, and cycle errors in a few kilobytes. Range
  functions are easier to keep correct when they are separate from the
  general expression parser: a sweep over other cells must not disturb an
  expression that is already in progress.
- **Filename prompts belong in the CIO buffer.** DOS 2.5 expects the name at
  `$1D00`; editing that buffer in place means the title, the prompt, and the
  open call all agree without copying a second string.

## Verification checklist

- Dump the display list and confirm it stays inside one 1K page and under
  240 scan lines.
- Confirm the screen base is page-aligned and every 40-byte row stays inside
  a 4K block.
- Dump `DLISTL/H`, `SDLSTL`, `CHBASE`, `PMBASE`, colors, and shadows.
- Check both `ICSTA` and `Y` on CIO calls; test success, EOF, missing file,
  write-protected disk, and disk full.
- Test insert/delete at the first line, last line, and middle; test a full
  line and a 128-line document.
- Run with DOS 2.5, `atari800 -run`, and a 48K profile as well as a 130XE.
- Measure redraw, scroll, insert, and save time; if a key takes more than a
  frame or two, fix the hot path before adding features.

## Sources

- Avery Lee, [Altirra Hardware Reference Manual](https://www.virtualdub.org/downloads/Altirra%20Hardware%20Reference%20Manual.pdf)
- Ian Chadwick, [Mapping the Atari](https://seriouscomputerist.atariverse.com/media/pdf/book/Mapping%20the%20Atari.pdf)
- Atari, [De Re Atari](https://seriouscomputerist.atariverse.com/media/pdf/book/De%20Re%20Atari.pdf)
- Charles Brannon, [SpeedScript source and manual](https://archive.org/download/ataribooks-speedscript/speedscript_djvu.txt)
- [AtariWriter manual](https://archive.org/download/AtariWriter/AtariWriter_djvu.txt)
- [PaperClip Atari Edition manual](https://archive.org/details/paper-clip-atari-edition-may-1986-batteries-included)
- [Atari Program-Text Editor manual](https://archive.org/details/atari-program-text-editor-apx)
- [The Last Word 2.1 manual](https://atari8.co.uk/wp-content/uploads/2015/03/The-Last-Word-2.1.pdf)
- [Player/Missile DLI tutorial](https://playermissile.com/dli_tutorial/) and
  [scrolling tutorial](https://playermissile.com/scrolling_tutorial/)
- [NESdev RTS trick](https://www.nesdev.org/wiki/RTS_Trick)
- [Codebase64: multiplication by a constant](https://codebase64.net/doku.php?id=base:multiplication_with_a_constant)
  and [advanced optimizing](https://codebase64.net/doku.php?id=base:advanced_optimizing)
- [6502.org self-modifying code thread](https://6502.org/forum/viewtopic.php?t=1255)
- [Atari Graphics File Formats: Micro-Painter, Koala, Raw Screens](https://atari8.com/news/atari-graphics-file-formats)
- [Atarimania filename FAQ](https://www.atarimania.com/machines/atari-400-800-xl-xe/faq/86)
- [Wikipedia: ATASCII](https://en.wikipedia.org/wiki/ATASCII)
