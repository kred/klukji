# Atari 8-bit Reference

This is the hardware reference used by the compiler, the library, and the game.
It is not a complete Atari hardware manual; it documents the registers and
memory conventions this project relies on.

For the language and library APIs, see the [Language Reference](language.md)
and [Library Reference](library.md).

## Memory map

### Project map

| Address | Size | Use |
|---|---|---|
| `$0000-$007F` | 128 B | OS zero page (do not use) |
| `$0080-$0083` | 4 B | compiler expression temporaries |
| `$0084-$00CE` | 75 B | compiler user allocation |
| `$00CF-$00D0` | 2 B | runtime screen pointer (`$CF` low byte always 0, `$D0` page byte) |
| `$00D1-$00D3` | 3 B | closure runtime (next ID, pointer, argument pointer) |
| `$00D4-$00E5` | 18 B | OS FP registers FR0/FR1 (float programs) |
| `$00E6-$00FF` | 26 B | OS FP workspace (avoid unless using floats) |
| `$0100-$01FF` | 256 B | 6502 stack |
| `$0600-$0617` | 24 B | compiler word/string runtime scratch |
| `$0618-$061A` | 3 B | closure call ID and saved closure pointer |
| `$0620-$062B` | 12 B | `funcall` argument block |
| `$0700-$1CFB` | 5,628 B | DOS 2.5 resident memory (user programs avoid it) |
| `$0800-$08C7` | 200 B | Tetris board (10×20 cells) |
| `$08D0-$08D6` | 7 B | shuffled seven-bag |
| `$08DA-$08DC` | 3 B | keyboard scan/repeat state |
| `$08DE-$08E1` | 4 B | pause, last key, repaint, soft-drop state |
| `$0900-$0937` | 56 B | Tetris shape table (7×4×4 packed nibbles) |
| `$0940-$094F` | 16 B | sequencer note table |
| `$0950-$096F` | 32 B | four sequencer voice records |
| `$0970-$097F` | 16 B | sequencer globals and saved timer vector |
| `$0980-$098F` | 16 B | display-list builder state |
| `$0990-$099F` | 16 B | effect overlay and IRQ scratch |
| `$0A00-$0ACF` | 208 B | packed music score |
| `$0B00-$1AFF` | 4 KB | 256-entry closure table (16 B each) |
| `$2000-$6EA0` | 20,129 B | current generated code |
| `$7000-$7FFF` | 4 KB | Klukji heap (when heap features are used) |
| `$8000-$83BF` | 960 B | visible screen (40×24) |
| `$8400-$87BF` | 960 B | double-buffer draw page |
| `$8800-$8BFF` | 1 KB | custom mode-4 font |
| `$8C00-$8CFF` | 255 B usable | ANTIC display list area (current list is 32 B; JVB needs 3 bytes) |
| `$8D00-$8D7F` | 128 B | bank-page allocation bitmap |
| `$8D80-$8D87` | 8 B | bank-page masks |
| `$9000-$97FF` | 2 KB | player/missile graphics |

### Application maps

The project map above is Tetris's layout. The native applications reuse the
upper memory in different ways:

| Application | Code ends | Application memory |
|---|---|---|
| Scribe | `$4730` (10,033 B) | document `$6000-$73FF`; line tables `$5D80-$5F7F`; screen `$8000-$83BF` |
| Scribe v2 | `$587A` (14,459 B) | document `$6600-$8FFF` (168 lines × 64 columns); font `$9000-$92FF`; line tables `$9300-$95FF`; shift/row/mask tables `$9600-$98FF` and shifted high `$9F00-$9FFF`; static arena `$9900-$9DFF`; line cache and column tables `$9E00-$9EBF`; bitmap `$A000-$AFEF` and `$B000-$BE0F`; display list `$BE10-$BED9` |
| Abacus | `$6E00` (19,969 B) | screen `$9E00-$A1BF`; display list `$A200-$A21F`; cell text `$A300-$A9BF`; values `$AA00/$AA80`; flags `$AB00`; edit buffer `$AB80` |
| Easel | `$6928` (18,729 B) | fill stack `$8500-$88FF`; PMG base `$8000` (player 0 data `$8400`); display list `$8C00-$8CAF`; bitmap `$A000-$AFEF` and `$B000-$B90F` with a 16-byte hole at `$AFF0`; text rows `$BA00-$BA9F` |

Easel's bitmap is split because a mode-E scan line cannot cross a 4K
boundary. Its display list reloads the screen pointer with LMS at `$B000`.

### General Atari layout

- `$0000-$00FF`: zero page, fast one-byte addresses.
- `$0100-$01FF`: hardware stack.
- `$0200-$07FF`: low RAM (DOS 2.5 uses `$0700-$1CFB` when resident).
- `$A000-$BFFF`: RAM when no cartridge is mapped there.
- `$C000-$CFFF`: XL/XE OS ROM; writes are ignored and reads return ROM, so
  never place code, fonts, tables, or data here.
- `$D000-$D7FF`: GTIA, ANTIC, POKEY, PIA.
- `$D800-$DFFF`: OS floating-point package.
- `$E000-$FFFF`: OS ROM.

## CPU and zero page

The CPU is a 6502-family processor with a 16-bit address bus and 8-bit
registers `A`, `X`, `Y`, a stack pointer `S`, and status flags.

The compiler's zero-page allocation is a language-level budget:

```text
$80-$83   expression temporaries
$84-$CE   user globals, byte/word parameters, let arenas
$CF/$D0   screen pointer
$D1-$D3   closure runtime
$D4-$E5   Atari OS FP registers FR0/FR1 (float programs)
$E6-$FF   OS FP workspace (float programs)
```

The allocator reports exhaustion as a compile-time error. The current game
uses 73 of 75 user bytes (`$84-$CE`, last byte `$CC`; two free). Word
variables and word parameters consume two bytes each.

## Floating point

Klukji floats call the Atari OS decimal floating-point package at
`$D800-$DB28`. The compiler uses these entry points:

| Entry | Address | Function |
|---|---|---|
| `AFP` | `$D800` | ASCII to float in FR0 |
| `IFP` | `$D9AA` | 16-bit integer in FR0 to float |
| `FPI` | `$D9D2` | float in FR0 to 16-bit integer (rounds) |
| `FSUB` | `$DA60` | FR0 = FR0 - FR1 |
| `FADD` | `$DA66` | FR0 = FR0 + FR1 |
| `FMUL` | `$DADB` | FR0 = FR0 * FR1 |
| `FDIV` | `$DB28` | FR0 = FR0 / FR1 |

`FR0` is `$D4-$D9`; `FR1` is `$E0-$E5`. Float literals are parsed by `AFP` at
run time and stored in the Klukji heap. The OS format is six-byte decimal BCD,
not IEEE binary floating point. The OS routines are slow relative to integer
code and should not be called inside a tight game loop.

## Display

### Mode 4

The game uses ANTIC mode 4:

- 40 columns × 24 rows;
- 4×8 character cells;
- 2 bits per pixel;
- 160×192 visible pixels;
- four colors: COLBK, PF0, PF1, PF2;
- PF3 is spare/unused in this mode.

The screen memory is one byte per character. The screen base is `$8000`; the
draw buffer is `$8400`.

### ANTIC modes

The display-list builder supports every text and map mode:

| Mode | Kind | Bytes/line | Scanlines | Colors |
|---|---|---|---|---|
| 2 | text | 40 | 8 | 2 |
| 3 | text | 40 | 10 | 2 |
| 4 | text | 40 | 8 | 4 |
| 5 | text | 40 | 16 | 4 |
| 6 | text | 20 | 8 | 5 |
| 7 | text | 20 | 16 | 5 |
| 8 | map | 10 | 8 | 4 |
| 9 | map | 10 | 4 | 2 |
| 10 | map | 20 | 4 | 4 |
| 11 | map | 20 | 2 | 2 |
| 12 | map | 20 | 1 | 2 |
| 13 | map | 40 | 2 | 4 |
| 14 | map | 40 | 1 | 4 |
| 15 | map | 40 | 1 | 1.5 |

Modes 2-7 are character modes; modes 8-15 are map/bitmap modes. Mode 0 is a
blank line and mode 1 is a jump. `display-list` has a `blank` clause and
appends the JVB automatically; when building manually, call `dl-jvb!`. There
is no `jvb` macro clause.

### Mode 15 and Scribe v2

Mode 15 is the 320×192 one-bit map mode (GRAPHICS 8). It uses 40 bytes per
scanline and one scanline per mode line, so a full screen needs 192 mode
lines and 7,680 bytes. Scribe v2 builds this list once at `$BE10`:

```text
$70 $70 $70          three blank 8-scanline lines (24-line top border)
$4F $00 $A0          line 0, LMS to $A000
$0F × 101            lines 1..101
$4F $00 $B0          line 102, LMS to $B000
$0F × 89             lines 103..191
$41 $10 $BE          JVB back to $BE10
```

The list is 202 bytes. The bitmap is split at the 4K boundary: rows 0..101
are at `$A000-$AFEF`, the 16 bytes at `$AFF0-$AFFF` are unused, and rows
102..191 are at `$B000-$BE0F`. The second LMS is required because a scanline
may not cross a 4K boundary.

Scribe v2 uses COLPF1 for the 1 bits and COLBK for the 0 bits. Its dark theme
is COLPF1 `$0E` on COLBK `$00`; the light theme swaps them. The 5×8 cell is
drawn from a row-major 4×6 glyph table at `$9000-$92FF`, with pre-shifted pattern
tables at `$9F00/$9600` and masks at `$9880`. The application memory map is
in the [Scribe v2 guide](../apps/scribe2.md).

### Display list

The game's list at `$8C00` is:

```text
$70 $70 $70          three blank instructions (24 scanlines)
$44 $00 $80          first mode-4 row, LMS to $8000
$04 × 23             remaining mode-4 rows, no new LMS
$41 $00 $8C          JVB: jump to $8C00, wait for VBLANK
```

`$44` is a mode-4 line with an LMS address; `$04` continues with the next 40
bytes; `$41` is a JVB instruction. The `display-list` macro and the `dl-*`
procedures in `hw-lib.scm` generate this pattern for any mix of modes, with
automatic LMS placement and optional DLI bits.

The display-list area is 256 bytes (`$8C00-$8CFF`); a malformed list that
overflows stops emitting rather than corrupting the bank bitmap at `$8D00`.
The game's screen map is only 960 bytes, enough for mode 4. Full map modes
need a larger screen buffer at an address the program owns.

### Character set

The font is 1 KB at `$8800`, 128 glyphs × 8 bytes. It is a custom 2-bit
multicolor font, not the OS 1-bit font.

Block/glyph codes used by the game:

| Code | Purpose |
|---|---|
| 0 | blank |
| 1 | solid PF0 frame block |
| 3 | falling block, cyan top cap, background shadow |
| 4 | PF1 ghost outline |
| 5 | landed block, cyan top cap, background shadow |
| 6 | solid PF1 title block |
| 8 | flat landed/preview block |
| 10 | 2×2 PF1 sparkle |
| 11 | flat PF1 logo brick |
| 16-25 | digits 0-9 |
| 33/35/36/37/38/39/40/41/44/45/46/47/48/50/51/52/53/54/56 | A/C/D/E/F/G/H/I/L/M/N/O/P/R/S/T/U/V/X |

The HUD and title use the letter codes above. Code 0 is the space.

The block glyphs are 3×6 bodies with a cyan top cap and a background-colored
right/bottom shadow. A 2×2 piece therefore reads as four tiles rather than two
bars.

### Colors

The palette registers are GTIA color bytes: high nibble hue, low nibble
luminance.

| Register | Address (hex / dec) | Value | Role |
|---|---|---|---|
| PF0 | `$D016` / 53270 | `$2C` | orange/coral frame and landed blocks |
| PF1 | `$D017` / 53271 | `$9C` | cyan HUD, ghost, bevels |
| PF2 | `$D018` / 53272 | `$BC` | green falling piece |
| PF3 | `$D019` / 53273 | `$0E` | white (spare in mode 4) |
| COLBK | `$D01A` / 53274 | `$84` | dark navy background |

The OS shadows are at `$02C4-$02C8` (708-712). Update both the GTIA register and
the shadow when changing a color; `set-color!` does this.

The actual RGB output depends on NTSC vs PAL and the emulator/monitor palette.
The roles are more important than the exact hue.

### Vertical blank and timing

- `VCOUNT` is `$D40B` / 54283, in scanline/2 units.
- `wait-vblank` polls until VCOUNT is 0.
- `present!` calls `wait-vblank`.
- NTSC refresh is about 60 Hz; PAL about 50 Hz.
- Gameplay timers (gravity, lock delay, DAS) are counted in loop iterations,
  one per `present!`. Music uses the independent POKEY timer-2 interrupt.

## Players and missiles (PMG)

### Registers

| Register | Address (hex / dec) | Purpose |
|---|---|---|
| HPOSP0-3 | `$D000-$D003` / 53248-53251 | player horizontal position |
| SIZEP0-3 | `$D008-$D00B` / 53256-53259 | player width: 0=8, 1=16, 2=8 (normal duplicate), 3=32 px |
| COLPM0-3 | `$D012-$D015` / 53266-53269 | player color |
| PRIOR | `$D01B` / 53275 | priority and GTIA mode |
| GRACTL | `$D01D` / 53277 | enable players/missiles |
| HITCLR | `$D01E` / 53278 | clear collisions |
| PMBASE | `$D407` / 54279 | PM memory page |
| SDMCTL | `$022F` / 559 | OS shadow of DMACTL |

### DMACTL

`DMACTL` (`$D400` / 54272) controls display-list and PMG DMA:

- `$22` = display-list DMA + normal playfield (no PMG DMA).
- `$2A` = `$22` + player DMA (double-line PM).
- `$3A` = `$22` + player DMA + single-line PM.
- `$26` = `$22` + missile DMA only — **not players**.
- `$2E` = players + missiles, double-line.

The project uses **`$3A`** for single-line player DMA. Update `SDMCTL` (559) to
the same value; otherwise the OS VBI restores `DMACTL=$22` and PMG flickers off.

### PMG memory

`PMBASE=$90` → PM memory at `$9000`.

- Visible player data starts at `PMBASE+$400+32` = `$9420` for screen scanline 0.
- Player 0 data page: `$9400-$94FF`; player 1: `$9500`; player 2: `$9600`;
  player 3: `$9700`.
- In single-line resolution, data bytes 32..223 correspond to the 192 visible
  scanlines.
- The library's `player-fill!` accepts screen scanlines and adds the +32 offset.

### Priority

`PRIOR` bits 0-3 select a priority mode. The project uses `PRIOR=4`:

```text
playfield pixels (PF0-PF2) in front of players in front of background
```

That is what lets a black player mask show through empty background cells
without hiding blocks, text, or the ghost.

### Black well mask

The game covers the 10-cell interior with four players:

| Player | Screen x | Width | HPOSP |
|---|---|---|---|
| P0 | 60 | 8 | 108 |
| P1 | 68 | 8 | 116 |
| P2 | 76 | 8 | 124 |
| P3 | 84 | 16 | 132 |

`HPOSP = 48 + screen_x`. All four use `COLPM=0` (black). `GRACTL=2` enables
players only. The well data fills screen scanlines 16-175 (text rows 2-21),
which is raw player data 48-207.

The title screen does not enable PMG; the mask is set up by `start-game` and
`reset-game`.

## POKEY

### Sound

POKEY has four channels. Each channel has:

- `AUDF` (frequency): `$D200`, `$D202`, `$D204`, `$D206`;
- `AUDC` (control/volume): `$D201`, `$D203`, `$D205`, `$D207`;
- `AUDCTL`: `$D208` (53768).

A pure tone uses `AUDC = $A0 | volume`. Volume is 0-15; higher is louder.
Distortion bits 4-7 select the waveform: 10 and 14 are pure tones, 8 is
17-bit polynomial noise, and 0 is also noise; the other values give
buzzy/noisy timbres. 9-bit polynomial noise requires AUDCTL bit 7, which the
sequencer does not set.

POKEY channels are numbered 0–3 in the API. Musicians often call them
voices 1–4. The game's interrupt-driven sequencer uses:

- channel 0 (voice 1): melody;
- channel 1 (voice 2): timer 2; the game leaves the old percussion channel
  silent;
- channel 2 (voice 3): bass; paired with channel 3 in wide mode;
- channel 3 (voice 4): quiet harmony, or a short effect overlay.

The sequencer tick uses timer 2:

- `AUDCTL` bit 0 = 1 selects the 15 kHz clock;
- `AUDF2 = $7F` gives a nominal 15000/128 = 117.19 Hz; the real 15.7 kHz
  clock gives about 122.65 Hz (about 121.5 Hz on PAL);
- `IRQEN` bit 1 enables the timer 2 interrupt;
- the OS dispatches it through `VTIMR2` at `$0212/$0213`;
- the handler must finish with `RTI` and preserve A, X, Y, and the
  compiler temporaries it uses.

The library installs its handler at `$0212`, not at the DLI vector `$0200`, so
DLIs can run at the same time. `music-stop` restores the previous vector.
A DLI that uses compiled expressions while music plays must preserve `$80-$83`
and X/Y, because the NMI can interrupt the timer tick.

POKEY timer interrupts are level-sensitive. The OS clears the timer status
before jumping to the vector. The handler runs with interrupts disabled and
must not perform long blocking work.

### Random

`RANDOM` is at `$D20A` / 53770. The seven-bag shuffle reads it. The exact
sequence depends on the emulator/machine state; tests should compare previews
against actual spawns, not against a hard-coded bag.

### Keyboard and console

- `KBCODE` (`$D209` / 53769) holds the scanned key code.
- `SKSTAT` (`$D20F` / 53775) bit 2 is the any-key/scan status.
- `CH` (`$02FC` / 764) holds the raw keyboard code, `$FF` when no key is
  pending; bits 7 and 6 are Ctrl and Shift and bits 5..0 are the hardware
  key. It is not ATASCII.
- `ATACHR` (`$02FB` / 763) receives the translated ATASCII only when the OS
  `K:` handler processes a pending `CH` through CIO GETCH. `read-ch` in
  `text-lib.scm` opens `K:` once on IOCB #6, calls GETCH only when `CH` is
  non-empty, and returns `ATACHR`; polling `CH` while reading `ATACHR`
  directly returns stale or zero data on a real Atari.
- `CONSOL` (`$D01F` / 53279) reads START/SELECT/OPTION.
- Joystick port 1 directions: `PORTA` (`$D300` / 54016) low nibble.
- Joystick port 2: high nibble.
- Fire buttons: `TRIG0`/`TRIG1` (`$D010`/`$D011`, 53264/53265), active low.

## Banking

The bank API supports:

| Model | Build flag | Hardware |
|---|---|---|
| 64 KB | `xl` / `atari800` | no banking |
| 130XE | `xe` | 4 extended banks |
| RAMBO | `rambo` | 16 extended banks |
| Compy 320XE | `320xe` | 16 extended banks |

`bank!` selects a bank in `$4000-$7FFF`; `bank-base!` restores the base bank. On
a 64 KB machine `bank!` is a documented no-op. The compiler rejects a direct
`bank!` when the 24-byte PORTB sequence would cross `$4000` (roughly `$3FE8`
and above). Valid bank numbers are 0..3 on a 130XE and 0..15 on RAMBO/320XE.

Safe API:

- `bank-init` clears the allocation map.
- `bank-alloc bank` returns a page 0..63, or 255 if full.
- `bank-free bank page` frees a page.
- `bank-read bank page off` returns a byte.
- `bank-write bank page off value` writes a byte.
- `bank-fill bank page off count value` fills bytes.
- `peek-page`/`poke-page` provide raw `$4000+page*256+off` access.

The map is at `$8D00`, masks at `$8D80`. Pages are 256 bytes; a 130XE has
4 banks × 64 pages, RAMBO/320XE have 16 × 64.

## Binary load files and code layout

The compiler emits a binary load file (`.xex` on the PC/emulator;
`.COM`/`.EXE` on Atari DOS). The format is often called XEX after the
emulator filename; DOS loads the same bytes from a `.COM` file:

- load segment starting at `$2000`;
- entry trampoline at `$2000` jumps over procedure bodies;
- procedure bodies follow, then re-entrant wrappers and initialization;
- executable top-level forms run in source order;
- an `RTS` follows them;
- RUNAD is `$2000`.

Literal string/vector/float data is emitted inline where it is used. The code
must end before the `$7000` heap when heap features are used, or before the
`$8000` screen otherwise. The current game ends at `$6EA0`: 352 bytes below
the heap and about 4.4 KB below `$8000`.

## Current budgets

```text
Tetris:    code $2000-$6EA0, 20,129 bytes, 73 / 75 zero-page bytes
Scribe:    code $2000-$4730, 10,033 bytes, 70 / 75 zero-page bytes
Scribe v2: code $2000-$587A, 14,459 bytes, 73 / 75 zero-page bytes,
           45 / 1,280 static-arena bytes
Abacus:    code $2000-$6E00, 19,969 bytes, 72 / 75 zero-page bytes
Easel:     code $2000-$6928, 18,729 bytes, 64 / 75 zero-page bytes
```

When adding code or globals, check these budgets before assuming a feature will
fit. The current numbers already include whole-program dead procedure
elimination and the instruction-level second pass; both are described in
[Compiler Internals](../compiler.md).

For the wider hardware/technique context behind the native applications, see
[Atari 8-bit programming notes](atari-programming-notes.md).
