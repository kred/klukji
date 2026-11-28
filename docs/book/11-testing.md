# 11. Testing and debugging

An 8-bit program can fail in ways that are hard to see: a wrong byte in a
register, a zero-page collision, a stale screen cell, a timer that never
expires. This project uses several layers of tests so you do not have to guess.

## The test pyramid

```text
compiler-tests.scm       byte-level and negative tests
run_semantic_tests.py    50 tiny programs executed by a 6502 interpreter
run_game_tests.py        30 game probes in atari800
run_hw_tests.py          28 hardware probes in atari800
run_mutation_tests.py    deliberate compiler mutations
```

The layers answer different questions:

- **Compiler tests** prove the encoder, fixups, validation, and codegen shapes.
- **Semantic tests** execute small programs and check their memory/register
  results. They prove behavior, not just bytes.
- **Emulator probes** run the game and the library on atari800 and read POKEY
  registers, memory, and collision registers.
- **Mutation tests** change the compiler in a small, plausible way and check
  that the suite catches it.

## Running the suites

From the repository root:

```sh
make test              # compiler + semantic
make test-emulator      # game + hardware probes
make test-mutation      # mutation suite
make test-all           # all three
```

Current results:

```text
compiler-tests.scm:        140 passed, 0 failed
run_semantic_tests.py:      50 passed, 0 failed
game probes:                30 passed, 0 failed
hardware probes:            28 passed, 0 failed
mutation suite:             9/10 killed (90%)
```

The emulator suites require `atari800` on `PATH`. The compiler and semantic
suites do not; they run entirely on the host.

The optimizer is tested at three levels: compiler tests assert the exact
shortened byte sequences for branch relaxation, jump removal, tail calls,
`PHA`/`PLA`, `CMP #0`, and dead procedure elimination; the semantic suite runs
the optimized output on the 6502 interpreter; and the game/hardware probes run
the optimized game and library on atari800. A wrong branch displacement or a
deleted flag-producing instruction shows up as a normal semantic or emulator
failure.

## How the emulator probes work

`run_game_tests.py` and `run_hw_tests.py` build a small executable, run it in
atari800, and read the **POKEY recording** at the end. The recording is a
sequence of 9-byte records:

```text
8 bytes of POKEY registers $D200-$D207 + AUDCTL at $D208
```

A probe writes its results to `53760` (`$D200`) and the next registers, then
loops forever. The harness reads the last record and compares the values. This
is a simple, robust way to get 8 bytes out of an emulator.

Some probes are built from the game source. The harness cuts the file at the
`START` marker, appends a small `(label START) ...` program, and builds it with
`build-game`. That gives the probe access to the game's procedures without
running the full game loop. For example, `next-preview` forces a known bag and
checks `[0,6,1]`.

### A game probe

```python
"well-mask": ('''
 (label START)
 (call init-system)
 (call start-game)
 (screen! 2 15 1)
 (screen! 2 24 1)
 (call clear-collisions!)
 (call present!)
 (call present!)
 ...
''', [1, 1, 4, 58, 0, 255, 255, 0])
```

The tuple's second element is the expected 8-byte result. If the probe returns
a different sequence, the test prints both values.

### A hardware probe

The hardware suite builds a standalone program with `hw-lib.scm` and checks
register/data results. `pm-api`, for example, writes a solid player, reads the
data bytes, clears it, and checks the values. `scroll-monitor` uses the
atari800 monitor to inspect the write-only scroll registers.

## The 6502 interpreter

`run_semantic_tests.py` compiles 50 executable cases and runs them with `emu6502.py`, a
small 6502 interpreter. This catches semantic errors that byte-level tests
cannot: wrong branch conditions, bad stack order, incorrect indexed addressing,
re-entrancy frame loss, and so on.

The interpreter is not a full Atari. It does not emulate ANTIC, GTIA, POKEY, or
the OS floating-point ROM; the emulator probes cover those. Float programs are
tested in `run_hw_tests.py` under atari800.

## Mutation testing

`run_mutation_tests.py` copies the compiler, introduces a small mutation, and
runs the unit + semantic suites. If the suite fails, the mutant is "killed". A
surviving mutant means the tests do not distinguish that change.

Current result: **9/10 killed (90%)**. The surviving `let-arena` guard is an
off-by-one check that normal source cannot trigger; it is documented rather
than forced.

Mutation testing is a good way to find weak spots in a compiler test suite. It
is not a proof of correctness, but it catches tests that only check the happy
path.

## Debugging with the atari800 monitor

Start the emulator with the monitor:

```sh
atari800 -xl -nobasic -nosound -monitor -bbrk -run program.xex
```

At the monitor prompt:

```text
CONT            continue execution
ANTIC           display ANTIC registers and display list
GTIA            display GTIA registers (colors, players, priority)
M 0600 0610     dump memory
D address       disassemble
WRITE 8000 83BF screen.bin
QUIT            exit
```

A useful workflow:

1. Put a `(brk)` in the program after the state you want to inspect.
2. Run with `-monitor -bbrk`.
3. Type `CONT`, wait for the breakpoint.
4. Use `ANTIC`, `GTIA`, and `M` to inspect.
5. Use `WRITE` to dump screen/font/PMG memory for a host-side render.

The `well-mask` work used this method: the monitor showed `DMACTL=3A`,
`HPOSP0-3`, `SIZEP3=01`, `COLPM0-3=00`, `PRIOR=04`, and `GRACTL=02`, while a
memory dump showed the mask bytes at the expected offsets.

### POKEY recording

The emulator can record POKEY register writes:

```sh
atari800 -xl -nobasic -nosound -pokeyrec -pokeyrec-file run.dat \
         -pokeyrec-interval 20 -run program.xex
```

The file is a sequence of 9-byte records (`$D200-$D208`, including `AUDCTL`);
the last record is usually the probe result. This is how the game/hardware
probes read results without a serial port. The music probes examine the whole
stream to verify notes, volumes, the timer divisor, 16-bit paired bass, and
that the game score leaves the timer channel silent.

## Common testing pitfalls

- **Trusting write-only registers.** `HPOSP`, `SIZEP`, `COLPM`, and some ANTIC
  registers cannot be read back. Use the monitor, collision registers, or
  memory data.
- **Checking bytes but not behavior.** A byte-perfect instruction sequence can
  still compute the wrong thing. The semantic suite exists for this reason.
- **Stale XEX files.** If a test reuses an old `.xex`, it may pass against old
  code. The harness rebuilds each probe; the Makefile declares dependencies.
- **Ignoring emulator differences.** NTSC/PAL timing and color differences are
  real. The project tests in the configured atari800 mode; document the mode.
- **Assuming a screen code is a color.** In mode 4, the code selects a glyph
  whose pixels select playfield colors. A code is not a palette index.

## Adding a test

For a new game behavior:

1. Add a case to `run_game_tests.py` with a small `START` program.
2. Write results to `53760+n`.
3. Run `python3 tests/run_game_tests.py`.
4. If the probe needs the game source, use the existing `MARK` split; it will
   include the procedures before `START`.

For a new hardware routine:

1. Add a case to `run_hw_tests.py`.
2. Build with `hw-lib.scm` and the probe.
3. Check the register/memory effect, not just the presence of a call.

## What you learned

- The project has four test layers: compiler, semantic, emulator, mutation.
- Emulator probes return eight bytes through POKEY registers.
- The monitor can inspect write-only hardware and dump memory.
- Mutation testing measures whether the suite actually catches changes.
- Good tests check behavior and hardware state, not just bytes.

## Try it

1. Run `make test` and read the compiler test names.
2. Add a probe that fills the board and reads back a cell.
3. Use the monitor to dump the PMG data after `start-game`.
4. Deliberately break a comparison in the compiler and see which test catches
   it. Restore the file afterward.
