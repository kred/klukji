# Self-hosting compiler (K0)

K0 is a small Scheme-subset compiler that runs on the 130XE (validated
here with the atari800 emulator). It compiles itself byte-identically,
and it builds the full Tetris game byte-identically to the host
compiler. This page takes you through the three stages in order and
ends with how to compile your own program with the finished compiler.

## The whole story in one picture

```text
Stage 0  S0BAS.LST (Atari BASIC)
           compiles small S0 programs        -> K0BASIC.XEX (bootstrap proof)

         compiler.s0 (the resident compiler source, written in S0)
           compiled by the checked-in seed   -> K0M4_LOADER.XEX
           K0SELF.XEX, with the expander       (the final on-target
           overlay loaded from LAYER1.BIN       compiler used below)

Stage 2  expander.scm (host-compiled Scheme)  -> expander.bin, served to
                                                  K0 as D1:LAYER1.BIN
         your Scheme source (native form, e.g. tetris-native.scm)
           lower-to-s0.py                     -> your-program.s0
           K0M4_LOADER.XEX                    -> OUT.XEX (your program)
```

Read the stages as one chain: each stage's output is the next stage's
starting tool. The three stage pages follow the same order:
[`stage0/`](stage0/) → [`stage1/`](stage1/) → [`stage2/`](stage2/).

One naming note, because every K0 program uses it: a K0 compiler
always reads its source as `D1:IN.S0` and writes `D1:OUT.XEX`. On the
emulator the Python harness (`stage1/runk0lib.py`) maps those names
to files for you; under DOS 2.5 they are real files on the disk (see
"On DOS 2.5" below). When a build finishes, K0 pokes `42` into
address `53760` (`$D200`) — that is the success marker every script
here checks.

## Build everything, in order

Run from the repository root. You need Python 3 and `atari800` on
`PATH`. Rebuilding the overlays in step 2 also needs the host
compiler (`make` + CHICKEN Scheme `csc`, see the top-level README);
the overlay binaries are checked in, so steps 3–5 work without it.

### 1. Stage 0 — the BASIC bootstrap works

```sh
python3 selfhost/stage0/build-stage0.py
# -> atari/tests/tmp/k0/K0BASIC.XEX (2,376 bytes)
```

`S0BAS.LST` is a compiler written in Atari BASIC. This step compiles
`stage0/stage0.s0` with it, proving the bootstrap path end to end:
BASIC reads an S0 source file and writes a runnable XEX. Details and
the real-machine version: [`stage0/README.md`](stage0/README.md).

### 2. Build the expander overlay (needed by stage 1)

```sh
python3 selfhost/stage2/build-expander.py
# -> selfhost/stage2/expander.bin (7,798 bytes)
```

The stage-1 loader loads this overlay (`D1:LAYER1.BIN`) at startup
and calls it before each source form; it adds `when`/`unless`/
`cond`/`case`, `let*`/`letrec`, named `let`, and multi-form `begin`.
It is compiled by the host compiler, not by K0 — that is why it is
built before stage 1 even though it belongs to stage 2.

### 3. Stage 1 — build the final compiler (`K0M4_LOADER.XEX`)

```sh
python3 selfhost/stage1/build-k0-loader.py
# -> atari/tests/tmp/k0loader/K0M4_LOADER.XEX (18,640 bytes)
#    sha256 beb735ad7d75f6ffa0e055712a4fb3c526328c3180d2b3984e820e160ffc7e99
```

The checked-in seed [`stage1/K0SELF.XEX`](stage1/K0SELF.XEX)
(18,044 bytes) compiles [`stage1/compiler.s0`](stage1/compiler.s0) —
the resident compiler source — with the expander overlay present.
The result is the loader compiler: the same resident compiler, plus
startup code that loads `LAYER1.BIN`. From here on, this loader image
is "the final K0 compiler". Provenance: the seed is the verified
stage-0-lineage build of the same `compiler.s0` (see
[`HISTORY.md`](HISTORY.md)); the BASIC compiler that started the
lineage is too limited for today's full compiler source, so the seed
is checked in and step 4 proves it still matches the source.

### 4. Prove the compiler reproduces itself

```sh
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
# cmp prints nothing: byte-identical
```

The loader recompiles its own source. Identical output means the
source and the compiler in hand agree — the fixpoint that makes K0
self-hosting rather than just host-built. Regression probes:
[`stage1/README.md`](stage1/README.md).

### 5. Stage 2 — build Tetris through K0

```sh
./selfhost/stage2/build-tetris.sh
# -> atari/tests/tmp/tetris/TETRIS.XEX (23,993 bytes, $2000-$7DAC)
shasum -a 256 atari/tests/tmp/tetris/TETRIS.XEX
# e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
```

The script lowers [`tetris-native.scm`](tetris-native.scm) to S0 with
`stage2/lowerers/lower-to-s0.py`, then compiles the result with the
loader from step 3. Same hash as the host build: that is the parity
check. Overlay details, the bank-2 lifter, and the DOS 2.5 run:
[`stage2/README.md`](stage2/README.md).

## Use the final compiler on your own program

You now have the final compiler at
`atari/tests/tmp/k0loader/K0M4_LOADER.XEX`. It understands S0 (see
[`stage0/S0.md`](stage0/S0.md)) plus the expander forms from step 2.
The full accepted subset and its limits are in
[`../docs/reference/language.md`](../docs/reference/language.md)
("Self-hosted K0 subset") and [`STATUS.md`](STATUS.md).

### If your program is already `.s0`

On the emulator, one command compiles it:

```sh
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    path/to/your-program.s0 atari/tests/tmp/myprog
# -> atari/tests/tmp/myprog/OUT.XEX ; success line prints "OK: ..."
```

The harness converts your file to Atari `$9B` line endings as
`IN.S0`, serves `stage2/expander.bin` as `D1:LAYER1.BIN`, and
collects `OUT.XEX`. Try it on the checked-in showcase, which draws a
border and the word SCHEME using the overlay's `when`:

```sh
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/tests/showcase/screen.s0 atari/tests/tmp/showcase
atari800 -xl -nobasic atari/tests/tmp/showcase/OUT.XEX
```

### If your program is Scheme

Write it in the host compiler's native, expanded form — the checked-in
[`tetris-native.scm`](tetris-native.scm) is the example shape — then
lower and compile exactly as `build-tetris.sh` does:

```sh
python3 selfhost/stage2/lowerers/lower-to-s0.py \
    path/to/your-program.native.scm atari/tests/tmp/myprog/your-program.s0
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    atari/tests/tmp/myprog/your-program.s0 atari/tests/tmp/myprog
# -> atari/tests/tmp/myprog/OUT.XEX
```

### On DOS 2.5 (emulator or real 130XE)

Put three files on the DOS disk in drive `D1:`:

- `AUTORUN.SYS` — the loader image `K0M4_LOADER.XEX`
- `LAYER1.BIN` — `stage2/expander.bin`
- `IN.S0` — your `.s0` source, with Atari `$9B` line endings

Boot the disk. K0 compiles `IN.S0` and writes `OUT.XEX` on the same
disk. [`stage2/run-dos25-tetris.sh`](stage2/run-dos25-tetris.sh)
automates this layout for Tetris; its arguments are
`[compiler.xex] [source.s0] [overlay.bin]`, so it doubles as the
template for your own DOS build. It needs a local DOS 2.5 disk image
at `selfhost/dos25.atr` (not in the repo).

## Layout and limits

| Path | What |
| --- | --- |
| `stage0/` | BASIC bootstrap: `S0BAS.LST`, smoke-test source `stage0.s0`, S0 reference (`S0.md`) |
| `stage1/` | Resident compiler `compiler.s0`, checked-in seed `K0SELF.XEX`, loader builder, `self-compile.py`, harness `runk0lib.py` |
| `stage2/` | Overlays (`expander.*`, `lifter.scm`, `bank-*`), image builders, `build-tetris.sh`, DOS runner, `lowerers/` |
| `tests/` | Emulator probes (`run-*.py` plus probe sources) |
| `tetris-native.scm` | Game source lowered by `stage2/lowerers/lower-to-s0.py` for the K0 build |
| `STATUS.md` | Current sizes, regression commands, subset limits |
| `HISTORY.md`, `HISTORY-STAGE2B.md` | Archived development logs |
| `SELFHOST-PLAN.md` | Plan and acceptance criteria |

Budgets: resident compiler ≤ 32 KB + 8 KB tables; ≤ 8 KB per overlay
(expander 7,798 B; bank-2 lifter 8,155 B program). Real-130XE boot
verification is deferred by user decision (2026-12-09); the emulator
results above are the acceptance evidence for now.
