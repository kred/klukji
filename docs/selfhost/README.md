# K0: the compiler that runs on the Atari

K0 is a small Scheme-subset compiler that runs on an Atari 130XE under
DOS 2.5. It compiles itself byte-identically and builds the full Tetris game;
the PC-side K0 and DOS 2.5 builds are the same 23,993-byte binary load
file. The CHICKEN host compiler has its own 20,141-byte Tetris: same game,
different binary.
The seed compiler, the overlay, and the build scripts are checked in,
so you can compile a program without building CHICKEN Scheme or the host
compiler.

## Two ways to use K0

| You want | Start with | Needs |
| --- | --- | --- |
| Compile a program and run it now | [Compile on your PC](atari.md#compile-on-your-pc) | Python 3, `atari800` for running |
| Compile on the Atari itself | [Compile under DOS 2.5](atari.md#compile-on-the-atari-itself-dos-25) | 130XE or emulator, DOS 2.5 disk, a way to copy three files |
| Build the compiler from source | [Build K0](build.md) | Python 3; CHICKEN only to rebuild the overlays |
| Understand the language | [K0 Reference](../reference/k0.md) | — |
| Understand the implementation | [How K0 works](internals.md) | — |
| Verify a change | [Testing K0](testing.md) | Python 3, `atari800` |

## How the pieces fit

Stage 0 is the BASIC bootstrap: a full S0 compiler with a block map, an
opcode reference, DATA tables, and comments. It can build the current Stage-1
source from scratch, or you can use the checked-in seed as a fast path.

Stage 1 is the resident compiler. Its rungs are a fixed poke parser, a
tokens/symbols/expressions/control-flow snapshot, and the full loader compiler.
The loader loads `LAYER1.BIN` — the `$8000` expander built from a Stage 2
source — and that pair compiles programs.

Stage 2 adds language features in overlay layers and host passes. It also
builds Tetris. `selfhost/compile.py` drives the loader and expander for you;
the full sequence is in [Build K0](build.md#the-chain-in-one-view).

## Read the internals

The overview is [Inside K0](internals.md). If the stage code looks finished
rather than grown, start with its
[root-cause section](internals.md#root-cause-why-the-stages-used-to-look-finished);
the rungs and the buffer story explain why. Each stage then has a deep dive with
source maps, data structures, worked traces, and the design lessons:

| Stage | Page | What you will see |
| --- | --- | --- |
| 0 | [A compiler in Atari BASIC](internals/stage0.md) | block map, DATA tables, opcode reference, the 255-byte wall, tokenizer, hash symbols, two passes, fixups, hello binary load file |
| 1 | [K0 in S0](internals/stage1.md) | three rungs, token tables, symbol table, staged calls, entry layout, fixpoint |
| 2 | [Expander and lifter](internals/stage2.md) | token rewriting, bank switching, closure lifting, macros |
| host | [Host lowerers](internals/lowerers.md) | data, quasiquote, map, words, floats |

## Five-minute try

From the repository root:

```sh
python3 selfhost/compile.py selfhost/examples/hello.s0
# hello.com: 54 bytes ($2000-$2029)
# OK: compiled with K0 (success marker 42)

atari800 -xl -nobasic -run selfhost/examples/hello.com
```

The emulator shows `HELLO` in the top-left corner. `compile.py` runs the
on-target compiler in a Python 6502 emulator with DOS file calls, so the
compiler is really K0 — it is just running on your PC instead of an Atari.
The first run builds the loader image if it is missing; later runs start
immediately.

[`selfhost/examples/overlay.s0`](../../selfhost/examples/overlay.s0) uses
`let` and `when`, which the `$8000` overlay expands. It builds a 90-byte binary load file
that shows `HI`.

## What is here

| Path | What it is |
| --- | --- |
| [`selfhost/README.md`](../../selfhost/README.md) | Source-tree map and quick commands |
| [`selfhost/stage0/`](../../selfhost/stage0/) | Atari BASIC bootstrap: `S0BAS.LST`, K0M1, and the from-source driver |
| [`selfhost/stage1/`](../../selfhost/stage1/) | Resident compiler `compiler.s0`, checked-in seed `K0SELF.COM`, loader build, self-compile driver |
| [`selfhost/stage2/`](../../selfhost/stage2/) | `$8000` expander, bank-2 lifter, overlay builders, Tetris build, DOS runner, host lowerers |
| [`selfhost/tests/`](../../selfhost/tests/) | Emulator probes and their source files |
| [`selfhost/compile.py`](../../selfhost/compile.py) | Compile an S0 program with the on-target compiler |
| [`selfhost/examples/`](../../selfhost/examples/) | Two small programs to compile and run |
| [`selfhost/tetris-native.scm`](../../selfhost/tetris-native.scm) | The game source the K0 Tetris build consumes |
| [`selfhost/STATUS.md`](../../selfhost/STATUS.md) | Current sizes, regression commands, limits |
| [`selfhost/SELFHOST-PLAN.md`](../../selfhost/SELFHOST-PLAN.md) | Plan and acceptance criteria |
| [`selfhost/HISTORY.md`](../../selfhost/HISTORY.md), [`HISTORY-STAGE2B.md`](../../selfhost/HISTORY-STAGE2B.md) | The development record |

## What is verified today

All of these run in this repository; exact commands and outputs are in
[Testing K0](testing.md).

```text
Stage-0 -> K0             K0STAGE0 19,792 bytes -> loader 20,478 bytes
K0 loader compiler       20,478 bytes  sha256 9e812e56…  self-compiles byte-identically
Tetris through K0        23,993 bytes  sha256 188bebd6…  same as K0's PC-side and DOS builds
Loader probes            34/34
Stage-0 S0 probes        8/8
Full probe matrix        55/55 scripts, full run (2026-12-12)
Seed compiler            19,792 bytes  sha256 a38ff35b…  fast path
$8000 expander           7,798 bytes   sha256 b62ab75e…  checked in
Bank-2 lifter            8,155-byte program, 16,337-byte image
```

The 130XE hardware is emulated with atari800. Real-hardware boot verification
is deferred by user decision (2026-12-09); the emulator and DOS 2.5 results
are the acceptance evidence for now.

## Vocabulary

- **COM / XEX** — the Atari binary load format. K0 and DOS use the `.COM`
  convention; the host compiler's PC-side examples use the emulator name
  `.XEX`. The bytes are identical.
- **S0** — the small Scheme subset the BASIC compiler accepts and K0 is
  written in. The reference is the [K0 Reference](../reference/k0.md).
- **K0SELF** — the fast-path seed compiler, `selfhost/stage1/K0SELF.COM`
  (19,792 bytes). It is a Stage-0 image patched to emit `$9C00` parameter
  slots and builds the current loader. The older from-source Stage-0 path is
  legacy.
- **K0STAGE0** — the compiler built from source by the current BASIC compiler,
  `atari/tests/tmp/frombasic/K0STAGE0.COM`.
- **Loader K0** — the final on-target compiler, built from the seed or
  K0STAGE0; it loads `LAYER1.BIN` (the expander) at startup.
  `selfhost/stage1/build-k0-loader.py` builds it.
- **Layer 1 / `LAYER1.BIN`** — the `$8000` expander overlay,
  `selfhost/stage2/expander.bin`.
- **Layer 2 / `LAYER2.BIN`** — the optional bank-2 lifter,
  `selfhost/stage2/bank-lifter.bin`, used by closure and macro probes.
