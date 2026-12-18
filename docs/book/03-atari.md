# 3. The Atari 8-bit, gently

You can write a lot of Atari code without knowing every register. But a few
hardware ideas explain almost everything in this project. This chapter is the
minimum you need; the precise addresses are in the
[Atari Reference](../reference/atari.md).

## The 6502 in one page

The CPU is a 6502-family processor. It has:

- a 16-bit address bus, so it can see 64 KB of memory (`$0000-$FFFF`);
- three 8-bit registers: `A` (accumulator), `X`, and `Y`;
- a stack in page 1 (`$0100-$01FF`);
- status flags such as zero, carry, and overflow;
- instructions that move bytes, add, subtract, compare, branch, and jump.

The compiler emits 6502 instructions. You do not need to write them, but it
helps to know that byte values are one byte and byte operations are 8-bit.
There is no automatic 16-bit promotion: a byte `+` that overflows wraps at 256,
just like the hardware. General 16-bit values are explicit (`define-word`,
`w+`, and friends) and use two bytes.

The CPU does not know what a "screen" is. The custom chips do that work while
the CPU runs your code.

## The three custom chips

### ANTIC: the display list processor

ANTIC reads a small program called a **display list** from memory. The display
list says, essentially:

- draw 24 rows of characters;
- use this character set;
- start each row at this screen address;
- end with a jump back to the top and wait for vertical blank.

Our display list lives at `$8C00`. Each character row is 8 scanlines tall and
40 characters wide, so the visible screen is 320×192 pixels? No — in the
project's ANTIC mode 4, each character is 4 pixels wide and 8 pixels tall. The
screen is 160×192 pixels.

The display list bytes for the game are:

```text
$70 $70 $70   three blank instructions (24 scanlines)
$44 $00 $80   first text row, LMS to $8000
$04 ...       the next 23 text rows
$41 $00 $8C   jump to the display list and wait for vertical blank
```

`$44` means "mode 4 row with an LMS (load memory scan) address"; `$04` means
"mode 4 row continuing after the previous row"; `$41` is a JVB (jump and wait
for vertical blank). The library's `display-list` builder can also mix text
modes 2-7 and bitmap modes 8-15, with automatic LMS placement and DLI bits.

### GTIA: colors, players, and collision detection

GTIA receives ANTIC's playfield pixels and turns them into colors. In ANTIC
mode 4 each pixel is two bits, so it can select one of four colors:

| Pixel value | Register | Project role |
|---|---|---|
| `00` | `COLBK` | background (navy) |
| `01` | `PF0` | frame/landed blocks (coral) |
| `10` | `PF1` | HUD, ghost, bevels (cyan) |
| `11` | `PF2` | falling piece (green) |

The color registers hold bytes in the format **hue in the high nibble,
luminance in the low nibble**. The project uses:

```text
PF0 = $2C   orange/coral
PF1 = $9C   cyan
PF2 = $BC   green
COLBK = $84 dark navy
```

The exact RGB values depend on whether the machine is NTSC or PAL and on the
TV/monitor. The roles are stable even when the hues shift.

GTIA also draws **players** and **missiles** on top of the playfield. A player
is 8 pixels wide and can be widened to 16 or 32 pixels (the GTIA size code
`2` is a duplicate normal 8-pixel width). There are four players and four
missiles. The project uses the four players as a black mask
behind the playfield; see [Chapter 10](10-tetris.md).

### POKEY: sound and input

POKEY has four audio channels. Each channel has a frequency register
(`AUDF`) and a control register (`AUDC`). The control byte selects distortion
and volume. In this project, a pure tone uses:

```scheme
(poke 53761 (+ 160 volume))   ; AUDC = $A0 | volume
```

POKEY also scans the keyboard and provides the `RANDOM` register used by the
game's seven-bag shuffle.

The game uses an interrupt-driven sequencer playing a 16-bar arrangement of
"Ode to Joy" (about 31 seconds per loop):

- API channel 0: melody;
- API channel 1: POKEY timer 2, now silent because the noise percussion is gone;
- API channel 2: bass;
- API channel 3: a quiet chord tone in the second half, also used by effects.

The timer runs at 122.65 Hz and advances the score independently of the game
loop. A long frame or a pause screen therefore does not disturb the music. The
`M` key toggles the score on and off.

## The memory map

The Atari has 64 KB of address space. The project uses it like this:

| Address | Use |
|---|---|
| `$0000-$00FF` | zero page; compiler temporaries, globals, pointers |
| `$0100-$01FF` | 6502 stack |
| `$0600-$0617` | word/string runtime scratch (page 6) |
| `$0618-$061A` | closure call ID and saved pointer |
| `$0620-$062B` | `funcall` argument block |
| `$0800-$08C7` | 10×20 board, one byte per cell |
| `$08D0-$08D6` | shuffled seven-bag |
| `$08DA-$08DC` | keyboard scan/repeat state |
| `$08DE-$08E1` | pause/last-key/repaint/soft-drop state |
| `$0900-$0937` | packed shape table |
| `$0940-$094F` | sequencer note table |
| `$0950-$096F` | voice records |
| `$0970-$097F` | sequencer globals and saved vector |
| `$0980-$098F` | display-list builder state |
| `$0990-$099F` | effect overlay and IRQ scratch |
| `$0A00-$0ACF` | packed music score (208 bytes) |
| `$0B00-$1AFF` | 256-entry closure table |
| `$2000-$6FFF` | generated code (must end before the heap) |
| `$7000-$7FFF` | Klukji heap (when heap features are used) |
| `$8000-$83BF` | visible screen memory |
| `$8400-$87BF` | double-buffer draw page |
| `$8800-$8BFF` | 1 KB custom character set |
| `$8C00-$8CFF` | ANTIC display-list area |
| `$8D00-$8D7F` | bank-page allocation bitmap |
| `$9000-$97FF` | player/missile graphics memory |

The compiler's zero page is a hard budget. `$80-$83` are reserved for
expression temporaries, `$84-$CE` are user globals/parameters/let arenas,
`$CF/$D0` hold the runtime screen pointer, and `$D1-$D3` are used by the
closure runtime. Float programs also use the OS FP registers at `$D4-$E5` and
workspace at `$E6-$FF`. The allocator stops with an error if user variables
exceed the limit. The current game uses 73 of 75 user zero-page bytes (`$84-$CC`; two free).

## The screen and the character set

The visible screen is character memory at `$8000`. Each byte is a character
code. In mode 4, the font defines a 4×8 glyph for each code. The screen is 40
columns × 24 rows, but each column is only 4 pixels wide.

The font is a custom 1 KB image at `$8800`; it is not the OS font. Code 0 is
blank, code 1 is the frame block, codes 3/5 are falling/landed block glyphs,
code 4 is the ghost outline, and so on. The title wordmark and the digits use
other codes. The [Library Reference](../reference/library.md) lists all of
them.

The compiler has two special screen primitives:

- `(screen! row col code)` computes the 16-bit address
  `$8000 + row*40 + col` and clips invalid coordinates.
- `(screen-page! page)` sets the high byte of the shared screen pointer, used
  by the double-buffer support.

Because the screen pointer is in zero page, drawing is fast, but the address
calculation is hidden behind the primitive.

## Vertical blank and frame pacing

The television draws 50 or 60 frames per second. During the short gap between
frames — vertical blank — it is safe to change certain display registers.
`wait-vblank` polls the VCOUNT register until it reaches zero; `present!` calls
it. The game loop ends with `present!`, so game logic runs once per frame.

This is also why gravity and timers are measured in frames. At 50 Hz, the
level-0 gravity of 30 frames is about 0.6 seconds; at 60 Hz it is about 0.5
seconds.

## Players and missiles

PMG is the Atari's sprite hardware:

- four players, each 8 pixels wide by default (widened by `SIZEP`);
- four missiles, 1–4 pixels wide;
- one byte per player per scanline in memory;
- priority controlled by `PRIOR`;
- collision registers for player/playfield and player/player hits.

PMG memory starts at `PMBASE=$9000`. In single-line resolution the visible
player data starts at `PMBASE+$400+32`; the first 32 bytes are above the
screen. The project's black-well trick uses four players whose data is `255`
for the 160 scanlines of the playfield. `PRIOR=4` puts the playfield in front,
so only empty background cells show the black players. The library hides the
details.

## Banked memory

A stock 64 KB Atari has no free RAM above the screen. 130XE, RAMBO, and
Compy 320XE machines have extra RAM that appears in the `$4000-$7FFF` window
when a bank is selected. The library provides:

- `bank-init`, `bank-alloc`, `bank-free`;
- `bank-read`, `bank-write`, `bank-fill`;
- `bank!` and `bank-base!` for low-level control.

The important rule: code and data above `$4000` cannot safely call `bank!`
directly, because switching the bank would pull the code out from under the
CPU. The library's bank routines live below `$4000` and restore the base bank
before returning.

## What you learned

- The 6502 is an 8-bit CPU with a 64 KB address space.
- ANTIC reads a display list; GTIA supplies colors and sprites; POKEY supplies
  sound and input.
- The project uses ANTIC mode 4, a 1 KB custom font, and a fixed memory map.
- Zero page, screen memory, and the `$8000` code limit are practical budgets.
- PMG players are used as a black well mask; the library hides the registers.

## Try it

1. Open the [Atari Reference](../reference/atari.md) and find the display list
   bytes. Compare them with the table above.
2. Look at `init-video` in `atari/hw-lib.scm` and find the four color writes.
3. Run the game in the emulator and use the monitor's `ANTIC` and `GTIA`
   commands to inspect the display list and color registers.
