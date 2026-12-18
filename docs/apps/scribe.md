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

For the 64-column graphics version, see [Scribe v2](scribe2.md). It keeps the
same editing model and file format but draws a 320×192 mode-15 screen with a
5×8 font, light/dark themes, and a 168-line buffer.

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
build ends at `$4730` (10,033 bytes of code). The document buffer is at
`$6000-$73FF`, the line mapping tables are at `$5D80-$5F7F`, and the screen is
`$8000`. It uses 70 of the 75 zero-page bytes.

## Keys

| Key | Action |
| --- | --- |
| Arrows | Move the cursor; the view scrolls at the edges |
| Printable characters | Insert at the cursor; a full line wraps to a new line |
| Return | Split the line at the cursor and move to the new line |
| Backspace | Delete the character to the left |
| `Ctrl+D` | Delete the current line |
| `Ctrl+S` | Save; asks for a filename |
| `Ctrl+O` | Load; asks for a filename |
| `Ctrl+U` (in the name prompt) | Clear the filename |
| Esc (in the name prompt) | Cancel without saving or loading |
| `Ctrl+N` | New, empty document |
| `Ctrl+H` | Help overlay |
| `Ctrl+Q` | Stop the editor with the "press RESET" message |

Scribe polls `CH` for a pending raw key code and asks the Atari OS `K:`
handler for the translated ATASCII through CIO GETCH, so Shift, Ctrl, arrows,
Caps Lock, and the OS repeat behavior work as they do in other native text
tools. The shared `read-ch` helper in `text-lib.scm` implements this path.

`Ctrl+S` and `Ctrl+O` open a one-line prompt at the bottom of the screen. The
prompt starts with the current name so Return keeps it; type a new DOS name,
use Backspace, or press `Ctrl+U` to clear it. The title bar always shows the
name in the prompt buffer, so save-as and open update it immediately.

## What is on screen

```text
row 0       inverse title bar: SCRIBE, current filename, modified marker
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

The default name is `D1:NOTES.TXT`, but the prompt accepts any DOS 2.5
filename, including another disk or directory. The file format is ordinary
ATASCII text; `atr get notes.txt out.txt` or a PC conversion tool can move it
out of an ATR. The CIO and filename-prompt wrappers are in
`atari/text-lib.scm` and are shared with Abacus and Easel. The build compiles
`hw-lib.scm`, `text-lib.scm`, then `scribe.scm`.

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
keeping the line-oriented display simple. Inserting or deleting a line moves
128 one-byte slot numbers; drawing the visible window is the main cost.

## Limits and next steps

- 40 columns only; no horizontal window.
- 128 lines, 40 columns per line; no word wrap.
- No undo, selection, search, or delete-right.
- No gap buffer yet; line insert/delete is fast because only slot numbers
  move, but the document is still fixed-size.
- No PMG cursor or DLI status split yet.

Natural next steps are a gap buffer, a proper message/confirmation row, and a
PMG block cursor. A mode-3 option for descenders would need a 10-scanline
display list and a different font layout. The hardware background for those
changes is in
[Atari 8-bit programming notes](../reference/atari-programming-notes.md).

## Tests

```sh
make test-scribe
make test-scribe-dos   # needs atr and selfhost/dos25.atr
```

The headless test builds `scribe.com`, runs it in the project's 6502
interpreter with the CIO harness, injects raw Atari key codes through `CH`
and lets the harness emulate the OS `K:` KEYDEF translation, and checks the
visible screen, the line buffer, save/load bytes, the help overlay, cursor
movement, save-as, open, prompt cancellation, and a missing file. The same
test exercises the CIO path against the `CioFiles` harness; the real DOS path
is verified separately with an ATR and `atari800`.

`make test-real-apps` boots the host binary under DOS 2.5 in atari800 with
keyboard event playback, edits with cursor movement and Backspace, saves the
file, and checks both the saved bytes and a clean filesystem.

## See also

- [Atari Reference](../reference/atari.md) — memory map, modes, and registers
- [Library Reference](../reference/library.md) — video, input, and CIO API
- [Atari 8-bit programming notes](../reference/atari-programming-notes.md) —
  source-backed techniques and pitfalls
- [Scribe v2](scribe2.md) — the 64-column mode-15 editor
- [Tetris Guide](../tetris.md) — the other native application
