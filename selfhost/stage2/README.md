# Stage 2: overlays, Tetris, and the DOS run

Stage 1's resident compiler is deliberately small. Stage 2 adds the rest of
the language around it as overlays, each under 8 KB, and uses the final
compiler to build Tetris. It also holds the host lowerers that prepare
higher-level sources for K0.

| File | What |
| --- | --- |
| `expander.scm` → `expander.bin` | `$8000` overlay: `when`, `unless`, `cond`, `case`, multi-form `begin`, `let`/`let*`/`letrec`, named `let`, internal `define` — 7,798 bytes |
| `lifter.scm` → `bank-lifter.bin` | Bank-2 lifter at `$4000`: anonymous `lambda`, closures, self-hosted macros — 8,155-byte program, 16,337-byte image |
| `bank-queue.{s,bin}`, `bank-lift-prep/finish.{s,bin}` | Pending-form queue and prep/finish services used by the lifter |
| `build-expander.py`, `build-bank-lifter.py` | Build the overlays with the host compiler |
| `build-tetris.sh` | Lower `../tetris-native.scm` and compile it with the loader K0 |
| `build-app.sh` | Lower and compile Scribe, Scribe v2, Abacus, or Easel with the loader K0 |
| `link-data.py` | Append an app’s read-only data segments to a K0 binary load file |
| `run-dos25.sh` | Compile an S0 source under emulated DOS 2.5 (Tetris by default) |
| `lowerers/` | Host passes: `lower-to-s0.py` (Tetris), `lower-app.py` (apps), plus data, quasiquote, map, words, floats |

## Build the overlays (optional, needs CHICKEN)

The images are checked in. Rebuild them only if you changed the Scheme
sources:

```sh
python3 selfhost/stage2/build-expander.py     # -> expander.bin (7,798 B)
python3 selfhost/stage2/build-bank-lifter.py  # -> bank-lifter.bin (16,337 B)
```

The expander is required by Stage 1: the loader loads it as `LAYER1.BIN` at
startup. The bank-2 lifter is used by the closure and macro probes, not by
the Tetris build.

## Build Tetris

Prerequisite: the loader from [`../stage1/README.md`](../stage1/README.md).
The script falls back to the checked-in seed if the loader is missing.

```sh
./selfhost/stage2/build-tetris.sh
# -> atari/tests/tmp/tetris/TETRIS.COM (23,993 bytes, $2000-$7DAC)
```

Expected hash:
`156ab799f4f1f0b9216bd0492220a9b8c4412b8954d8f92d61c59ad55baa2b4f`.

The script lowers `../tetris-native.scm` with `lowerers/lower-to-s0.py`,
compiles the S0 with `../stage1/self-compile.py` (which serves `expander.bin`
as `LAYER1.BIN`), and checks that the code ends below `$8000`.

## DOS 2.5

Prerequisites: `selfhost/dos25.atr` and the `atr` tool.

```sh
ATR=/path/to/atr ./selfhost/stage2/run-dos25.sh
```

It writes the loader as `AUTORUN.SYS`, the expander as `LAYER1.BIN`, and the
lowered source as `IN.S0`; boots atari800; reads `OUT.COM` back; and checks
the POKEY success marker. The final `cmp` must be silent.

The script takes `[compiler.com] [source.s0] [overlay.bin]`, so it also
compiles a custom program. The default source is the lowered Tetris. It uses
`AUTORUN.SYS` so the emulator compiles without keystrokes; the interactive
disk layout uses `K0.COM` instead (see
[Using K0 on an Atari](../../docs/selfhost/atari.md#the-disk)).

Next: [Using K0 on an Atari](../../docs/selfhost/atari.md). The full build
guide is [Build K0](../../docs/selfhost/build.md); the language is the
[K0 Reference](../../docs/reference/k0.md); the implementation tour is
[Stage 2 internals](../../docs/selfhost/internals/stage2.md).
