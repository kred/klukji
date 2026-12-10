# Stage 1: the resident compiler

`compiler.s0` is the resident K0 compiler, written in S0 and compiled to
6502. This stage turns the checked-in seed compiler into the final loader
compiler and proves that it reproduces itself.

| File | What |
| --- | --- |
| `compiler.s0` | Resident compiler source |
| `K0SELF.XEX` | Checked-in seed compiler, 18,044 bytes; the starting tool |
| `build-k0-loader.py` | Seed compiles `compiler.s0` → loader image |
| `self-compile.py` | Run any K0 image on a `.s0` source |
| `runk0lib.py` | CIO harness shared by the builds and probes |
| `empty.scm` | Empty form used as padding by the overlay builders |
| `history/k0m2.s0` | Archived milestone-2 source |

## Build the loader

Prerequisite: `selfhost/stage2/expander.bin` (checked in).

```sh
python3 selfhost/stage1/build-k0-loader.py
# -> atari/tests/tmp/k0loader/K0M4_LOADER.XEX (18,640 bytes)
```

The loader is the resident compiler plus startup code that loads
`D1:LAYER1.BIN` into `$8000` and calls the expander before each form.

## Prove the fixpoint

```sh
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
```

Expected: `OK: ... 18640 bytes`, and `cmp` prints nothing.

## Regression

```sh
python3 selfhost/tests/run-m4-tests.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX   # 34/34
python3 selfhost/tests/run-s0-tests.py         # 8/8 (stage 0)
```

Next: [`../stage2/README.md`](../stage2/README.md). The full build and
troubleshooting guide is [Build K0](../../docs/selfhost/build.md); the
language is the [K0 Reference](../../docs/reference/k0.md); the implementation
tour is [Stage 1 internals](../../docs/selfhost/internals/stage1.md).
