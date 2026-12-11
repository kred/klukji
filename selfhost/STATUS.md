# K0 current state

K0 is the Scheme-subset compiler that runs on the Atari 130XE under DOS 2.5.
It compiles itself byte-identically and builds the full Tetris game; the
PC-side K0 and DOS 2.5 builds are the same 23,993-byte XEX. This page is the
short current-state
summary; start with [the K0 documentation](../docs/selfhost/README.md) if you
want to use or build it. The language is in the
[K0 Reference](../docs/reference/k0.md); the layer-by-layer record is in
[HISTORY.md](HISTORY.md) and [HISTORY-STAGE2B.md](HISTORY-STAGE2B.md).

## Components

| Component | Source | Image | Notes |
| --- | --- | --- | --- |
| Stage-0 tiny rung | `stage0/S0TINY.LST` | 34-byte hello XEX | One `(poke addr value)` form; byte-identical to K0 |
| Stage-0 compiler | `stage0/S0BAS.LST` | `K0BASIC.XEX` 2,376 B | Builds K0M1; from-source path builds K0 |
| From-source K0 | `stage1/compiler.s0` via Stage 0 | `K0STAGE0.XEX` 19,792 B (`4ae7db69…`) | Reproducible BASIC -> K0 path |
| Seed compiler | `stage1/compiler.s0` (older Stage-0 build) | `stage1/K0SELF.XEX` 18,044 B (`d89720a5…`) | Fast path; same loader output |
| Resident compiler | `stage1/compiler.s0` | loader `K0M4_LOADER.XEX` 18,640 B (`beb735ad…`) | Built by the seed or K0STAGE0; self-compile is a fixpoint |
| `$8000` expander | `stage2/expander.scm` | `expander.bin` 7,798 B (`b62ab75e…`, 394 free) | `when`/`unless`/`cond`/`case`, `let*`/`letrec`, named `let`, internal `define` |
| Bank-2 lifter | `stage2/lifter.scm` | `bank-lifter.bin` 8,155-B program in a 16,337-B image (37 free) | Lambda lifting with captures, closure runtime, self-hosted `define-macro` |
| Tetris built by K0 | `tetris-native.scm` via `stage2/build-tetris.sh` | 23,993 B (`e7f0c933…`), `$2000-$7DAC` | Byte-identical to the PC-side K0 and DOS builds |

Budgets: resident ≤ 32 KB + 8 KB tables; ≤ 8 KB per overlay layer.

## Regression

Build the loader first; most probes use it:

```sh
python3 selfhost/tests/run-s0-tiny.py                                           # first BASIC rung
python3 selfhost/stage0/build-stage0.py                                          # stage 0 bootstrap
python3 selfhost/stage0/build-k0-from-basic.py                                  # BASIC -> K0 -> fixpoint
python3 selfhost/stage1/build-k0-loader.py
python3 selfhost/tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX  # 34/34
python3 selfhost/tests/run-s0-tests.py                                          # 8/8 (stage 0)
python3 selfhost/stage1/self-compile.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck && \
  cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
for t in selfhost/tests/run-*.py; do python3 "$t" || exit 1; done              # 56 scripts
./selfhost/stage2/build-tetris.sh                                                # then check e7f0c933…
./selfhost/stage2/run-dos25.sh                                            # needs local dos25.atr; POKEY 42
```

The full probe list and what each group proves are in
[Testing K0](../docs/selfhost/testing.md). The build steps and expected
outputs are in [Build K0](../docs/selfhost/build.md).

## Limits

- 224 symbols; 8-character names; 200-character source lines.
- One top-level form per line; 255 tokens and 1 KB of code per form.
- Byte values only; no heap, strings, vectors, characters, or floats in the
  resident core.
- No `peek`, `screen!`, `band`, `bor`, `shl`, or `shr`; the reference lists
  the replacements.
- `define` initializers are literals; `if` and `begin` are statements, not
  expression values; `+` and friends take exactly two operands.
- Bindings from the overlay are globals with sequential `set!` semantics;
  expression-position `if` is not reliable; closures must be created as body
  statements.

The full list, with error codes and workarounds, is in the
[K0 Reference](../docs/reference/k0.md#limits-at-a-glance).

## Open item

Real-130XE boot/photo verification is deferred by user decision (2026-12-09);
emulator validation is accepted for now. See
[SELFHOST-PLAN.md](SELFHOST-PLAN.md) acceptance item 3.
