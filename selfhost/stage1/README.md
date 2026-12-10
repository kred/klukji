# Stage 1: resident K0 compiler

`compiler.s0` is the resident Scheme-subset compiler that runs on
the 130XE. It is written in the S0 subset (see
[`../stage0/S0.md`](../stage0/S0.md)) and compiled by the stage-0
BASIC compiler. Its loader image is 18,640 bytes
(sha256 `beb735ad7d75f6ffa0e055712a4fb3c526328c3180d2b3984e820e160ffc7e99`).

| File | What |
| --- | --- |
| `compiler.s0` | Resident compiler source (the stage-1 compiler) |
| `history/k0m2.s0` | Archived milestone-2 source |
| `build-k0-loader.py` | Build the loader image from a verified K0SELF compiler |
| `self-compile.py` | Compile a `.s0` source with a K0 image; used for the fixpoint check |
| `runk0lib.py` | Shared emulator/CIO harness used by the probes in `../tests/` |
| `empty.scm` | Empty Scheme form used as a padding input by image builders |

## Build it (emulator)

Prerequisite: a verified stage-1 compiler image ("K0SELF"), by
default at `atari/tests/tmp/selfstage1/OUT.XEX` — the stage-0
compiler's own output, checked into the build tree as a verified
artifact. The loader build fails loudly if it is missing.

```sh
# 1. Build the loader image: K0SELF compiles compiler.s0 (with the
#    stage-2 expander overlay loaded as LAYER1.BIN by the harness).
python3 selfhost/stage1/build-k0-loader.py
# -> atari/tests/tmp/k0loader/K0M4_LOADER.XEX (18,640 bytes)

# 2. Fixpoint check: the loader compiler recompiles its own source;
#    the output must be byte-identical to the loader image.
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
# (cmp must print nothing)
```

`build-k0-loader.py [K0SELF.xex] [OUT.xex]` accepts explicit paths
when the defaults do not fit.

## On a real 130XE with DOS 2.5

The stage-2 DOS runner shows the file layout the loader expects:
the compiler image boots as `AUTORUN.SYS`, the expander overlay as
`LAYER1.BIN`, the source as `IN.S0` (Atari `$9B` line endings — see
[`../stage0/README.md`](../stage0/README.md); on a real machine that
file is `compiler.s0` copied under the name `IN.S0` — the emulator
scripts generate it from `compiler.s0` automatically), and the result comes
back as `OUT.XEX`. Reproduce it by running
`python3 ../stage2/run-dos25-tetris.sh` with any `.s0` source in
place of the Tetris input (its third argument overrides the overlay,
its second the source); the emulator does the same disk choreography.

## Regression

```sh
python3 ../tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX  # 34/34
python3 ../tests/run-s0-tests.py                                          # 8/8 (stage 0)
```

Current state, sizes, and subset limits: [`../STATUS.md`](../STATUS.md).
