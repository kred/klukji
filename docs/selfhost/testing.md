# Testing K0

K0 is tested at three levels: the Atari BASIC bootstrap, the resident
compiler, and the overlays plus host lowerers. The tests are small programs
that are compiled and then run, either in the Python 6502 emulator or in
atari800, with their results checked as bytes in memory or in the POKEY
recording.

Run commands from the repository root. The loader compiler must exist for the
loader probes:

```sh
python3 selfhost/stage1/build-k0-loader.py
```

## Quick gates

| Command | Expected |
| --- | --- |
| `python3 selfhost/tests/run-s0-tiny.py` | `ok: tiny Stage 0 -> 34-byte hello XEX` |
| `python3 selfhost/stage0/build-stage0.py` | `K0BASIC.XEX: 2376 bytes`, `$0600 = 7` |
| `python3 selfhost/tests/run-s0-tests.py` | `s0-tests: 8/8 passed` |
| `python3 selfhost/stage0/build-k0-from-basic.py` | `K0STAGE0.XEX 19792`, loader `18640`, `fixpoint: IDENTICAL` |
| `python3 selfhost/tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX` | `m4-tests: 34/34 passed` |
| self-compile + `cmp` (below) | `OK: ... 18640 bytes`, `cmp` silent |
| `./selfhost/stage2/build-tetris.sh` | `TETRIS.XEX 23993 bytes`, hash `e7f0c933…` |
| `./selfhost/stage2/run-dos25.sh` | POKEY frame starts with `42`, `cmp` identical |

## Current results (2026-12-11)

These are the results from a clean checkout on the emulator:

```text
Stage-0 tiny rung:       34-byte hello XEX, byte-identical to K0
Stage-0 build:           K0BASIC.XEX 2,376 bytes; hello probe $0600 = 7
Stage-0 S0 probes:       8/8
Stage-0 -> K0:           K0STAGE0 19,792 bytes; loader 18,640 bytes
Loader probes:           34/34
Self-compile fixpoint:   18,640 bytes; cmp identical
Tetris through K0:       23,993 bytes; sha256 e7f0c933…
DOS 2.5 Tetris:          POKEY frame 42; cmp identical to the PC-side K0 build
Examples:                hello 54 B, overlay 90 B, count 115 B
```

The full 56-script matrix and its groups are below. The 2026-12-10 clean run
passed 55/55; the new S0TINY gate adds one more script and is verified
separately in the quick gates.

## Stage 0: the BASIC bootstrap

The first rung is a one-form compiler. It is the smallest end-to-end test of
the BASIC file path and the XEX writer:

```sh
python3 selfhost/tests/run-s0-tiny.py
```

```text
ok: tiny Stage 0 -> 34-byte hello XEX
```

The grown compiler builds K0M1 and runs it:

```sh
python3 selfhost/stage0/build-stage0.py
```

Expected:

```text
K0BASIC.XEX: 2376 bytes
k0: XEX sets $0600 = 7 (expect 7)
```

The from-source chain is the strong test: the same BASIC compiler builds the
current Stage-1 source, and the result converges on the same loader as the
checked-in seed:

```sh
python3 selfhost/stage0/build-k0-from-basic.py
```

```text
K0STAGE0.XEX: 19792 bytes 4ae7db69465b4e29
K0M4_LOADER.XEX: 18640 bytes beb735ad7d75f6ff
fixpoint: IDENTICAL beb735ad7d75f6ff
```

The S0 regression suite compiles eight checked-in programs and compares their
bytes:

```sh
python3 selfhost/tests/run-s0-tests.py
```

```text
ok   beginproc
ok   core
ok   forward
ok   hello
ok   memory
ok   nest
ok   procs
ok   screen
s0-tests: 8/8 passed
```

The cases cover arithmetic, comparisons, globals, parameters, calls,
`if`/`while`/`begin`, `aset!`/`abyte`, bit operations, and `jsr`. This is the
Stage-0 dialect; K0 itself is smaller (see the
[K0 Reference](../reference/k0.md)).

## Stage 1: the resident compiler

### The 34 loader probes

```sh
python3 selfhost/tests/run-m4-tests.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX
```

Each fixture is a small S0 program; the suite compiles it with K0, runs the
output in the 6502 emulator, and checks one byte. The 34 cases cover:

- literals, arithmetic, globals, `set!`, `1+`/`1-`;
- `if` with and without `else`, nested `if`, `while`, `begin` in statement and
  body positions;
- procedures, forward calls, parameter passing, tail calls, `ret`;
- `aset!`/`abyte` with literal and computed indices, `mw`, `ldx`, `jsr`;
- `and`/`or`/`not`, `defun` layout after top-level code.

Expected: `m4-tests: 34/34 passed`.

### The self-compile fixpoint

```sh
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
```

Expected: the run ends with `OK: .../OUT.XEX 18640 bytes` and `cmp` prints
nothing. The loader recompiles its own source to the same bytes. This is the
central self-hosting proof.

### The checked-in seed

`selfhost/stage1/K0SELF.XEX` is the fast-path compiler image that builds the
loader. Its SHA-256 is:

```text
d89720a5957b9b844ae2e618a7824da8af2aef7a04b4b6df7fb13b199419e264
```

It is an older 18,044-byte Stage-0 build. The current Stage-0 compiler builds
the same `compiler.s0` from scratch into a 19,792-byte `K0STAGE0.XEX`; both
images produce the same 18,640-byte loader. The seed is checked in for speed,
not because the Stage-0 path is missing. The from-source test above is the
reproducibility proof.

## Stage 2: overlays and lowerers

### Overlay probes

The `$8000` expander is exercised by:

```sh
python3 selfhost/tests/run-stage2b-layer1-overlay.py
python3 selfhost/tests/run-stage2b-layer2-overlay.py
python3 selfhost/tests/run-stage2b-layer2b-named.py
python3 selfhost/tests/run-stage2b-layer2c-when.py
python3 selfhost/tests/run-stage2b-layer2d-unless.py
python3 selfhost/tests/run-stage2b-layer2f-inverted.py
python3 selfhost/tests/run-stage2b-layer2g-cond.py
python3 selfhost/tests/run-stage2b-layer2h-cond2.py
python3 selfhost/tests/run-stage2b-layer2i-cond3.py
python3 selfhost/tests/run-stage2b-layer2j-cond4.py
python3 selfhost/tests/run-stage2b-layer2k-accum.py
python3 selfhost/tests/run-showcase-screen.py
```

They cover `when`, `unless`, `cond`, `case`, `let`, `let*`, `letrec`, named
`let` (including the accumulator shape), internal `define`, and the screen
showcase. Each prints a `PASS` line with the bytes it checked.

### Bank-2 lifter probes

These build a bank loader image from the seed and serve
`bank-lifter.bin` as `D1:LAYER2.BIN`:

```sh
python3 selfhost/tests/run-bank-token.py
python3 selfhost/tests/run-bank-overlay.py
python3 selfhost/tests/run-bank-queue.py
python3 selfhost/tests/run-bank-lift.py
python3 selfhost/tests/run-bank-loader.py
python3 selfhost/tests/run-selfmacro.py
python3 selfhost/tests/run-selfmacro-freeid.py
python3 selfhost/tests/run-selfmacro-hygiene.py
python3 selfhost/tests/run-selfmacro-lambda.py
python3 selfhost/tests/run-selfmacro-unspaced.py
```

They cover the token mirror, the call/restore trampoline, the pending-form
queue, `let`/`let*`/named `let` through the lifter, the CIO loader for
`LAYER2.BIN`, and self-hosted macro expansion including hygiene and free
identifiers.

The closure probes are in the same group:

```sh
python3 selfhost/tests/run-stage3-funcall-overlay.py
python3 selfhost/tests/run-stage3b-lambda-overlay.py
python3 selfhost/tests/run-stage3c-funcall-args-overlay.py
python3 selfhost/tests/run-stage3d-closure-abi.py
python3 selfhost/tests/run-stage3e-closure-proc.py
python3 selfhost/tests/run-stage3g-closure-generated.py
python3 selfhost/tests/run-stage3h-nested-closure.py
python3 selfhost/tests/run-stage3i-lambda-syntax.py
python3 selfhost/tests/run-stage3j-multi-closure.py
```

### Host lowerer probes

These test the mechanical passes that turn higher-level forms into S0:

```sh
python3 selfhost/tests/run-stage4-word.py
python3 selfhost/tests/run-stage4b-word-define.py
python3 selfhost/tests/run-stage4c-word-local.py
python3 selfhost/tests/run-stage4d-word-calls.py
python3 selfhost/tests/run-stage4e-word-mul.py
python3 selfhost/tests/run-stage4f-word-div.py
python3 selfhost/tests/run-stage5-data.py
python3 selfhost/tests/run-stage5b-data-literals.py
python3 selfhost/tests/run-stage6-quasiquote.py
python3 selfhost/tests/run-stage6b-quasiquote-splice.py
python3 selfhost/tests/run-stage6c-map-macro.py
python3 selfhost/tests/run-stage6d-for-each.py
python3 selfhost/tests/run-stage6e-runtime-splice.py
python3 selfhost/tests/run-stage7-macro-hygiene.py
python3 selfhost/tests/run-stage8-case-lambda.py
python3 selfhost/tests/run-stage8-case-varargs.py
python3 selfhost/tests/run-stage8-chars.py
python3 selfhost/tests/run-stage8-do.py
python3 selfhost/tests/run-stage8-floats.py
python3 selfhost/tests/run-stage8-varargs.py
```

They cover words, strings/vectors, quoted data, quasiquote and splicing,
`map`/`for-each`, host macro hygiene, `do`, characters, `case-lambda`,
varargs, and software floats. Each prints the bytes it checked and a `PASS`
line.

## Tetris and DOS 2.5

Build Tetris through K0. Prerequisite: the loader from the quick gates. If
the loader is missing, the script falls back to the smaller seed compiler and
the size and hash are different; build the loader first.

```sh
./selfhost/stage2/build-tetris.sh
shasum -a 256 atari/tests/tmp/tetris/TETRIS.XEX
```

Expected:

```text
TETRIS.XEX 23993 bytes, segment $2000-$7DAC
PASS: code fits below $8000
e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
```

The DOS build below must reproduce this hash. That byte identity is the
stage-2 acceptance check. The CHICKEN host compiler's Tetris is a different
binary, so its hash is not the comparison here.

### DOS 2.5 build

Prerequisites: `selfhost/dos25.atr` and the `atr` tool.

```sh
ATR=/path/to/atr ./selfhost/stage2/run-dos25.sh
```

Expected:

```text
DOS 2.5 final POKEY frame [42, ...]
PASS: DOS-built TETRIS.XEX is byte-identical to the PC-side K0 build
```

The script writes the disk with the loader as `AUTORUN.SYS`, the expander as
`LAYER1.BIN`, and the lowered Tetris as `IN.S0`, boots atari800, and reads
`OUT.XEX` back. `AUTORUN.SYS` is for hands-free emulator testing; the
interactive disk layout uses `K0.XEX` (see
[Using K0 on an Atari](atari.md#the-disk)).

## Examples

The checked-in examples are real programs and are part of the docs evidence:

```sh
python3 selfhost/compile.py selfhost/examples/hello.s0
python3 selfhost/compile.py selfhost/examples/overlay.s0
python3 selfhost/compile.py selfhost/examples/count.s0
```

| Source | Output | Screen |
| --- | --- | --- |
| `hello.s0` | 54 bytes ($2000-$2029) | `HELLO` |
| `overlay.s0` | 90 bytes ($2000-$204D) | `HI` |
| `count.s0` | 115 bytes ($2000-$2066) | `0123` |

The sizes are what the current loader produces. If they change, update the
example table in [Using K0 on an Atari](atari.md) and this page.

## Teaching traces

Two small tools print what the compilers actually produced. They are not
pass/fail tests; they are for reading the internals:

```sh
python3 selfhost/stage0/trace-s0.py   # BASIC -> source -> 34-byte hello XEX
python3 selfhost/tests/trace-k0.py    # K0 -> tokens, symbols, code bytes
```

The first needs atari800; the second needs the loader image. Use
[Stage 0 internals](internals/stage0.md) and
[Stage 1 internals](internals/stage1.md) as the commentary.

## The full matrix

The `run-*.py` files are 56 probes and drivers. A full run needs the loader,
the seed, the Stage-0 output, and atari800:

```sh
python3 selfhost/stage0/build-stage0.py
python3 selfhost/stage1/build-k0-loader.py
for t in selfhost/tests/run-*.py; do python3 "$t" || exit 1; done
```

This takes a while: the bank and macro probes rebuild a compiler image for
each run. The quick gates above are the fast checks; the full matrix is the
pre-release sweep. A clean-checkout run on 2026-12-10 passed 55/55; the new
S0TINY gate adds the 56th script and is verified in the quick gates.

## How the probes work

Most probes share `selfhost/stage1/runk0lib.py`, a small CIO implementation
for the Python 6502 emulator (`atari/tests/emu6502.py`). It maps:

- `D1:IN.S0` to the probe source;
- `D1:LAYER1.BIN` to `selfhost/stage2/expander.bin`;
- `D1:LAYER2.BIN` to a named in-memory image (for the lifter);
- `D1:OUT.XEX` to a host file.

A probe compiles the source, loads the output in a second CPU, runs it, and
reads the bytes it wrote. The atari800 probes instead record POKEY registers
and read the last frame; this checks the real OS path.

## Adding a probe

1. Put the source under `selfhost/tests/` (`.s0` for the core, `.scm` for a
   host-lowered probe).
2. Copy the smallest existing `run-*.py` that uses the same compiler image.
3. Check a small number of bytes at a known address; print `PASS` and return
   0 on success.
4. Add the command to this page and to `selfhost/STATUS.md` if it is a gate.

Keep the check tiny. A probe that asserts ten unrelated things is hard to
debug when one byte moves.

## What is not tested

Real 130XE hardware. Boot and photo verification is deferred by user decision
(2026-12-09). The emulator uses the real Atari OS and DOS 2.5 disk path, so
the DOS 2.5 result is the current hardware stand-in. See
[`selfhost/STATUS.md`](../../selfhost/STATUS.md).
