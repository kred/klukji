# Klukji

**A small Scheme → 6502 compiler, a hardware library, and a complete seven-piece Tetris game for Atari XL/XE computers.**

![Tetris running on an Atari 8-bit](docs/images/gameplay.png)

Klukji is a self-contained 8-bit development stack:

- **A Scheme → 6502 compiler** written in CHICKEN Scheme. It targets a
  deliberately readable subset and emits ordinary Atari executable files.
- **A real optimizing back end**: whole-program dead procedure elimination,
  branch relaxation, jump threading, tail calls, and safe instruction-level
  peepholes. The current feature build is 23,379 bytes before the second pass
  and 20,085 bytes after it, a saving of 3,294 bytes (14.1%). An earlier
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
- **A native bootstrap**: `selfhost/` contains the portable compiler core that
  runs under DOS 2.5 on a 130XE, compiles itself byte-identically, and builds
  Tetris natively. It uses the 130XE extended banks for compiler tables, map
  metadata, and executable overlays. A real code-generation pass (`s-cond`)
  now runs from bank 2 and the partitioned compiler still reproduces stage 3
  byte-for-byte. The partitioner now removes moved procedure bodies and
  compacts the resident image. Native lowerings of the main compiler's relative, absolute,
  and byte-fixup passes run both resident and from bank 2, as does a
  symbol-id lowerings of the branch-inversion and conditional-branch helpers,
  a runtime-interned symbol/name table, a tagged source-value layer and native
  streaming DOS-backed reader with strings, quotes, vectors, characters, and
  hex, an interned symbol table that owns its names,
  mechanically lowered `expand-cond`, `expand-quote`, and `emit!`/`emit2!`
  passes over unchanged compiler forms, lifted `map`/`for-each` lambdas with
  read-only captures, native closure values with mutable capture boxes and
  dynamic funcall over the real `filter-list` pass, a multi-pass native image
  linking `expand-cond`, `filter-list`, and `emit!`, a file-backed bank-2
  overlay loader for the reader/cond/quote front end and a hardware-safe
  structural digest, a two-bank overlay linker, a fixed-size bank-2 page
  loader, a native platform bitwise
  subset, a
  native DOS output port, an
  interned
  opcode list in the conditional-branch helper, correct word equality, and a
  named-let lowering of
  `fixup-position-map`; native `case` works there too.  The full compiler now
  preserves caller frames across non-tail `funcall` and fixes word-parameter
  spacing for static and captured predicate closures. The full optimizing compiler with
  macros, closures, strings, lists, vectors, floats, and banks remains the
  host tool; see
  [selfhost/README.md](selfhost/README.md) for the architecture, verified
  hashes, and the remaining gap.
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
| [Portability](docs/portability.md) | R7RS/platform boundary, banked overlay prototype, and the remaining native-compiler work. |
| [Optimization](docs/optimization.md) | Second-pass design, safety rules, measured savings, and research references. |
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
│   ├── build-game.scm      Build driver (reads exactly two source files)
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
make test              # 140 compiler tests + 50 executable 6502 semantics
make test-emulator     # 30 game probes + 28 hardware probes in atari800
make test-mutation     # compiler mutation suite
```

Current results:

```text
compiler-tests.scm:        140 passed, 0 failed
run_semantic_tests.py:      50 passed, 0 failed
game probes:                30 passed, 0 failed
hardware probes:            28 passed, 0 failed
mutation suite:             9/10 killed (90%)
```

The emulator suites require `atari800` on `PATH`; the compiler and semantic
suites do not. Float tests run under atari800 because they call the Atari OS
floating-point ROM. The current game build is code `$2000-$6E74` (20,085
bytes) with 73 of 75 zero-page bytes used.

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
