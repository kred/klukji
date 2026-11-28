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

### `(init-video)`

Install the mode-4 display:

- fill the display list at `$8C00` with three blank lines, mode-4 rows, and a
  JVB;
- install the custom font at `$8800`;
- clear the screen at `$8000`;
- set PF0/PF1/PF2/COLBK and the OS shadows;
- set `SDLST`, `CHBASE`, `DMACTL`, and `SDMCTL`;
- enable the VBI (`NMIEN=$40`).

Call once at startup. It does not enable PMG; call `init-pm` when needed.

### `(init-font)`

Fill the 1 KB font with zero and install the project's glyphs. It calls
`fill-chars 0` first, so it can be used to reset the font. The block/glyph
codes are listed below.

### `(fill-chars value)`

Fill all four font pages (`$8800-$8BFF`) with `value`.

### `(fill-dlist value)`

Fill 32 bytes of the display list at `$8C00` with `value`. `init-video` uses
this before writing the actual display list.

### Double buffering

```scheme
(call draw-buffer!)   ; draw into $8400
(call show-buffer!)   ; display $8400
(call draw-screen!)   ; draw into $8000
(call show-screen!)   ; display $8000
```

`draw-buffer!`/`draw-screen!` change the shared screen pointer (`screen-page!`).
`show-buffer!`/`show-screen!` change the display list LMS address. The caller
owns which page is front; there is no automatic copy.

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

### `(sound-init)`

Set `AUDCTL=0`, silence all four voices, and clear the four tone timers at
`$0A80-$0A83`. Call once before using sound.

### `(set-tone! channel freq volume)`

Set a continuous pure tone.

- `channel`: `0..3`.
- `freq`: `0..255` (`AUDF`).
- `volume`: `0..15`.

`AUDC = $A0 | volume` (distortion 10, pure tone). The tone continues until
changed or silenced.

### `(tone-start channel freq volume frames)`

Arm a one-shot tone. `frames` is stored in the channel's timer; `tone-tick`
decrements it once per frame and silences the voice at zero. `frames=0` never
auto-expires; use `tone-stop` to cancel. Channels are not validated; use 0..3.

### `(tone-tick)`

Advance the four one-shot timers. Call once per frame.

### `(tone-stop channel)`

Cancel a one-shot tone immediately and silence the voice.

### `(set-tone16! pair lo hi volume)` / `(clear-tone16! pair)`

Configure a 16-bit paired voice:

- `pair=0` joins channels 0+1;
- `pair=1` joins channels 2+3;
- `lo`/`hi` are the low/high frequency bytes.

The library keeps `AUDCTL` state in the global `audctl`. It **ORs** the join
bit into `AUDCTL`; it does not clear the other pair's join bit.
`clear-tone16!` clears only the selected pair.

### `(play-envelope channel freq volume)`

A simple blocking software decay: sets the tone at `volume`, `volume-1`, ...,
calls `delay 1` between steps, and silences at zero.

### `(play-tone channel freq volume duration)`

Blocking: set a tone, `delay duration`, silence.

### `(silence-voice! channel)` / `(silence!)`

Silence one voice or all voices. `silence!` calls `sound-init`.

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

- The library assumes ANTIC mode 4 and the 40×24 screen layout.
- `screen!` owns the `$8000 + row*40 + col` calculation and clips invalid
  coordinates.
- The display list and screen addresses are fixed; moving them requires
  changing `init-video`, the linker map, and the font/PMG addresses.
- The current code ends at `$5788`; the `$8000` boundary is the hard link
  limit.
- Zero page usage is reported by the compiler; the game uses 198 of 206 bytes.

## See also

- [Language Reference](language.md) — forms and limits.
- [Atari Reference](atari.md) — registers and memory map.
- [Tetris Guide](../tetris.md) — real usage of every major library area.
