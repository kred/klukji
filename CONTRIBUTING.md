# Contributing

Thanks for taking an interest in Klukji. This is a small, deliberately readable
8-bit stack. Contributions that keep it understandable are welcome.

## Before you start

Read the [book](docs/book/README.md) if you are new to the project. The
[Language Reference](docs/reference/language.md) and
[Library Reference](docs/reference/library.md) are the quickest way to check
the supported subset and API.

Klukji has no runtime dependencies on the Atari beyond the generated binary load file. The
host tools are:

- CHICKEN Scheme 5+ with `csc`
- atari800
- Python 3.10+ (standard library only)
- `make`

## Build and test

```sh
make                 # build Tetris, Scribe, Scribe v2, Abacus, and Easel
make test            # compiler + semantic tests
make test-emulator   # game + hardware probes
make test-mutation   # mutation suite
make test-scribe     # Scribe screen/CIO tests
make test-scribe2    # Scribe v2 bitmap/font/theme/scroll tests
make test-abacus     # spreadsheet editing/formula/save tests
make test-easel      # paint tools/bitmap/.MIC tests
make test-all        # compiler, semantic, emulator, mutation, apps
```

The emulator suites need `atari800` on `PATH`. The compiler and semantic
suites do not.

Before sending a change, run at least:

```sh
make test
make test-emulator
```

If you change the compiler, also run `make test-mutation`.

If you change `selfhost/`, also run the K0 gates:

```sh
make k0
python3 selfhost/tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.COM
./selfhost/stage2/build-tetris.sh
```

The self-compile fixpoint and the full probe matrix are in
[docs/selfhost/testing.md](docs/selfhost/testing.md).

## What to change

### Compiler (`atari/compiler.scm`)

- Keep passes explicit and readable.
- Validate before generating code; report source-level diagnostics.
- Do not add a raw-byte peephole optimizer. Safe structured reductions are
  welcome.
- Add a byte-level test and a semantic execution test for new behavior.
- Update the [Language Reference](docs/reference/language.md) and
  [Compiler Internals](docs/compiler.md) if semantics or the ABI change.

### Hardware library (`atari/hw-lib.scm`)

- Keep the library written in the supported subset.
- Document registers, shadows, and write-only behavior.
- Add a hardware probe for every new register interaction.
- Do not write hardware registers from the game when a library procedure can
  own the protocol. The PMG black-well work is the model: the game calls
  `init-pm`, `player-*`, `player-fill!`, and `pm-priority!`; the library owns
  the DMA/priority/data details.

### Text library and applications (`atari/text-lib.scm`, `atari/*.scm`)

- Keep the text-mode setup direct where DOS compatibility matters: the
  display-list builder's `$0980` state is inside DOS 2.5, so text mode uses a
  fixed list at `$8C00`.
- Use the OS font and ATASCII/screen-code conversion helpers; do not store
  ATASCII directly in screen memory.
- Add screen and CIO tests for editing, save/load, and key handling.
- Keep the filename prompt and CIO name buffer in sync; apps should call
  `filename-set`, `prompt-filename`, and `cio-open-buf`.
- Bitmap applications build their own fixed display list and do not touch the
  builder state at `$0980`. Scribe v2 also passes `-a 40448` so the compiler
  rejects a static arena that would grow into its font or row tables.
- The shared record buffer is 65 bytes. A full 64-column line plus `$9B` must
  not overlap the CIO scratch at `$1DC0/$1DC1`.
- Update the [Scribe](docs/apps/scribe.md), [Scribe v2](docs/apps/scribe2.md),
  [Abacus](docs/apps/abacus.md), and [Easel](docs/apps/easel.md) guides and
  the [Library Reference](docs/reference/library.md) when the API changes.

### Game (`atari/tetris-atari.scm`)

- Keep hot per-cell paths direct; avoid `funcall`/closures in the inner loop.
- Add a game probe for gameplay behavior.
- Update the [Tetris Guide](docs/tetris.md) and controls in the README when
  behavior changes.
- Respect the zero-page, `$8000` code, and `$7000` heap budgets.

### Self-hosting (`selfhost/`)

- K0 is byte-oriented and space-constrained; keep the resident compiler and
  each overlay within its budget.
- Never hand-edit the game source to make K0 build it. Fix the lowering
  pipeline.
- After a K0 change, run the loader probes, the self-compile fixpoint, the
  Tetris build, and the DOS run. Update
  [docs/selfhost/build.md](docs/selfhost/build.md) and
  [selfhost/STATUS.md](selfhost/STATUS.md) with any size or hash change.
- `python3 selfhost/compile.py SOURCE.s0` is the quickest way to try a
  language change on the on-target compiler.

### Documentation

- Keep the book beginner-friendly; put exact tables and edge cases in the
  references.
- Use `$` for hexadecimal addresses and decimal for values.
- When a hardware claim changes, update the source comment, the reference,
  and the test expectation together.

## Style

- Two-space indentation inside forms; one form per line where practical.
- Use lowercase symbols with hyphens: `draw-piece-at`, `bank-read`.
- Prefer explicit `return` in procedures.
- Keep the game's shared scratch names (`si`, `sj`, `bx`, `by`, `t0`-`t7`)
  for hot paths; use `let` for clear local structure.
- Comments explain *why* and hardware details, not obvious syntax.
- Avoid new globals unless they are justified by a zero-page budget.

## Tests and evidence

A change is not complete until it has evidence:

- a build (`make`);
- the relevant suite(s);
- for hardware, a monitor/POKEY/memory dump or a probe expectation;
- for a game visual, a screen dump or a probe that checks the screen codes.

Do not claim a hardware behavior without a probe or a dump. The project's
convention is: hardware is the authority.

## Pull request checklist

- [ ] The change has a clear purpose and a small diff.
- [ ] `make` succeeds.
- [ ] `make test` and `make test-emulator` pass.
- [ ] Compiler changes also pass `make test-mutation`.
- [ ] New behavior has a test and documentation.
- [ ] The README/book/reference are consistent.
- [ ] No build artifacts, temporary files, or `.DS_Store` are included.
- [ ] The change respects zero page, the `$7000` heap base, and the `$8000` limit.

## License

This project is released under the [MIT License](LICENSE). By contributing, you
agree that your contributions are provided under the same license.
