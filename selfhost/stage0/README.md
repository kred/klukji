# Stage 0: Atari BASIC S0 compiler

`S0BAS.LST` is a small compiler written in Atari BASIC. It reads a
source file named `IN.S0` from drive `D1:`, compiles it, and writes
the program to `D1:OUT.XEX`. On success it also pokes `42` into
memory address `53760` ($D200) so other programs can tell it finished.

## On a real 130XE with DOS 2.5

You need a DOS disk in drive `D1:` containing two files:

- `S0BAS.LST` — this BASIC program (copy it from the repo onto the disk)
- `IN.S0` — the source to compile. There is no file called `IN.S0`
  in the repo: at build time you copy the `.s0` file you want compiled
  onto the disk under this name. To build the compiler itself, that
  file is `stage0.s0` from this directory (copied as `IN.S0`, plain
  text, one statement per line)

`IN.S0` is a file on the disk — you do not type its name anywhere.
The compiler opens it by itself when it runs. (The emulator build
below creates it for you from `stage0.s0`; on a real machine you put
the file there yourself, e.g. by copying `stage0.s0` to the disk as
`IN.S0` with your DOS tools.)

1. Boot the machine with the BASIC cartridge enabled.
2. Type `ENTER "D1:S0BAS.LST"` and press RETURN. This loads the
   compiler program into BASIC (it does not run yet).
3. Type `RUN` and press RETURN.
4. When it finishes, `OUT.XEX` appears on the `D1:` disk. That file
   is the compiled program; run it like any other XEX file.

### Line endings: why "$9B" matters

Each line in `IN.S0` must end with byte `$9B` (155). That is the byte
the Atari RETURN key produces, and it is how DOS text files mark the
end of a line on the Atari. PC and Mac text files end lines with a
different byte (`$0A`, "LF"), which the BASIC program cannot read
correctly — the compile will fail or produce garbage.

So: if you prepare `IN.S0` on a PC/Mac editor, convert its line
endings to Atari style first (every line ends with a single `$9B`
byte, no other changes). The emulator build below does this for you.

## On the emulator (what the test suite uses)

```sh
python3 selfhost/stage0/build-stage0.py
```

This copies `S0BAS.LST` into a virtual disk, writes `stage0.s0` as
`IN.S0` with `$9B` line endings, runs it under atari800 in BASIC, and
collects the result as `K0BASIC.XEX` (2,376 bytes) in
`atari/tests/tmp/k0/`.

## If something goes wrong

The error handler pokes diagnostics you can read from BASIC (or a
monitor) after a failure:

- `53760` = S0 error code (200 = unexpected BASIC error)
- `53761/53762` = BASIC error line, low/high byte
- `53763` = input line counter (the line it reached)
- `53764/53765` = free BASIC memory at startup, low/high byte

The listing leaves about 8.6 KB free without DOS after its arrays are
dimensioned; it is not yet DOS-safe on a machine with DOS loaded.

Regression suite (emulator, no DOS needed):

```sh
python3 selfhost/tests/run-s0-tests.py   # 8/8 cases
```

It compiles each `selfhost/tests/s0-tests/*.s0` in BASIC, runs the
resulting XEX in the Python 6502 emulator, and compares expected bytes.
