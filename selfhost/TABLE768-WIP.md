# 768-procedure table prototype (WIP)

Status: validates, compiles small programs, but the full overlay extension
still jumps into data. Do not merge without fixing the enlarged table's
label/lbase/branch ABI.

Changes:

- procedure entries 0-255 in bank 1 at `$4000`
- procedure entries 256-511 in bank 3 at `$4000`
- procedure entries 512-767 in bank 3 at `$6000`
- word-indexed `pget`/`pset`/`pstore`/`peq`
- lbase table in bank 3 at `$7800` with the byte ABI
- procedure lengths at bank 3 `$6000`, relocations at `$7000`
- partition/test map offsets updated

Build the stage 0 with the static arena above the enlarged code:

```sh
cd atari
KLUKJI_ABS_BASE=43008 ./build-game -l 45056 tests/empty.scm \
  ../selfhost/bcomp-overlay2.scm ../selfhost/.layers-stage0.xex
```

Known failure: `.cold2-ext.min.scm` reaches `$80E3` and executes data after
the table enlargement.  Small programs and the `case` probe compile.
