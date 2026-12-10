# Stage 0: the Atari BASIC bootstrap

`S0BAS.LST` is a compiler written in Atari BASIC. It reads `D1:STAGE0.S0`,
compiles it, and writes `D1:OUT.XEX`. It is the proof that the bootstrap path
works: BASIC reads S0 source and produces a runnable Atari executable.

Stage 0 starts the chain. It built the early resident compiler generations.
Rebuilding today's larger compiler from Stage 0 is not part of the normal
workflow; the verified result of that lineage is checked in as
[`../stage1/K0SELF.XEX`](../stage1/K0SELF.XEX), and Stage 1 takes it from
there.

| File | What |
| --- | --- |
| `S0BAS.LST` | The BASIC compiler listing |
| `stage0.s0` | A small S0 program used as the build smoke test |
| `hello.s0` | The smallest S0 program: `(poke 1536 7)` |
| `build-stage0.py` | Emulator build: BASIC compiles `stage0.s0` |
| `trace-s0.py` | Compile one source and print the generated XEX bytes |

## Build it

From the repository root:

```sh
python3 selfhost/stage0/build-stage0.py
# K0BASIC.XEX: 2376 bytes
# k0: XEX sets $0600 = 7 (expect 7)
```

Output: `atari/tests/tmp/k0/K0BASIC.XEX`. The script copies the listing to a
virtual disk, writes `stage0.s0` as `STAGE0.S0` with Atari `$9B` line endings,
runs atari800 in BASIC, and collects `OUT.XEX`.

The BASIC compiler's input is `STAGE0.S0`, not `IN.S0`. That is the one name
difference from the K0 compiler.

## On a real 130XE

Put `S0BAS.LST` and your source as `STAGE0.S0` on a DOS disk in `D1:`, boot
with BASIC enabled, then:

1. `ENTER "D1:S0BAS.LST"` and press RETURN.
2. `RUN` and press RETURN.
3. When it finishes, `OUT.XEX` is on the disk.

Every line of `STAGE0.S0` must end with byte `$9B` (the RETURN key byte).
PC/Mac text files use `$0A`; convert them first.

## Regression

```sh
python3 selfhost/tests/run-s0-tests.py   # 8/8 cases
```

The suite compiles each `selfhost/tests/s0-tests/*.s0` in BASIC and checks the
bytes in the Python 6502 emulator.

Next: [`../stage1/README.md`](../stage1/README.md). The full build story is
in [Build K0](../../docs/selfhost/build.md); the language is in the
[K0 Reference](../../docs/reference/k0.md); the implementation tour is in
[Stage 0 internals](../../docs/selfhost/internals/stage0.md).
