# Compiler Portability

The compiler is being moved from a CHICKEN-only implementation to one source
with a small, explicit platform boundary.

## Source boundary

`atari/compiler.scm` now imports only R7RS libraries and uses `platform-*`
names for the host services it needs:

- `platform-print`
- `platform-write-byte`
- `platform-bitwise-and`, `platform-bitwise-ior`, `platform-arithmetic-shift`
- `platform-exact-int?`, `platform-flonum?`
- `platform-eval`, `platform-interaction-environment`

`atari/platform.scm` is the host implementation.  It uses only R7RS
procedures, including a small two's-complement bitwise layer, so the compiler
source itself contains no CHICKEN imports.  `atari/build-game.scm` is also
R7RS; `atari/compiler-tests.scm` and `selfhost/expand-native.scm` remain host
test/build drivers.

The same compiler body can therefore be concatenated with a native
`platform-native.scm` for the Atari build.  That native platform still has to
provide the memory allocator, strings/lists/vectors, symbol interning, macro
evaluation, and DOS CIO.

## Verified host result

```text
compiler-tests:             140 passed, 0 failed
semantic:                    52 passed, 0 failed
game:                        30 passed, 0 failed
hardware:                    28 passed, 0 failed
mutation:                    10/10 killed
```

The refactored compiler produces the same Tetris XEX as before:

```text
93dfcf1e15454b6a8eef80d2bcc2c4ac05d5faec  tetris-atari.xex
```

## Native runtime foundation

`selfhost/native-runtime.scm` implements the first platform-native objects in
the portable core.  It uses the host compiler's object layout:

| Object | Bytes |
| --- | --- |
| list | tag 0, car word, cdr word |
| string | tag 1, length word, bytes |
| vector | tag 2, length word, element words |

The heap is a bump arena at `$AD00`.  `alloc`, `cons`, `car`, `cdr`,
`salloc`, `slen`, `sset`, `sref`, `valloc`, `vlen`, `vset`, and `vref` are
ordinary core word procedures, compiled by `bcomp.scm` and run on the Atari.

```sh
make -C selfhost test-runtime
# runtime: list/string/vector heap objects OK
```

The probe now uses the compiler's direct forms `(cons ...)`, `(car ...)`,
`(string-alloc ...)`, `(string-set! ...)`, `(vector-ref ...)`, and so on.  The
compiler maps them to runtime procedures through its named-call path.  It
builds `(17 34)`, `"HELLO"`, and a two-element vector `(4660 22136)`, then
checks the bytes at `$0600-$0608`:

```text
11 22 05 45 02 34 12 78 56
```

The same XEX was run through Atari800 in 130XE mode under DOS 2.5 and
produced the same bytes.

## Banked overlay prototype

The 130XE has four 16K banks at `$4000-$7FFF`.  The native compiler already
uses bank 1 for its tables.  `selfhost/overlay-demo.scm` now exercises the
next step: resident code copies a nine-byte routine into bank 2, selects bank
2, calls `$4000`, and returns to base memory.  The routine stores `5` at
`$0600`.

```sh
make -C selfhost test-overlay
# overlay: resident call into bank 2 returned 5
```

The same demo was run through Atari800 in 130XE mode under DOS 2.5; the
Atari-built XEX reports `05 05` and bank 2 contains

```text
a9 02 18 69 03 8d 00 06 60
```

`overlay-trampoline.scm` adds the other direction.  Resident trampolines at
`$0500` and `$0540` switch banks, push a return stub in RTS order (address
minus one, high byte first), jump through `$04/$05`, and restore the caller's
bank.  The bank-2 routine calls a resident routine at `$0600`; the resident
routine increments a counter, the overlay copies it back, and the resident
code reads `11`.

```text
overlay: resident call into bank 2 returned 5
overlay: bank 2 called back into resident code; result 11
```

This is the two-way call ABI a segmented compiler will use.  Both demos were
also run through Atari800 in 130XE mode under DOS 2.5.

## First procedure partitioner

`selfhost/partition.py` is the first descriptor/linker step.  It runs the
bootstrap compiler under the Python harness, reads procedure names from the
bank-1 table and explicit code lengths/relocation records from bank 2, selects
one or more procedures, and copies them into a contiguous overlay at `$4000`
in bank 2.  The recorded JSR/JMP operands are relocated to the new addresses,
resident call sites are patched to descriptor stubs.  Calls from an overlay
into the banked resident `$4000-$7FFF` window go through a resident `$0700`
trampoline: the linker appends a per-target overlay thunk that puts the target
in `$06/$07`, calls `$0700`, and lets the trampoline switch to bank 0, jump
indirectly with an RTS-order return stub, restore bank 2, and preserve A.

The resident side gets:

- a descriptor stub at `$0500` that loads the overlay address and jumps to the
  generic bank trampoline;
- a generic trampoline at `$0510` that selects bank 2, pushes an RTS-order
  return stub, and jumps through `$04/$05`;
- a return stub that saves A, restores bank 0, restores A, and returns;
- a loader at `$0540` that copies the overlay image from `$AE00` into bank 2
  at `$4000` before jumping to the program entry.

The demo moves `inc` and `twice-inc`; `twice-inc` calls `inc` twice, so the
linker relocates an internal JSR.  Relative branches inside a moved procedure
remain valid because each procedure body is copied contiguously.  It
demonstrates the descriptor, loader, stub, relocation, and bank-return path
end to end:

```sh
make -C selfhost test-partition
# partitioned inc, twice-in (43 overlay bytes at $4000)
# partition: inc/twice-inc ran from bank 2 and returned 42

make -C selfhost test-partition-cross
# partition-cross: overlay called hidden resident code and returned 42
```

The next extension is to record procedure lengths and relocation fixups in
the map itself, then add overlay-to-resident trampolines for targets in the
banked `$4000-$7FFF` window and partition compiler passes.

## Remaining work

The full main compiler is not native yet.  The missing pieces are:

1. A native `platform.scm` implementing the API above with DOS CIO, a target
   heap, and the compiler's string/vector/list/symbol representations.
2. An overlay ABI: procedure descriptors, resident-to-overlay trampolines,
   overlay-to-resident trampolines, and relocation records for absolute
   labels.
3. A linker that partitions the compiler's procedures into resident segments
   and bank 2/3 overlays, rewrites calls through trampolines, and emits the
   loader plus overlay images.
4. Porting the optimizer, macro evaluator, closures, floats, banks, and
   interrupt forms into the portable source subset.
5. Rebuilding stage 1 from the host, then stage 2 and stage 3 on the Atari,
   and checking that stages 2 and 3 are byte-identical.

The overlay demo and the R7RS platform boundary are the two foundations for
that work.
