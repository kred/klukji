# K0 native compiler

K0 is a Scheme-subset compiler that runs on the 130XE itself (here:
atari800 with 128 KB and a DOS 2.5 ATR). It compiles itself
byte-identically and builds the full Tetris game byte-identically to
the host compiler. Higher-level syntax is added by two Scheme overlays
under a strict budget: resident ≤ 32 KB + 8 KB tables, ≤ 8 KB per
overlay.

Start with [`STATUS.md`](STATUS.md) for the current state and the
regression commands, and [`../../docs/reference/language.md`](../../docs/reference/language.md)
("Self-hosted K0 subset") for the supported language. The
layer-by-layer record is [`HISTORY.md`](HISTORY.md); the plan is
[`../SELFHOST-PLAN.md`](../SELFHOST-PLAN.md).

## Tree

| Path | What |
| --- | --- |
| `compiler.s0` | Resident K0 compiler source (loader image, 18,640 B) |
| `stage0.s0` / `build-stage0.py` | Bootstrap source and its BASIC-stage build |
| `history/k0m2.s0` | Milestone-2 compiler source, archived |
| `expander.scm` / `expander.bin` | `$8000` overlay: `when`/`unless`/`cond`/`case`, `let*`/`letrec`, named `let`, internal `define` (7,798 B) |
| `lifter.scm` / `bank-lifter.bin` | Bank-2 lifter at `$4000`: lambda lifting with captures, closure runtime, self-hosted macros with hygiene (8,155 B program) |
| `bank-queue.{s,bin}`, `bank-lift-prep/finish.{s,bin}` | Pending-form queue module and its prep/finish services |
| `bank-loader.bin` | Bank-2 loader probe image |
| `build-expander.py`, `build-bank-lifter.py`, `build-k0-loader.py` | Image builders for the overlays and the loader |
| `build-tetris.sh` | Build `TETRIS.XEX` through K0 (23,993 B, `e7f0c933…`) |
| `run-dos25-tetris.sh` | End-to-end DOS 2.5 build (needs local `../dos25.atr`) |
| `self-compile.py`, `runk0lib.py` | Compile-with-K0 driver and the shared emulator/CIO harness |
| `closure_runtime.py`, `lift-closures.py` | Host-side closure lifting helpers for the bank-2 runtime |
| `lowerers/` | Host-side source lowerers feeding K0 (`lower-to-s0.py` pipeline: words, data, quasiquote, map/macros, floats) |
| `tests/` | Emulator probes: `run-*.py` drivers plus probe sources (`stage*.scm`/`.s0`, `m4-*.s0`, `s0-tests/`, `showcase/`) |
| `S0.md` | Stage-0 (S0) subset reference |
| `HISTORY.md`, `HISTORY-STAGE2B.md` | Archived development logs |

## Quick check

```sh
python3 selfhost/native/tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX
./selfhost/native/build-tetris.sh
for t in selfhost/native/tests/run-*.py; do python3 "$t" || break; done
```

See [`STATUS.md`](STATUS.md) for the full regression list, build
hashes, and subset limits.
