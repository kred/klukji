# 12. Where to go next

You have seen the whole stack: a Scheme source file, a compiler, a 6502
executable, an emulator, a hardware library, a game, and tests that prove the
pieces work. The remaining question is what to build next.

## Extend the game

The game is deliberately readable, so small changes are good exercises:

- add a level-up flash or chime;
- change the gravity table or the scoring curve;
- add a next-piece queue length of two or three;
- add a soft-drop sound or a line-clear animation;
- add a second palette for later levels;
- add a high-score table in banked RAM (with the bank API);
- add a simple two-player mode on joystick port 2.

Each of these touches a different part of the stack. A palette change is a
few register writes; a high-score table needs memory/banking; a two-player mode
needs input and more state.

## Build another application

The repository includes four native applications: Scribe (a 40-column text
editor), Scribe v2 (a 64-column mode-15 editor with a 5×8 font and light/dark
themes), Abacus (a spreadsheet), and Easel (a paint program). Together they
cover the OS font and inverse bars, a filename prompt, text and binary DOS
files, a mode-E bitmap, a mode-15 bitmap, a mixed display list, and a PMG
cursor. Read their guides in
[apps/](../apps/) and the
[Atari 8-bit programming notes](../reference/atari-programming-notes.md), then
try an application of your own: a contact list, a maze editor, a simple music
tracker, or a disk catalogue. The display-list, PMG, and file-I/O patterns
carry over.

## Extend the library

The hardware library is a good place for reusable primitives:

- a general PMG sprite API (move, animate, collision helpers);
- DLI handlers for split palettes or raster effects;
- a reusable bitmap text routine extracted from Scribe v2's font and
  pre-shifted cell tables;
- timers/VBI callbacks;
- more POKEY envelopes and noise effects;
- a generic banked data reader/writer.

Keep the library written in the subset; that is what makes it part of the
project rather than a C add-on. Add a hardware probe for every new register
interaction.

## Extend the compiler

The compiler has clear extension points:

- a garbage collector for the 4 KB heap;
- string mutation/append and a richer string/vector library;
- first-class word procedures;
- binary/IEEE floats or a numeric tower on top of the explicit byte/word
  representations;
- a software stack larger than the 6502's 256-byte hardware stack;
- a register allocator beyond the expression temporaries;
- more structured optimizations (branch folding, call-argument staging
  reductions);
- higher-level bitmap drawing/text helpers (the display-list builder already exists).

Each one is a serious project. Start with a precise semantic definition and a
test, then change the compiler. The mutation suite is a useful guardrail.

## Run the compiler on the Atari itself

The project also has a second compiler, K0, which runs on the 130XE under
DOS 2.5. It compiles itself byte-identically and builds Tetris byte-identically
to the host compiler. You can try it without CHICKEN:

```sh
python3 selfhost/compile.py selfhost/examples/hello.s0
atari800 -xl -nobasic -run selfhost/examples/hello.com
```

Start at [Self-Hosting (K0)](../selfhost/README.md) for the end-user guide,
language reference, internals, and tests.

## If you publish the repository

A clean public repository should have:

1. **A license.** This project uses the MIT License; keep the `LICENSE` file
   with the repository and any substantial copies.
2. **A short README with a screenshot and quick start.** This repository has
   one.
3. **A reproducible build.** `make` should work from a clean checkout with the
   documented prerequisites.
4. **A test command that does not require private hardware.** The compiler and
   semantic suites run without an emulator; the emulator suites require
   `atari800`.
5. **A release artifact.** `dist/tetris-atari.xex` is the current build.
6. **A changelog or history.** `docs/history.md` records the milestones.
7. **A contribution guide.** `CONTRIBUTING.md` covers setup and expectations.

## Keep the docs honest

The project has a useful convention: every hardware claim should be backed by
a build, a memory dump, a register read, or an emulator run. When you change a
register value, update:

- the corresponding library comment;
- the [Atari Reference](../reference/atari.md);
- the test that checks the register or behavior;
- the README or book if the change is user-visible.

Documentation drift is a bug. The test suite is the authority; the prose should
point at the evidence.

## A final note on 8-bit programming

The machine is small, but it is not primitive. With a clear memory map, a
compact calling convention, and a good test loop, you can build something that
looks and feels like a real game. The constraints are what make the design
interesting: a 4-color playfield, a 1 KB font, 64 KB of address space, and a
few hundred bytes of zero page.

The next time a feature seems impossible, ask which constraint you are really
fighting. Sometimes the answer is a better data layout, sometimes a sprite
mask, sometimes a tail call, and sometimes simply a smaller number.

## Try it

1. Pick one game extension and one library extension. Write the smallest test
   that proves each one.
2. Read `docs/history.md` and identify a decision you would make differently.
3. Build the project from a clean checkout and run the host, emulator, app,
   and self-host suites that match your changes.
4. If you publish it, keep the `LICENSE` file and add a release note.
