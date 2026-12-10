# Stage 2: overlays and the Tetris build

Stage 1's resident compiler is deliberately tiny. Stage 2 adds the
rest of the language as banked Scheme overlays, each ≤ 8 KB, plus the
host-side lowerers that prepare game source for K0.

| File | What |
| --- | --- |
| `expander.scm` → `expander.bin` | `$8000` overlay source expander: `when`/`unless`/`cond`/`case`, multi-form `begin`, `let*`/`letrec`, named `let` (incl. accumulator pattern), internal `define` — 7,798 B |
| `lifter.scm` → `bank-lifter.bin` | Bank-2 lifter at `$4000`: anonymous-`lambda` lifting with captures, closure runtime calls, self-hosted macros with hygiene — 8,155 B program in a 16,337 B image |
| `bank-queue.{s,bin}`, `bank-lift-prep/finish.{s,bin}` | Pending-form queue module and prep/finish services the lifter loads |
| `bank-loader.bin` | Bank-2 loader probe image |
| `build-expander.py`, `build-bank-lifter.py` | Build the two overlay images with the host compiler |
| `build-tetris.sh` | Lower `../tetris-native.scm` and compile it with the stage-1 loader K0 |
| `run-dos25-tetris.sh` | End-to-end build under emulated DOS 2.5 |
| `lowerers/` | Host lowerers: `lower-to-s0.py` pipeline (words, strings/vectors, quasiquote, map/macros, `do`, floats, `case-lambda`) |
| `closure_runtime.py`, `lift-closures.py` | Host-side closure lifting for the bank-2 runtime |

## Build the overlays (emulator)

```sh
python3 selfhost/stage2/build-expander.py    # -> expander.bin  (7,798 B)
python3 selfhost/stage2/build-bank-lifter.py # -> bank-lifter.bin (16,337 B image)
```

Each builder compiles its Scheme source with the host compiler
(`atari/build-game`), checks the ≤ 8 KB budget, and fails loudly if
the image would overlap the queue area at `$6000` (lifter) or the
`$A000` limit (expander).

## Build Tetris through K0

Prerequisite: the stage-1 loader image
`atari/tests/tmp/k0loader/K0M4_LOADER.XEX` (see
[`../stage1/README.md`](../stage1/README.md)); the script falls back
to the bootstrap K0SELF image if the loader has not been built.

```sh
./selfhost/stage2/build-tetris.sh
# -> atari/tests/tmp/tetris/TETRIS.XEX  (23,993 bytes)
shasum -a 256 atari/tests/tmp/tetris/TETRIS.XEX
# e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
```

The script lowers `../tetris-native.scm` with `lowerers/lower-to-s0.py`,
compiles it with K0 (`../stage1/self-compile.py`), and checks the
code fits below `$8000` (screen memory).

## Build under DOS 2.5 (emulator)

```sh
./selfhost/stage2/run-dos25-tetris.sh
```

This copies a DOS 2.5 disk image and writes onto it: the loader as
`AUTORUN.SYS`, `expander.bin` as `LAYER1.BIN`, and the lowered Tetris
source as `IN.S0` (Atari `$9B` line endings — see
[`../stage0/README.md`](../stage0/README.md); the script generates it
from the lowered Tetris source, there is no `IN.S0` in the repo). It boots atari800 on
that disk, then reads `OUT.XEX` back and compares it byte-for-byte
with the host build; the final POKEY frame must start with `42`
(K0's success marker).

Prerequisite: a DOS 2.5 disk image at `../dos25.atr` (local file, not
in the repo — copy any DOS 2.5-mastered ATR there).

## Regression

```sh
for t in ../tests/run-*.py; do python3 "$t" || break; done
./run-dos25-tetris.sh   # byte-identical OUT.XEX, POKEY 42
```

Real-130XE boot verification is deferred by user decision
(2026-12-09); the emulator DOS run above is the acceptance evidence.
Current state and limits: [`../STATUS.md`](../STATUS.md).
