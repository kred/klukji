# Using K0 on an Atari

This page is for the person at the keyboard: you have an Atari 130XE (or
atari800 on a PC) and you want to compile a program with K0 and run it. By
the end you will have compiled the checked-in examples and your own small
program, on the PC or on the Atari itself.

K0 is a compiler, not an editor or an IDE. It reads one source file and writes
one executable. The source is the small Scheme subset described in the
[K0 Reference](../reference/k0.md).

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
hello.xex: 54 bytes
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

Expected result: `overlay.xex: 90 bytes`, then `HI` on screen. This example
uses `let` and `when`; the `$8000` overlay expands them before code
generation.

You can run both steps at once with `--run`:

```sh
python3 selfhost/compile.py selfhost/examples/hello.s0 --run
```

### What `compile.py` does

1. Finds the loader compiler
   `atari/tests/tmp/k0loader/K0M4_LOADER.XEX`, or builds it from
   `selfhost/stage1/K0SELF.XEX` if it is missing.
2. Converts your source to `D1:IN.S0` with Atari `$9B` line endings.
3. Runs K0 with `D1:LAYER1.BIN` set to
   `selfhost/stage2/expander.bin`.
4. Copies the compiler's `OUT.XEX` to `SOURCE.xex` next to your source.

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
# count.xex: 115 bytes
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

Put three files on a DOS 2.5 disk in drive `D1:`:

| File on disk | Copy from | What it is |
| --- | --- | --- |
| `AUTORUN.SYS` | `atari/tests/tmp/k0loader/K0M4_LOADER.XEX` | The loader compiler |
| `LAYER1.BIN` | `selfhost/stage2/expander.bin` | The `$8000` expander |
| `IN.S0` | your source | The program to compile, with Atari `$9B` line endings |

`AUTORUN.SYS` is the name DOS runs automatically at boot. The loader reads
`IN.S0`, writes `TMP.S0` (the raw code) and then `OUT.XEX` (the executable)
on the same disk. The disk must have room for all three; the Tetris build
removes unused DOS utilities to make room.

**Line endings:** `IN.S0` must use byte `$9B` at the end of every line. The
Atari RETURN key produces that byte. PC text files use `$0A`; convert them
before copying. The PC-side `compile.py` converts automatically.

### The run

1. Boot DOS 2.5 with BASIC disabled (the compiler does not need BASIC).
2. DOS runs `AUTORUN.SYS`. K0 loads `LAYER1.BIN` and starts compiling.
3. Wait until the disk stops. K0 does not print anything to the screen. When
   it finishes it writes `OUT.XEX` and stops in a loop; press **Reset** to
   return to DOS.
4. Run the result: in DOS 2.5 choose **L (Binary Load)** and enter
   `D1:OUT.XEX`. Or copy `OUT.XEX` to your PC and run it with
   `atari800 -xl -nobasic -run OUT.XEX`.

If `OUT.XEX` does not appear, the compiler hit an error. The error code is
in memory at `$D201` (53761); the code table is in the
[K0 Reference](../reference/k0.md#errors-and-diagnostics). There is no
on-screen error message.

### Automating the DOS disk on a PC

`selfhost/stage2/run-dos25-tetris.sh` builds this disk layout in an ATR,
boots atari800, and reads `OUT.XEX` back. It defaults to the Tetris source
and the loader compiler. Its arguments are:

```sh
./selfhost/stage2/run-dos25-tetris.sh [compiler.xex] [source.s0] [overlay.bin]
```

The script needs:

- a DOS 2.5 disk image at `selfhost/dos25.atr` (not in the repository);
- the `atr` disk tool, set with `ATR=/path/to/atr`.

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
strings, vectors, characters, floats, or closures in the resident compiler.
Those names are treated as procedure calls, so a typo can compile and then
fail at run time. The reference lists the replacements.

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
