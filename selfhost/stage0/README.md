# Stage 0: Atari BASIC S0 compiler

`S0BAS.LST` is a small compiler written in Atari BASIC. It reads
`STAGE0.S0` from drive `D1:`, compiles it, and writes `D1:OUT.XEX`.
On success it also pokes `42` into address `53760` ($D200) so other
programs can tell it finished.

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
endings to Atari style first. The emulator build below does this
automatically.

## On the emulator

```sh
python3 selfhost/stage0/build-stage0.py
```

Copies the listing to a virtual disk, writes `stage0.s0` there as
`STAGE0.S0` with `$9B` line endings, runs it under atari800 in BASIC,
and collects the result as `K0BASIC.XEX` (2,376 bytes) in
`atari/tests/tmp/k0/`.

## If something goes wrong

The error handler pokes diagnostics you can read afterwards:

- `53760` = S0 error code (200 = unexpected BASIC error)
- `53761/53762` = BASIC error line, low/high byte
- `53763` = input line counter (the line it reached)
- `53764/53765` = free BASIC memory at startup, low/high byte

The listing leaves about 8.6 KB free without DOS after its arrays
are dimensioned; it is not yet DOS-safe on a machine with DOS loaded.

Regression suite (emulator, no DOS needed):

```sh
python3 selfhost/tests/run-s0-tests.py   # 8/8 cases
```

It compiles each `selfhost/tests/s0-tests/*.s0` in BASIC (presented
to `S0BAS.LST` as `STAGE0.S0`), runs the resulting XEX in the Python
6502 emulator, and compares expected bytes.
