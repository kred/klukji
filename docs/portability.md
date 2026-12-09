# Compiler Portability

> Historical note: this page describes the pre-K0 `bcomp` generation.
> Those sources were removed from the tree (preserved in git history);
> the current self-hosting compiler is described in
> [`../selfhost/README.md`](../selfhost/README.md).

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

The 130XE has four 16K banks at `$4000-$7FFF`.  The native compiler uses
bank 1 for its tables, bank 2 for executable procedure overlays, and bank 3
for procedure lengths and relocation records.  `selfhost/overlay-demo.scm`
exercises the basic step: resident code copies a nine-byte routine into bank
2, selects bank 2, calls `$4000`, and returns to base memory.  The routine
stores `5` at `$0600`.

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

## Procedure partitioner and banked compiler pass

`selfhost/partition.py` is the first descriptor/linker step.  It runs the
bootstrap compiler under the Python harness, reads procedure names from the
bank-1 table and explicit code lengths/relocation records from bank 3, selects
one or more procedures, and copies them into a contiguous overlay at `$4000`
in bank 2.  The recorded JSR/JMP operands are relocated to the new addresses,
the moved bodies are removed from the resident image, all following code and
relocations are shifted down, and resident call sites are patched to
descriptor stubs.

Every overlay call to resident code goes through a high-memory cross-bank
trampoline: the linker appends a per-target overlay thunk that puts the target
in `$06/$07` and calls the trampoline, which switches to base memory, jumps
indirectly with an RTS-order return stub, restores bank 2, and preserves A.
This is required even for resident helpers below `$4000`, because a helper may
select bank 1 or 3 for a table access and return with base memory selected.
The trampoline, descriptor stubs, and loader sit above `$8000`, outside the
DOS-owned low-memory area and outside the window bank 2 hides.

The resident side gets:

- per-procedure descriptor stubs that load the overlay address and jump to the
  generic bank trampoline;
- a generic trampoline that selects bank 2, pushes an RTS-order return stub,
  and jumps through `$04/$05`;
- a return stub that saves A, restores base memory, restores A, and returns;
- an overlay-to-resident trampoline with the mirror-image ABI;
- a loader that copies the staged overlay into bank 2 at `$4000` before
  jumping to the program entry.

The demo moves `inc`, `twice-inc`, and `branchy`; `twice-inc` calls `inc`
twice, so the linker relocates an internal JSR.  `branchy` uses `if` and
`while`, so the relocated conditional jumps are exercised as well.  Relative
branches inside a moved procedure remain valid because each procedure body is
copied contiguously.  The demo demonstrates the descriptor, loader, stub,
relocation, and bank-return path end to end:

```sh
make -C selfhost test-partition
# partitioned inc, twice-in, branchy (174 overlay bytes, 174 resident bytes saved)
# partition: inc/twice-inc/branchy ran from bank 2 and returned 42/9

make -C selfhost test-partition-cross
# partition-cross: overlay called hidden resident code and returned 42
```

The map is now explicit: bank 3 holds a per-procedure length table and up to
3,072 relocation records.  A real compiler pass, `s-cond`, has been moved into
a 590-byte bank-2 overlay and its 458 resident bytes have been removed by the
compactor.  The partitioned compiler rebuilds itself and Tetris
byte-identically, and it also ran under DOS 2.5 on Atari800:

```sh
make -C selfhost test-partition-pass
# partition-pass: s-cond ran from bank 2; stage3 == stage4
```

## First pass from the main compiler

`selfhost/fixup-passes-native.scm` is a native lowering of the relative,
absolute, and low/high-byte fixup resolvers from `atari/compiler.scm`.  They
walk the fixup alists, look each label up, and write relative displacements,
absolute addresses, or their low/high bytes into the code vector.  List,
alist, and vector pointers are words; label ids, offsets, and byte fields are
bytes.  The bootstrap now resets `named?` after entering a direct form, so a nested
`call-word` consumes its own procedure name; byte `let*` and `case` are also
handled by the statement compiler.  Word values from the original `let*` are hoisted to
named globals for this first pass.

The test compiles the three passes resident, then moves them into bank 2.
Both builds produce the same code vector:

```sh
make -C selfhost test-fixup-passes
# fixup-passes: relative/absolute/byte, resident and bank 2
```

This proves the native linker can carry real compiler algorithms, not only a
synthetic demo.  It does not yet compile the original source automatically;
that requires the general closure/`let*`/symbol lowering layer below.

## Simplified source values

The unmodified compiler source assumes full R7RS dynamic values.  For the
Atari target the plan is deliberately smaller: `selfhost/ast-runtime.scm`
tags only the source-value kinds the compiler needs.

```text
0 pair, 1 string, 2 vector, 3 number, 4 symbol
```

Numbers and symbols are boxed, so type predicates are unambiguous; compiler
internals still use raw bytes and words.  The probe runs resident and from
bank 2:

```sh
make -C selfhost test-ast
# ast: tagged number/symbol/pair/string/vector, resident and bank 2
```

This is the simplified front-end boundary rather than a full R7RS object
system.

## Native reader and tagged pass

`selfhost/reader-runtime.scm` parses lists, decimal and `#x` numbers,
symbols, quotes, strings with basic escapes, vectors, characters, and
`#t`/`#f` into the tagged source-value layer.  The extended probe runs
resident and from bank 2:

```sh
make -C selfhost test-reader-ext
# reader-ext: symbol/string/vector/char/hex, resident and bank 2
```

The reader also loads `D:INPUT.SCM` through DOS CIO and parses the same
extended form:

```sh
make -C selfhost test-reader-dos
# reader-dos: extended form read through D:INPUT.SCM
```

Nested lists use an explicit reader stack, so inner list construction does not
overwrite the outer list's head and tail.  `read-stream` reads directly from the
DOS port with one-byte lookahead, so source files are no longer limited to the
old 255-byte buffer.  Tokens reuse one atom buffer and new symbol names are
copied into the intern table:

```sh
make -C selfhost test-reader-stream
# reader-stream: 292 bytes, 100 numbers, resident and bank 2
```

`selfhost/lower-expand-cond.py` extracts the compiler's `expand-cond` and
lowers its quasiquotes and tagged predicates mechanically.  The test reads the
unchanged `cond` forms from `alist-set!` and `compile-value` through
`D:INPUT.SCM`, runs the pass, and compares the native result with the host
compiler:

```sh
make -C selfhost test-expand-cond
# expand-cond: compiler.scm alist-set! and compile-value forms, resident and bank 2
```

`selfhost/lower-expand-quote.py` extracts `expand-quote` and maps its platform
predicates and recursive `map` to the native tagged runtime.  It expands a
nested quoted list and matches the host compiler:

```sh
make -C selfhost test-expand-quote
# expand-quote: nested quoted list, resident and bank 2
```

`selfhost/partition.py ... FILE` writes cold overlay bytes to a separate
`OUT.xex.ovl`, and `selfhost/overlay-load.scm` reads `D:OVERLAY.BIN` into bank 2
at startup.  This removes the base-memory staging limit that forced the larger
front end to `$BB2D`:

```sh
make -C selfhost test-native-front
# native-front: reader/cond/quote image overlaid, code ends $AB70
```

The diagnostic serializer was replaced by a 10-byte structural digest written
by an iterative heap worklist.  The quote digest now matches the host under DOS
2.5 on hardware:

```text
07000200800304000a00
```

The cond path is hardware-verified in the earlier resident-cond image; the
current digest image exercises it in the harness.

`selfhost/page-load-fixed.scm` provides a fixed 8 KB bank-2 page loader that
does not depend on DOS EOF handling:

```sh
make -C selfhost test-page-fixed
# page-fixed: 8 KB copied to bank 2, first/last bytes 5A C7
```

The emulator path works; hardware still reads zero from the loaded page.

`selfhost/partition2.py` adds a second cold group in bank 1 with bank-aware
resident stubs.  A two-bank call test returns `0B 16` in the emulator:

```sh
make -C selfhost test-two-bank
# two-bank: bank-2 and bank-1 calls, emulator
```

The bank-1 hardware boot still fails before output, so multi-bank hardware
execution is not yet verified.

Several extracted passes now link into one native image.  The integration test
runs `expand-cond`, `filter-list` with a closure predicate, and `emit!` in a
single executable:

```sh
make -C selfhost test-integration
# integration: cond + closures + emit in one image, resident and bank 2
```

That image ends at `$8309` and runs resident and from bank 2.  Adding the full
reader, serializer, and DOS layer grows it past the `$B800` state area, so the
full front end requires the overlay linker.

`selfhost/closure-runtime.scm` provides native closure values with code ids,
capture slots, and mutable capture boxes.  `selfhost/lower-filter-list.py`
compiles the real `filter-list` with dynamic `funcall1` dispatch.  The test
selects one of two closures at runtime; one mutates a shared counter:

```sh
make -C selfhost test-closure
# closure: filter-list, dynamic funcall, mutable capture, resident and bank 2
```

The dispatch table is generated for the closure bodies in the unit
(defunctionalized funcall), not a raw code-pointer call.

`selfhost/lower-higher-order.py` lifts `map`/`for-each` lambdas into helper
procedures with captures as extra parameters.  It lowers the real
`emit-save-frame!` function and checks a capturing map lambda resident and
from bank 2:

```sh
make -C selfhost test-higher-order
# higher-order: for-each lifted, map capture, resident and bank 2
```

Mutable captures and escaping higher-order values still require a closure
runtime.

`selfhost/lower-emit.py` moves the first real code-generation functions into
the native core: `emit!`, `emit2!`, and `here`.  `selfhost/platform-native.scm`
provides the native bitwise/shift subset used by the lowering:

```sh
make -C selfhost test-emit
# emit: 3 bytes 123434, resident and bank 2
```

The native DOS layer now has both directions.  `selfhost/dos-input.scm` reads
`D:INPUT.SCM`; `selfhost/dos-output.scm` opens `D2:OUTPUT.XEX` and writes bytes
through CIO:

```sh
make -C selfhost test-dos-output
# dos-output: HELLO written, resident and bank 2
```

## Symbol ids and branch inversion

`selfhost/lower-invert.py` extracts the optimizer's `invert-branch-op` from
`atari/compiler.scm` and lowers its quoted opcode symbols to stable numeric
ids.  The `case` datums are rewritten to the same ids, and the failure path
records an error instead of formatting a host string.  The pass runs resident
and from bank 2:

```sh
make -C selfhost test-invert-branch
# invert-branch: BPL..BEQ inverted, resident and bank 2
```

`selfhost/symbol-runtime.scm` packages the representation as a reusable
runtime table: byte-sized ids, a name vector, `sym-add`, `symbol?`,
`symbol->string`, and runtime `string->symbol` interning.  The probe registers
`BPL`, `BMI`, a fresh `BPL`, and `NOP`; the fresh copy reuses id 1 and `NOP`
gets id 3:

```sh
make -C selfhost test-symbols
# symbols: runtime interning, ids/names, resident and bank 2
```

`conditional-branch?` extends the same representation to a quoted opcode
list and a native word `memv`.  The opcode names are interned at runtime and
the resulting ids form the membership list:

```sh
make -C selfhost test-cond-branch
# conditional-branch: runtime-interned symbol list, resident and bank 2
```

This is a runtime intern table: ids are byte-sized, pointer identity is the
fast path, and equal string contents share an id.  The front end still owns
the source-level id assignment for `case`/quoted lists; symbol literals in the
native reader are the remaining integration step.

## Funcall frame preservation

A non-tail `funcall` now saves and restores the current procedure frame, just
as a cyclic named call does.  Word parameter slots also use the correct byte
spacing; previously every word procedure reserved four bytes per parameter, so
adjacent procedures and globals overlapped.  The full compiler now runs
`all?`/`any?` with static and captured predicate closures over recursive list
traversal:

```sh
make -C selfhost test-closures
# closures: captured/static predicates through recursive all?/any?
```

This is real work on the full compiler's closure support, not bcomp.

## Named-let closure elimination

`selfhost/lower-named-let.py` extracts the optimizer helper
`fixup-position-map` from `atari/compiler.scm` and rewrites its tail-recursive
named `let` as a native loop with word globals.  The helper reverses
`(label . position)` pairs and runs resident and from bank 2:

```sh
make -C selfhost test-named-let
# named-let: fixup-position-map reversed pairs, resident and bank 2
```

This removes the local recursive closure for this shape.  General first-class
closures and arbitrary captured lambdas are still missing.

## Remaining work

The full main compiler is not native yet.  The overlay ABI and the first
linker are now working.  A source audit shows what still separates the two
compilers: `atari/compiler.scm` uses 59 `let*`, 21 `case`, 51 `map`, 79
`for-each`, 12 `apply`, 88 `string-append`, 57 `symbol->string`, and many
`lambda`s.  `bcomp` currently handles `let`, byte `let*`, byte `case`, `cond`, `when`,
`unless`, and `while`, word-valued `wlow`/`whigh`, plus direct
list/string/vector forms, but it has no closures, higher-order list
procedures, or first-class symbols.  The
remaining pieces are:

1. A native `platform.scm` implementing the API above with DOS CIO, a target
   heap, and the compiler's string/vector/list/symbol representations.
2. Porting the optimizer, macro evaluator, closures, floats, banks, and
   interrupt forms into the portable source subset.
3. Partitioning the main compiler's code-generation and optimizer passes
   into bank-2 overlays, with lengths and relocations stored in bank 3.
4. Rebuilding stage 1 from the host, then stage 2 and stage 3 on the Atari,
   and checking that stages 2 and 3 are byte-identical.

The overlay ABI, the explicit length/relocation map, and the R7RS platform
boundary are the foundations for that work.
