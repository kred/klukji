# Building K0 from source

This page builds the on-target compiler and the Tetris executable from the
sources in this repository. It follows the same three stages as the compiler
itself:

| Stage | Source | Builds | Runs on |
| --- | --- | --- | --- |
| 0 | `selfhost/stage0/S0TINY.LST`, `S0BAS.LST` (Atari BASIC) | the tiny hello XEX, `K0BASIC.XEX`, and optionally `K0STAGE0.XEX` from `compiler.s0` | atari800 with BASIC |
| 1 | `selfhost/stage1/compiler.s0` (S0) | `K0M4_LOADER.XEX` from the seed or from `K0STAGE0.XEX` | Python 6502 emulator |
| 2 | `selfhost/stage2/expander.scm`, `lifter.scm` (Scheme) | overlay images; Tetris from `tetris-native.scm` | host compiler for overlays; Python for Tetris |

Stage 0 proves the bootstrap path and can now build the current Stage-1 source
from scratch. Stage 1 builds the final compiler. Stage 2 adds the expander
overlay and uses the final compiler to build Tetris.

## The chain in one view

```text
Stage 0  S0TINY.LST + hello.s0   -> 34-byte hello XEX   first rung
         S0BAS.LST + stage0.s0   -> K0BASIC.XEX        proves the BASIC path
         S0BAS.LST + compiler.s0 -> K0STAGE0.XEX       from-source path
Stage 1  K0SELF.XEX + compiler.s0 + LAYER1.BIN
                                 -> K0M4_LOADER.XEX    the final compiler
         K0STAGE0.XEX + compiler.s0
                                 -> K0M4_LOADER.XEX    same bytes
         K0M4_LOADER.XEX + compiler.s0
                                 -> selfcheck/OUT.XEX  must equal the loader
Stage 2  expander.scm            -> expander.bin       served as LAYER1.BIN
         tetris-native.scm       -> tetris.s0          via lower-to-s0.py
         tetris.s0 + loader      -> TETRIS.XEX         the game
         TETRIS.XEX under DOS    -> OUT.XEX            must equal TETRIS.XEX
```

The loader is the hand-off point: Stage 1 produces it, and Stage 2 (and
`selfhost/compile.py`) consume it. The expander is the other hand-off: it is
built from a Stage 2 source but needed by the Stage 1 loader at startup,
which is why it is checked in.

### Build order when rebuilding everything

The stage numbers are the compiler's bootstrapping order, not the order of
commands. Use this order:

1. **Stage 0** (optional): prove the BASIC path with `S0TINY`, or build the
   current Stage-1 source from scratch with `build-k0-from-basic.py`.
2. **Expander** (Stage 2 source): needed by the loader at startup. Skip if
   you use the checked-in `expander.bin`.
3. **Loader and fixpoint** (Stage 1): build the final compiler and prove it
   reproduces itself.
4. **Tetris and DOS** (Stage 2): use the loader.

If you are not changing `expander.scm`, step 2 is already done by the
checked-in file; `make k0` and `make k0-tetris` are enough. Use the Stage-0
from-source path when you want to verify the bootstrap itself.

## Prerequisites

| Tool | Needed for |
| --- | --- |
| Python 3.10+ | Everything: the build drivers run a 6502 emulator |
| `atari800` | Stage 0 (BASIC) and the DOS 2.5 run |
| CHICKEN Scheme 5+ with `csc`, and `make` | Only rebuilding the overlay images from Scheme source |
| DOS 2.5 disk image and the `atr` tool | Only the automated DOS 2.5 run |

The seed compiler and the overlay images are checked in, so **CHICKEN is
optional**. `make k0` and `make k0-tetris` work with Python alone.

## Fast path: compiler and Tetris

From the repository root:

```sh
make k0
# -> atari/tests/tmp/k0loader/K0M4_LOADER.XEX (18,640 bytes)

make k0-tetris
# -> atari/tests/tmp/tetris/TETRIS.XEX (23,993 bytes)
```

Expected hashes:

```text
K0M4_LOADER.XEX   beb735ad7d75f6ffa0e055712a4fb3c526328c3180d2b3984e820e160ffc7e99
TETRIS.XEX        e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
```

The DOS run below must reproduce the Tetris hash; that byte identity is the
stage-2 acceptance check. The CHICKEN host compiler's Tetris is a different
binary, so its hash is not the comparison here.

## Stage 0: the BASIC bootstrap

Stage 0 has two runnable rungs:

- `S0TINY.LST` compiles one `(poke addr value)` form to a 34-byte XEX. It is
  the smallest end-to-end check.
- `S0BAS.LST` is the grown compiler: tokens, symbols, expressions, control
  flow, procedures, two passes, and the XEX writer.

First the tiny rung:

```sh
python3 selfhost/tests/run-s0-tiny.py
# ok: tiny Stage 0 -> 34-byte hello XEX
```

Then the grown listing compiles K0M1:

```sh
python3 selfhost/stage0/build-stage0.py
```

How the BASIC compiler is put together: [Stage 0 internals](internals/stage0.md).

Expected result:

```text
K0BASIC.XEX: 2376 bytes
k0: XEX sets $0600 = 7 (expect 7)
```

The output is `atari/tests/tmp/k0/K0BASIC.XEX`. This proves that BASIC can
read S0 source, compile it, and write a working XEX.

The BASIC compiler is still tight: 224 symbols, 200-character lines, and a
319-byte code buffer per form. The buffer started at 255 bytes, but the current
Stage-1 source's `compf` form needs more; 255 stops with error 3. The 319-byte
buffer is enough, and it leaves more BASIC memory than a 1 KB buffer.

The current Stage-1 source can be built from Stage 0 from scratch. This is the
reproducibility path, not a historical note:

```sh
python3 selfhost/stage0/build-k0-from-basic.py
```

```text
K0STAGE0.XEX: 19792 bytes 4ae7db69465b4e29
K0M4_LOADER.XEX: 18640 bytes beb735ad7d75f6ff
fixpoint: IDENTICAL beb735ad7d75f6ff
```

The result is a working K0. It is larger than the checked-in 18,044-byte seed
because it comes from the current BASIC compiler rather than the older seed
generation; the byte size is not the contract. It produces the same
18,640-byte loader. The seed remains the fast path.

The S0 regression suite uses the same BASIC compiler:

```sh
python3 selfhost/tests/run-s0-tests.py
# s0-tests: 8/8 passed
```

## Stage 1: the resident compiler

The input is `selfhost/stage1/compiler.s0`, the resident compiler source. You
can start from the checked-in seed `selfhost/stage1/K0SELF.XEX` (18,044 bytes)
or from the from-source `K0STAGE0.XEX` (19,792 bytes). Both compile this
source to the same loader image. The loader then proves the fixpoint below.

To build the from-source image first, run
`python3 selfhost/stage0/build-k0-from-basic.py`; it leaves
`atari/tests/tmp/frombasic/K0STAGE0.XEX` and the loader. The normal fast path
uses the checked-in seed.

### 1. Build the loader compiler

The loader is the resident compiler plus startup code that loads
`D1:LAYER1.BIN` into `$8000` and calls the expander before each form.

```sh
python3 selfhost/stage1/build-k0-loader.py
```

Prerequisite: `selfhost/stage2/expander.bin` must exist. It is checked in;
rebuild it with Stage 2 if you changed `expander.scm`.

Expected result:

```text
marker 42 error 0 ...
wrote atari/tests/tmp/k0loader/K0M4_LOADER.XEX (18640 bytes)
```

### 2. Prove the fixpoint

The loader recompiles its own source. The output must be byte-identical to the
loader image:

```sh
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
```

Expected result: the self-compile ends with
`OK: .../OUT.XEX 18640 bytes`, and `cmp` prints nothing. Identical output is
the self-hosting proof: the source and the compiler in hand agree.

How the resident compiler is put together: [Stage 1 internals](internals/stage1.md).

### 3. Run the loader probes

```sh
python3 selfhost/tests/run-m4-tests.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX
# m4-tests: 34/34 passed
```

The probes compile small S0 programs and check the bytes they write when run.

## Stage 2: overlays and Tetris

### 1. Build the overlays (optional, needs CHICKEN)

The two overlay images are checked in. Rebuild them only if you changed their
Scheme sources.

```sh
python3 selfhost/stage2/build-expander.py
# expander.bin 7798 bytes (origin $8000, limit $A000)

python3 selfhost/stage2/build-bank-lifter.py
# bank-lifter.bin 16337 bytes; program 8155 bytes
```

Both builders compile their Scheme source with the host compiler
(`atari/build-game`, built by `make -C atari build-game`), check the 8 KB
budget, and fail loudly if an image would overlap its limit.

The expander is required by Stage 1: the loader loads it as `LAYER1.BIN` at
startup. The bank-2 lifter is optional and is used by the closure and macro
probes, not by the Tetris build.

### 2. Build Tetris with the final compiler

```sh
./selfhost/stage2/build-tetris.sh
# -> atari/tests/tmp/tetris/TETRIS.XEX (23,993 bytes, $2000-$7DAC)
```

Build the loader first. If it is missing, the script falls back to the
smaller seed compiler and the resulting size and hash are different; the
expected result above is the loader build.

The script:

1. lowers `selfhost/tetris-native.scm` to S0 with
   `selfhost/stage2/lowerers/lower-to-s0.py`;
2. compiles the S0 with the loader K0,
   `selfhost/stage1/self-compile.py`, which serves `expander.bin` as
   `LAYER1.BIN`;
3. checks that the code ends below `$8000`.

Expected final lines:

```text
TETRIS.XEX 23993 bytes, segment $2000-$7DAC
PASS: code fits below $8000
```

Verify the hash:

```sh
shasum -a 256 atari/tests/tmp/tetris/TETRIS.XEX
# e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
```

`selfhost/tetris-native.scm` is already in the host-expanded native shape.
`lower-to-s0.py` performs the final mechanical rewrite; there is no general
host Scheme front end in this pipeline.

How the expander, lifter, and lowerers work:
[Stage 2 internals](internals/stage2.md) and
[host lowerers](internals/lowerers.md).

## DOS 2.5 run

The Tetris build under DOS 2.5 is the end-to-end check: the loader,
expander, and lowered source go onto a DOS disk, and the resulting
`OUT.XEX` must be byte-identical to the PC-side K0 build. The script names the
loader `AUTORUN.SYS` so the emulator compiles without keyboard input; the
interactive disk layout in [Using K0 on an Atari](atari.md#the-disk) uses
`K0.XEX` instead.

Prerequisites:

- a DOS 2.5 disk image at `selfhost/dos25.atr` (not in the repository);
- the `atr` command-line disk tool, set with `ATR=/path/to/atr`.

```sh
ATR=/path/to/atr ./selfhost/stage2/run-dos25.sh
```

Expected result: the final POKEY frame starts with `42`, and:

```text
PASS: DOS-built TETRIS.XEX is byte-identical to the PC-side K0 build
```

The same script accepts a custom source and compiler:

```sh
ATR=/path/to/atr ./selfhost/stage2/run-dos25.sh \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/examples/hello.s0 \
    selfhost/stage2/expander.bin
```

The script writes `OUT.XEX` back to
`atari/tests/tmp/dos25tetris/OUT.XEX`.

## Checked-in binaries

| File | Size | Why it is checked in |
| --- | --- | --- |
| `selfhost/stage1/K0SELF.XEX` | 18,044 B | Fast-path starting tool for the loader build; an older Stage-0 image |
| `selfhost/stage2/expander.bin` | 7,798 B | The loader needs it as `LAYER1.BIN`; avoids a CHICKEN build for every user |
| `selfhost/stage2/bank-lifter.bin` | 16,337 B | Optional closure/macro overlay; avoids a CHICKEN build |
| `selfhost/stage2/bank-*.bin` | small | Bank-2 queue, prep/finish, and loader services used by the probes |

Build outputs go under `atari/tests/tmp/`, which is gitignored. Deleting that
directory is safe; the next build recreates what it needs.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `missing K0SELF` | The seed is not at `selfhost/stage1/K0SELF.XEX` | Restore it, or run `python3 selfhost/stage0/build-k0-from-basic.py` and pass `K0STAGE0.XEX` to the loader build |
| `missing expander.bin` | The overlay is not checked in or was deleted | `python3 selfhost/stage2/build-expander.py` (needs CHICKEN) |
| `csc: command not found` | Rebuilding an overlay | Install CHICKEN or use the checked-in `.bin` |
| `atari800: command not found` | Stage 0 or the DOS run | Install atari800; the loader and Tetris builds do not need it |
| `cmp` reports a difference | Source and compiler disagree; or a different compiler image | Re-run the loader build and the fixpoint from a clean `atari/tests/tmp/` |
| Tetris hash differs | Different compiler, overlay, or lowerer output | Rebuild the loader; rebuild `expander.bin`; check `git status` |
| `missing atr tool` | DOS run without `ATR` | Set `ATR=/path/to/atr` |
| `missing selfhost/dos25.atr` | DOS image not present | Copy a DOS 2.5-mastered ATR there |

## Where next

- Use the compiler and write programs: [Using K0 on an Atari](atari.md).
- Language and limits: [K0 Reference](../reference/k0.md).
- Internals overview: [Inside K0](internals.md), then the stage deep dives.
- Verification matrix: [Testing K0](testing.md).
