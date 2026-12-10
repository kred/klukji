# K0 native compiler — current state

K0 is the resident Scheme-subset compiler that runs on the 130XE
(emulated here with atari800 + DOS 2.5). It compiles itself
byte-identically and builds Tetris byte-identically to the host
compiler. This file is the short current-state summary; the
layer-by-layer development record is in [`HISTORY.md`](HISTORY.md) and
[`HISTORY-STAGE2B.md`](HISTORY-STAGE2B.md), and the language subset is
documented in [`../docs/reference/language.md`](../docs/reference/language.md)
("Self-hosted K0 subset"). How the stages fit together and how to compile
your own program: [`README.md`](README.md).

## Components

| Component | Source | Image | Notes |
| --- | --- | --- | --- |
| Resident compiler | `compiler.s0` | 18,640 B (`beb735ad…`) | Stage-0 S0 subset; self-compile is a fixpoint |
| Seed compiler | `compiler.s0` (stage-0 lineage) | `stage1/K0SELF.XEX` 18,044 B (`d89720a5…`), checked in | Starting tool for the loader build; see `stage1/README.md` |
| Overlay expander at `$8000` | `expander.scm` | `expander.bin` 7,798 B (394 free) | `when`/`unless`/`cond`/`case`, `let*`/`letrec`, named `let` incl. the additive accumulator pattern, internal `define` |
| Bank-2 lifter at `$4000` | `lifter.scm` | `bank-lifter.bin` 8,155 B program (37 free), 16,337 B image | Lambda lifting with captures, closure runtime (`call1`–`call4`), self-hosted `define-macro` with bound-name renaming and free-identifier aliasing |
| Tetris built by K0 | `../tetris-native.scm` via `build-tetris.sh` | 23,993 B (`e7f0c933…`), `$2000-$7DAC` | Byte-identical to host and DOS builds |

Budgets: resident ≤ 32 KB + 8 KB tables; ≤ 8 KB per overlay layer.

## Regression

All of these must pass:

```sh
python3 selfhost/stage2/build-expander.py   # LAYER1.BIN for the loader build
python3 selfhost/stage1/build-k0-loader.py  # seed K0SELF.XEX -> K0M4_LOADER.XEX
python3 selfhost/tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX  # 34/34
python3 selfhost/stage1/self-compile.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck && \
  cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
for t in selfhost/tests/run-*.py; do python3 "$t" || break; done  # probe matrix (~60 probes)
./selfhost/stage2/build-tetris.sh   # then compare sha256 to e7f0c933…
cd atari && make test               # 52/52 semantic tests
./selfhost/stage2/run-dos25-tetris.sh  # needs local selfhost/dos25.atr; POKEY frame 42
```

## Limits (subset quirks)

- 224 symbols; 255-token forms; 200-character source lines; 8-character
  symbol names (`define-macro` tokenizes as `define-m`).
- `define` initializers must be literal; 3-argument `+` miscompiles;
  expression-position `if` returns the condition operand.
- Inline `begin` is invalid as a call argument; closures must be
  created as body statements.
- Free macro identifiers are aliased at macro-store time, so define a
  referenced global/procedure before the macro that uses it.

## Open item

Real-130XE boot/photo verification is deferred by user decision
(2026-12-09); emulator validation is accepted for now. See
[SELFHOST-PLAN.md](SELFHOST-PLAN.md) acceptance item 3.
