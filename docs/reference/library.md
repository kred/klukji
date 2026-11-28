# Library Reference

`atari/hw-lib.scm` is the hardware library for the compiler. It is written in
the supported Scheme subset and compiled together with the game. This document
lists every public procedure, its arguments, its result, and the hardware it
touches.

Conventions:

- `x`, `y`, `row`, `col` are character coordinates unless stated otherwise.
- `code` is an 8-bit character code (a glyph index).
- Colors are GTIA color bytes (`$HL`, hue/luminance).
- Addresses in `peek`/`poke` and literal-base forms are `0..65535`.
- The library assumes `init-video` has run before any drawing.
- The compiler preserves frames for procedures in a call-graph recursion
  cycle, but an interrupt can preempt any procedure outside that graph. Do not
  call the same library procedure from a DLI/IRQ and main code unless it is
  leaf-safe and documented as such.

## Banked memory

The bank API is emitted first so its code stays below `$4000`. Each routine
restores the base bank before returning.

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
| 8 | map | 10 | 8 | 4 | 40×24 pixels |
| 9 | map | 10 | 4 | 2 | 80×48 |
| 10 | map | 20 | 4 | 4 | 80×48 |
| 11 | map | 20 | 2 | 2 | 160×96 |
| 12 | map | 20 | 1 | 2 | 160×192 |
| 13 | map | 40 | 2 | 4 | 160×96 |
| 14 | map | 40 | 1 | 4 | 160×192 |
| 15 | map | 40 | 1 | 1.5 | 320×192 |

The builder does not allocate screen memory. The default `$8000` page is
sized for the game's 960-byte mode-4 screen; a full mode-15 screen needs 7,680
bytes, so place it with `dl-screen-at!` in a region your program owns.

The builder procedures behind the macro are public for dynamic layouts:

- `(dl-reset!)` — cursor `$8C00`, screen `$8000`, force an LMS, clear DLI state.
- `(dl-blank! n)` / `(dl-blank-dli! n)` — blank scan lines.
- `(dl-mode! mode rows)` / `(dl-mode-dli! mode rows)` — mode lines.
- `(dl-dli!)` — set the DLI bit on the next instruction.
- `(dl-lms! page)` / `(dl-screen! page)` — load screen memory at `page*256`.
- `(dl-screen-at! hi lo)` — load an arbitrary 16-bit screen address.
- `(dl-jvb!)` — emit `JVB $8C00`.
- `(dl-install!)` — write SDLST and DLISTL/H.
- `(dl-first-lms)` / `(dl-patch-lms! page)` — locate or rewrite the first LMS.

`dl-mode!` advances the screen pointer by `rows * bytes-per-line` and inserts
an LMS before a line that would begin a new 4K page. For map modes, keep the
screen buffer arranged so a single mode line does not cross a 4K boundary;
ANTIC's screen address counter wraps inside 4K.

### `(init-video)`

Install the mode-4 display used by the game:

- build three blank instructions (24 scanlines), 24 mode-4 rows, and a JVB;
- install the custom font at `$8800`;
- clear the screen at `$8000`;
- set PF0/PF1/PF2/COLBK and the OS shadows;
- set `SDLST`, `CHBASE`, `DMACTL`, and `SDMCTL`;
- enable the VBI (`NMIEN=$40`).

Call once at startup. It does not enable PMG; call `init-pm` when needed.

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
automatic copy.

### `(set-hscroll! n)`, `(set-vscroll! n)`, `(set-chactl! n)`

Write the ANTIC register and its OS shadow:

- HSCROL `$D404` (54276), shadow 35872.
- VSCROL `$D405` (54277), shadow 35873.
- CHACTL `$D401` (54273), shadow 35874.

Scroll registers are write-only; verify them with the emulator monitor.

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
`NEXT`, `HOLD`). The title uses `PRESS START` and `MUSIC ON`. Unlisted codes
are blank unless a program installs its own glyphs.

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
`AUDF2=$7F`, `AUDCTL` bit 0 = 15 kHz, giving one tick every 8.53 ms
(117.19 Hz). API channel 1 (POKEY channel 2) is therefore the percussion
voice and must not be retuned while the sequencer is running.

### `(sound-init)`

Set `AUDCTL=0` and silence all four channels. This is a raw reset; it does not
stop the sequencer or restore the timer vector.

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

The library keeps `AUDCTL` state in the global `audctl`. It **ORs** the join
bit into `AUDCTL`; it does not clear the other pair's join bit.
`clear-tone16!` clears only the selected pair. Do not mix this with the
sequencer; use `music-wide!` for interrupt-driven 16-bit bass.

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
    (inst 10) (vol 12) (decay 3)
    (a4 s) (c5 s) (e5 s) (a5 s)
    (loop))
  (voice 1
    (inst 8) (vol 10) (decay 1)
    (c3 e) (r e) (c3 e) (r e)
    (loop))
  (voice 2
    (inst 10) (vol 10) (decay 0)
    (a3 q) (e3 q)
    (loop)))
(call music-play)
```

`music-init` resets voices, loads the note table, and clears the effect state.
`play` installs the timer-2 vector and enables the tick; `stop` disables it,
restores the previous vector, and silences.

- `(music-init)` — reset the sequencer.
- `(music-load score)` — word procedure; copy a packed score string into the
  `$0A00-$0ACF` page. Longer strings are truncated at 208 bytes so the closure
  call block at `$0AD0` is never overwritten.
- `(music-start voice offset)` — start one voice at a byte offset.
- `(music-play)` / `(music-stop)` — install/remove the timer IRQ. While
  active the sequencer owns POKEY timer 2; `music-stop` restores the previous
  vector and leaves `AUDCTL=0`.
- `(music-playing?)` — 1 while the timer is enabled.
- `(music-irq-count)` — monotonic tick counter (useful in probes).
- `(music-wide! on)` — pair channels 3+4 into a 16-bit voice on track 2.
  Track 3 and `music-sfx!` are unavailable while wide mode is on. `music-play`
  configures `AUDCTL` for the selected mode.
- `(music-sfx! note ticks distortion volume)` — overlay an effect on voice 3.
  The effect starts immediately, lasts `ticks` sequencer ticks, and then
  voice 3 resumes its track. It is disabled in wide mode. It briefly masks
  IRQs while updating the shared effect state.

Voices 0, 1, 2, and 3 map to channels 0, 1, 2, and 3. Voice 1 is the timer
channel, so it is a percussion/noise voice: note events only change its volume
and distortion, never `AUDF2`. Voice 3 is the effect overlay.

### Song notation

`song` is a compile-time macro. It packs each `voice` into one 208-byte score
page and expands to `music-load` plus one `music-start` per voice. Events:

| Event | Meaning |
|---|---|
| `(c4 s)` or `c4 s` | note and duration |
| `(r s)` or `r s` | rest and duration |
| `(inst n)` | distortion/instrument `0..15` (10 = pure, 8 = 9-bit noise) |
| `(vol n)` | starting volume `0..15` |
| `(decay n)` | volume step every `n` ticks (0 = sustain) |
| `(trans n)` | signed semitone transpose |
| `(loop)` | jump to the start of this voice |
| `(end)` | stop this voice |

Notes are `c`, `cs`, `d`, `ds`, `e`, `f`, `fs`, `g`, `gs`, `a`, `as`, `b`
followed by octave `0..7` (`a4`, `cs5`, ...). Durations are sequencer ticks or
`s`=15, `e`=30, `q`=60, `h`=120, `w`=240. At 117.19 Hz, `s` is a 16th note at
about 117 BPM.

The note table is tuned for the 64 kHz POKEY clock. Eight-bit voices cover
roughly C3 and above; lower notes clamp at the bottom of that range. Use
`music-wide! 1` for 16-bit bass on voice 2 when you need octaves 1–2.

### Interrupt behavior

`music-play` writes the handler address to `VTIMR2` (`$0212/$0213`) and sets
`POKMSK`/`IRQEN` bit 1. The OS clears the timer interrupt and jumps to the
handler; the handler saves A, X, Y, and the compiler temporaries `$80-$83`,
runs the tick, restores them, and returns with `RTI`. It never touches the
display-list or DLI vectors, so DLIs (`$0200`) and VBIs continue to work.

The tick is independent of the main loop. A busy title screen, line-clear
animation, or pause loop cannot delay a note; only a long `SEI` section can.

### Sequencer memory

| Address | Use |
|---|---|
| `$0940-$094F` | note table (octave-3 `AUDF+1`) |
| `$0950-$096F` | four 8-byte voice records |
| `$0970-$097F` | playing flag, song page, active mask, wide flag, scratch, IRQ count, saved vector |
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
  A/D/W/S/P/R/H, Space, Return, Escape. Other keys return 0.
- `(read-key)` returns the decoded key while held, or 0 when none. It shares
  the repeat state at `$08DA-$08DC` with `key-repeat?`.
- `(key-repeat?)` returns 1 on the initial press and at repeat intervals, 0
  between repeats. It uses `$08DA-$08DC`.

The game maps `A/D/W/S` and Space to joystick bits in `merge-key`; see the
Tetris source or the book.

### Paddles and console

- `(start-paddles)` writes POTGO (`$D20B`) to start a paddle scan.
- `(read-paddle n)` returns POT0..POT7 (`53760-53767`) for `n=0..7`, or 255
  for an invalid index. These addresses overlap POKEY audio registers when
  paddles are not enabled, so use them deliberately.
- `(read-console)` returns the low 3 bits of CONSOL (`$D01F`): START, SELECT,
  OPTION, active low.

## Timing and hardware notes

- The character drawing helpers (`screen!`, `fill-screen`, `fill-rect!`, ...)
  assume the game's 40×24 mode-4 screen. The display-list builder itself
  supports every mode; text helpers for 20-column modes or bitmap modes are
  application code.
- `screen!` owns the `$8000 + row*40 + col` calculation and clips invalid
  coordinates.
- `init-video` and the drawing helpers use `$8000`; a custom list can point
  LMS at another page with `dl-screen!`/`dl-screen-at!`.
- The current code ends at `$68DE`; the `$8000` boundary is the hard link
  limit.
- Zero page usage is reported by the compiler; the game uses 203 of 206 bytes.

## See also

- [Language Reference](language.md) — forms and limits.
- [Atari Reference](atari.md) — registers and memory map.
- [Tetris Guide](../tetris.md) — real usage of every major library area.
