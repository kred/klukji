# Self-hosting compiler (K0)

K0 is a Scheme-subset compiler that bootstraps itself on the 130XE
(emulated here with atari800 + DOS 2.5) in three stages. It compiles
itself byte-identically and builds the full Tetris game
byte-identically to the host compiler.

| Stage | Directory | What | Build |
| --- | --- | --- | --- |
| 0 | [`stage0/`](stage0/) | BASIC interpreter `S0BAS.LST` compiles `stage0.s0` | `python3 selfhost/stage0/build-stage0.py` → `K0BASIC.XEX` (2,376 B) |
| 1 | [`stage1/`](stage1/) | Resident compiler `compiler.s0`; self-compiles to a fixpoint, loader image for stage 2 | `python3 selfhost/stage1/self-compile.py …` (see [`STATUS.md`](STATUS.md)) |
| 2 | [`stage2/`](stage2/) | Scheme overlays — expander at `$8000`, bank-2 lifter at `$4000` — plus host lowerers; builds Tetris | `./selfhost/stage2/build-tetris.sh` → 23,993 B (`e7f0c933…`) |

## Build it

```sh
python3 selfhost/stage0/build-stage0.py        # stage 0 -> K0BASIC.XEX
./selfhost/stage2/build-tetris.sh              # stage 2 -> TETRIS.XEX (23,993 B)
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
./selfhost/stage2/run-dos25-tetris.sh          # DOS 2.5 end-to-end (needs local dos25.atr)
```

Tetris must hash to `e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2`
and the self-compile `cmp` must be silent (fixpoint).

## Layout

| Path | What |
| --- | --- |
| `stage0/` | BASIC bootstrap: interpreter listing, bootstrap source, S0 reference (`S0.md`) |
| `stage1/` | Resident compiler `compiler.s0`, self-compile driver, loader builder, shared harness `runk0lib.py` |
| `stage2/` | Overlays (`expander.*`, `lifter.scm`, `bank-*` images), image builders, `build-tetris.sh`, DOS runner, `lowerers/` (host lowerers feeding K0) |
| `tests/` | Emulator probes: `run-*.py` drivers plus probe sources (`stage*.scm`/`.s0`, `m4-*.s0`, `s0-tests/`, `showcase/`) |
| `tetris-native.scm` | Game source lowered by `stage2/lowerers/lower-to-s0.py` for the K0 build |
| `STATUS.md` | Current state: component sizes, regression commands, limits |
| `HISTORY.md`, `HISTORY-STAGE2B.md` | Archived layer-by-layer development logs |
| `SELFHOST-PLAN.md` | Plan, acceptance criteria, and stage notes |

Budgets: resident ≤ 32 KB + 8 KB tables; ≤ 8 KB per overlay
(expander 7,798 B, lifter 8,155 B program). The language subset is
documented in [`../docs/reference/language.md`](../docs/reference/language.md)
("Self-hosted K0 subset"). Real-130XE boot verification is deferred by
user decision (2026-12-09) — emulator results above are the acceptance
evidence for now.
