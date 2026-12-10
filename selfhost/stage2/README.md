# Stage 2: overlays, Tetris, and using the final compiler

You arrive here from [`../stage1/README.md`](../stage1/README.md)
with the final compiler image
`atari/tests/tmp/k0loader/K0M4_LOADER.XEX`. Stage 1's resident
compiler is deliberately tiny; this stage adds the rest of the
language around it — banked overlays, each ≤ 8 KB, plus the host
lowerers that prepare Scheme programs for K0 — and ends with the
Tetris build and the DOS 2.5 run. Compiling your own program with
the final compiler is covered in
[`../README.md`](../README.md#use-the-final-compiler-on-your-own-program);
this page is the build underneath it.

| File | What |
| --- | --- |
| `expander.scm` → `expander.bin` | `$8000` overlay: `when`/`unless`/`cond`/`case`, multi-form `begin`, `let*`/`letrec`, named `let`, internal `define` — 7,798 B. The loader loads it as `LAYER1.BIN`; the Tetris path uses this overlay |
| `lifter.scm` → `bank-lifter.bin` | Bank-2 lifter at `$4000`: anonymous-`lambda` lifting with captures, closure runtime calls, self-hosted macros — 8,155 B program in a 16,337 B image. Used by the closure/macro probes, not by the Tetris build |
| `bank-queue.{s,bin}`, `bank-lift-prep/finish.{s,bin}` | Pending-form queue and prep/finish services the lifter loads |
| `bank-loader.bin` | Bank-2 loader probe image |
| `build-expander.py`, `build-bank-lifter.py` | Build the two overlay images with the host compiler |
| `build-tetris.sh` | Lower `../tetris-native.scm` and compile it with the stage-1 loader K0 |
| `run-dos25-tetris.sh` | The same build end to end under emulated DOS 2.5 |
| `lowerers/` | Host lowerers feeding K0: `lower-to-s0.py` (the Tetris pipeline) plus data/quasiquote/map, words, and floats passes for the probes |
| `closure_runtime.py`, `lift-closures.py` | Host-side closure lifting for the bank-2 runtime |

## 1. Build the overlays

From the repository root (needs the host compiler: `make` + CHICKEN
`csc` — see the top-level README):

```sh
python3 selfhost/stage2/build-expander.py    # -> expander.bin  (7,798 B)
python3 selfhost/stage2/build-bank-lifter.py # -> bank-lifter.bin (16,337 B image)
```

Each builder compiles its Scheme source with the host compiler
(`atari/build-game`), checks the ≤ 8 KB budget, and fails loudly if
the image would overlap the queue area at `$6000` (lifter) or the
`$A000` limit (expander). Note the order: the expander is needed
already in stage 1 (the loader loads it at startup), so if you
followed the stages in order you built it there; the lifter is
additional and only the probes need it.

## 2. Build Tetris through K0

Prerequisite: the stage-1 loader image from
[`../stage1/README.md`](../stage1/README.md) (the script falls back
to the checked-in seed `../stage1/K0SELF.XEX` if the loader has not
been built yet).

```sh
./selfhost/stage2/build-tetris.sh
# -> atari/tests/tmp/tetris/TETRIS.XEX  (23,993 bytes, $2000-$7DAC)
shasum -a 256 atari/tests/tmp/tetris/TETRIS.XEX
# e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
```

The script lowers `../tetris-native.scm` with
`lowerers/lower-to-s0.py`, compiles it with K0
(`../stage1/self-compile.py`, which serves `expander.bin` as
`LAYER1.BIN`), and checks the code fits below `$8000` (screen
memory). The hash must match the host build — that byte identity is
the stage-2 acceptance check.

## 3. Build under DOS 2.5 (emulator)

```sh
./selfhost/stage2/run-dos25-tetris.sh
```

This copies a DOS 2.5 disk image and writes onto it: the loader as
`AUTORUN.SYS`, `expander.bin` as `LAYER1.BIN`, and the lowered
Tetris source as `IN.S0` (generated with Atari `$9B` line endings —
see [`../stage0/README.md`](../stage0/README.md)). It boots atari800
on that disk, then reads `OUT.XEX` back and compares it byte-for-byte
with the host build; the final POKEY frame must start with `42`
(K0's success marker). Arguments: `[compiler.xex] [source.s0]
[overlay.bin]` — the same script compiles any `.s0` program under
DOS, given those three inputs.

Prerequisite: a DOS 2.5 disk image at `../dos25.atr` (local file,
not in the repo — copy any DOS 2.5-mastered ATR there).

## Regression

From the repository root:

```sh
python3 selfhost/tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX  # 34/34
./selfhost/stage2/build-tetris.sh   # byte-identical Tetris (hash above)
./selfhost/stage2/run-dos25-tetris.sh   # DOS build: POKEY 42, cmp identical
```

The wider probe matrix in `../tests/run-*.py` exercises the lifter
and each lowerer pass; see [`../STATUS.md`](../STATUS.md) for the
full list. Real-130XE boot verification is deferred by user decision
(2026-12-09); the emulator DOS run above is the acceptance evidence.
Current state and limits: [`../STATUS.md`](../STATUS.md).
