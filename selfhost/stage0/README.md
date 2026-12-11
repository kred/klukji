# Stage 0: the Atari BASIC bootstrap

Stage 0 is the BASIC compiler that starts the chain. It has two runnable
rungs:

| File | What |
| --- | --- |
| `S0TINY.LST` | rung 0: one `(poke addr value)` form -> 34-byte XEX |
| `S0BAS.LST` | the grown compiler: tokens, symbols, expressions, control flow, procedures, two passes, XEX |
| `stage0.s0` | K0M1, the first Stage-1 source, not the Stage-0 compiler |
| `build-stage0.py` | compile K0M1 with S0BAS and run it |
| `build-k0-from-basic.py` | build the current Stage-1 source from scratch and close the fixpoint |
| `basic_build.py` | shared atari800 runner for the BASIC compiler |
| `trace-s0.py` | compile one source and print the generated XEX bytes |

## Build it

From the repository root:

```sh
python3 selfhost/tests/run-s0-tiny.py
# ok: tiny Stage 0 -> 34-byte hello XEX

python3 selfhost/stage0/build-stage0.py
# K0BASIC.XEX: 2376 bytes
# k0: XEX sets $0600 = 7 (expect 7)
```

The strong test builds the current Stage-1 source with Stage 0:

```sh
python3 selfhost/stage0/build-k0-from-basic.py
# K0STAGE0.XEX: 19792 bytes 4ae7db69465b4e29
# K0M4_LOADER.XEX: 18640 bytes beb735ad7d75f6ff
# fixpoint: IDENTICAL beb735ad7d75f6ff
```

The BASIC compiler's form buffer is 319 bytes. It started at 255 bytes, but
`compf` in the current Stage-1 source needs more; 255 stops with error 3. The
build now fits comfortably in the free BASIC memory.

Outputs go under `atari/tests/tmp/`. The scripts copy the listing to a virtual
disk, write the source as `STAGE0.S0` with Atari `$9B` line endings, run
atari800 in BASIC, and collect `OUT.XEX`.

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
