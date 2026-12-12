# 2. Getting started

## Install the tools

You need three things:

- **CHICKEN Scheme** with the `csc` compiler on your `PATH`.
- **atari800**, the emulator used by the game and the tests.
- **Python 3.10+** for the test runner. Only the standard library is used.

On macOS with Homebrew:

```sh
brew install chicken atari800 python
```

On Debian/Ubuntu:

```sh
sudo apt install chicken-bin atari800 python3
```

Check the tools:

```sh
csc -version
atari800 -version
python3 --version
```

If `csc` is missing, the build will fail before it reads any Atari source.

## Build the project

From the repository root:

```sh
make
```

This delegates to `atari/Makefile` and produces:

```text
atari/build-game       host-side compiler driver
atari/tetris-atari.xex Atari executable
```

When you run the test suite, CHICKEN also builds `atari/compiler-tests`. You
can watch the individual steps:

```sh
make -C atari build-game
make -C atari
```

The second command is the one that runs:

```text
./build-game hw-lib.scm tetris-atari.scm tetris-atari.xex
```

`build-game` reads the library and program source files, compiles them as one program,
and writes a binary load file. Atari DOS conventionally names this `.COM`;
`.XEX` is the emulator name for the same format. The file is a sequence of
load segments; the game loads at `$2000`, jumps through a small entry
trampoline, and runs.

## Run the game

With `atari800` installed:

```sh
make run
```

or, directly:

```sh
atari800 -xl -nobasic -run atari/tetris-atari.xex
```

For keyboard play, map the host keyboard to joystick port 1:

```sh
atari800 -xl -nobasic -kbdjoy0 -run atari/tetris-atari.xex
```

A prebuilt executable is also available at `dist/tetris-atari.xex`. It is the
same program, built from the current source.

### Controls

| Action | Joystick | Keyboard |
|---|---|---|
| Move | Left/Right | `A` / `D` |
| Rotate | Up | `W` |
| Soft drop | Down (hold) | `S` (hold) |
| Hard drop | Fire | `Space` |
| Hold | — | `H` |
| Pause | — | `P` |
| Music on/off | — | `M` |
| Start/restart | Fire | `Space` / `Return` |

The title screen starts a 31-second classical score. Press `M` to turn it off
or back on, then fire or Space/Return to begin.

## A five-minute source tour

Open `atari/tetris-atari.scm`. The file is one large parenthesized program. The
first section defines globals:

```scheme
(define px 4) (define py 0) (define pt 0) (define prot 0)
(define tick 0) (define grav 30)
(define score 0) (define lines 0) (define level 0) (define highscore 0)
```

`px`, `py`, `pt`, and `prot` are the current piece: x, y, type, and rotation.
`grav` is the gravity interval in frames. The game starts at 30 frames per cell.

Later you will find procedures such as `(define (spawn-piece) ...)`,
`(define (draw-board) ...)`, and `(define (game-loop) ...)`. The entry point is
at the bottom:

```scheme
(label START)
(call init-system)
(call init-title)
(call title-loop)
```

`START` is an ordinary label, not a special keyword. The compiler's entry
trampoline jumps over the procedure bodies to these executable top-level forms.

## Make a tiny change

Change the level-0 gravity from 30 to 15. The global initializer is
overwritten by `start-game`/`reset-game`, so edit the final `(return 30)` in
`gravity-for` (or the `(call gravity-for 0)` assignment in those procedures):

```scheme
(define (gravity-for lvl)
  ...
  (return 15))
```

Rebuild and run:

```sh
make
make run
```

The pieces now start falling twice as fast. Change it back when you are done.
This is the basic loop of 8-bit development: change a number, rebuild, look at
the screen.

A more visible change: find `(call fill-screen 0)` in `start-game` and the
palette registers in `atari/hw-lib.scm`. The palette values are explained in
[Chapter 3](03-atari.md). Keep a note of the original values before you
experiment.

## What `make` actually does

The top-level `Makefile` is only a convenience wrapper:

```make
build:
	$(MAKE) -C atari

run: build
	atari800 -xl -nobasic -run atari/tetris-atari.xex
```

The real build lives in `atari/Makefile`:

```make
build-game: compiler.scm build-game.scm
	$(CSC) build-game.scm -o build-game

tetris-atari.xex: build-game hw-lib.scm tetris-atari.scm
	./build-game hw-lib.scm tetris-atari.scm tetris-atari.xex
```

The `.xex` target depends on the library and game source, so editing either
one rebuilds the executable. The host-side compiler is rebuilt only when
`compiler.scm` or `build-game.scm` changes.

## Troubleshooting

**`csc: command not found`** — install CHICKEN and make sure its `bin`
directory is on `PATH`.

**`atari800: command not found`** — install atari800. The compiler and
semantic tests still work without it; only the emulator probes and `make run`
need it.

**A build error mentions a line in the game** — the compiler reports the source
form and a diagnostic. Start with the line number in the message. The error is
usually an unknown variable, a wrong argument count, an out-of-range literal,
or a zero-page exhaustion.

**The emulator shows a black screen** — check that you passed `-run` and the
`.xex` path. Also check the emulator's ROM configuration; a stock Atari XL/XE
OS ROM is enough.

**The game is too fast or too slow** — the emulator's TV mode matters. The
probes launch atari800 without forcing PAL or NTSC, so they use the local
configuration; set the TV mode explicitly when timing or colors matter.
Gravity is measured in frames, so 30 frames is about 0.6 s at 50 Hz and 0.5 s
at 60 Hz.

## What you learned

- How to install the host tools and build the Atari executable.
- What `build-game` reads and what an `.xex` is.
- How to run the game and change a number in the source.
- Where the game's entry point and globals live.

## Try it

1. Change `grav` to 12 and observe the difference.
2. Change the title prompt from `M MUSIC ON` to different letters by editing
   `draw-music-prompt` (look up the codes in the Library Reference).
3. Run `make test` and read the last lines. You have just executed 50 small
   6502 cases without an Atari.
