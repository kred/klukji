# Atari 8-bit sources

This directory contains the Klukji Scheme compiler, the hardware library, the
Tetris example, and the test suites. For the project overview and quick start,
see the [top-level README](../README.md). For the guided manual, see the
[book](../docs/book/README.md).

## Build

```sh
make                 # build tetris-atari.xex
make test            # compiler + semantic tests
make test-emulator   # game + hardware probes
make test-mutation   # compiler mutation suite
make clean
```

The host-side compiler is built with `csc` (CHICKEN Scheme). The Atari
executable is written by `build-game`:

```sh
./build-game [-m xl|xe|rambo|320xe] hw-lib.scm tetris-atari.scm out.xex
```

## Sources

| File | Purpose |
|---|---|
| `compiler.scm` | Reader, validator, macro expansion, code generator, XEX writer |
| `hw-lib.scm` | ANTIC/GTIA/POKEY library: all display modes, display-list DSL, interrupt-driven sequencer |
| `tetris-atari.scm` | Complete seven-piece Tetris example |
| `build-game.scm` | Host driver; reads the library and program source and writes an XEX |
| `compiler-tests.scm` | Compiler byte/unit/negative tests |
| `tests/` | Semantic, game, hardware, and mutation test harnesses |

`tests/empty.scm` is a minimal input file used by the semantic/mutation
harnesses.

## Memory and budgets

The generated code starts at `$2000` and must end below the `$7000` heap when heap features are used (otherwise below `$8000`). The game uses:

```text
code:      $2000-$6E74, 20,085 bytes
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
- [Testing](../docs/testing.md)

## Verification

```text
compiler-tests.scm:        140 passed, 0 failed
run_semantic_tests.py:      50 passed, 0 failed
game probes:                30 passed, 0 failed
hardware probes:            28 passed, 0 failed
mutation suite:             9/10 killed (90%)
```
