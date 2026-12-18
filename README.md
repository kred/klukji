# Klukji

**A small Scheme → 6502 compiler, a hardware library, and native applications for Atari XL/XE computers.**

![Tetris running on an Atari 8-bit](docs/images/gameplay.png)

Klukji is a self-contained 8-bit development stack:

- **A Scheme → 6502 compiler** written in CHICKEN Scheme. It targets a
  deliberately readable subset and emits ordinary Atari executable files.
- **A real optimizing back end**: whole-program dead procedure elimination,
  branch relaxation, jump threading, tail calls, and safe instruction-level
  peepholes. The current feature build is 23,423 bytes before the second pass
  and 20,129 bytes after it, a saving of 3,294 bytes (14.1%). An earlier
  optimizer milestone cut a smaller build from 19,503 to 14,217 bytes.
- **A practical teaching language**: byte and 16-bit word arithmetic, lists,
  strings, vectors, characters, Atari OS floats, user macros, non-tail
  recursion, and re-entrant procedures.
- **A hardware library** for ANTIC/GTIA/POKEY: a Scheme-friendly display-list
  builder for every text and bitmap mode, fonts, colors, timing, keyboard and
  joystick input, an interrupt-driven four-track POKEY sequencer with 16-bit
  paired voices, player/missile graphics, and bank-switched memory.
- **A complete example game**: a seven-piece Tetris with a title screen,
  ghost piece, hold/next previews, NES-inspired gravity, a 31-second classical score, sound effects,
  a black playfield well driven by PMG sprites, and an automated emulator
  test suite.
- **Native applications**: Scribe, a 40-column screen editor with a filename
  prompt and DOS 2.5 text file I/O; Scribe v2, a 64-column mode-15 editor with
  a 5×8 font, light/dark themes, and a 168-line buffer; Abacus, a 6×18
  spreadsheet with labels, formulas, and range functions; and Easel, a
  four-colour paint program that saves MicroPainter-style `.MIC` pictures. All
  share the language, hardware library, and `text-lib.scm`.
- **A native bootstrap**: `selfhost/` holds K0, a small Scheme compiler built
  in three stages (BASIC bootstrap, resident compiler, Scheme overlays) that
  runs on the 130XE under DOS 2.5. It compiles itself byte-identically and
  builds the full Tetris game (23,993 bytes) from
  `selfhost/tetris-native.scm`; the PC-side K0 and DOS 2.5 builds are
  identical. (The CHICKEN host compiler produces its own 20,141-byte Tetris:
  the same game, a different binary.) You can
  compile an S0 program with `python3 selfhost/compile.py SOURCE.s0`; the
  checked-in seed and overlays mean this needs Python, not CHICKEN. Start at
  [Self-Hosting (K0)](docs/selfhost/README.md) for the guide, language,
  internals, and tests. The earlier `bcomp` partitioner generation was removed
  from the tree (preserved in git history) when K0 superseded it. Current
  facts are in [selfhost/STATUS.md](selfhost/STATUS.md); the plan is
  [selfhost/SELFHOST-PLAN.md](selfhost/SELFHOST-PLAN.md).
- **A book and a reference manual** that explain the machine, the language,
  the library, the compiler, and the game from first principles.

The compiler is still not a full Scheme implementation. The additions are
deliberately explicit: bytes and words are separate representations, and the
heap is small and fixed. It produces understandable 6502 code and explicit
diagnostics.

## Language highlights

- Byte arithmetic is modulo 256; `w+`, `w-`, `w*`, `w/`, and friends provide
  general 16-bit expressions and word procedures.
- Lists use `cons`/`car`/`cdr`/`list` and quoted lists; strings and vectors
  have length/access/mutation forms; characters have conversion and case
  predicates; floats use the Atari OS decimal FP package.
- Non-tail recursion and mutual recursion are supported. Procedures in a
  recursion cycle save their zero-page frames, and recursive closures receive
  re-entrant wrappers.
- `define-macro` adds compile-time macros evaluated in the host Scheme.
- Heap objects live at `$7000-$7FFF`; there is no garbage collector, so the
  heap is deliberately small and fixed.

## Compiler optimization

The compiler has two late passes, both driven by explicit analysis rather than
raw-byte pattern matching:

- **Whole-program dead procedure elimination** removes procedures that no
  executable form, call, value reference, `dli!` handler, or shared-global
  definition can reach. It runs after full validation and recomputes parameter
  slots, closure IDs, and recursion cycles for the live program.
- **A second-pass instruction optimizer** decodes emitted code into instruction
  records with symbolic labels and inline data blobs kept opaque. It then
  relaxes long branches to short branches to a fixed point, threads jumps,
  turns `JSR`+`RTS` into `JMP`, replaces `JMP` to a bare return with that
  return, removes unreachable tails, and applies flag-safe peepholes such as
  `PHA`/`PLA` removal, redundant reload removal, and `CMP #0` → `SEC`.

The pass never moves an instruction across a label or call, never touches
hardware registers, and keeps all inline string/vector/float data byte-exact.
See [Compiler Internals](docs/compiler.md) for the safety conditions and the
measured byte savings.

## Quick start

### Prerequisites

- **CHICKEN Scheme 5 or newer** with `csc` on `PATH`
- **atari800** (for running and emulator tests)
- **Python 3.10+** (standard library only, for the test runner)
- `make`

### Build and run

```sh
make                 # build Tetris, Scribe, Scribe v2, Abacus, and Easel
make run             # build, then start Tetris in atari800
make run-scribe      # build, then start Scribe in atari800
make run-scribe2     # build, then start Scribe v2 in atari800
make run-abacus      # build, then start Abacus in atari800
make run-easel       # build, then start Easel in atari800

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
| Music on/off | — | `M` |
| Start / restart | Fire | `Space` or `Return` |

The game starts on a title screen. The score is a 16-bar, three-voice
arrangement of Beethoven's "Ode to Joy" (about 31 seconds per loop). It runs
from a POKEY timer interrupt and keeps playing while the game loop, pause
screen, or title animation runs. Press `M` on the title, during play, or on the
game-over screen to turn it off or back on; the title prompt shows the current
state. Short effects temporarily overlay the harmony voice.

## Documentation

| Document | What it covers |
|---|---|
| [The Book](docs/book/README.md) | A guided, beginner-friendly tour from “what is a 6502?” to a working game. Start here. |
| [Language Reference](docs/reference/language.md) | Every supported form, its semantics, limits, and error behavior. |
| [Library Reference](docs/reference/library.md) | Complete API for the Atari hardware library, with parameters and examples. |
| [Atari Reference](docs/reference/atari.md) | Memory map, display modes, font codes, palette, PMG, POKEY, and banking. |
| [Compiler Internals](docs/compiler.md) | Pipeline, zero-page ABI, code generation, closures, tail calls, and XEX layout. |
| [Self-Hosting (K0)](docs/selfhost/README.md) | Using and building the compiler that runs on the Atari: end-user guide, build stages, language reference, internals, and tests. |
| [Portability](docs/portability.md) | R7RS/platform boundary and how the on-target K0 compiler relates to the host compiler. |
| [Optimization](docs/optimization.md) | Second-pass design, safety rules, measured savings, and research references. |
| [Tetris Guide](docs/tetris.md) | Game rules, architecture, rendering, audio, PMG mask, and source tour. |
| [Scribe](docs/apps/scribe.md) | The 40-column screen editor: keys, document model, filename prompt, CIO file I/O, limits, and tests. |
| [Scribe v2](docs/apps/scribe2.md) | The 64-column mode-15 editor: 5×8 font, 320×192 bitmap, light/dark themes, scrolling, 65-byte records, and tests. |
| [Abacus](docs/apps/abacus.md) | The 6×18 spreadsheet: labels, formulas, range functions, file format, limits, and tests. |
| [Easel](docs/apps/easel.md) | The four-colour paint program: mode-E canvas, PMG cursor, tools, `.MIC` files, limits, and tests. |
| [Atari 8-bit Programming Notes](docs/reference/atari-programming-notes.md) | Source-backed hardware, 6502, editor-design, and verification notes. |
| [Testing](docs/testing.md) | Test suites, emulator probes, monitor recipes, mutation testing, and current results. |
| [Project History](docs/history.md) | Milestones and the design decisions behind the current implementation. |
| [Contributing](CONTRIBUTING.md) | Development setup, style, and review checklist. |

## Repository layout

```text
.
├── atari/                  Compiler, hardware library, game, and tests
│   ├── compiler.scm        Scheme reader, validator, code generator, XEX writer
│   ├── hw-lib.scm          Atari hardware library written in the subset
│   ├── text-lib.scm        Text-mode, keyboard, and DOS CIO helpers
│   ├── tetris-atari.scm    The example game
│   ├── scribe.scm          The 40-column screen editor
│   ├── abacus.scm          The 6×18 spreadsheet
│   ├── easel.scm           The four-colour paint program
│   ├── build-game.scm      Build driver (one or more library sources plus a program)
│   ├── compiler-tests.scm  Compiler byte/unit/negative tests
│   ├── Makefile
│   └── tests/              Semantic, game, hardware, app, and mutation tests
├── dist/                   Prebuilt XEX releases
├── docs/                   Book, references, apps, images
│   └── selfhost/           K0 guide, build, internals, and testing
├── selfhost/               K0 compiler, overlays, examples, and probes
├── Makefile                Top-level convenience targets
├── LICENSE                 MIT license
└── CONTRIBUTING.md
```

## Verification

```sh
make test              # 140 compiler tests + 52 executable 6502 semantics
make test-emulator     # 30 game probes + 28 hardware probes in atari800
make test-mutation     # compiler mutation suite
make test-scribe       # Scribe screen and CIO tests
make test-scribe-dos   # Scribe load/save on a real DOS 2.5 ATR
make test-scribe2      # Scribe v2 bitmap/font/theme/scroll tests
make test-scribe2-dos  # Scribe v2 65-byte record on a real DOS 2.5 ATR
make test-abacus       # spreadsheet editing, formulas, save/load
make test-abacus-dos   # spreadsheet load/save on a real DOS 2.5 ATR
make test-easel        # paint tools, bitmap, PMG cursor, .MIC save/load
make test-real-apps    # host apps: real keyboard playback + DOS 2.5 checks
make test-real-k0-apps # K0 apps: same playback (run make k0 first)
```

Current results:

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
real keyboard/DOS playback:  host and K0 Scribe, Scribe v2, Abacus, Easel passed
```

The emulator suites require `atari800` on `PATH`; the compiler and semantic
suites do not. Float tests run under atari800 because they call the Atari OS
floating-point ROM. The current game build is code `$2000-$6EA0` (20,129
bytes) with 73 of 75 zero-page bytes used.

The on-target compiler has its own gates: `make k0`, 34/34 loader probes,
the byte-identical self-compile fixpoint, the 23,993-byte Tetris build, and
the DOS 2.5 run. See [Self-Hosting (K0)](docs/selfhost/README.md) and
[Testing K0](docs/selfhost/testing.md).

## Scope and limits

This is a teaching-oriented compiler for the Atari 8-bit, not a portable
Scheme. The important limits are:

- Byte arithmetic is unsigned and modulo 256. 16-bit arithmetic is explicit
  (`w+`, `w-`, `w*`, `w/`, `wmod`, bit operations, `wbytes`) and uses word
  variables/procedures; it is not a transparent polymorphic numeric tower.
- Lists, strings, vectors, and floats are pointers. There is no uniform boxed
  value type and no runtime type check; passing the wrong representation is
  undefined behavior.
- The heap is 4 KB at `$7000-$7FFF` and has no garbage collector. Heap-using
  programs must end below `$7000`. Lists/vectors use 16-bit elements.
- Strings are immutable. There is no `string-append`, `string-set!`, or
  string-to-list conversion. String literals are limited to 252 bytes and
  literal `string-ref` indices to 251; these forms use an 8-bit Y offset.
  Vector literals/constructors are limited to 126 elements and literal indices
  to 125 for the same reason. `string-length`, `string=?`, and
  `vector-length` expose only the low length byte.
- Floats use the Atari OS decimal floating-point package, not IEEE binary
  floats. `f->int` rounds to nearest and does not check overflow.
- Word procedures are not first-class values. Byte procedures can be used as
  values; closures capture by value, with mutable captures written back before
  every return, including a tail call. Up to 12 arguments/captures and 256
  closure IDs.
- Recursion and re-entrancy are supported by saving zero-page frames. The
  6502 stack is only 256 bytes, so very deep non-tail recursion can overflow.
  Tail-only cycles remain constant-space; tail calls in other cycles become
  normal calls.
- Macros are unhygienic, top-level only, and must be defined before use.
- Compilation is whole-program: unused procedures are removed, and call
  targets, branch layout, and fixups are rebuilt. Calling a procedure by a
  hard-coded address from outside the XEX is not supported.
- `peek`, `poke`, `abyte`, `aset!`, and `screen!` use literal bases.
  `mem-read`/`mem-write` accept computed page/offset pairs.
- Zero page is a finite resource: 75 user bytes (`$84-$CE`), with 73 used by
  the current game build (last byte `$CC`). Exhaustion is a compile-time error.
- Code is linked at `$2000` and must stay below the `$7000` heap when heap
  features are used, or the `$8000` video boundary otherwise.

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
