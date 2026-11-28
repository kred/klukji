# 1. Welcome to the machine

## A small language on a small computer

The Atari 8-bit computers were sold from the late 1970s through the early
1990s. Inside a 65XE or 800XL you will find a 6502-family CPU running at about
1.79 MHz (NTSC) or 1.77 MHz (PAL), 64 KB of address space, and three custom
chips that do most of the visual and audio work:

- **ANTIC** reads a *display list* and turns screen memory into a television
  picture.
- **GTIA** turns ANTIC's playfield data into colors, and draws players,
  missiles, and collisions.
- **POKEY** produces four channels of sound and scans the keyboard.

That is not much by modern standards. It is exactly enough to make a classic
falling-block game feel at home.

This repository contains a complete toolchain for that machine:

```text
Scheme source  ->  compiler  ->  6502 machine code  ->  .xex executable
                                      |
                                      +-- hardware library
                                      +-- Tetris game
```

The compiler is written in **CHICKEN Scheme**. It reads a deliberately small
subset of Scheme, checks it, and emits a normal Atari executable. The hardware
library is written *in that same subset*, so the library and the game are both
compiled by the compiler they exercise. Nothing is hidden behind a C runtime.

## Why Scheme?

Scheme is small enough to describe in a book and expressive enough to make a
game readable. A procedure call looks like a procedure call. A loop is a loop.
A closure is a closure. There is no header file, no build system for the
language itself, and no mystery about where a value lives.

The trade-off is that this is **not** a general-purpose Scheme. The base
arithmetic is 8-bit and wraps modulo 256; 16-bit arithmetic is explicit
(`w+`, `w-`, and friends). Lists, strings, vectors, characters, and floats
exist, but they are low-level: a list or vector element is a 16-bit word, and
a float is a pointer to an Atari OS decimal FP value. The heap is a fixed 4 KB
bump area with no garbage collector.

Recursion works, including non-tail recursion. Procedures in a recursion cycle
save their zero-page frames around calls; recursive closures get a re-entrant
wrapper. The 6502 stack is still only 256 bytes, so very deep recursion can
overflow it.

If you have used a modern Lisp or Scheme, think of this as a *portable idea*
implemented for a machine with 64 KB, a tiny heap, and no operating-system
heap.

## What you will build

The example game is a seven-piece Tetris. It has:

- a colorful 5×7 brick title wordmark;
- a 10×20 playfield with a solid black well;
- a seven-bag randomizer with an accurate NEXT preview;
- ghost landing preview, hold piece, score, lines, level, and high score;
- faster NES-inspired gravity: 30 frames per cell at level 0, speeding up every ten lines;
- an 8-frame lock window and DAS movement for last-moment slides;
- a 31-second, three-voice classical POKEY score, an `M` music toggle, and
  short sound effects;
- a PMG (player/missile graphics) black mask that gives the well a true black
  background while the frame and HUD stay navy.

You will see all of those pieces in the source, and you will be able to change
them.

## The shape of the project

The repository is organized around four questions:

1. **How do I write a program?**
   The [Language Reference](../reference/language.md) and the compiler in
   `atari/compiler.scm`.
2. **How do I talk to the hardware?**
   The [Library Reference](../reference/library.md) and `atari/hw-lib.scm`.
3. **What does a complete program look like?**
   `atari/tetris-atari.scm` and the [Tetris Guide](../tetris.md).
4. **How do I know it works?**
   The [Testing](../testing.md) chapter and the suites under `atari/tests/`.

The book follows the same path, adding one layer at a time.

## A first look at the build

From the repository root:

```sh
make
make run
```

`make` compiles the compiler, compiles the hardware library and the game, and
writes `atari/tetris-atari.xex`. `make run` starts `atari800` with that file.
If you prefer to run the emulator by hand:

```sh
atari800 -xl -nobasic -run atari/tetris-atari.xex
```

A prebuilt copy is in `dist/tetris-atari.xex` if you want to play before
building anything.

The build has two stages:

1. `csc` (the CHICKEN Scheme compiler) builds the host-side compiler and its
   test runner. These are ordinary programs on your development machine.
2. The host-side compiler reads `hw-lib.scm` and `tetris-atari.scm` and writes
   the Atari executable. At that point the 6502 code is just bytes in a file;
   the emulator gives it a machine to run on.

There is no Atari code running on your development machine during the build.
The emulator is only needed to run the result and to run the emulator probes.

## What you need

- A computer with CHICKEN Scheme and `atari800`.
- A text editor.
- Patience with an 8-bit machine. Programs are small, but every byte matters.

You do **not** need an original Atari. The emulator is the reference machine
for this project, and the test suite uses it. Real hardware is a bonus.

## What you learned

- The project is a Scheme-to-6502 compiler, a hardware library, and a game.
- The compiler targets a small Scheme subset, not full Scheme.
- The Atari's display, colors, sound, and input are handled by ANTIC, GTIA,
  and POKEY.
- The build has a host-side compiler stage and an Atari executable stage.

## Try it

1. Build the project and run it in the emulator.
2. Find `atari/tetris-atari.scm` and `atari/hw-lib.scm` in the source tree.
3. Open the [Atari Reference](../reference/atari.md) and find the address of
   the screen memory. Compare it with the start of the game's memory map.
