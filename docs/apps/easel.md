# Easel: a four-colour paint program

![Easel showing a loaded picture](../images/easel.png)

*Easel with a loaded MicroPainter-style picture. The PMG cursor is the vertical
white bar; the status row shows its position and the current tool.*

Easel is a small paint program in the spirit of Koala Painter and Micro
Illustrator. The picture is 160×160 pixels in ANTIC mode E (BASIC GRAPHICS 15),
four colours, with four text rows at the bottom for the title, status, and key
reminders. It draws with the keyboard, saves ordinary `.MIC` pictures, and
loads pictures made by other Atari paint programs.

The interesting part for a reader is the display list and memory layout: a
mode-E screen is one scanline per mode line and 40 bytes per line, so the
bitmap is split around the `$B000` 4K boundary, and a PMG player is used as the
cursor so the pointer never writes into the picture.

## Build and run

From the repository root:

```sh
make easel
atari800 -xl -nobasic -run atari/easel.com
```

Or from `atari/`:

```sh
make easel.com
atari800 -xl -nobasic -run easel.com
```

The current build is 18,729 bytes of code and ends at `$6928`. It uses 64 of
the 75 zero-page bytes and 58 bytes of its static arena at `$7E00-$7E39`
(including the dedicated `save-err` variable; `cur-x` starts at `$7E00`).

## Keys

| Key | Action |
| --- | --- |
| Arrows | Move the cursor one pixel |
| Space | Use the current tool |
| `P` | Pencil (freehand) |
| `L` | Line |
| `R` | Rectangle outline |
| `F` | Filled rectangle |
| `C` | Circle outline |
| `B` | Bucket fill |
| `0`–`3` | Choose colour: black, orange, white, cyan |
| `X` | Clear the picture |
| `S` | Save; asks for a filename |
| `O` | Load; asks for a filename |
| `H` | Help overlay |
| `Q` | Stop with the "press RESET" message |

Pencil is a toggle: press Space to start freehand drawing, move with the
arrows, then press Space again to stop. Line, rectangle, and circle are
two-step tools: press Space to set the anchor, move to the other corner or
radius, then press Space again to draw. Bucket fills as soon as Space is
pressed.

The status row shows `C` and the colour number, `X`/`Y` coordinates, the tool
name, `DRAW` when freehand is on, and `ANCH` when an anchor is waiting.

## Screen and memory

```text
$8500-$88FF   flood-fill stack, 512 (x,y) pairs
$7E00-$7E39   static variables, including save-err
$8000-$83FF   PMG base; player 0 data starts at $8400
$8C00-$8CAF   display list
$A000-$AFEF   bitmap, lines 0..101
$B000-$B90F   bitmap, lines 102..159
$BA00-$BA9F   four mode-2 text rows
```

The canvas is 160 lines of 40 bytes. A mode-E line cannot straddle a 4K
boundary, so lines 0–101 live at `$A000`, lines 102–159 live at `$B000`, and
the display list reloads ANTIC's scan pointer with an LMS instruction at each
block. The 16-byte hole at `$AFF0` is unused. The text rows are loaded with a
final LMS at `$BA00`; the gap from `$B910` to `$B9FF` is padding.

The PMG player is a two-pixel-wide white bar, 160 scanlines tall, placed at
`HPOSP0 = 48 + X`. It overlays the picture and never modifies bitmap memory.
The display list enables single-line player DMA (`SDMCTL = $3A`), and the
OS shadow at 559 is kept in step so the VBI does not disable it.

## Drawing

A pixel is two bits. Four pixels share one byte, leftmost in bits 7–6. The
program builds the byte address from the line and the column:

```text
offset = y * 40 + x / 4
```

and uses two different bases for the two halves of the bitmap. The mask table
is `#(64 16 4 1)`, so a pixel write is a read-modify-write with the other six
bits preserved.

- **Line**: a DDA over the longer axis. Differences are sign-extended to
  16-bit words; `sdiv` keeps the intermediate coordinates signed.
- **Rectangle**: normalized corners, then four lines or a filled nested loop.
- **Circle**: the midpoint algorithm. Each step plots eight symmetric points;
  coordinates that fall outside the canvas are simply clipped.
- **Bucket**: a four-connected flood fill with an explicit stack at `$8500`.
  The stack holds 512 pixels, so very large fills can stop early; `X` clears
  the whole canvas.

There is no undo and no preview while an anchor is set. The cursor is the
preview: the status row and the PMG bar show where the next press will act.

## File format

`Ctrl+S` writes a standard MicroPainter/Koala-style `.MIC` file:

- 7,680 bytes of mode-E screen data for a 160×192 picture;
- four colour bytes in the order background, PF0, PF1, PF2.

Easel's canvas is the top 160 lines, so the bottom 32 lines are written as
zeros. This keeps the file readable by other Atari paint programs and picture
viewers. Loading reads the first 160 lines into the canvas, discards the next
32 lines, and applies the four colours. A 160×192 picture made elsewhere
therefore shows its top 160 lines, which is the part Easel can edit.

The full 7,684-byte round-trip is covered by the headless CIO harness.
`make test-real-apps` also saves a 7,684-byte `.MIC` under real DOS 2.5 and
verifies the fetched bytes and a clean filesystem.

The default name is `D1:EASEL.MIC`, but the filename prompt accepts any DOS
name. Return accepts, Esc cancels, and `Ctrl+U` clears the prompt.

## Limits and next steps

- 160×160 editable pixels; the file is a 160×192 picture.
- Four fixed colours; no palette editor.
- One-pixel brush; no brush sizes, spray, text, zoom, or selection.
- No undo or copy/paste.
- Circle is an outline only; there is no filled-circle tool.
- Bucket fill is bounded by a 512-entry stack.
- Keyboard only; no joystick, mouse, or touch-tablet input.

Natural next steps are a palette editor, filled circles, a zoomed pencil mode,
one-level undo in banked RAM, and a Koala compressed-file reader.

## Tests

```sh
make test-easel
make test-real-apps   # needs atari800, atr, selfhost/dos25.atr
```

The headless test builds `easel.com`, runs it in the 6502 interpreter, and
checks the bitmap through the mode-E address calculation: pencil dots, lines,
rectangle outlines, filled rectangles, circle points, bucket fill, the PMG
cursor registers, `.MIC` size and palette, save-as, load, Esc, and help.
`make test-real-apps` drives the real host binary under DOS 2.5 with keyboard
playback: cursor moves, line and rectangle drawing, saving, and checking the
fetched `.MIC` bytes and clean disk.

## See also

- [Scribe](scribe.md) — the text editor and mode-2 pattern
- [Abacus](abacus.md) — the spreadsheet application
- [Atari Reference](../reference/atari.md) — display modes and PMG registers
- [Atari 8-bit programming notes](../reference/atari-programming-notes.md) —
  display-list, 4K-boundary, and paint-program sources
