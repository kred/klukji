# K0 source tree

This directory holds K0, the Scheme-subset compiler that runs on an Atari
130XE, plus its overlays, build scripts, and probes. The documentation lives
under [`docs/selfhost/`](../docs/selfhost/):

| If you want to | Read |
| --- | --- |
| Compile and run a program | [Using K0 on an Atari](../docs/selfhost/atari.md) |
| Build the compiler and Tetris | [Build K0](../docs/selfhost/build.md) |
| Know the language | [K0 Reference](../docs/reference/k0.md) |
| Understand the implementation | [How K0 works](../docs/selfhost/internals.md) |
| Verify a change | [Testing K0](../docs/selfhost/testing.md) |

## Quick commands

From the repository root:

```sh
python3 selfhost/compile.py selfhost/examples/hello.s0   # compile a program
make k0                                                  # build the loader compiler
make k0-tetris                                           # build Tetris through K0
python3 selfhost/stage0/build-k0-from-basic.py           # BASIC -> K0 -> fixpoint
python3 selfhost/tests/run-s0-tiny.py                    # first BASIC rung
python3 selfhost/tests/run-m4-tests.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX             # 34/34 loader probes
```

The seed compiler, the `$8000` expander, and the bank-2 lifter images are
checked in as fast paths. The seed is an older Stage-0 build; the current
Stage-0 compiler can build K0 from source. Only rebuilding an overlay from
Scheme source needs CHICKEN.

## Layout

| Path | What |
| --- | --- |
| `stage0/` | Atari BASIC bootstrap: `S0TINY.LST`, `S0BAS.LST`, K0M1, and `build-k0-from-basic.py` |
| `stage1/` | Resident compiler `compiler.s0`, rungs, seed `K0SELF.XEX`, loader builder, `self-compile.py`, CIO harness |
| `stage2/` | `$8000` expander, bank-2 lifter, image builders, Tetris build, DOS runner, host lowerers |
| `tests/` | Emulator probes and their sources |
| `examples/` | `hello.s0`, `overlay.s0`, `count.s0` |
| `compile.py` | Compile an S0 program with the on-target compiler |
| `tetris-native.scm` | The game source the K0 Tetris build consumes |
| `STATUS.md` | Current sizes, commands, and limits |
| `SELFHOST-PLAN.md` | Plan and acceptance criteria |
| `HISTORY.md`, `HISTORY-STAGE2B.md` | Development record |

Build outputs go under `atari/tests/tmp/` and are gitignored. Real-130XE boot
verification is deferred; emulator and DOS 2.5 results are the current
evidence. See [STATUS.md](STATUS.md).
