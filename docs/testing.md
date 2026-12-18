# Testing

The project tests the compiler, the generated 6502 code, the hardware library,
and the game at several levels. This document describes the suites, how the
emulator probes work, and how to add new tests. The on-target K0 compiler has
its own suites and results: [Testing K0](selfhost/testing.md).

## Commands

```sh
make test              # compiler unit/negative + executable semantics
make test-emulator     # game + hardware probes in atari800
make test-mutation     # deliberate compiler mutations
make test-scribe       # Scribe screen/CIO tests
make test-scribe-dos   # Scribe load/save on a real DOS 2.5 ATR
make test-scribe2      # Scribe v2 bitmap/font/theme/scroll tests
make test-scribe2-dos  # Scribe v2 65-byte record on a real DOS 2.5 ATR
make test-abacus       # spreadsheet editing, formulas, save/load
make test-abacus-dos   # Abacus load/save on a real DOS 2.5 ATR
make test-easel        # paint tools, bitmap, PMG cursor, .MIC save/load
make test-real-apps    # host apps: keyboard playback + DOS 2.5 ATR checks
make test-real-k0-apps # K0 apps: same real DOS playback (run make k0 first)
make test-all          # compiler, semantic, game, hardware, mutation, apps
```

Requirements:

- `csc` (CHICKEN Scheme) for the compiler and its test runner.
- Python 3.10+ for the test harnesses (standard library only).
- `atari800` for the emulator probes; the compiler/semantic suites do not need
  it.

## Current results

```text
compiler-tests.scm:        140 passed, 0 failed
run_semantic_tests.py:      52 passed, 0 failed
game probes:                30 passed, 0 failed
hardware probes:            28 passed, 0 failed
Scribe tests:                1 suite + DOS round-trip passed
Scribe v2 tests:             1 suite + DOS round-trip passed
Abacus tests:                1 suite + DOS round-trip passed
Easel tests:                 1 suite passed (headless .MIC round-trip)
mutation suite:             10/10 killed (100%)
real keyboard/DOS playback:  Scribe, Scribe v2, Abacus, Easel (host and K0) passed
```

All compiler mutations are killed. The `let-arena` guard is covered by the
current tests; if it survives again, treat that as a regression in the test
suite, not as an accepted exception.

## Compiler tests

`atari/compiler-tests.scm` is a Scheme program that builds a set of small
programs, compiles them, and checks bytes/behavior. It covers:

- reader/validation and diagnostics;
- byte/word/address encoding;
- fixups and long branches;
- literal `aset!`/`abyte`/`screen!` codegen;
- constant-operand arithmetic/comparisons;
- power-of-two quotient/modulo;
- lambdas, closures, funcall, tail calls;
- word expressions, word procedures, and re-entrant frames;
- user macros and quoted data;
- lists, strings, vectors, characters, and floats;
- `mem-read`/`mem-write`;
- bank encodings for all models;
- second-pass branch relaxation, jump removal, tail calls, dead tails, and
  peepholes;
- dead procedure elimination, including shared-global dependencies;
- XEX framing/run address.

Run directly:

```sh
cd atari
./compiler-tests
```

## Semantic tests

`atari/tests/run_semantic_tests.py` compiles 52 executable cases and runs them with
`emu6502.py`, a small 6502 interpreter. It checks arithmetic, comparisons,
loops, procedures, nested calls, `let`, `or`, division, memory, `screen!`,
closures, tail and non-tail recursion, re-entrant closures, runtime
page/offset memory, entry initialization, forward calls, bank switching,
characters, user macros, words/word procedures, lists, strings, vectors, and
quoted data.

The interpreter is not an Atari: it does not emulate ANTIC/GTIA/POKEY or the
OS floating-point ROM. It is a CPU/memory oracle for language semantics. Float
tests therefore live in the atari800 probe suite.

Run:

```sh
cd atari
python3 tests/run_semantic_tests.py
```

## Game probes

`atari/tests/run_game_tests.py` compiles a probe by taking the game source up to
the `START` marker, appending a small `(label START) ...` program, and building
it with `build-game`. The probe writes results to POKEY registers `53760+n` and
loops forever. The harness runs atari800, reads the last POKEY record, and
compares the first 8 bytes.

Current game probes:

```text
bounds, clear-two, gravity-curve, gravity-frames, level-up, soft-drop-hold,
well-mask, next-preview, hard-drop, hard-drop-after-move, keyboard-map,
ghost-state, ghost-landing, hold-state, pause-state, bag-permutation,
rotation-kicks, edge-reach, shape-sanity, hud-labels, board-layout,
block-bevel, lock-bevel, counter-saturate, music-state, tone-sfx,
title-layout, hard-drop-clean, lock-slide, title-prompts
```

Highlights:

- `gravity-curve` checks the faster level curve and that a fresh game starts
  at 30 frames per cell.
- `gravity-frames` checks that `py` stays put for 29 updates and moves on the
  30th.
- `hard-drop-after-move` checks that a same-frame move cannot leave stale
  falling-piece cells after a hard drop.
- `level-up` clears the tenth line and checks lines/level/gravity/score.
- `soft-drop-hold` checks immediate first drop and every-other-frame repeat.
- `well-mask` checks the PMG mask: `SDMCTL=58`, `GPRIOR=4`, raw data
  47=0/48=255/207=255/208=0, and P0/P3 collisions with blocks at x60/x96.
- `next-preview` forces the seventh piece and checks `[0,6,1]`.
- `hard-drop-clean` checks old screen cells and the exposed/covered landing
  codes.
- `ghost-landing` checks that the landing-frame ghost erase cannot hide the
  falling piece.
- `lock-bevel` checks that a newly covered cell loses its cyan cap.
- `counter-saturate` checks score/lines saturation at the 8-bit cap.
- `music-state` checks the three active voices, the 183-byte score length, and
  a clean stop.
- `tone-sfx` checks that effects are refused before the sequencer is installed
  and recorded after it is.
- `title-layout` checks the 5×7 wordmark, the R's leg, and the sparkles.
- `title-prompts` checks the `M MUSIC ON/OFF` prompt, its F glyph, and the `M`
  toggle edge, including release and re-press.

Run:

```sh
cd atari
python3 tests/run_game_tests.py
```

If `atari800` is missing, the harness prints a skip message.

## Hardware probes

`atari/tests/run_hw_tests.py` builds standalone programs with `hw-lib.scm` and
checks registers, memory, and POKEY behavior. It covers:

```text
pokey-tone, pokey-16bit, video-registers, input-idle, buffer-api, pm-api,
bank-alloc, scroll-api, display-list-dli, display-list-guard, font-pages,
font-blocks, font-logo, floats, float-compare, float-int, bank-api, dli,
envelope, pm-collision, scroll-monitor, display-list, music-irq, dli-music,
music-wide, music-pitch, init-video-list, all-modes
```

`scroll-monitor` and `display-list` use the atari800 monitor because HSCROL/
VSCROL and display-list memory are easier to inspect directly. `music-irq`
checks that notes, volumes, percussion, the 123 Hz timer, and `AUDCTL` keep
changing while mainline spins. `dli-music` checks that a DLI and the POKEY
timer IRQ coexist. `music-wide` checks the 16-bit paired bass. `music-pitch`
checks exact 15.7 kHz note divisors and compile-time semitone transpose.
`init-video-list` checks the default 24-blank + 24 mode-4 + JVB list;
`all-modes` checks one line of every mode 2-15; `display-list-dli` checks the
LMS+DLI bit combination; `display-list-guard` checks 4K-crossing rejection,
boundary LMS insertion, and JVB room. The other probes use the POKEY result
channel. `floats`, `float-compare`, and `float-int` exercise the Atari OS FP
package and the Klukji float heap objects.

## Scribe tests

`atari/tests/run_scribe_tests.py` builds `scribe.com` and runs it in the 6502
interpreter with the CIO harness. Raw Atari key codes are injected into `CH`,
the same register the OS keyboard IRQ writes; the harness emulates the XL/XE
`K:` GETCH translation using the real KEYDEF tables and leaves `ATACHR` at
zero until GETCH fills it. The suite checks:

- the mode-2 screen, inverse title/status/help bars, and cursor;
- typing, Return, Backspace, and line/column status;
- the filename prompt, save-as, open, Esc cancellation, and a missing file;
- save and load of ATASCII text through `CioFiles`;
- Ctrl+N, Ctrl+O, Ctrl+H, and arrow movement.

```sh
python3 atari/tests/run_scribe_tests.py
# PASS: scribe boots, edits, saves, loads, help, cursor
```

The real-DOS path is separate: `run-dos25.sh` proves K0 file I/O on an ATR,
and Scribe's CIO wrappers use the same IOCB register layout.
`run_scribe_dos.py` builds a load+save probe from the real `scribe.scm`, boots
it as `AUTORUN.SYS`, and compares the file fetched from the ATR:

```sh
make test-scribe-dos
# PASS: Scribe loaded and saved 10 bytes under DOS 2.5
```

## Scribe v2 tests

`atari/tests/run_scribe2_tests.py` builds `scribe2.com` and runs it in the
6502 interpreter with the CIO harness. The screen is not a text screen, so the
suite decodes the 320×192 bitmap through the row-major 5×8 font at `$9000`.
It checks:

- the 64-column title, status, and help bars;
- typing, Return, Backspace, and the 64-column line buffer;
- save, save-as, Esc, new, load, and a missing file;
- dark/light theme registers and the status text;
- loading 25 lines and scrolling the 21-row window;
- the help overlay;
- a full 64-column line through the 65-byte record path.

```sh
make test-scribe2
# PASS: scribe2 boots, edits, saves, loads, themes, scrolls, help
```

The real-DOS companion builds a probe from the real `scribe2.scm`, boots it as
`AUTORUN.SYS`, loads a 65-byte record, saves it again, and compares the file
fetched from the ATR:

```sh
make test-scribe2-dos
# PASS: Scribe v2 loaded and saved 65 bytes under DOS 2.5
```

## Abacus tests

`atari/tests/run_abacus_tests.py` builds `abacus.com` and drives the real UI
in the 6502 interpreter with raw keys in `CH` and the `K:` KEYDEF
translation in `CioFiles`: it enters numbers, labels, cell references,
parentheses, unary minus, and
`SUM`/`AVG`/`MIN`/`MAX`/`ABS`, then checks the value table, flags, visible
screen, save file, save-as, load, and error cells (self-reference, division
by zero, unknown function). Labels are checked for flag 4, left alignment,
and zero when another formula refers to them.

```sh
make test-abacus
# PASS: abacus edits, evaluates, labels, errors, saves, loads, help
```

The real-DOS companion builds a load+save probe from `abacus.scm`, boots it as
`AUTORUN.SYS`, and compares `TEST.SHT` fetched from the ATR:

```sh
make test-abacus-dos
# PASS: Abacus loaded and saved 16 bytes under DOS 2.5
```

## Easel tests

`atari/tests/run_easel_tests.py` builds `easel.com` and checks the bitmap
through the mode-E address calculation, including the 16-byte hole at the
`$B000` boundary. It exercises pencil dots and freehand lines, line/rectangle/
filled-rectangle/circle tools, bucket fill, the PMG cursor registers, `.MIC`
size and palette, save-as, load, Esc, and help. The full 7,684-byte binary
round-trip runs in the headless CIO harness; `make test-real-apps` also saves a
7,684-byte `.MIC` under real DOS 2.5 and verifies the bytes fetched from the
ATR and a clean filesystem.

```sh
make test-easel
# PASS: easel draws dots, lines, boxes, circles, fill, save/load, help
```

## Real keyboard/DOS app tests

`atari/tests/run_real_app_tests.py` is the end-to-end check for the four
native apps. It builds the host binaries (`make test-real-apps`) or the K0
binaries (`make test-real-k0-apps`, after `make k0`), puts each app on a copy
of `selfhost/dos25.atr` as `AUTORUN.SYS`, and feeds Atari800 event playback
files. Each playback file holds real raw Atari key codes for every frame, so
the emulator runs the actual OS keyboard IRQ and `K:` translation and the real
DOS 2.5 filesystem.

Each scenario performs a human session and then checks both the saved bytes and
`atr check`:

- **Scribe**: type, Return, arrows, Backspace, save, accept filename; check
  `AXB\x9bCD\x9b`.
- **Scribe v2**: the same edit/cursor/Backspace/save session; check the saved
  ATASCII text.
- **Abacus**: enter numbers and formulas, move with arrows, save; check the
  `.SHT` text.
- **Easel**: move the cursor, draw a line and rectangle, save; check the 7,684
  byte `.MIC`, palette, pixels, and blank bottom 32 lines.

Host runs use 10–12-frame key spacing; K0 runs use the slower spacing noted in
[Building the apps with K0](apps/k0-apps.md). Requires `atari800`, `atr`, and
`selfhost/dos25.atr`; otherwise the script prints `SKIP`.

## Mutation tests

`atari/tests/run_mutation_tests.py` copies the compiler, applies 10 small
mutations, and runs the unit + semantic suites. A mutant is killed if the
suite fails. Current score: 10/10.

The mutation harness is a measure of test strength, not a proof. Add a test when
a mutation survives for an important path.

## Emulator probes: the POKEY channel

The emulator is started with:

```sh
atari800 -xl -nobasic -nosound -windowed \
  -pokeyrec -pokeyrec-interval 20 -pokeyrec-file probe.dat \
  -run probe.xex
```

The recording is a stream of 9-byte records:

```text
9 bytes: POKEY $D200-$D208 (the last is AUDCTL)
```

The last record is used as the result. A probe writes its outputs to
`53760..53767`, then loops. This gives eight bytes per probe without a serial
port or filesystem access.

## Monitor recipes

For write-only registers or visual state:

```sh
atari800 -xl -nobasic -nosound -monitor -bbrk -run probe.xex
```

Feed:

```text
CONT
ANTIC
GTIA
M 0600 0610
WRITE 8000 83BF screen.bin
QUIT
```

`ANTIC` shows the display list, DMACTL, PMBASE, CHBASE, scroll values.
`GTIA` shows colors, HPOSP/SIZEP/COLPM, PRIOR, GRACTL.
`M` dumps memory. `WRITE` saves a block for host-side analysis.

The PMG work used this to confirm:

```text
DMACTL=3A  PMBASE=90
HPOSP0=6C HPOSP1=74 HPOSP2=7C HPOSP3=84
SIZEP3=01 COLPM0-3=00
PRIOR=04 GRACTL=02
```

## Adding a game probe

1. Add a case to `CASES` in `run_game_tests.py`.
2. Write a `(label START)` program using the game procedures.
3. Poke results to `53760+n`.
4. Run `python3 tests/run_game_tests.py`.

Example:

```python
"my-probe": ('''
 (label START)
 (call init-system)
 (call start-game)
 (poke 53760 (peek 623))
 (label DONE) (goto DONE))
''', [4, 0, 0, 0, 0, 0, 0, 0]),
```

The expected list is compared against the last 8 bytes.

## Adding a hardware probe

1. Add a case to `run_hw_tests.py`.
2. Build with `hw-lib.scm` and the probe.
3. Check the register/memory effect, not just that a procedure was called.

## What is not covered

- Heap exhaustion and very deep non-tail recursion (the 6502 stack is only
  256 bytes).
- Garbage collection, because there is no collector.
- Malformed forms outside the negative-test corpus.
- Timing/interrupt races and re-entrancy from an interrupt handler.
- Game full-frame input playback and image-diff visual regression; the app
  playback tests cover keyboard/DOS scenarios and saved-file bytes.
- Real hardware; atari800 is the reference.

## Common pitfalls

- Write-only registers cannot be read back; use the monitor or collisions.
- A stale XEX can hide a build error; the harness rebuilds each probe.
- A screen code is a glyph index, not a color.
- The emulator's TV mode affects colors/timing; test in the intended mode.
- A byte-perfect sequence can still be semantically wrong; use the interpreter
  and emulator probes.
