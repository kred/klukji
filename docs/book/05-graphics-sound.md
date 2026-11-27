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
voices 1..4). A tone needs a frequency and a volume:

```scheme
(call sound-init)
(call set-tone! 0 121 8)   ; channel 0, frequency 121, volume 8
```

`set-tone!` leaves the tone running until you change or silence it. For
one-shot effects, use the non-blocking timer API:

```scheme
(call tone-start 0 42 5 2)  ; channel 0, freq 42, volume 5, 2 frames
(call tone-tick)            ; call once per frame
```

`tone-start` arms a channel; `tone-tick` counts down and silences it when the
timer expires. `tone-stop` cancels immediately. The game calls
`tone-tick` through its `audio-tick` closure every frame, including on the
title screen and while paused.

For music, the game keeps a table of note frequencies and advances a step
every 16 frames. Channels 1 and 2 (voices 2 and 3) play melody and bass;
effects use channels 0 and 3 (voices 1 and 4). The [Tetris Guide](../tetris.md) shows the tables and sequencer.

### A simple beep

```scheme
(call sound-init)
(call tone-start 0 60 6 10)
(label LOOP)
(call tone-tick)
(call present!)
(goto LOOP)
```

The tone stops after ten frames, but the loop keeps running. In a game you
would combine this with input and drawing in the same loop.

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
- POKEY has four channels; one-shot effects use `tone-start`/`tone-tick`.
- Joystick and keyboard input are available through simple library calls.

## Try it

1. Draw a checkerboard using `plot` and two codes.
2. Change PF1 to a different color and rebuild; note which elements change.
3. Make a program that moves a filled square with the joystick and plays a
   short tone on fire.
