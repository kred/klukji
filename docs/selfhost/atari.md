# Using K0 on an Atari

This page is for the person at the keyboard: you have an Atari 130XE (or
atari800 on a PC) and you want to compile a program with K0 and run it. By
the end you will have compiled the checked-in examples and your own small
program, on the PC or on the Atari itself.

K0 is a compiler, not an editor or an IDE. It reads one source file and writes
one binary load file: `.xex` on the PC/emulator, conventionally `.com` (or
`.exe`) on Atari DOS. The source is the small Scheme subset described in the
[K0 Reference](../reference/k0.md).

On the PC, `atari800 -run` uses the emulator's direct binary loader. On DOS
2.5, use the `L` command or `AUTORUN.SYS`; the file format is the same.

## Before you start

You need:

- this repository;
- **Python 3** on the PC for the PC-side path;
- **atari800** to run the result on the PC (optional if you only want the
  `.xex` file);
- for the on-target path, a **130XE (128 KB)** and a **DOS 2.5 disk**, or
  atari800 with a DOS 2.5 disk image.

You do **not** need CHICKEN Scheme or the host compiler to use K0. The seed
compiler and the overlay are checked in.

## Compile on your PC

This is the shortest path. `selfhost/compile.py` runs the real on-target
compiler in a Python 6502 emulator with DOS file calls, then saves the
executable next to your source.

### 1. Compile an example

From the repository root:

```sh
python3 selfhost/compile.py selfhost/examples/hello.s0
```

Expected result:

```text
hello.xex: 54 bytes ($2000-$2029)
OK: compiled with K0 (success marker 42)
```

The first run may print `building the on-target compiler (first run)...`
while it builds `atari/tests/tmp/k0loader/K0M4_LOADER.XEX` from the
checked-in seed. Later runs start immediately.

### 2. Run it

```sh
atari800 -xl -nobasic -run selfhost/examples/hello.xex
```

Expected result: `HELLO` in the top-left corner of the emulator screen.

### 3. Try the overlay

```sh
python3 selfhost/compile.py selfhost/examples/overlay.s0
atari800 -xl -nobasic -run selfhost/examples/overlay.xex
```

Expected result: `overlay.xex: 90 bytes ($2000-$204D)`, then `HI` on screen. This example
uses `let` and `when`; the `$8000` overlay expands them before code
generation.

You can run both steps at once with `--run`:

```sh
python3 selfhost/compile.py selfhost/examples/hello.s0 --run
```

### 4. Build Tetris with the same compiler

Tetris is larger than a one-file S0 program: its checked-in source is in the
host-expanded "native" shape, so it gets one mechanical lowering pass before
K0 sees it. The script does both steps:

```sh
./selfhost/stage2/build-tetris.sh
# TETRIS.XEX 23993 bytes, segment $2000-$7DAC
# PASS: code fits below $8000
```

The output is `atari/tests/tmp/tetris/TETRIS.XEX`; its SHA-256 must be
`e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2`.
That is the same compiler you used for `hello.s0`; the only extra step is
`lowerers/lower-to-s0.py`. The lowered source is left at
`atari/tests/tmp/tetris/build/tetris.s0`; that is the file to put on a DOS
disk as `IN.S0` if you want to compile Tetris on the Atari itself. The full
stage-by-stage build is in [Build K0](build.md).

### What `compile.py` does

1. Finds the loader compiler
   `atari/tests/tmp/k0loader/K0M4_LOADER.XEX`, or builds it from
   `selfhost/stage1/K0SELF.XEX` if it is missing.
2. Converts your source to `D1:IN.S0` with Atari `$9B` line endings.
3. Runs K0 with `D1:LAYER1.BIN` set to
   `selfhost/stage2/expander.bin`.
4. Checks that the code ends below `$8000`, then copies the compiler's
   `OUT.XEX` to `SOURCE.xex` next to your source.

The compiler really is K0 — the same 18,640-byte image that runs on the
Atari. The Python harness only supplies the CPU and the DOS file calls.

## Write your own program

A K0 program is a sequence of top-level forms, one per line. Forms can span
lines. Comments start with `;`. Integers are decimal. Names are limited to
8 characters. The full rules and every form are in the
[K0 Reference](../reference/k0.md).

### Put text on the screen

The Atari text screen is at `$8000` (32768), 40 bytes per row. Each byte is
a **screen code**, not an ATASCII code. For uppercase letters, the screen
code is the ATASCII code minus 32:

| Letter | ATASCII | Screen code |
| --- | --- | --- |
| A | 65 | 33 |
| H | 72 | 40 |
| I | 73 | 41 |
| E | 69 | 37 |

This program writes `HI` at the top-left:

```scheme
; hi.s0
(poke 32768 40)
(poke 32769 41)
```

Compile and run it:

```sh
python3 selfhost/compile.py hi.s0
atari800 -xl -nobasic -run hi.xex
```

For a position that is not the start of the screen, use `aset!` with the
screen base as the literal base:

```scheme
(define col 2)
(aset! 32768 (+ 80 col) 40)   ; row 2, column 2: 80 is row 2 * 40
```

K0 has no `*`. Write the row offset as a literal, or build it with repeated
addition.

### A program with a procedure and a loop

[`selfhost/examples/count.s0`](../../selfhost/examples/count.s0) writes
`0123` across the top row:

```scheme
; count.s0 -- write 0123 across the top row.
(define digit 0)
(defun show (d) (aset! 32768 d (+ 16 d)))
(while (< digit 4)
  (show digit)
  (set! digit (1+ digit)))
```

```sh
python3 selfhost/compile.py selfhost/examples/count.s0
# count.xex: 115 bytes ($2000-$2066)
```

Expected result: `0123` at the top-left. Digit glyphs are screen codes
`16 + digit`; `0` is 16, `1` is 17, and so on. `poke` needs a literal
address, so this example uses `aset!` with the screen base `32768` and a
computed index.

## Compile on the Atari itself (DOS 2.5)

Use this path when you want the compiler running on real hardware, or when
you want to see the DOS workflow. The PC path above is faster for day-to-day
work.

### The disk

First build the loader if it is not there yet:

```sh
make k0
# or: python3 selfhost/stage1/build-k0-loader.py
# -> atari/tests/tmp/k0loader/K0M4_LOADER.XEX (18,640 bytes)
```

Then put three files on a DOS 2.5 disk in drive `D1:` (`D1:` means disk
drive 1):

| File on disk | Copy from | What it is |
| --- | --- | --- |
| `K0.COM` | `atari/tests/tmp/k0loader/K0M4_LOADER.XEX` | The loader compiler (DOS binary load file) |
| `LAYER1.BIN` | `selfhost/stage2/expander.bin` | The `$8000` expander |
| `IN.S0` | your source | The program to compile, with Atari `$9B` line endings |

**Format vs name.** DOS 2.5's `L` command and `AUTORUN.SYS` read the binary
load format: `FF FF`, load start/end, data, then a run address. DOS does not
use the extension to decide what to load. `.COM` is the Atari DOS convention;
`.XEX` is the emulator name for the same bytes.

**Do not name the compiler `AUTORUN.SYS` for interactive use.** DOS runs
`AUTORUN.SYS` automatically on every boot from that disk, so after compiling,
pressing Reset would start the compiler again instead of returning to DOS.
Name it `K0.COM` and load it from the DOS menu.

The loader reads `IN.S0`, writes `TMP.S0` (the raw code) and then `OUT.XEX`
(the executable) on the same disk. The disk must have room for the source,
`TMP.S0`, `OUT.XEX`, and the two compiler files. The Tetris source is about
30 KB and needs room for two more files of similar size, so the automated
Tetris run removes unused DOS utilities first; do the same on a manually
prepared disk.

If you use the `atr` command-line tool, start from a copy of a DOS 2.5 disk
image and run:

```sh
cp selfhost/dos25.atr mydisk.atr
atr mydisk.atr put atari/tests/tmp/k0loader/K0M4_LOADER.XEX K0.COM
atr mydisk.atr put selfhost/stage2/expander.bin LAYER1.BIN
atr mydisk.atr put -l myprog.s0 IN.S0
```

`mydisk.atr` must have enough free space. The `-l` option converts PC line
endings to Atari `$9B`. On a real Atari, use your usual PC-to-Atari disk tool
(SIO2PC, SIO2SD, FujiNet, or similar) to put the same three files on the
disk.

**Line endings:** `IN.S0` must use byte `$9B` at the end of every line. The
Atari RETURN key produces that byte. PC text files use `$0A`; convert them
before copying. The PC-side `compile.py` converts automatically.

### The run

1. Boot DOS 2.5 with BASIC disabled (the compiler does not need BASIC).
2. In the DOS menu choose **L (Binary Load)** and enter `D1:K0.COM`. K0
   loads `LAYER1.BIN` and starts compiling.
3. Wait until the disk stops. K0 does not print anything to the screen. When
   it finishes it writes `OUT.XEX` and stops in a loop; press **Reset**. DOS
   boots to its menu; nothing starts automatically because the disk has no
   `AUTORUN.SYS`.
4. Rename `OUT.XEX` to `OUT.COM` with the DOS rename command. (Or skip the
   rename and load `D1:OUT.XEX` directly; DOS reads the binary header, not
   the extension.)
5. Choose **L (Binary Load)** again and enter `D1:OUT.COM` to run your
   program. If the program returns, you are back at the DOS menu; if it
   loops, press Reset.

You can also copy `OUT.XEX` to your PC and run it with
`atari800 -xl -nobasic -run OUT.XEX`.

If `OUT.XEX` does not appear, the compiler hit an error. The error code is
in memory at `$D201` (53761); the code table is in the
[K0 Reference](../reference/k0.md#errors-and-diagnostics). There is no
on-screen error message.

The automated test scripts use the name `AUTORUN.SYS` so the emulator
compiles without keyboard input. That is convenient for testing, but it is
not the interactive flow above: an `AUTORUN.SYS` reruns on every reset.

### Automating the DOS disk on a PC

`selfhost/stage2/run-dos25.sh` builds this disk layout in an ATR,
boots atari800, and reads `OUT.XEX` back. It defaults to the Tetris source
and the loader compiler; build Tetris first if you use the defaults. Its
arguments are:

```sh
./selfhost/stage2/run-dos25.sh [compiler.xex] [source.s0] [overlay.bin]
```

The script needs:

- a DOS 2.5 disk image at `selfhost/dos25.atr` (not in the repository);
- the `atr` disk tool, set with `ATR=/path/to/atr`.

The ATR listing after a run shows `autorun.sys (load=2000-68c3 run=2000)`
and `out.xex (load=2000-7dac run=2000)`. DOS 2.5 booted and ran the first;
the second is the Tetris output. Same format, different names.

It is the same path the automated tests use; see
[Testing K0](testing.md#dos-25-build).

### Real hardware

The emulator path is verified. Real-130XE boot/photo verification is deferred
by user decision (2026-12-09); the same DOS 2.5 disk layout is what the
emulator runs. If you boot it on a real 130XE, the only difference is the
physical drive.

## What K0 accepts

K0 accepts the S0 core plus the forms the `$8000` overlay expands:

- core: `define`, `defun`, `set!`, `if`, `while`, `begin`, `poke`, `aset!`,
  `abyte`, `mw`, `ret`, `rt`, `jsr`, `ldx`, `+ - 1+ 1- < > = and or not`,
  and procedure calls;
- overlay: `when`, `unless`, `cond`, `case`, `let`, `let*`, `letrec`, named
  `let`, internal `define`, `funcall`.

It does **not** accept `peek`, `screen!`, `band`, `bor`, `bxor`, `shl`, `shr`,
strings, vectors, characters, or floats. Those names are treated as procedure
calls, so a typo can compile and then fail at run time. Strings, vectors,
characters, floats, quasiquote, `map`, words, and `case-lambda` are
host-lowered forms: they can be prepared on the PC, but they are not part of
a program compiled directly on the Atari. Closures and self-hosted macros
need the optional bank-2 lifter, not the standard DOS compiler disk. The
reference lists the exact forms and replacements.

The most common limits:

- 8-character names; 224 symbols;
- 200-character lines; one top-level form per line;
- 255 tokens per form; 1 KB of code per form;
- no outer wrapper around the program;
- decimal integers only; no `$` or `#x`;
- `define` initializers must be literals;
- `if` and `begin` are statements, not expression values;
- exactly two operands for `+`, `-`, `<`, `>`, `=`, `and`, `or`.

## Troubleshooting

| Symptom | Likely cause | Where to look |
| --- | --- | --- |
| `missing source` | Wrong path | Pass the `.s0` file path |
| `K0 did not produce OUT.XEX` with error code 11 | Wrong number of arguments at a call | Count the `defun` parameters and the call arguments |
| Error code 1 | Two `defun`s with the same 8-character name | Shorten or rename |
| Error code 21 | One form is over 1 KB, or the program has an outer wrapper | Split the form; remove the wrapper |
| Error code 24 | `LAYER1.BIN` missing from the disk | Put `expander.bin` on the disk as `LAYER1.BIN` |
| Program compiles but does nothing | An unsupported name or wrong address | Check the name against the reference; `peek`/`screen!` do not exist |
| Screen shows garbage | Screen codes versus ATASCII | Subtract 32 from uppercase ATASCII codes |
| DOS compiler seems frozen | It finished and is looping; there is no screen output | Wait for the disk to stop, then press Reset |
| `atari800: command not found` | Emulator not installed | Install atari800 or copy the `.xex` elsewhere |

## Where next

- Every form and limit: [K0 Reference](../reference/k0.md).
- Build the compiler and Tetris from source: [Build K0](build.md).
- How the compiler works inside: [How K0 works](internals.md).
- Prove a change: [Testing K0](testing.md).
