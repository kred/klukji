# Scribe: a 40-column screen editor

![Scribe editing a short document](../images/scribe.png)

*Scribe's 40-column screen, rendered from the emulator screen memory.*

Scribe is a small text editor written in the same Scheme subset as Tetris. It
is the first application built for the native end of the toolchain rather
than for the game: a 40-column mode-2 screen, the OS character set, inverse
status bars, a line-oriented document, and DOS 2.5 text files.

It is deliberately a **screen editor**, not a line-numbered BASIC-style
editor. Type directly into the page, use the arrows to move, and press Return
to split a line.

## Build and run

Requires CHICKEN Scheme (`csc`). From the repository root:

```sh
make scribe
atari800 -xl -nobasic -run atari/scribe.com
```

Or from `atari/`:

```sh
make scribe.com
atari800 -xl -nobasic -run scribe.com
```

The program is linked at `$2000` and must end below `$5D80`; the current
build ends at `$4111` (8,466 bytes of code). The document buffer is at `$6000-$73FF`, the line
mapping tables are at `$5D80-$5F7F`, and the screen is `$8000`.

## Keys

| Key | Action |
| --- | --- |
| Arrows | Move the cursor; the view scrolls at the edges |
| Printable characters | Insert at the cursor; a full line wraps to a new line |
| Return | Split the line at the cursor and move to the new line |
| Backspace | Delete the character to the left |
| `Ctrl+D` | Delete the current line |
| `Ctrl+S` | Save `D1:NOTES.TXT` |
| `Ctrl+O` | Load `D1:NOTES.TXT` |
| `Ctrl+N` | New, empty document |
| `Ctrl+H` | Help overlay |
| `Ctrl+Q` | Stop the editor with the "press RESET" message |

The Atari OS handles key repeat. Scribe reads `CH`/`ATACHR`, not the raw
POKEY scan code, so Shift, Ctrl, and the OS click/repeat behavior work as
they do in other native text tools.

## What is on screen

```text
row 0       inverse title bar: SCRIBE, filename, modified marker
rows 1-21   21-line editing window
row 22      inverse status bar: LINE nnn COL nn INS MOD
row 23      inverse help/command bar
```

The cursor is an inverted character cell, the same cursor style the Atari
screen editor uses. There is no blinking timer and no PMG DMA in this first
version; the cursor is cheap and does not disturb the display list.

## Document model

The document is up to 128 logical lines of 40 columns. It is stored in a
fixed 5 KB area at `$6000`. Two small tables make editing responsive on a
1 MHz machine:

- `$5E00` maps a logical line to a physical 40-byte slot. Inserting or
  deleting a line shifts 128 slot bytes, not 5 KB of text.
- `$5E80` maps a physical slot to its 16-bit address, so drawing a character
  is a table lookup and an indexed read rather than a 16-bit multiply.
- `$5D80` is a stack of free physical slots. Slots are pushed on delete and
  popped on insert; a full document has no free slot.

Each line is ATASCII, padded with spaces. The display routine converts
ATASCII to the OS screen code only when drawing. Saving writes ATASCII lines
with `$9B` endings; loading reads them back. A trailing spaces-only line is
trimmed to the last non-empty line, so files do not grow a wall of blank
lines.

## File I/O

Scribe uses DOS 2.5 CIO through IOCB #7:

- filename buffer at `$1D00`, one-record buffer at `$1D40`;
- `ICCOM=3` open, `5` get record, `11` put bytes, `12` close;
- `ICAX1=4` read, `8` write (mode 8 truncates an existing file).

The fixed name is `D1:NOTES.TXT`. The file format is ordinary ATASCII text;
`atr get notes.txt out.txt` or a PC conversion tool can move it out of an ATR.
The CIO wrapper is in `atari/text-lib.scm` and can be reused by other programs. The build compiles `hw-lib.scm`, `text-lib.scm`, then `scribe.scm`.

## Design notes

Scribe follows the layout used by 1980s Atari text tools: one inverse
title/status row, a scrolling text window, a message/help row, and
keyboard-first commands. The screen is written directly; CIO is used only for
files, never for drawing. The `init-text-video` library procedure builds a
mode-2 display list, selects the OS ROM font at `$E000`, sets white text on
black, and enables the VBI for keyboard handling.

One DOS-specific detail is worth copying: `init-text-video` builds its fixed
32-byte display list directly at `$8C00` instead of using the general
display-list builder. The builder's state lives at `$0980`, which is inside
DOS 2.5's resident area; touching it before a CIO call can crash the machine.
Scribe's display list is static, so it does not need that state.

The 128-line line-pointer design is a deliberate first step toward the gap
buffer used by high-end Atari editors. It removes the per-keystroke tail move
that makes a contiguous buffer slow near the top of a large document, while
keeping the line-oriented display simple. In the headless harness a normal
keystroke takes about 30,000 interpreter steps; Return, which redraws the
window, takes about 180,000. That is the difference between moving 128 slot
bytes and copying a 5 KB line array on every newline.

## Limits and next steps

- 40 columns only; no horizontal window.
- 128 lines, 40 columns per line; no word wrap.
- No undo, selection, search, delete-right, or file-name prompt.
- No gap buffer yet; line insert/delete is fast because only slot numbers
  move, but the document is still fixed-size.
- No PMG cursor or DLI status split yet.

Natural next steps are a gap buffer, a proper message/confirmation row, a PMG
block cursor, a mode-3 option for descenders, and a filename prompt. The
hardware background for those changes is in
[Atari 8-bit programming notes](../reference/atari-programming-notes.md).

## Tests

```sh
make test-scribe
make test-scribe-dos   # needs atr and selfhost/dos25.atr
```

The headless test builds `scribe.com`, runs it in the project's 6502
interpreter with the CIO harness, injects keys through `CH`/`ATACHR`, and
checks the visible screen, the line buffer, save/load bytes, the help
overlay, and cursor movement. The same test exercises the CIO path against
the `CioFiles` harness; the real DOS path is verified separately with an ATR
and `atari800`.

## See also

- [Atari Reference](../reference/atari.md) — memory map, modes, and registers
- [Library Reference](../reference/library.md) — video, input, and CIO API
- [Atari 8-bit programming notes](../reference/atari-programming-notes.md) —
  source-backed techniques and pitfalls
- [Tetris Guide](../tetris.md) — the other native application
