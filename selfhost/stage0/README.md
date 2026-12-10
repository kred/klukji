# Stage 0: the BASIC bootstrap

Stage 0 is where K0 starts: a small compiler written in Atari BASIC.
It reads an S0 source file, compiles it, and writes a runnable XEX.
Everything in stages 1–2 is built on the language this compiler
defines — read [`S0.md`](S0.md) for the S0 subset. When K0 finishes
successfully it pokes `42` into address `53760` (`$D200`); every
script in this directory checks for that marker.

## Try it on the emulator

From the repository root:

```sh
python3 selfhost/stage0/build-stage0.py
# -> atari/tests/tmp/k0/K0BASIC.XEX (2,376 bytes)
```

This copies `S0BAS.LST` to a virtual disk, writes
[`stage0.s0`](stage0.s0) there as `STAGE0.S0` with Atari `$9B` line
endings, runs it under atari800 in BASIC, and collects the result as
`K0BASIC.XEX`. The script then feeds `hello.s0` to that result as a
smoke test. `stage0.s0` itself is a minimal compiler-shaped program
(it handles `(poke ADDR VALUE)` lines): what matters here is the
proof that the BASIC compiler turns S0 source into a working XEX.

## On a real 130XE with DOS 2.5

Put two files on a DOS disk in drive `D1:`:

- `S0BAS.LST` — this BASIC program (copy it from the repo)
- `STAGE0.S0` — the source to compile (in the repo it is
  `stage0.s0`; copy it onto the disk under the name `STAGE0.S0`)

Then:

1. Boot with the BASIC cartridge enabled.
2. Type `ENTER "D1:S0BAS.LST"` and press RETURN (loads the compiler).
3. Type `RUN` and press RETURN.
4. When it finishes, `OUT.XEX` appears on the `D1:` disk — that is
   the compiled program.

**Line endings matter:** every line of `STAGE0.S0` must end with
byte `$9B`. That is the byte the Atari RETURN key produces, and how
DOS text files mark line ends on the Atari. PC/Mac text files end
lines with `$0A` instead, which the BASIC compiler cannot read
correctly. If you prepare the file on a PC/Mac, convert its line
endings to Atari style first. The emulator build above does this
automatically — and so does every other harness in `selfhost/`.

## Where this leads (stage 1)

The BASIC compiler is a bootstrap, not the final tool: it handles
small S0 programs like the smoke test above. Historically it built
the first generations of the resident compiler, generation by
generation (the record is in [`../HISTORY.md`](../HISTORY.md)). The
verified result of that lineage is checked in as
[`../stage1/K0SELF.XEX`](../stage1/K0SELF.XEX), the seed stage 1
starts from. You do not need to rebuild the seed — go straight to
[`../stage1/README.md`](../stage1/README.md), which picks up with
`compiler.s0`.

## If something goes wrong

The error handler pokes diagnostics you can read afterwards:

- `53760` = S0 error code (200 = unexpected BASIC error)
- `53761/53762` = BASIC error line, low/high byte
- `53763` = input line counter (the line it reached)
- `53764/53765` = free BASIC memory at startup, low/high byte

The listing leaves about 8.6 KB free without DOS after its arrays
are dimensioned; it is not yet DOS-safe on a machine with DOS loaded.

Regression suite (emulator, no DOS needed), from the repository root:

```sh
python3 selfhost/tests/run-s0-tests.py   # 8/8 cases
```

It compiles each `selfhost/tests/s0-tests/*.s0` in BASIC (presented
to `S0BAS.LST` as `STAGE0.S0`), runs the resulting XEX in the Python
6502 emulator, and compares expected bytes. The same mechanism —
any `.s0` file presented as `STAGE0.S0` — is how stage 0 compiles
arbitrary small S0 programs.
