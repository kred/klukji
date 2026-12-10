# Stage 1: the resident compiler

You arrive here from [`../stage0/README.md`](../stage0/README.md):
the BASIC bootstrap proved that S0 source becomes a working XEX.
Stage 1 builds the real thing — a compiler that runs on the 130XE
itself. Its source is [`compiler.s0`](compiler.s0), written in the
S0 subset ([`../stage0/S0.md`](../stage0/S0.md)). By the end of this
page you will have the final K0 compiler image,
`K0M4_LOADER.XEX`, and proof that it reproduces itself. Stage 2 then
uses it to build Tetris and your own programs.

| File | What |
| --- | --- |
| `compiler.s0` | Resident compiler source — the stage-1 compiler |
| `K0SELF.XEX` | Checked-in seed compiler (18,044 B, sha256 `d89720a5…`): the verified stage-0-lineage build of `compiler.s0`. This is your starting tool |
| `build-k0-loader.py` | The stage-1 build: seed compiles `compiler.s0` → loader image |
| `self-compile.py` | Run any K0 image on a `.s0` source; also the generic "compile my program" command |
| `runk0lib.py` | Emulator harness shared by the builds and probes: maps `IN.S0`/`OUT.XEX`, serves `LAYER1.BIN` |
| `empty.scm` | Empty Scheme form used as a padding input by the overlay builders |
| `history/k0m2.s0` | Archived milestone-2 source |

## Before you start: the expander overlay

One prerequisite comes from stage 2, because the loader loads it at
startup. Build it first (host compiler; details in
[`../stage2/README.md`](../stage2/README.md)):

```sh
python3 selfhost/stage2/build-expander.py
# -> selfhost/stage2/expander.bin (7,798 bytes; also checked in)
```

The harness (`runk0lib.py`) serves this file to K0 as
`D1:LAYER1.BIN`. Without it the loader build below fails.

## Build the loader compiler

From the repository root:

```sh
python3 selfhost/stage1/build-k0-loader.py
# -> atari/tests/tmp/k0loader/K0M4_LOADER.XEX (18,640 bytes)
#    sha256 beb735ad7d75f6ffa0e055712a4fb3c526328c3180d2b3984e820e160ffc7e99
```

What happens: the seed `K0SELF.XEX` reads `compiler.s0` (as
`IN.S0`, with Atari `$9B` line endings), with the expander overlay
present, and writes the loader image. The loader is the resident
compiler plus startup code that loads `LAYER1.BIN` into `$8000` and
calls it before each form — that overlay is what gives K0 its
`when`/`cond`/`let*`/named-`let` forms. Optional arguments:
`build-k0-loader.py [seed.xex] [output.xex]`.

## Prove it reproduces itself

```sh
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
# cmp prints nothing
```

The loader recompiles its own source byte-identically. That
fixpoint is the stage-1 acceptance test: from now on K0 maintains
itself, and this image is the final compiler stage 2 uses.

## On DOS 2.5

The loader expects the same disk layout as every K0 program: boot
image `AUTORUN.SYS` (the loader), `LAYER1.BIN` (the expander), and
source as `IN.S0` with `$9B` endings; the result is `OUT.XEX`.
[`../stage2/run-dos25-tetris.sh`](../stage2/run-dos25-tetris.sh)
builds exactly that layout on an emulator DOS disk (arguments:
`[compiler.xex] [source.s0] [overlay.bin]`). See "On DOS 2.5" in
[`../README.md`](../README.md) for the three files.

## Regression

From the repository root:

```sh
python3 selfhost/tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX  # 34/34
python3 selfhost/tests/run-s0-tests.py                                          # 8/8 (stage 0)
```

Current state, sizes, and subset limits: [`../STATUS.md`](../STATUS.md).
Next: [`../stage2/README.md`](../stage2/README.md) — overlays, the
Tetris build, and compiling your own programs.
