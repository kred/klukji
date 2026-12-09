# Stage 0: Atari BASIC S0 compiler

`S0BAS.LST` is the typed-in BASIC bootstrap for the S0 subset. It reads
`D1:IN.S0`, writes `D1:OUT.XEX`, and pokes 42 to `53760` on success.

On a 130XE with DOS 2.5:

1. Boot BASIC (the cartridge must be enabled).
2. `ENTER "D1:S0BAS.LST"`
3. Put the source in `D1:IN.S0` with Atari EOL ($9B).
4. `RUN`
5. `D1:OUT.XEX` is the compiled program.

Failure markers (POKE from the error handler):

- `53760` = S0 error code (200 = unexpected BASIC error)
- `53761/53762` = BASIC error line, low/high
- `53763` = input line counter
- `53764/53765` = free BASIC memory at startup, low/high

The current listing leaves about 8.6 KB free without DOS after its arrays
are dimensioned. DOS 2.5 memory is the next gate; this listing is not yet
DOS-safe. The regression suite runs on the emulator without DOS:

    python3 selfhost/native/tests/run-s0-tests.py

It compiles each `selfhost/native/tests/s0-tests/*.s0` in BASIC, runs the resulting
XEX in the Python 6502 emulator, and compares the expected bytes.
