# Atari 8-bit sources

This directory contains the Klukji Scheme compiler, the hardware and text
libraries, the Tetris, Scribe, Scribe v2, Abacus, and Easel examples, and the
test suites. For the
project overview and quick start, see the [top-level README](../README.md). For the guided manual, see the
[book](../docs/book/README.md).

## Build

```sh
make                 # build tetris-atari.xex, scribe.com, scribe2.com, abacus.com, easel.com
make test            # compiler + semantic tests
make test-emulator   # game + hardware probes
make test-mutation   # compiler mutation suite
make test-scribe     # Scribe screen/CIO tests
make test-scribe-dos # Scribe load/save on a real DOS 2.5 ATR
make test-scribe2    # Scribe v2 bitmap/font/theme/scroll tests
make test-scribe2-dos # Scribe v2 65-byte record on a real DOS 2.5 ATR
make test-abacus     # spreadsheet editing, formulas, save/load
make test-abacus-dos # spreadsheet load/save on a real DOS 2.5 ATR
make test-easel      # paint tools, bitmap, PMG cursor, .MIC save/load
make test-real-apps  # host apps: keyboard playback + DOS 2.5 ATR checks
make test-real-k0-apps # K0 apps: the same playback (run make k0 first)
make clean
```

The host-side compiler is built with `csc` (CHICKEN Scheme). The Atari
executable is written by `build-game`:

```sh
./build-game [-m xl|xe|rambo|320xe] [-l LIMIT] [-a ABS-LIMIT] hw-lib.scm [text-lib.scm] program.scm out.xex
```

## Sources

| File | Purpose |
|---|---|
| `compiler.scm` | Reader, validator, macro expansion, code generator, XEX writer |
| `hw-lib.scm` | ANTIC/GTIA/POKEY library: all display modes, display-list DSL, interrupt-driven sequencer |
| `text-lib.scm` | Text-mode setup, ATASCII screen conversion, full-keyboard input, DOS 2.5 CIO file I/O |
| `tetris-atari.scm` | Complete seven-piece Tetris example |
| `scribe.scm` | 40-column screen editor with a filename prompt and DOS 2.5 text file I/O |
| `scribe2.scm` | 64-column mode-15 editor with a 5×8 font, themes, and scrolling |
| `font5x8.scm` | Row-major 4×6 public-domain glyphs in 5×8 cells |
| `abacus.scm` | 6×18 spreadsheet with labels, formulas, range functions, and text file I/O |
| `easel.scm` | 160×160 four-colour paint program with `.MIC` save/load |
| `build-game.scm` | Host driver; reads one or more library sources plus a program and writes a binary load file |
| `compiler-tests.scm` | Compiler byte/unit/negative tests |
| `tests/` | Semantic, game, hardware, app, and mutation test harnesses |

`tests/empty.scm` is a minimal input file used by the semantic/mutation
harnesses.

## Memory and budgets

The generated code starts at `$2000` and must end below the `$7000` heap when heap features are used (otherwise below `$8000`). The game uses:

```text
code:      $2000-$6EA0, 20,129 bytes
zero page: 73 / 75 bytes
```

The visible screen, font, display list, bank map, and PMG memory live above
`$8000`. See the [Atari Reference](../docs/reference/atari.md) for the map.

## Compiler passes

`build-game` runs two late passes after validation and code generation:

- whole-program dead procedure elimination, with calls, procedure values,
  `dli!` handlers, and shared-global definers as roots;
- an instruction-record second pass that relaxes long branches, threads jumps,
  removes dead tails, converts tail calls, and applies flag-safe peepholes.

The second pass keeps inline string/vector/float data opaque and rebuilds all
relative, absolute, low-byte, and high-byte fixups from symbolic labels. See
[Compiler Internals](../docs/compiler.md) for the safety rules.

## Documentation

- [Language Reference](../docs/reference/language.md)
- [Library Reference](../docs/reference/library.md)
- [Atari Reference](../docs/reference/atari.md)
- [Compiler Internals](../docs/compiler.md)
- [Optimization](../docs/optimization.md)
- [Tetris Guide](../docs/tetris.md)
- [Scribe](../docs/apps/scribe.md)
- [Scribe v2](../docs/apps/scribe2.md)
- [Abacus](../docs/apps/abacus.md)
- [Easel](../docs/apps/easel.md)
- [Atari 8-bit Programming Notes](../docs/reference/atari-programming-notes.md)
- [Testing](../docs/testing.md)

## Verification

```text
compiler-tests.scm:        140 passed, 0 failed
run_semantic_tests.py:      52 passed, 0 failed
game probes:                30 passed, 0 failed
hardware probes:            28 passed, 0 failed
Scribe tests:                1 suite + DOS round-trip passed
Scribe v2 tests:             1 suite + DOS round-trip passed
Abacus tests:                1 suite + DOS round-trip passed
Easel tests:                 1 suite passed
mutation suite:             10/10 killed (100%)
real keyboard/DOS playback:  host and K0 apps passed
```
