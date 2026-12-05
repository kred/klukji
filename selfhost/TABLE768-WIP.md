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

## Progress after the first WIP commit

Fixed the `$80E3` failure: relocate records were placed at bank 3 `$7000`
and could grow past `$7FFF` into base memory.  The layout is now:

```text
bank 3 $4000  relocation count/records (up to ~$7002)
bank 3 $7000  procedure lengths
bank 3 $7700  lbase table
```

The full `.cold2-ext.min.scm` compiles successfully (47,120-byte image,
40,981-byte output) and a larger cold batch brings stage2 under the RC
trampoline:

```text
.cold2-stage2.xex  38,757 bytes
overlay            9,848 bytes
```

Stage2 now runs, but crashes at `$60FE` with a one-byte return-address
misalignment after an overlay thunk returns to resident code.  The thunk at
`$65AB` targets resident `$585A`; the caller's JSR return should be `$60FC`
but execution resumes at `$60FB`.  This is the remaining overlay ABI bug.

Build stage0 with `KLUKJI_ABS_BASE=43008`; tests now set it automatically.

## High-memory cold-stub trampoline

Source-level cold stubs were the overlay return bug: a stub above `$4000`
switches bank 2 on before its JSR, so the JSR operand itself is fetched from
the overlay.  The test now routes resident -> overlay calls through a fixed
`$C000` trampoline (outside the bank window), with the entry in `$04/$05`.
The loader, stubs, RC trampoline, and trampoline now all select bank 2 with
mask `$C3`/bit 3.

The source-label functions were also moved below `$4000`.

Current status:

```text
full extension compiles: 40,981 bytes
stage2: 37,605 bytes, overlay 9,848 bytes
stage2 runs, but stops at $4383 with bank 1 selected
last bank select: return address $3403 (reloc-add region)
```

So stage2/stage3 identity is still not reached.  The remaining issue is a
bank-1 window crossing/left-on select during the write pass, not the original
thunk return.  Stage2/stage3 and hardware parity remain unverified.

## Stage2/stage3 identity reached

The final bank-window offender was `slabel-addr`: it was at `$4382` and
called after bank 1 was selected.  Moving it below `$4000`, removing the
unused `tab-getw`, and compacting `reloc-add` (scratch-buffer loop, no
3072-record branch) brought the entire bank-sensitive set below the window.

Verified:

```text
cold-overlay-selfhost: stage2 == stage3, 36529 bytes, overlay 9847 bytes
cold-overlay-selfhost: sha1 ca2303e30b69f2cf6adc2355ec5ae5296ef45091
cold-overlay-selfhost: stage2 compiled word-let -> 7
cold-overlay-selfhost: stage2 compiled w</w> -> 1/0/1/0
```

This is emulator identity, not hardware identity yet.

## Full typed main source: stack progress

Two host passes prepare the typed main source for the compact compiler:

- `fold-typed-constants.scm` folds pure deep `cons`/symbol tables into
  quoted data, so the existing constant blob absorbs `opcode-table` and the
  runtime helper tables.
- `flatten-if-chains.scm` turns right-nested body `if` chains into `cond`,
  which bcomp compiles iteratively.

The folded/flattened/desugared source is 322 KB with a 78 KB blob.  Running
it through the 768-procedure stage0 no longer overflows the 6502 stack:

```text
SP low-water $76 (122 bytes free)
```

but it does not finish within 600M steps (no output, no error byte).  The
remaining blocker for the full main compiler is compile time/step budget, not
stack depth or procedure-table capacity.

## Typed main-source profiling

The 600M-step failure is a throughput limit, not a stall.  Instrumented
stage0 reports:

```text
100M steps: collect complete, definition 160, no procedure compiled yet
150M steps: definition 180, procedure 69, 57,571 emitted bytes
```

A longer run is in progress to determine the completion step count and the
emitted image size.  The compile remains emulator-only for now.

## Code-label table enlargement and entry-linked driver

The compact compiler's code-label table was still 2048 entries.  The
source-label table moved from bank 1 `$7200` to `$7800`, expanding code
labels to `$6000-$7800` (3072 entries) while keeping up to 128 source labels
per procedure.  Stage2/stage3 identity was re-verified:

```text
stage2 == stage3, 36529 bytes, overlay 9847 bytes
sha1 dcfda7770a67b82e853b6470ffaa34d6486a2feb
```

The main compiler's own analyzer was also run with an entry-point driver
(`compile-program` over an embedded tiny program).  The live typed dump has
869 definitions and includes the driver.  A compact compile of that
entry-linked source is running.

## Main-source label capacity wall

The entry-linked typed main source was profiled with markers.  At the crash:

```text
definition 561 of 869
procedure  416
code       19,601 bytes
lbase      3,166
SP low     0
```

The code-label table holds 2048 entries, and the earlier enlargement only
reached 3072.  `lbase` exceeds 3072, so label entries overwrite the source
label table and the stack/return path collapses.

Moving source labels to bank 3 `$5000` or bank 2 `$7000` does not work:
bank 3 is occupied by relocation records and procedure entries, while the
bank-2 overlay loader writes up to `$7FFF`.  The verified 3072-label layout
is therefore the current maximum:

```text
stage2 == stage3, 36529 bytes, overlay 9847 bytes
sha1 dcfda7770a67b82e853b6470ffaa34d6486a2feb
```

The full main compiler needs pruning below 3072 labels or a module split;
the current single-image compact build cannot finish.

## Core-compiler pruning attempt

To get under the 3072-label wall, the target source's validator, macro
expander, and optimizer definitions were replaced with tiny stubs before the
main compiler analyzed it.  Dead-code elimination reduced the live
entry-linked dump from 869 to 773 definitions; after constant folding,
if-flattening, and desugaring it is 262 KB with a 68 KB blob.

A compact build of this pruned core compiler is running.  It is a reduced
compiler (no target validation, macro expansion, or optimizer), not yet the
full feature set.
