# Library Reference

`atari/hw-lib.scm` is the hardware library for the compiler. It is written in
the supported Scheme subset and compiled together with the application.
`atari/text-lib.scm` adds the text-mode, full-keyboard, and DOS CIO helpers
used by Scribe; it is compiled after `hw-lib.scm`. This document lists every
public procedure, its arguments, its result, and the hardware or OS service it
touches.

Conventions:

- `x`, `y`, `row`, `col` are character coordinates unless stated otherwise.
- `code` is an 8-bit character code (a glyph index).
- Colors are GTIA color bytes (`$HL`, hue/luminance).
- Addresses in `peek`/`poke` and literal-base forms are `0..65535`.
- The game helpers assume `init-video` has run before drawing. The text
  helpers assume `init-text-video` has run.
- The compiler preserves frames for procedures in a call-graph recursion
  cycle, but an interrupt can preempt any procedure outside that graph. Do not
  call the same library procedure from a DLI/IRQ and main code unless it is
  leaf-safe and documented as such.

## Banked memory

The bank API is emitted first so its code stays below `$4000`. Each routine
restores the base bank before returning. Bank numbers are 0..3 on a 130XE and
0..15 on RAMBO/320XE; the library does not know the memory model, so passing a
bank the machine lacks is undefined.

### `(bank-init)`

Clears the 128-byte page bitmap at `$8D00` and initializes the eight bit masks
at `$8D80` (`1,2,4,8,16,32,64,128`). Call once before allocating pages.

### `(bank-alloc bank)`

- `bank`: `0..15`.
- Returns a free page number `0..63`, or `255` if the bank is invalid or full.
- Marks the page used in the bitmap.

### `(bank-free bank page)`

- `bank`: `0..15`; `page`: `0..63`.
- Returns `0`.
- Clears the page bit. Invalid arguments are ignored.

### `(bank-read bank page off)`

- `bank`: `0..15`; `page`: `0..63`; `off`: `0..255`.
- Returns the byte at `$4000 + page*256 + off` in the selected bank, or `0` if
  `page >= 64`.
- Switches the bank, reads, and restores the base bank. `bank` is not validated
  by the routine; use 0..15.

### `(bank-write bank page off value)`

Writes `value` to the same address and returns `0`. Restores the base bank.

### `(bank-fill bank page off count value)`

Fills `count` bytes starting at `page:off`, advancing to the next page when the
offset wraps. Stops at page 64. Returns `0`.

### `(peek-page page off)` / `(poke-page page off value)`

Compiler primitives for raw `$4000 + page*256 + off` access. They do not
allocate/free or restore the bank. Use them only inside code that manages the
bank state.

### `(bank! n)` / `(bank-base!)`

Compiler forms for selecting a bank and restoring the base bank. Direct
`bank!` is rejected at or above `$4000`. Use the API above unless you are
writing low-memory bank code.

## Video

### `(fill-screen value)`

Fill all 24 rows × 40 columns of the current screen with character code
`value`. Uses `screen!`, so invalid coordinates are never produced.

### `(clear-screen!)`

Equivalent to `(fill-screen 0)`.

### `(fill-rect! x y w h code)`

Fill a `w`×`h` rectangle of character cells starting at column `x`, row `y`.
The rectangle is clipped only by `screen!` for out-of-range cells; it does not
wrap.

### `(plot x y code)`

Draw one cell at column `x`, row `y`. Equivalent to `(screen! y x code)`.

### `(draw-hline x y len code)`

Draw `len` cells from `(x,y)` to the right.

### `(draw-vline x y len code)`

Draw `len` cells from `(x,y)` downward.

### `(draw-box x y w h code)`

Draw the outline of a `w`×`h` box. `w` and `h` must be at least 1.

### `(draw-char x y code)`

Draw one character at column `x`, row `y`. The code is a font index, not
ATASCII; see [Font codes](#font-codes).

### `(draw-digit x y digit)`

Draw one digit `0..9` at column `x`, row `y`. The glyph code is
`16 + digit`. The high nibble of `digit` is masked, so invalid values wrap.

### `(draw-number x y n)`

Draw exactly three digits of `n` (`0..255`) at columns `x..x+2`. Values above
255 wrap at the byte level. This is why the HUD uses `000`-style numbers.

### `(set-color! reg value)`

Set a GTIA playfield color and its OS shadow.

- `reg`: `0..3` = PF0..PF3, `4` = COLBK.
- `value`: GTIA color byte (`$HL`).
- Writes `$D016-$D01A` (53270-53274) and shadows 708-712.

Example:

```scheme
(call set-color! 0 44)    ; PF0 coral
(call set-color! 4 132)   ; COLBK navy
```

### Display lists

`display-list` is a compile-time form that builds a display list at `$8C00`
and installs it:

```scheme
(display-list
  (blank 24)          ; 24 blank scan lines
  (mode 4 24))        ; 24 mode-4 rows, LMS to $8000
```

The macro expands to `dl-reset!`, each clause, `dl-jvb!`, and `dl-install!`.
Clauses are evaluated in order:

| Clause | Meaning |
|---|---|
| `(blank n)` | `n` blank scan lines, compressed into 1..8-line instructions |
| `(blank-dli n)` | same, with the DLI bit on the last blank instruction |
| `(mode m rows)` | `rows` mode lines of ANTIC mode `m` |
| `(mode-dli m rows)` | same, with the DLI bit on the last mode line |
| `(lms page)` / `(screen page)` | next mode line loads screen memory at `page*256` |
| `(screen-at hi lo)` | next mode line loads an arbitrary screen address |
| `(dli)` | set the DLI bit on the next emitted instruction |

All ANTIC text and map modes are supported:

| Mode | Kind | Bytes/line | Scanlines | Colors | Notes |
|---|---|---|---|---|---|
| 2 | text | 40 | 8 | 2 | OS/BASIC text; 40×24 |
| 3 | text | 40 | 10 | 2 | 40 columns, descenders |
| 4 | text | 40 | 8 | 4 | multicolor text; Tetris |
| 5 | text | 40 | 16 | 4 | double-height mode 4 |
| 6 | text | 20 | 8 | 5 | 20 columns, 8×8 |
| 7 | text | 20 | 16 | 5 | 20 columns, 8×16 |
| 8 | map | 10 | 8 | 4 | 40×192 pixels |
| 9 | map | 10 | 4 | 2 | 80×192 pixels |
| 10 | map | 20 | 4 | 4 | 80×192 pixels |
| 11 | map | 20 | 2 | 2 | 160×192 pixels |
| 12 | map | 20 | 1 | 2 | 160×192 |
| 13 | map | 40 | 2 | 4 | 160×192 pixels |
| 14 | map | 40 | 1 | 4 | 160×192 |
| 15 | map | 40 | 1 | 1.5 | 320×192 |

The builder does not allocate screen memory. The default `$8000` page is
sized for the game's 960-byte mode-4 screen; a full mode-15 screen needs 7,680
bytes, so place it with `dl-screen-at!` in a region your program owns.

The builder's screen pointer is separate from the compiler's drawing pointer
(`$CF/$D0`). `(display-list (screen 132) ...)` shows `$8400`; call
`draw-buffer!` (or `screen-page! 132`) before drawing so the two agree.

The builder procedures behind the macro are public for dynamic layouts:

- `(dl-reset!)` — cursor `$8C00`, screen `$8000`, force an LMS, clear DLI state.
- `(dl-blank! n)` / `(dl-blank-dli! n)` — blank scan lines.
- `(dl-mode! mode rows)` / `(dl-mode-dli! mode rows)` — mode lines.
- `(dl-dli!)` — set the DLI bit on the next instruction.
- `(dl-lms! page)` / `(dl-screen! page)` — load screen memory at `page*256`.
- `(dl-screen-at! hi lo)` — load an arbitrary 16-bit screen address.
- `(dl-jvb!)` — emit `JVB $8C00` when three bytes remain.
- `(dl-install!)` — write SDLST and DLISTL/H; does nothing if the builder
  rejected the layout.
- `(dl-error?)` / `(dl-scanlines)` — layout error flag and scanline count.
- `(dl-first-lms)` / `(dl-patch-lms! page)` — locate or rewrite the first LMS.
  Patching is a no-op when there is no LMS, the list is in error, or the
  operand would leave the 256-byte area. The first LMS must be page-aligned.
- `(dl-emit! byte)`, `(dl-antic-bytes mode)`, `(dl-antic-scanlines mode)`,
  `(dl-screen-add! count)`, and `(dl-mode-flags! mode rows dli-last)` are
  lower-level builder procedures for custom lists.

`dl-mode!` advances the screen pointer by `rows * bytes-per-line`. It forces
an LMS when a line starts exactly on a 4K boundary. A line that would cross a
4K boundary is rejected: the builder sets its error flag and `dl-install!`
leaves the previous list installed. ANTIC's 12-bit screen counter wraps inside
the 4K block, and an LMS cannot repair a mid-line crossing, so lay out map
screens so every line fits before the boundary. The builder also rejects a
list whose scanline total would exceed 255. `(dl-error?)` reports a rejected
layout; `(dl-scanlines)` returns the accumulated scanlines.

### `(init-video)`

Install the mode-4 display used by the game:

- build three blank instructions (24 scanlines), 24 mode-4 rows, and a JVB;
- install the custom font at `$8800`;
- clear the screen at `$8000`;
- set PF0/PF1/PF2/COLBK and the OS shadows;
- set `SDLST`, `CHBASE`, `DMACTL`, and `SDMCTL`;
- enable the VBI (`NMIEN=$40`).

Call once at startup. It does not enable PMG; call `init-pm` when needed.

### `(init-text-video)` (text-lib)

Install a plain 40x24, two-color text screen using the OS font at `$E000`.
It builds a mode-2 display list with 24 blank scan lines, clears the screen,
sets `CHBASE=$E0`, white text on black, `SDMCTL`/`DMACTL=$22`, and enables
the VBI so the OS keyboard handler runs. This is the setup Scribe and Abacus
use; it does not install the custom mode-4 font or PMG.

### `(atascii-screen c)` / `(screen-atascii c)` (text-lib)

Convert between ATASCII and the internal screen code used by ANTIC text
modes. ATASCII 32..95 maps to 0..63, ATASCII 96..127 maps to the lowercase
page 96..127, and the high bit is inverse video. `screen-atascii` ignores the
inverse bit.

### `(invert-screen c)` (text-lib)

XOR the screen code's high bit. The screen editor's cursor is an inverted
cell; no timer is required.

### `(draw-ascii x y c)` (text-lib)

Draw one ATASCII character at `x,y` by converting it to a screen code.

### `(draw-bar row)` (text-lib)

Fill one 40-column row with inverse spaces. This is the standard 8-bit
menu/status strip; Scribe, Abacus, and Easel all use it.

### `(draw-digit-inv x y digit)` / `(draw-number-inv x y n)` (text-lib)

Draw one inverse digit or a three-digit inverse number. Use these when the
number sits on an inverse bar; normal `draw-digit`/`draw-number` cells would
stand out as dark boxes.

### `(draw-text x y lo hi)` / `(draw-text-inv x y lo hi)` (text-lib)

Draw a Scheme string given its low/high pointer bytes in normal or inverse
video. The compiler's byte procedure ABI cannot pass a word parameter, so
callers pass `(wlow s)` and `(whigh s)`; the helpers assemble the pointer in
the library's `text-ptr` word.

### `(str-length lo hi)` / `(str-byte lo hi i)` (text-lib)

Read a string literal's length and a character directly from its header. A
literal is laid out as a tag byte, two length bytes, then the characters.
These helpers avoid the `string-length`/`string-ref` forms in code that needs
to control its heap footprint. The literal itself still makes the compiler
reserve `$7000-$7FFF`, so keep heap-using code below `$7000`.

### Filename prompt (text-lib)

The prompt edits the CIO name buffer at `$1D00` in place, so the name used by
`cio-open-buf` is exactly the name on screen.

- `(filename-set lo hi)` copies a Scheme string into `$1D00`, truncated to 33
  characters, and places the cursor at the end.
- `(filename-length)` and `(filename-char i)` read the current name.
- `(filename-clear)`, `(filename-insert c)`, `(filename-backspace)`, and
  `(filename-delete)` edit the buffer and cursor.
- `(draw-filename-inv x y max)` draws the name as inverse title text.
- `(prompt-filename row)` runs the interactive prompt on `row`. Return
  accepts and returns 1; Esc cancels and returns 0. Backspace, Delete, arrows,
  and `Ctrl+U` (clear) are supported.
- `(cio-open-buf mode)` opens the name already in `$1D00`.

### `(set-chbase! page)`, `(set-dmactl! value)`, `(set-nmien! value)`

Write ANTIC's character base, DMA control, and NMI enable registers and the
corresponding OS shadows where they exist. Use `set-chbase!` to switch between
the custom `$88` font and the OS font (`$E0` on XL/XE).

### `(init-font)`

Fill the 1 KB font with zero and install the project's glyphs. It calls
`fill-chars 0` first, so it can be used to reset the font. The block/glyph
codes are listed below.

### `(fill-chars value)`

Fill all four font pages (`$8800-$8BFF`) with `value`.

### `(fill-dlist value)`

Fill the first 32 bytes of the display list at `$8C00` with `value`. This is a
low-level helper kept for tests and hand-written lists; new code should use
`display-list` or the `dl-*` procedures.

### Double buffering

```scheme
(call draw-buffer!)   ; draw into $8400
(call show-buffer!)   ; display $8400
(call draw-screen!)   ; draw into $8000
(call show-screen!)   ; display $8000
```

`draw-buffer!`/`draw-screen!` change the shared screen pointer (`screen-page!`).
`show-buffer!`/`show-screen!` patch the first LMS address recorded by the
display-list builder. The caller owns which page is front; there is no
automatic copy. Only the first LMS is patched, so this supports one screen
region of at most 4 KB. The patch is not synchronized to VBLANK; do it from
blanking code if tearing matters.

### `(set-hscroll! n)`, `(set-vscroll! n)`, `(set-chactl! n)`

Write the ANTIC register, plus the OS shadow where one exists:

- HSCROL `$D404` (54276): write-only, no OS shadow.
- VSCROL `$D405` (54277): write-only, no OS shadow.
- CHACTL `$D401` (54273), OS shadow `$02F3` (755).

Scroll registers are write-only; verify HSCROL/VSCROL with the emulator
monitor (`ANTIC`). The builder does not set the HS/VS display-list bits, so
these calls only move the display when the list was built with those bits
set. The default `display-list` clauses emit LMS and DLI bits only.

### `(enable-dli!)` / `(disable-dli!)`

Set `NMIEN` to `$C0` (VBI+DLI) or `$40` (VBI only). Use `(dli! handler)` in
the compiler to install the handler.

### Frame pacing

- `(wait-vblank)` polls VCOUNT (`$D40B`) until it is 0.
- `(present!)` calls `wait-vblank` and returns 0.

If VCOUNT is already 0, the call returns immediately, so it is not a guaranteed
full-frame wait in that edge case. Call `present!` once per game-loop iteration.

### `(delay n)`

Busy-wait approximately `n` × 180 inner loop iterations. Intended for short
beeps or tests, not as a frame clock.

## Font codes

The font is a project-specific 2-bit multicolor font. The codes used by the
game and title:

| Code | Glyph |
|---|---|
| 0 | blank/space |
| 1 | solid PF0 frame block |
| 3 | falling block with cyan top cap |
| 4 | PF1 ghost outline |
| 5 | landed block with cyan top cap |
| 6 | solid PF1 title block |
| 8 | flat landed/preview block |
| 10 | 2×2 PF1 sparkle |
| 11 | flat PF1 logo brick |
| 16-25 | digits 0-9 |
| 33 | A |
| 35 | C |
| 36 | D |
| 37 | E |
| 38 | F |
| 39 | G |
| 40 | H |
| 41 | I |
| 44 | L |
| 45 | M |
| 46 | N |
| 47 | O |
| 48 | P |
| 50 | R |
| 51 | S |
| 52 | T |
| 53 | U |
| 54 | V |
| 56 | X |

The HUD labels use the letter codes above (`SCORE`, `LINES`, `LEVEL`, `HI`,
`NEXT`, `HOLD`). The title uses `PRESS START` and `M MUSIC ON/OFF`.
Unlisted codes are blank unless a program installs its own glyphs.

The palette roles are PF0 coral (frame/landed), PF1 cyan (HUD/ghost/bevels),
PF2 green (falling), COLBK navy. The exact color bytes are in the
[Atari Reference](atari.md).

## Player/missile graphics

### `(init-pm)`

Set up PMG:

- `PMBASE=$90` (`$9000`);
- `SDMCTL`/`DMACTL=$3A` — single-line player DMA, no missiles;
- `GRACTL=2` — players only;
- clear the visible player strip at data offset 32.

Call **after `init-video`** and before `player-fill!`/`player-*!`. `init-video`
sets `DMACTL=$22`; calling it after `init-pm` would disable PMG DMA. `init-pm`
does not set positions or colors; those default to zero.

### `(player-x! p x)`

Set player `p` (`0..3`) horizontal position. `x` is the raw HPOSP value:
`HPOSP = 48 + screen_x`. The library does not clamp; valid screen x is
`0..159` → HPOSP `48..207`.

### `(player-color! p c)`

Set player `p` color (`COLPM`). Color `0` is black.

### `(player-size! p s)`

Set player `p` width:

| `s` | Width |
|---|---|
| 0 | 8 px (normal) |
| 1 | 16 px (double) |
| 2 | 8 px (normal duplicate) |
| 3 | 32 px (quadruple) |

### `(player-fill! p start count value)`

Fill `count` visible scanlines of player `p`, starting at screen scanline
`start` (`0..191`), with `value`. The library adds the +32 PMG data offset
internally, so callers use screen coordinates. There is no clipping: keep
`start + count <= 192`.

```scheme
(call player-fill! 0 16 160 255)  ; solid P0 from row 2 through row 21
```

### `(player-solid! p)` / `(player-clear! p)`

Fill/clear the first eight visible scanlines of player `p`. These are
convenience wrappers around `player-fill!`.

### `(pm-priority! p)`

Set `PRIOR` and its OS shadow. The project uses `4`:

```text
playfield in front of all players, background last
```

Use it for a mask behind the playfield. Use `0` if players should be in front
of the playfield.

### Collision readers

- `(player-playfield-collision p)` returns the GTIA PnPF register
  (`53252-53255`).
- `(player-player-collision p)` returns the PnPL register (`53260-53263`).
- `(clear-collisions!)` writes HITCLR (`53278`).

Collisions are set by the hardware when the objects overlap; clear them once
per frame if you use them.

## POKEY sound

POKEY has four channels. The library exposes the raw registers and an
interrupt-driven four-track sequencer. The sequencer owns **timer 2**:
`AUDF2=$7F`, `AUDCTL` bit 0 selects the nominal 15 kHz clock, giving one tick
every 8.15 ms (122.65 Hz; about 121.5 Hz on PAL). API channel 1 (POKEY channel
2) is therefore the percussion voice and must not be retuned while the
sequencer is running. The game's score leaves it silent; its bass is on voice 2
and its quiet harmony is on voice 3.

### `(sound-init)`

Set `AUDCTL=0` and silence all four channels. This is a raw reset; it does not
restore the timer vector. Do not call it while the sequencer is playing: it
changes the clock shared by all four dividers. Use `music-stop` first.

### `(set-tone! channel freq volume)`

Set a continuous pure tone.

- `channel`: `0..3`.
- `freq`: `0..255` (`AUDF`).
- `volume`: `0..15`.

`AUDC = $A0 | volume` (distortion 10, pure tone). The tone continues until
changed or silenced.

### `(set-tone16! pair lo hi volume)` / `(clear-tone16! pair)`

Configure a 16-bit paired voice:

- `pair=0` joins channels 1+2 (zero-based 0+1);
- `pair=1` joins channels 3+4 (zero-based 2+3);
- `lo`/`hi` are the low/high frequency bytes.

The library keeps `AUDCTL` state in the global `audctl`. Pair 0 uses AUDCTL
bit 4 and pair 1 uses bit 3. The setter **ORs** the join bit; it does not clear
the other pair's join bit. `clear-tone16!` clears only the selected pair. Do
not mix this with the sequencer; use `music-wide!` for interrupt-driven 16-bit
bass.

### `(play-envelope channel freq volume)`

A blocking software decay: sets the tone at `volume`, `volume-1`, ..., calls
`delay 1` between steps, and silences at zero.

### `(play-tone channel freq volume duration)`

Blocking: set a tone, `delay duration`, silence.

### `(silence-voice! channel)` / `(silence!)`

Silence one voice or all voices. `silence!` calls `sound-init`.

### Sequencer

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

`music-init` resets voices, loads the note table, and clears the effect state.
If the timer is installed it stops it first, so calling `music-init` during
playback does not lose the saved vector. `play` installs the timer-2 vector and
enables the tick; `stop` disables it, restores the previous vector, and
silences.

- `(music-init)` — reset the sequencer.
- `(music-load score)` — word procedure; copy a packed score string into the
  `$0A00-$0ACF` page and record its length. Longer strings are truncated at
  208 bytes so the score stays on its page below the closure table at `$0B00`.
- `(music-start voice offset)` — start one voice at a byte offset. Voice must
  be 0..3 and the offset must be inside the loaded score; invalid calls are
  ignored. Load and start mask interrupts while updating shared state.
- `(music-play)` / `(music-stop)` — install/remove the timer IRQ. While
  active the sequencer owns POKEY timer 2; `music-stop` restores the previous
  vector and leaves `AUDCTL=0`.
- `(music-playing?)` — 1 while the timer is enabled.
- `(music-irq-count)` — 8-bit tick counter (wraps at 256; useful in probes).
- `(music-wide! on)` — join POKEY channels 3+4 (API channels 2+3) into a
  16-bit voice on track 2. Track 3 and `music-sfx!` are unavailable while wide
  mode is on. `music-play` configures `AUDCTL` for the selected mode. Set this
  before playback.
- `(music-sfx! note ticks distortion volume)` — overlay an effect on voice 3
  while the sequencer is installed. The effect starts immediately, lasts
  `ticks` sequencer ticks (minimum 1), and then voice 3 resumes at its next
  event. Without an installed timer the call is ignored, so it cannot leave a
  stuck tone. It is disabled in wide mode. It briefly masks IRQs while
  updating the shared effect state.

Voices 0, 1, 2, and 3 map to channels 0, 1, 2, and 3. Voice 1 is the timer
channel, so it is a percussion/noise voice: note events only change its volume
and distortion, never `AUDF2`. The game leaves voice 1 silent, uses voice 2 for
bass, and uses voice 3 for a quiet harmony that effects temporarily replace.

### Song notation

`song` is a compile-time macro. It packs all voices into the single 208-byte
score page and expands to `music-load` plus one `music-start` per voice. The
game's "Ode to Joy" arrangement is 183 bytes and lasts about 31 seconds per
loop. An overlong score is a compile error. Events:

| Event | Meaning |
|---|---|
| `(c4 s)` or `c4 s` | note and duration |
| `(r s)` or `r s` | rest and duration |
| `(inst n)` | distortion/instrument `0..15` (10 = pure, 8 = 17-bit noise) |
| `(vol n)` | starting volume `0..15` |
| `(decay n)` | volume step every `n` ticks (0 = sustain) |
| `(trans n)` | signed semitone transpose for the notes that follow (compile time) |
| `(loop)` | jump to the start of this voice |
| `(end)` | stop this voice |

Notes are `c`, `cs`, `d`, `ds`, `e`, `f`, `fs`, `g`, `gs`, `a`, `as`, `b`
followed by octave `0..7` (`a4`, `cs5`, ...). Durations are sequencer ticks or
`s`=15, `e`=30, `q`=60, `h`=120, `w`=240. At 122.65 Hz, `s` is a 16th note at
about 123 BPM.

The note table is tuned for the real 15.7 kHz POKEY clock (C3..B3). Eight-bit voices
cover roughly C2 and above; lower notes clamp at the bottom of that range. Use
`music-wide! 1` for 16-bit bass on voice 2 when you need lower octaves.
`(trans n)` is applied when the score is packed, not by the interrupt, so it
handles B/C crossings and octaves correctly; an out-of-range transposed note
is a compile error.

### Interrupt behavior

`music-play` writes the handler address to `VTIMR2` (`$0212/$0213`) and sets
`POKMSK`/`IRQEN` bit 1. The OS clears the timer interrupt and jumps to the
handler; the handler saves A, X, Y, and the compiler temporaries `$80-$83`,
runs the tick, restores them, and returns with `RTI`. It never touches the
display-list or DLI vectors, so DLIs (`$0200`) and VBIs continue to work.

A DLI handler runs as an NMI and is not masked by the timer IRQ. If music is
active and the DLI uses compiled expressions, it must also save/restore
`$80-$83` (and X/Y) or the timer tick can resume with corrupted temporaries.
DLI examples that only poke a byte need less state.

The tick is independent of the main loop. A busy title screen, line-clear
animation, or pause loop cannot delay a note; only a long `SEI` section can.

### Sequencer memory

| Address | Use |
|---|---|
| `$0940-$094F` | note table (C3..B3 `AUDF+1`, 15.7 kHz) |
| `$0950-$096F` | four 8-byte voice records |
| `$0970-$097F` | playing flag, song page, active mask, wide flag, scratch, IRQ count, saved vector, loaded score length |
| `$0990-$0993` | effect overlay |
| `$0998-$099F` | IRQ scratch |
| `$0A00-$0ACF` | packed score events (208 bytes) |

## Input

### Joystick

- `(read-joystick)` returns the low nibble of PORTA (`$D300`), active low:
  bit 0 up, 1 down, 2 left, 3 right. `15` means centered.
- `(read-joystick2)` returns the high nibble (`0..240`) for port 2.
- `(joystick-up?)`, `(joystick-down?)`, `(joystick-left?)`,
  `(joystick-right?)` return 1 when the direction is pressed.
- `(joystick-fire?)` reads TRIG0 (`$D010`) and returns 1 when pressed.
- `(joystick2-fire?)` reads TRIG1 (`$D011`).

### Keyboard

- `(read-kbcode)` returns the raw POKEY KBCODE (`$D209`), `$FF` when none.
- `(read-skstat)` returns SKSTAT (`$D20F`).
- `(any-key?)` returns 1 while SKSTAT bit 2 is clear.
- `(decode-scan s)` decodes the 6-bit scan code to ATASCII for the game keys:
  A/D/W/S/P/R/H/M, Space, Return, Escape. Other keys return 0.
- `(read-key)` returns the decoded key while held, or 0 when none. It shares
  the repeat state at `$08DA-$08DC` with `key-repeat?`.
- `(key-repeat?)` returns 1 on the initial press and at repeat intervals, 0
  between repeats. It uses `$08DA-$08DC`.
- `(read-ch)` (text-lib) returns the full ATASCII code of the last key, or 0
  when `CH` (`$02FC` / 764) is `$FF`. It opens `K:` once on IOCB #6 (name at
  `$1DC2`, read mode) and issues READ/GETCH only when `CH` is non-empty, so it
  never blocks; the OS `K:` handler translates the raw `CH` code through the
  XL/XE KEYDEF tables and leaves the result in `ATACHR` (`$02FB` / 763).
  Shift, Ctrl, arrows, the OS repeat, and Caps Lock translation are included.
  This is the text-input path used by all four apps.

The game maps `A/D/W/S` and Space to joystick bits in `merge-key`; see the
Tetris source or the book.

### Paddles and console

- `(start-paddles)` writes POTGO (`$D20B`) to start a paddle scan.
- `(read-paddle n)` returns POT0..POT7 (`53760-53767`) for `n=0..7`, or 255
  for an invalid index. These addresses overlap POKEY audio registers when
  paddles are not enabled, so use them deliberately.
- `(read-console)` returns the low 3 bits of CONSOL (`$D01F`): START, SELECT,
  OPTION, active low.

## DOS 2.5 file I/O (text-lib)

These procedures use IOCB #7, which avoids the channel DOS often keeps open.
The filename buffer is `$1D00`, the record buffer is `$1D40`, and the CIO
scratch bytes are `$1DC0/$1DC1`. The `K:` input name used by `read-ch` shares
the text-lib scratch area at `$1DC2-$1DC4`. The record buffer is 65 bytes so
Scribe v2 can write a full 64-column line and its `$9B` terminator without
touching the scratch. They are only available when DOS is resident; `atari800
-run` bypasses DOS, so use an ATR or the Python `CioFiles` harness for file
tests.

### `(cio-open lo hi mode)`

Open the file named by the string pointer `lo/hi`. `mode` is 4 for read or 8
for write; mode 8 truncates an existing file. Returns the CIO status; values
below 128 are success.

### `(cio-close)`

Close IOCB #7 and return the status.

### `(cio-write-buffer len)`

Write `len` bytes from `$1D40`. The caller appends ATASCII EOL (155) when a
line ending is wanted.

### `(cio-read-record max)`

Read one EOL-terminated record into `$1D40`, up to `max` bytes. Returns the
byte count; check `cio-last` for EOF/error (values at or above 128). Scribe v2
passes 65 to read a 64-column line and its terminator in one call.

### `(cio-write-bytes page off len)` / `(cio-read-bytes page off len)`

Binary block I/O through ICCOM 11/7. Write or read `len` bytes at
`page:off`; the data may contain any byte, including `$9B`. Returns the CIO
status. `cio-read-bytes` also stores the actual count in `cio-len`. On DOS 2.5,
keep each request inside a 125-byte sector; Easel uses five-byte chunks for
large pictures and stages them through `$1D40`.

### `cio-len`

The byte count from the last `cio-read-bytes` call.

### `cio-last`

The status of the last CIO call. On real DOS this is `ICSTA`, falling back to
the `Y` return value when `ICSTA` is zero.

## Timing and hardware notes

- The character drawing helpers (`screen!`, `fill-screen`, `fill-rect!`, ...)
  assume the game's 40×24 mode-4 screen. The display-list builder itself
  supports every mode; text helpers for 20-column modes or bitmap modes are
  application code.
- `screen!` owns the `$8000 + row*40 + col` calculation and clips invalid
  coordinates.
- `init-video` and the drawing helpers use `$8000`; a custom list can point
  LMS at another page with `dl-screen!`/`dl-screen-at!`.
- The current code ends at `$6EA0`, 352 bytes below the `$7000` heap; `$8000`
  is the hard screen boundary.
- Zero page usage is reported by the compiler; the game uses 73 of 75 user bytes (`$84-$CC`).

## See also

- [Language Reference](language.md) — forms and limits.
- [Atari Reference](atari.md) — registers and memory map.
- [Tetris Guide](../tetris.md) — real usage of every major library area.
- [Scribe](../apps/scribe.md) — the text-mode and CIO usage in a complete app.
- [Atari 8-bit Programming Notes](atari-programming-notes.md) — source-backed
  hardware and editor notes.
