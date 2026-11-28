# 5. Drawing, color, and sound

The hardware library gives you a small but practical toolkit. This chapter
uses it directly. The complete signatures are in the
[Library Reference](../reference/library.md); here we focus on the ideas.

## Starting the display

Every program that wants a screen calls:

```scheme
(call init-video)
```

`init-video` does a lot in one call:

- installs the mode-4 display list at `$8C00`;
- loads the custom 1 KB font at `$8800`;
- clears the screen at `$8000`;
- sets the palette (coral, cyan, green, navy);
- points ANTIC and GTIA at the right memory;
- enables the OS VBI for keyboard handling.

After that, the screen is a 40×24 grid of character cells. Each cell is 4×8
pixels. The visible playfield is 160×192 pixels.

The screen memory is ordinary RAM. A byte is a character code from the font.
`screen!` computes the address for you:

```scheme
(screen! row col code)
```

Rows are 0..23, columns are 0..39. For example:

```scheme
(screen! 0 0 1)     ; a solid frame block in the top-left corner
(screen! 12 20 0)   ; blank the center of the screen
```

`screen!` clips coordinates that are outside the screen, so a bad coordinate
does not corrupt memory.

## Drawing helpers

The library builds on `screen!`:

| Procedure | Meaning |
|---|---|
| `(fill-screen code)` | fill all 24×40 cells |
| `(fill-rect! x y w h code)` | filled rectangle in character cells |
| `(plot x y code)` | one cell |
| `(draw-hline x y len code)` | horizontal line |
| `(draw-vline x y len code)` | vertical line |
| `(draw-box x y w h code)` | outline |
| `(draw-char x y code)` | one character |
| `(draw-digit x y digit)` | one digit |
| `(draw-number x y n)` | three-digit number, 0..255 |

Coordinates are screen coordinates: `x` is the column, `y` is the row.
`draw-number` always writes exactly three characters, which is why the HUD
values are zero-padded (`000`, `010`, `255`).

The game uses `fill-rect!` for the frame and the message strips, and `screen!`
for individual cells. For example, this is the playfield frame:

```scheme
(call fill-rect! 14 1 12 1 1)    ; top
(call fill-rect! 14 22 12 1 1)   ; bottom
(call fill-rect! 14 2 1 20 1)    ; left
(call fill-rect! 25 2 1 20 1)    ; right
```

The playfield interior is columns 15–24 and rows 2–21: ten cells wide, twenty
cells tall.

## Other display modes

`init-video` is the game's mode-4 setup. The library itself is not limited to
mode 4: `display-list` builds a mixed list from text and bitmap modes in one
declarative form.

```scheme
(display-list
  (blank 24)
  (mode 2 4)       ; four rows of 40-column OS-style text
  (mode 4 20))     ; twenty rows of mode-4 tiles
```

Every mode from 2 to 15 is available. Text modes 2-7 consume 40 or 20 bytes
per row; bitmap modes 8-15 consume 10, 20, or 40 bytes per row. The builder
tracks the screen pointer and inserts LMS instructions for you. Use
`(lms page)` to switch to a different screen page, `(mode-dli m rows)` to end
a region with a DLI, and `(dli)` to put the DLI bit on the next instruction.

The screen start is `$8000` by default. Character modes use `CHBASE` to select
the font; `set-chbase!` chooses the custom `$88` font or the OS font (`$E0` on
XL/XE). The full mode table and the `dl-*` procedures are in the
[Library Reference](../reference/library.md).

## Color

Mode 4 has four colors:

```text
COLBK  background
PF0    playfield color 0
PF1    playfield color 1
PF2    playfield color 2
```

The project's default palette is:

```text
PF0   $2C   orange/coral
PF1   $9C   cyan
PF2   $BC   green
COLBK $84   dark navy
```

`set-color!` changes a register and its OS shadow:

```scheme
(call set-color! 0 44)    ; PF0
(call set-color! 1 156)   ; PF1
(call set-color! 2 188)   ; PF2
(call set-color! 4 132)   ; COLBK
```

The number is an Atari color byte: high nibble is hue, low nibble is
luminance. The exact RGB result depends on the TV standard. The roles matter
more than the exact hues:

- coral/orange: frame and landed blocks;
- cyan: HUD, ghost, bevel highlights;
- green: falling piece;
- navy: surrounding background;
- black: the playfield well (via PMG, see Chapter 10).

### Characters and colors

A character code selects a glyph. The glyph itself contains 2-bit pixel
values, so one character can use the playfield colors. The block glyphs use
pixel values 1, 2, and 3 for body/cap/shadow; the HUD text uses value 2. This
is why the font is not a normal 1-bit OS font. The font definitions live in
`init-font`; the [Atari Reference](../reference/atari.md) lists the codes.

## Timing

`present!` waits for vertical blank:

```scheme
(call present!)
```

Call it once at the end of each game-loop iteration. Without it, the program
runs as fast as the CPU allows and the screen tears or flickers. With it, the
loop runs at the display refresh rate: about 50 or 60 frames per second.

`(delay n)` is a short busy loop for tests and simple effects. Do not use it as
a game clock; use frame counts instead.

## A tiny drawing program

This is a complete program body that fills the screen, draws a box, writes a
number, and waits forever:

```scheme
(call init-video)
(call fill-screen 0)
(call draw-box 4 4 32 16 1)
(call draw-number 18 10 123)
(call present!)
(label DONE)
(goto DONE)
```

Build it with the hardware library:

```sh
cd atari
./build-game hw-lib.scm my-program.scm my-program.xex
atari800 -xl -nobasic -run my-program.xex
```

The file must contain one or more top-level forms; no `START` label is
required, but `DONE` gives the program somewhere to wait.

## Sound

POKEY has four channels, numbered 0..3 in the API (musicians often call them
voices 1..4). A raw tone needs a frequency and a volume:

```scheme
(call sound-init)
(call set-tone! 0 121 8)   ; channel 0, frequency 121, volume 8
```

`set-tone!` leaves the tone running until you change or silence it. That is
useful for experiments, but a game needs notes that end on time.

### The sequencer

The library has an interrupt-driven sequencer. You write a score with the
`song` macro, start it once, and the POKEY timer keeps playing it while the
rest of the program runs:

```scheme
(call music-init)
(song
  (voice 0
    (inst 10) (vol 9) (decay 15)
    (e4 q) (e4 q) (f4 q) (g4 q)
    (g4 q) (f4 q) (e4 q) (d4 q)
    (loop))
  (voice 2
    (inst 10) (vol 7) (decay 15)
    (c3 h) (g3 h)
    (g2 h) (d3 h)
    (loop)))
(call music-play)
```

- `(inst n)` selects the distortion: 10 is a pure tone, 8 is 17-bit noise.
- `(vol n)` sets the starting volume, 0..15.
- `(decay n)` drops the volume by one every `n` ticks; 0 sustains.
- `(trans n)` shifts following notes by semitones at compile time.
- `(loop)` repeats the voice from its first event.
- Notes are `c`, `cs`, `d`, ..., `b` plus an octave. Durations are ticks, or
  `s` (16th), `e` (8th), `q` (quarter), `h` (half), `w` (whole).

The sequencer uses POKEY timer 2 at about 122.65 Hz (about 121.5 Hz on PAL).
Channel 1 is the timer channel; it is silent in the game now that the old noise
percussion is gone, but the library still supports click/noise events there.
Melody, bass, and effects use the other channels. The note table is tuned for
the real 15.7 kHz clock. `music-play` installs the timer vector; `music-stop`
removes it. The handler saves the registers and compiler temporaries, so a long
main-loop frame cannot delay a note and a DLI can still run.

For a short effect while the sequencer is installed, call `music-sfx!`; it
borrows voice 3 for a few ticks and is ignored when music is not playing:

```scheme
(call music-sfx! 89 2 10 8)
```

The [Library Reference](../reference/library.md) lists the full event set,
16-bit `music-wide!` bass mode, and the sequencer memory map. The
[Tetris Guide](../tetris.md) shows the game's actual score: a 16-bar "Ode to
Joy" arrangement that runs about 31 seconds per loop. Press `M` in the game to
toggle it.

### A simple beep

```scheme
(call sound-init)
(call set-tone! 0 60 6)
(call delay 10)
(call silence-voice! 0)
```

`delay` is only for experiments; the sequencer is the right clock for music.

## Input

The joystick API returns the active-low direction bits already interpreted by
the library:

```scheme
(define joy 0)
(set! joy (call read-joystick))
```

The helper predicates are easier to read:

```scheme
(when (call joystick-left?) (call move-left))
(when (call joystick-right?) (call move-right))
(when (call joystick-up?) (call rotate))
(when (call joystick-down?) (call soft-drop))
(when (= (call joystick-fire?) 1) (call hard-drop))
```

Keyboard input uses `read-key`, which decodes the Atari scan code into a
character code. The game maps `A/D/W/S` and Space to the joystick bits in
`merge-key`:

```scheme
(when (or (= key 65) (= key 97)) (set! joy (band joy 11)))
```

`65` is `A`, `97` is `a`, and `(band joy 11)` clears the left-direction bit.
The exact scan-code map is in the [Library Reference](../reference/library.md).

For menu keys, `read-key` returns 0 when no key is down. The game compares
against 80/112 for `P`, 72/104 for `H`, and 32 for Space.

## What you learned

- `init-video` installs the display, font, palette, and screen.
- `screen!` and the drawing helpers work in a 40×24 character grid.
- Colors are GTIA color bytes with defined roles.
- `present!` paces a game to the display refresh.
- POKEY has four channels; the timer-driven sequencer keeps music on time.
- Joystick and keyboard input are available through simple library calls.

## Try it

1. Draw a checkerboard using `plot` and two codes.
2. Change PF1 to a different color and rebuild; note which elements change.
3. Make a program that moves a filled square with the joystick and plays a
   short tone on fire.
