# Stage 1: the resident compiler

`compiler.s0` is the resident K0 compiler, written in S0 and compiled to
6502. This stage turns a Stage-0 compiler into the final loader compiler and
proves that it reproduces itself.

The source is the third rung of the stage:

| Rung | Source | What it adds | Size |
| --- | --- | --- | --- |
| 1 | `../stage0/stage0.s0` | fixed `(poke addr value)` parser | 2,376 B |
| 2 | `history/k0m3.s0` | tokens, symbols, expressions, control flow | 11,921 B |
| 3 | `compiler.s0` | procedures, calls, two passes, overlay loader | 18,640 B |

Rung 2 is an archive. The current build uses rung 3.

| File | What |
| --- | --- |
| `compiler.s0` | Resident compiler source (rung 3) |
| `K0SELF.COM` | Fast-path seed compiler, 19,792 bytes; the current Stage-0 build |
| `build-k0-loader.py` | Seed or K0STAGE0 compiles `compiler.s0` → loader image |
| `self-compile.py` | Run any K0 image on a `.s0` source |
| `runk0lib.py` | CIO harness shared by the builds and probes |
| `empty.scm` | Empty form used as padding by the overlay builders |
| `history/k0m3.s0` | Archived middle-rung source |

## Build the loader

Prerequisite: `selfhost/stage2/expander.bin` (checked in).

```sh
python3 selfhost/stage1/build-k0-loader.py
# -> atari/tests/tmp/k0loader/K0M4_LOADER.COM (18,640 bytes)
```

The loader is the resident compiler plus startup code that loads
`D1:LAYER1.BIN` into `$8000` and calls the expander before each form.

The `.COM` names here are both host/emulator filenames and DOS binary-load
names. On a DOS 2.5 disk, copy the loader as `K0.COM`; the compiler writes
`OUT.COM`. See [Using K0 on an Atari](../../docs/selfhost/atari.md).

To start from the current Stage-0 compiler instead of the seed:

```sh
python3 selfhost/stage0/build-k0-from-basic.py
```

This builds `K0STAGE0.COM` (19,792 bytes), then the same 18,640-byte loader,
then the fixpoint. The seed remains the fast path.

## Prove the fixpoint

```sh
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.COM \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.COM atari/tests/tmp/k0loader/K0M4_LOADER.COM
```

Expected: `OK: ... 18640 bytes`, and `cmp` prints nothing.

## Regression

```sh
python3 selfhost/tests/run-m4-tests.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.COM   # 34/34
python3 selfhost/tests/run-s0-tests.py         # 8/8 (stage 0)
```

Next: [`../stage2/README.md`](../stage2/README.md). The full build and
troubleshooting guide is [Build K0](../../docs/selfhost/build.md); the
language is the [K0 Reference](../../docs/reference/k0.md); the implementation
tour is [Stage 1 internals](../../docs/selfhost/internals/stage1.md).
