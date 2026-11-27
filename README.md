# Klukji

**A small Scheme → 6502 compiler, a hardware library, and a complete seven-piece Tetris game for Atari XL/XE computers.**

![Tetris running on an Atari 8-bit](docs/images/gameplay.png)

Klukji is a self-contained 8-bit development stack:

- **A Scheme → 6502 compiler** written in CHICKEN Scheme. It targets a deliberately
  small, readable subset of Scheme and emits ordinary Atari executable files.
- **A hardware library** for ANTIC/GTIA/POKEY: video, fonts, colors, timing,
  keyboard and joystick input, POKEY sound, player/missile graphics, and
  bank-switched memory.
- **A complete example game**: a seven-piece Tetris with a title screen,
  ghost piece, hold/next previews, NES-style gravity, music, sound effects,
  a black playfield well driven by PMG sprites, and an automated emulator
  test suite.
- **A book and a reference manual** that explain the machine, the language,
  the library, the compiler, and the game from first principles.

The compiler is intentionally not a full Scheme implementation. It produces
understandable 6502 code and explicit diagnostics, and it is small enough to
read in an afternoon.

## Quick start

### Prerequisites

- **CHICKEN Scheme 5 or newer** with `csc` on `PATH`
- **atari800** (for running and emulator tests)
- **Python 3.10+** (standard library only, for the test runner)
- `make`

### Build and run

```sh
make                 # build atari/tetris-atari.xex
make run             # build, then start atari800

# or:
atari800 -xl -nobasic -run atari/tetris-atari.xex

# keyboard as joystick 1:
atari800 -xl -nobasic -kbdjoy0 -run atari/tetris-atari.xex
```

A prebuilt executable is also available at [`dist/tetris-atari.xex`](dist/tetris-atari.xex);
its SHA-256 is recorded in [`dist/SHA256SUMS`](dist/SHA256SUMS).

### Controls

| Action | Joystick | Keyboard |
|---|---|---|
| Move left/right | Left/Right | `A` / `D` |
| Rotate | Up | `W` |
| Soft drop | Down (hold) | `S` (hold) |
| Hard drop | Fire | `Space` |
| Hold piece | — | `H` |
| Pause | — | `P` |
| Start / restart | Fire | `Space` or `Return` |

The game starts on a title screen. Music runs on POKEY channels 1/2 (voices
2/3); effects use channel 0 (voice 1, rotate/drop) and channel 3 (voice 4, line
clear) so they never cut the music.

## Documentation

| Document | What it covers |
|---|---|
| [The Book](docs/book/README.md) | A guided, beginner-friendly tour from “what is a 6502?” to a working game. Start here. |
| [Language Reference](docs/reference/language.md) | Every supported form, its semantics, limits, and error behavior. |
| [Library Reference](docs/reference/library.md) | Complete API for the Atari hardware library, with parameters and examples. |
| [Atari Reference](docs/reference/atari.md) | Memory map, display modes, font codes, palette, PMG, POKEY, and banking. |
| [Compiler Internals](docs/compiler.md) | Pipeline, zero-page ABI, code generation, closures, tail calls, and XEX layout. |
| [Tetris Guide](docs/tetris.md) | Game rules, architecture, rendering, audio, PMG mask, and source tour. |
| [Testing](docs/testing.md) | Test suites, emulator probes, monitor recipes, mutation testing, and current results. |
| [Project History](docs/history.md) | Milestones and the design decisions behind the current implementation. |
| [Contributing](CONTRIBUTING.md) | Development setup, style, and review checklist. |

## Repository layout

```text
.
├── atari/                  Compiler, hardware library, game, and tests
│   ├── compiler.scm        Scheme reader, validator, code generator, XEX writer
│   ├── hw-lib.scm          Atari hardware library written in the subset
│   ├── tetris-atari.scm    The example game
│   ├── build-game.scm      Build driver (reads multiple source files)
│   ├── compiler-tests.scm  Compiler byte/unit/negative tests
│   ├── Makefile
│   └── tests/              Semantic, game, hardware, and mutation tests
├── dist/                   Prebuilt XEX releases
├── docs/                   Book, references, images
├── Makefile                Top-level convenience targets
├── LICENSE                 MIT license
└── CONTRIBUTING.md
```

## Verification

```sh
make test              # 105 compiler tests + 31 executable 6502 semantics
make test-emulator     # 26 game probes + 16 hardware probes in atari800
make test-mutation     # compiler mutation suite
```

Current results:

```text
compiler-tests.scm:        105 passed, 0 failed
run_semantic_tests.py:      31 passed, 0 failed
game probes:                26 passed, 0 failed
hardware probes:            16 passed, 0 failed
mutation suite:             9/10 killed (90%)
```

The emulator suites require `atari800` on `PATH`; the compiler and semantic
suites do not. The current build is code `$2000-$6C2E` (19,503 bytes) with
204 of 206 zero-page bytes used.

## Scope and limits

This is a teaching-oriented compiler for the Atari 8-bit, not a portable
Scheme. The important limits are:

- 8-bit unsigned arithmetic, modulo 256. No negative numbers or general
  16-bit expressions.
- Procedures are non-reentrant. Non-tail recursion is rejected; all-tail
  recursion cycles (including mutual recursion) are supported.
- First-class functions are 8-bit closure IDs. Closures capture by value;
  mutable captures are written back on return. Up to 12 arguments/captures,
  no garbage collector, no shared by-reference environments.
- `peek`, `poke`, `abyte`, `aset!`, and `screen!` use literal bases.
  `mem-read`/`mem-write` accept computed page/offset pairs.
- Zero page is a finite resource: 206 bytes, with 204 used by the current
  game build. Exhaustion is a compile-time error.
- Code is linked at `$2000` and must stay below the `$8000` video boundary.

The full list is in the [Language Reference](docs/reference/language.md) and
the [Atari Reference](docs/reference/atari.md).

## The name

*Klukji* is pronounced **KLUK-jee**. It combines *kluk*, the cluck of a hen in
Danish, Norwegian, and related languages, with *ji* (鸡), Mandarin for
“chicken.” The K also matches the author's initial.

## Contributing

Bug reports, tests, documentation fixes, and small, focused compiler or library
improvements are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the
development setup and the review checklist.

## License

Klukji is released under the [MIT License](LICENSE).
