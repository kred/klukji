# Native self-hosting compiler core

> Historical note (2026-12-09): the `bcomp` partitioner described below is
> the earlier generation. The current self-hosting compiler is K0 in
> [`k0/`](k0/); see [`SELFHOST-PLAN.md`](SELFHOST-PLAN.md) and
> [`k0/STATUS.md`](k0/STATUS.md).

The Atari side is a **scoped** compiler for the core language, not a build of
the full 1.1 MB host compiler.  See `ATARI-SCOPE.md` for the supported forms,
runtime preludes, limitations, and verification targets.

`bcomp.scm` is the portable, self-hosting core of the Klukji compiler.  It is a
general compiler for the core Klukji language, not a Tetris-specific code
generator: it handles top-level definitions, byte and word procedures,
`let`/`let-word`, `if`/`cond`/`when`/`unless`/`while`, global initializer
expressions, labels, memory primitives, and the byte/word arithmetic forms.
The host compiler in `../atari/compiler.scm` remains the full compiler with
the optimizer, macros, closures, strings, lists, vectors, floats, banks, and
interrupt support.

The core is compiled once by the host compiler (stage 1).  Stage 1 compiles
itself on a 130XE under DOS 2.5 (stage 2), and stage 2 compiles itself again
(stage 3).  Stages 2 and 3 are byte-identical.  The same stage-2 executable
also builds the native Tetris source.

## Memory map

The compiler uses the 130XE's extended 16K bank at `$4000-$7FFF` for its
tables.  Table helpers are deliberately placed below `$4000`; they select
bank 1, access the table, and return to base memory.  `D4` must be zero while
bank 1 is selected, so the helpers write `PORTB` carefully rather than only
changing the bank bits.

| Range | Use |
| --- | --- |
| `$2000-$B3D5` | compiler code (stage 2; grows upward) |
| `$B7A7-$B7FF` | compiler globals (downward from `$B800`) |
| `$B800-$BDFF` | procedure frames (upward from `$B800`) |
| `$BE00-$BE7F` | label-id stack |
| `$BE80-$BEFF` | word scratch stack |
| `$BF00-$BF1F` | `let` arena |
| `$BF20-$BF3F` | DOS byte buffer |
| `$BF40-$BF7F` | DOS input/output names |
| `$BF80-$BF8F` | token buffer |
| `$4000-$7FFF` bank 1 | procedure/global/local tables, labels, slices, source labels |
| `$4000-$7FFF` bank 2 | executable procedure overlays |
| `$4000-$7FFF` bank 3 | procedure code lengths and relocation records |

During a partitioned run the bank-call runtime sits just above compiler code
(`$B3D6-$B49D` in the current build) and overlay staging follows it.  The
loader, descriptor stubs, and both bank trampolines live above `$8000`, outside
the DOS-owned low-memory area and outside the window bank 2 hides.

The target program's frames are allocated at the same `$B800` base.  That is
safe because frame addresses are only emitted into the output XEX; the
compiler never writes target frames into live memory.  The Tetris XEX keeps
its code below the screen at `$8000` (last byte `$7FF7`).

## Host-side build

```sh
cd ../atari
./build-game tests/empty.scm ../selfhost/bcomp.scm ../selfhost/bcomp-stage1.xex

cd ../selfhost
python3 rename_long.py bcomp.scm bcomp-self.scm
python3 minify.py bcomp-self.scm bcomp-self.min.scm
```

The native Tetris source is still produced by host macro expansion and
lowering; see `expand-native.scm` and `make-native.py`:

```sh
cd ../atari
csi -s ../selfhost/expand-native.scm
cd ../selfhost
python3 make-native.py tetris-expanded.scm tetris-native.scm
```

## Atari build

`run-atari.sh` builds two 130K DOS 2.5 disks, boots the compiler with
`AUTORUN.SYS`, and extracts `D2:OUTPUT.XEX`:

```sh
./run-atari.sh ../.build/bcomp-stage1.xex bcomp-self.min.scm ../.build/stage2
./run-atari.sh ../.build/stage2/output.xex bcomp-self.min.scm ../.build/stage3
./run-atari.sh ../.build/stage2/output.xex tetris-native.scm ../.build/tetris
```

The script needs `atr` and `atari800` on `PATH` (or set `ATR` and
`ATARI800`) plus a DOS 2.5 ATR containing `dos.sys` (set `DOS25`).  One
working image is the Holmes CD `Dos 2.5.atr`
(`http://ftp.pigwa.net/stuff/collections/holmes%20cd/Holmes%201/ATR%20Programs/Applications%20A-Z/Dos%202.5.atr`).
The image is not checked in.  The script polls the output disk and stops the
emulator as soon as `OUTPUT.XEX` appears; the compiler finishes by entering a
one-instruction self-loop.

For a quick check without DOS, `emu-bcomp.py COMPILER.xex INPUT.scm OUT.xex`
runs the compiler under the Python 6502 harness with a CIO shim.  The harness
models the 130XE bank at `$4000-$7FFF`.

## Verified on Atari800 (130XE, DOS 2.5)

| Build | SHA-1 |
| --- | --- |
| stage 1 (host-built) | `9f321f402717c32564cb25fdf97a8d7e2bb99c36` |
| stage 2 / stage 3 | `6ab84529e80b763f323c343e86e961d95e7fac35` |
| native Tetris XEX | `07a37cebb5a94d5e2018771df8d4d348d35b14e6` |

The stage-2 XEX is 37,858 bytes including its RUNAD segment; its code ends at `$B3D5`.  The native Tetris
XEX is 24,580 bytes and its code segment ends at `$7FF7`, below the mode-4
screen.  The Atari-built XEX matches the Python-harness build byte for byte.

## Native runtime

`native-runtime.scm` provides the first heap objects: list cells, strings, and
vectors, with a bump arena at `$AD00`.  The compiler maps direct `cons`,
`car`, `cdr`, `string-*`, and `vector-*` forms to these runtime procedures.
The probe is compiled by stage 1 and run on the Atari:

```sh
make -C selfhost test-runtime
# runtime: list/string/vector heap objects OK
```

Expected probe bytes at `$0600`:

```text
11 22 05 45 02 34 12 78 56
```

## Banked overlay call path

`overlay-demo.scm` copies a nine-byte routine into 130XE bank 2 at `$4000`,
selects bank 2, calls it, and returns to base memory.  It verifies the call
path a segmented compiler will use:

```sh
make -C selfhost test-overlay
# overlay: resident call into bank 2 returned 5
# overlay: bank 2 called back into resident code; result 11
```

`overlay-trampoline.scm` exercises both directions: resident code switches to
bank 2 and calls an overlay, and the overlay calls a resident routine through
the `$0540` trampoline before returning to base memory.  Both demos were also
run through Atari800 under DOS 2.5.

## Procedure partitioner and banked compiler pass

`partition.py` reads bcomp's explicit procedure-length and relocation map from
bank 3, moves one or more procedures into a contiguous bank-2 overlay,
relocates internal JSR/JMP targets, **removes the moved bodies and compacts
the resident image**, installs resident descriptor/trampoline/return stubs,
and adds a loader that copies the overlay from base RAM into bank 2.  The
runtime and staging area are above `$8000`, clear of DOS and of the memory
bank 2 hides while an overlay runs:

```sh
make -C selfhost test-partition
# partitioned inc, twice-in, branchy (174 overlay bytes, 174 resident bytes saved)
# partition: inc/twice-inc/branchy ran from bank 2 and returned 42/9
```

```sh
make -C selfhost test-partition-cross
# partition-cross: overlay called hidden resident code and returned 42
```

It supports relative branches, internal JSR/JMP relocation, and overlay calls
to any resident address through the high-memory cross-bank trampoline and
per-target overlay thunks.  Every overlay-to-resident call is thunked because
a resident helper may select bank 1 or 3 and return with base memory selected.

A real compiler pass now runs this way.  `s-cond`, the `cond` code generator,
is moved into a 590-byte bank-2 overlay and its 458 resident bytes are
removed.  The partitioned compiler builds stage 4 from the same source and
stage 4 is byte-identical to stage 3:

```sh
make -C selfhost test-partition-pass
# partition-pass: s-cond ran from bank 2; stage3 == stage4
```

The compacted partitioned compiler was run under DOS 2.5 on Atari800 and
reproduced the same stage-3 XEX byte-for-byte.  It also builds
the native Tetris XEX byte-identically (`07a37ceb...`), and that game renders
its title screen.

## First real compiler passes from `atari/compiler.scm`

`fixup-passes-native.scm` is a native lowering of the main compiler's
`resolve-relative-fixups!`, `resolve-absolute-fixups!`, and
`resolve-byte-fixups!` passes.  It keeps the algorithms and the split between
list/alist/vector state and byte displacements, but makes word and byte
operations explicit for the bootstrap core.  The test uses byte `let*`, native
`case`, and nested explicit calls.  It compiles all three passes resident,
then moves them into bank 2; both builds must produce the same code vector:

```sh
make -C selfhost test-fixup-passes
# fixup-passes: relative/absolute/byte, resident and bank 2
```

The three passes resolve relative displacements 9/14, absolute addresses
$200A/$2014, and their low/high bytes.  This is a lowered form, not yet an
automatic compilation of the full `atari/compiler.scm` source.  Closures,
general word-typed `let*`, first-class symbols, and the full native platform
remain the next language layer.

## Simplified tagged source values

The full R7RS dynamic-object model is larger than the Atari target needs.
`ast-runtime.scm` defines the smaller source-value layer the simplified
compiler front end uses:

```text
tag 0 pair      tag 1 string     tag 2 vector
tag 3 number    tag 4 symbol
```

Numbers and symbols are boxed, so `number?`/`symbol?` are unambiguous while
compiler internals remain byte/word-typed.  The probe checks every tag and
runs resident and from bank 2:

```sh
make -C selfhost test-ast
# ast: tagged number/symbol/pair/string/vector, resident and bank 2
```

Expected bytes:

```text
01 34 12 01 07 01 00 01 01 00 01 00
```

The DOS-built XEX matches the Python build byte-for-byte.  This is the
simplified compiler front-end boundary, not a full R7RS runtime.

## Native reader and tagged pass

`reader-runtime.scm` parses lists, whitespace/comments, decimal and `#x`
numbers, symbols, quoted forms, strings (with basic escapes), vectors,
characters, and `#t`/`#f` into the tagged value layer.  The extended probe
parses symbols, a string, a vector, a character, and a hexadecimal number:

```sh
make -C selfhost test-reader-ext
# reader-ext: symbol/string/vector/char/hex, resident and bank 2
```

Expected bytes:

```text
01 01 01 02 48 49 02 02 03 01 02 05 41 03 1F
```

The same reader loads `D:INPUT.SCM` through DOS CIO and parses the extended
form:

```sh
make -C selfhost test-reader-dos
# reader-dos: extended form read through D:INPUT.SCM
```

The DOS-built extended reader matches the Python build byte-for-byte.

`reader-runtime.scm` keeps an explicit stack for nested list heads and tails,
so a list inside a list cannot overwrite the outer list.  `read-stream` reads
directly from the DOS port with one-byte lookahead instead of loading a fixed
255-byte buffer; both streaming and whole-file modes reuse one atom buffer, and
new symbol names are copied before entering the intern table:

```sh
make -C selfhost test-reader-stream
# reader-stream: 292 bytes, 100 numbers, resident and bank 2
```

## Real compiler passes over reader output

`lower-expand-cond.py` extracts `expand-cond` from `atari/compiler.scm` and
mechanically lowers its quoted symbols and quasiquotes to tagged cons
construction.  The test feeds it the unchanged `cond` forms from the compiler's
`alist-set!` and `compile-value` helpers through `D:INPUT.SCM` and compares the
native dump with the host compiler's `expand-cond` result:

```sh
make -C selfhost test-expand-cond
# expand-cond: compiler.scm alist-set! and compile-value forms, resident and bank 2
```

`lower-expand-quote.py` applies the same extraction to `expand-quote`, adding
the compiler's platform predicates and a native `map` helper.  It expands a
nested quoted list and compares the result with the host compiler:

```sh
make -C selfhost test-expand-quote
# expand-quote: nested quoted list, resident and bank 2
```

Both passes run resident and from bank 2.  The DOS-built XEX matches the Python
build byte-for-byte.

## File-backed bank-2 overlays

The integrated reader/cond/quote image no longer stages cold code below
`$B800` or at `$C000`.  `partition.py ... FILE` writes the overlay to
`OUT.xex.ovl`; `overlay-load.scm` reads `D:OVERLAY.BIN` into bank 2 at startup,
one byte at a time, and restores base memory before every DOS call.  The
overlay file is padded one byte because DOS drops the final byte at EOF.

```sh
make -C selfhost test-native-front
# native-front: reader/cond/quote image overlaid, code ends $AB70
```

The diagnostic serializer is gone.  The image now writes a 10-byte structural
digest: pair count, symbol count, symbol-name length/character sum, number
count, and numeric sum.  An iterative heap worklist visits the tagged form, so
there is no recursive serializer frame to corrupt.

The resident image ends at `$B070`, below the `$B800` compiler state, and the
overlay is 2,520 bytes at `$4000`.  Bank-2 overlays now carry up to sixteen
procedures and up to the full 16 KB window.  With `ec-pass` and `nf-init` cold, the
quote digest was booted under DOS 2.5 and matched the host exactly:

```text
want 07000200800304000a00
got  07000200800304000a00
match True
```

The cond path is hardware-verified in the earlier resident-cond configuration;
the current digest image exercises cond in the harness.

## Fixed-size page loader

`page-load-fixed.scm` reads exactly 8 KB from `D:P0.BIN` into bank 2 and ignores
EOF, avoiding the one-byte early-exit loop.  The test checks bank-2 bytes
`$4000` and `$5FFF`:

```sh
make -C selfhost test-page-fixed
# page-fixed: 8 KB copied to bank 2, first/last bytes 5A C7
```

The loader works in the emulator.  Booting the same target under DOS 2.5 still
returns zero from the bank-2 readback, so the hardware page-file path remains
unverified.

## Two-bank file overlays

`partition2.py` places one cold group in bank 2 and another in bank 1, with
bank-aware resident stubs and per-bank return trampolines.  Overlay files are
`OUT.xex.ovl2` and `OUT.xex.ovl1`; `overlay-load.scm` loads both before entry.

```sh
make -C selfhost test-two-bank
# two-bank: bank-2 and bank-1 calls, emulator
```

The test calls `b2fn` in bank 2 and `b1fn` in bank 1 and returns `0B 16`.
The emulator path works.  Booting the same two-bank image under DOS 2.5 still
fails before output, so the bank-1 loader/execution path remains unverified on
hardware.

## Multi-pass native image

`integration-test.scm` links several extracted `compiler.scm` functions into
one executable: `expand-cond`, `filter-list` with a closure predicate, and the
native `emit!`/`emit2!` pair.  The image expands a cond form, filters a list
through a mutating closure, and emits `$1234`, all in one run:

```sh
make -C selfhost test-integration
# integration: cond + closures + emit in one image, resident and bank 2
```

The image ends at `$8309`, below the `$B000` heap boundary, and runs resident
and with `ec-pass,fl-pass,funcall1,cb1` in bank 2.  A larger image that also
carries the reader, serializer, and DOS ports reaches `$BB2D` and overlaps the
`$B800` compiler state; that front end needs the overlay linker before it can
be a single image.

## Combined reader/expand/closures/emit image

`full-front-test.scm` and `full-front-driver.scm` link the reader, cond and
quote expansion, the iterative digest, a dynamic `filter-list` closure, and
the native emitter into one executable.  Cold procedures live in the file
overlay; the resident image ends at `$9B71` and the overlay is 16,170 bytes.

```sh
make -C selfhost test-full-front
# full-front: reader/cond/quote/closures/emit overlaid, code ends $9B71, overlay 16170 bytes
```

The driver writes a 16-byte digest: the structural digest of the expansion,
the closure visit count, the filtered head value, and the three emitted bytes.
Both inputs were booted under DOS 2.5 on Atari800 and matched the host:

```text
cond  2d 00 1d 00 c4 2e 00 00 00 00 04 00 00 12 34 34
quote 07 00 02 00 80 03 04 00 0a 00 04 01 01 12 34 34
```

The overlay loader now primes the first bank-2 write.  On hardware the first
write after a DOS read is dropped; without the dummy write, overlay byte
`$4000` (the entry opcode) became zero, the CPU executed a BRK, and `ec-init`
resumed at `$4002` with a corrupted first string argument.

## Real `compiler.scm` passes through the Scheme front end

`bcomp-scheme.scm` is a prototype extension of the self-hosting core with a
small word-Scheme mode.  A `(word-scheme NAME)` declaration marks the next
procedure; inside it, plain `let`, `if`, `cond`, and implicit procedure calls
use word values instead of the explicit `let-word`/`call-word` spelling.  The
algorithm text is the unchanged source from `../atari/compiler.scm`.

```sh
make -C selfhost test-word-scheme
# word-scheme: alist-ref-default 99/42
# word-scheme: alist-set! 11/20/30/1
# word-scheme: real compiler.scm passes compiled unmodified
```

The test extracts `alist-ref-default` and `alist-set!` directly from
`compiler.scm` and compiles them with `bcomp-scheme.xex`.  `alist-set!`
exercises `cond`, one-argument `list`, recursive calls, and the update and
append paths.  The resulting XEX was booted under DOS 2.5 on the 130XE and
wrote:

```text
0B 14 1E 01     ; updated 11, preserved 20, appended 30, first key 1
```

`assoc`, `null?`, `eq?`, `caar`, and the one-argument list constructor are
native helpers in the test prelude.  `list` with one argument currently maps
to `mk-lis1`; general `list`, general word `let` bindings, and type inference
remain to be added.

The prototype is not merged into `bcomp.scm`: the self-compiled stage2 image
with this front end ends at `$C128`, over the `$B800` frame area.  The front
end must move into a bank-2 overlay before it can join the self-hosting core.
The committed `bcomp.scm` still self-hosts at the verified hashes.

### Bank-2 front-end overlay

`bcomp-overlay.scm` adds a startup loader for `D:OVERLAY.BIN`.  The
`test-word-scheme-overlay.py` test builds a stage0 compiler with
`KLUKJI_ABS_BASE=$A000`, self-compiles it, and uses `partition.py` to move the
word-Scheme helpers and the expression/statement cores into bank 2:

```sh
make -C selfhost test-word-scheme-overlay
# word-scheme-overlay: code ends $A66A, overlay 8377 bytes
# word-scheme-overlay: alist-set! 11/20/30/1 from bank 2
```

The resident image now ends at `$A66A`, below the `$B800` frame area.  The
front end occupies 8,377 bytes at `$4000` and is loaded before `collect`.
Under DOS 2.5 the partitioned compiler produced an 8,946-byte XEX
(`b72994af485f34571094e7a4cbedead70462eeef`), byte-identical to the emulator
build.  That XEX ran on the 130XE and wrote:

```text
0B 14 1E 01
```

The partition is still an offline post-process: the compiler emits an
unpartitioned image when it compiles itself.  The remaining step is a
compiler that emits its own overlay/stub layout, so the partitioned
stage2/stage3 files can be byte-identical.

### Fixed `$4000` overlay and stage2/stage3 identity

`bcomp-tramp.scm` replaces the resident `stmt-cond` body with a `$4000`
trampoline.  `test-cond-overlay.py` builds a full stage0, self-compiles stage2,
links the real `stmt-cond` body at `$4000`, and routes its resident calls
through a fixed `$B770` bank-restoring trampoline:

```sh
make -C selfhost test-cond-overlay
# cond-overlay: stage2 == stage3, 38815 bytes, overlay 590 bytes
# cond-overlay: sha1 06580f241b65f4ed2930e1efe040c8b1b623a45f
```

The resident compiler ends at `$B76C`; the 32-byte rc trampoline sits at
`$B770`, below the `$B7A7` compiler globals.  The overlay is loaded from
`D:OVERLAY.BIN` before `collect`.

Stage2 was booted under DOS 2.5 with `bcomp-tramp`'s own minified source.
It wrote a stage3 XEX; after the same fixed rc segment is appended, stage3 is
byte-identical to stage2:

```text
06580f241b65f4ed2930e1efe040c8b1b623a45f  stage2
06580f241b65f4ed2930e1efe040c8b1b623a45f  stage3 (hardware)
```

#### Combined word-Scheme overlay

`test-word-overlay-selfhost.py` places `stmt-cond`, `compile-word-stmt`,
`word-list1`, and the word `cond`/`let`/`if`/`set!` helpers into one fixed
overlay and patches the resident trampolines to the resulting entries:

```sh
make -C selfhost test-word-overlay-selfhost
# word-overlay: stage2 == stage3, sha1 4cbdc19de7a0383452766c40ccdc5446c44185ee
# word-overlay: overlay 3575 bytes; cond $4000, word-stmt $41CA, list $43B2
# word-overlay: alist-set! 11/20/30/1
```

The self-hosted stage2 compiled the real `alist-set!` source from
`atari/compiler.scm` to the same XEX as the emulator
(`b72994af485f34571094e7a4cbedead70462eeef`) on the 130XE, and that XEX wrote
`0B 14 1E 01`.  Stage2 and stage3 are byte-identical with the combined overlay
on hardware as well.

The subset is still limited to the extracted list passes.  General `list`,
`let*`, named `let`, strings, vectors, and the main compiler source remain the
next layer.

## Main-compiler `fixup-position-map` on hardware

`fixup-position-hw.scm` is the explicit-dialect form of
`atari/compiler.scm`'s `fixup-position-map`.  The **main compiler**
(`atari/compiler.scm`) compiles it with word `let`, list operations,
`label`/`goto`, and the DOS output port:

```sh
make -C selfhost test-fixup-position-hw
# fixup-position-hw: main compiler output 02/14/01/0A
```

The pass maps `((1 . 10) (2 . 20))` to `((20 . 2) (10 . 1))`.  The same XEX
was booted under DOS 2.5 on the 130XE and wrote:

```text
02 14 01 0A
```

This exercises the main compiler backend rather than `bcomp`.  The host source
spelling (named `let` and implicit calls) still needs a portable front end
before the unmodified `compiler.scm` source can take this path.

The adjacent `label-position-map` is also compiled by the main compiler,
including native `alist-set!`/`alist-ref-default`:

```sh
make -C selfhost test-label-position-hw
# label-position-hw: main compiler output 03/01/02
```

Labels `((1 . 10) (2 . 20) (3 . 10))` group to offset 10 `(3 1)` and offset
20 `(2)`.  The same XEX ran under DOS 2.5 and wrote `03 01 02`.

The main compiler now expands named `let` and `'()` in a `define-word` body,
so the unmodified `fixup-position-map` text compiles directly:

```sh
make -C selfhost test-fixup-portable
# fixup-portable: unmodified named let 02/14/01/0A
```

The same XEX wrote `02 14 01 0A` under DOS 2.5 on the 130XE.  The named loop
becomes a `let-word` with a loop label; tail loop calls become temporary word
bindings, `set-word!` updates, and `goto`.  This is the first unmodified
compiler pass body accepted by the main compiler backend.

The front end now also expands `let*` into nested word lets, removes `'()` in
target forms, and rewrites implicit calls to known `define-word` procedures.
The unmodified `label-position-map` body therefore compiles directly:

```sh
make -C selfhost test-label-portable
# label-portable: unmodified let* 03/01/02
```

The same XEX wrote `03 01 02` under DOS 2.5 on the 130XE.  `label-position-map`
uses `let*`, named `let`, alist helpers, and word calls; the two native alist
helpers are explicit-dialect, but the pass body itself is unchanged.

`portable-word` now lets the main compiler accept the unmodified alist helper
bodies.  It rewrites `eq?`/`caar`, expands `cond`/`list`, turns word `let`/
`let*` into `let-word`, rewrites word truth tests, and returnizes the body:

```sh
make -C selfhost test-alist-portable
# alist-portable: set 0B/14/01, ref 0A/63
```

The 130XE wrote the same bytes under DOS 2.5:
`alist-set!` updates key 1 to 11, appends key 2 with 20, and preserves key 1;
`alist-ref-default` returns 10 for key 1 and the default 99 for a missing key.

String and vector forms now reach the portable front end.  `portable-word`
lowers `for-each`/`lambda` bodies to target loops, selects 16-bit arithmetic
and comparisons, converts booleans, and accepts word `if`/`begin`.  The main
backend gained word-valued `if`, `vector-length`, `string-length`, `string-ref`,
`string=?`, dynamic `make-vector`, and 16-bit vector indices.

The unmodified `resolve-byte-fixups!` pass from `compiler.scm` compiles with a
400-element code vector; its low and high fixups target word offsets 300 and
301:

```sh
make -C selfhost test-vector-pass
# vector-pass: resolve-byte 05/20 at word offsets 300/301, heap 70, len 90
# vector-pass: string/vector probe 0A/4D/03/03/42/01
```

The `70 90` bytes confirm the 400-element code vector lives at heap page
`$70` with length 400.  The 130XE wrote `05 20 70 90` for the fixup pass and
`0A 4D 03 03 42 01` for the string/vector probe under DOS 2.5.  The
`resolve-byte-fixups!` body is unchanged; lists, vectors, alists, `let`,
`for-each`, `vector-set!`, and the 16-bit index path are real.  Its label and
fixup keys are now interned native symbols, and its diagnostic expression uses
real `string-append`/`symbol->string`; only `fail` still halts without printing.

Native symbols use tag 4 and are interned by `string->symbol`.  The compiler
provides `%make-symbol`, `symbol->string`, `string-append`, and `symbol?`;
interning itself is ordinary target code over the symbol table.  Quoted symbols
now lower to `string->symbol`, so `'end` in compiler source is a real interned
symbol.

The unmodified `build-label-index` pass therefore compiles directly:

```sh
make -C selfhost test-symbol-pass
# symbol-pass: intern/string-append 01/00/01/01/01/05/08
# symbol-pass: build-label-index 0A/0B/01
```

The 130XE wrote `01 00 01 01 01 05 08` for interning/string operations and
`0A 0B 01` for `build-label-index`: label offsets 0 and 5 map to 10 and 11,
and the offset-7 label becomes the interned symbol `end`.

Portable compiler code now uses signed 16-bit comparisons (`ws<`, `ws>`,
`ws<=`, `ws>=`) and lowers negative literals to two's-complement words.  This
matters for loops such as `(when (>= i 0) ... (loop (- i 1)))`, which otherwise
wrap to `$FFFF` and never terminate.  Word `vector-length`/`string-length`
also return the full 16-bit length.  Expression-position named lets inside
`portable-word` procedures are lifted to static word procedures with their
lexical captures passed as parameters.

The unmodified `compute-code-offsets` pass from `compiler.scm` compiles with a
300-byte data instruction and returns offsets 0, 300, 301, and 303:

```sh
make -C selfhost test-offsets-pass
# offsets-pass: 0/300/301/303 with high bytes 0/1/1/1
# offsets-pass: signed loop termination 01/01/03/03
```

The 130XE wrote `00 2C 2D 2F 00 01 01 01`, confirming the two-byte offsets
across the 255 boundary.  The signed-comparison probe wrote `01 01 03 03`.

The compiler also accepts word `set!`/`or` in portable code, target
`append`/`memv`, and word-valued type predicates.  This is enough for the
unmodified `fixups-on-boundaries?` and `entry-map` helpers:

```sh
make -C selfhost test-entry-map-pass
# entry-map-pass: carry 0/0/1, live 0/1/1, boundaries 1/0
```

With a deleted middle instruction, labels carried from it mark the next live
entry (`0 0 1`); without deletions all three live entries are marked
(`0 1 1`).  The boundary predicate accepts the `1/3` fixup set and rejects an
unconsumed offset.  The 130XE wrote:

```text
00 00 01 00 01 01 01 00
```

Non-recursive local `define` procedures are now inlined into their enclosing
scope, so calls such as `consume!` can mutate captured word variables without
closure boxes.  Word-valued `let-word` expressions are also supported.  This is
enough for the unmodified `decode-instructions` body.

The decode image is size-stripped: `fail` messages are replaced by a halt, and
the test uses integer opcode identities rather than the interned symbol table.
The full diagnostic build is 27.6 KB and needs banking; the stripped image is
21,995 bytes, ending at `$75EB`.  The test places the heap at `$7600` with
`KLUKJI_HEAP_BASE`, below the screen at `$8000`:

```sh
make -C selfhost test-decode-pass
# decode-pass: 3 insns, LDA arg 5, JMP $1234, 3 offsets
```

The 130XE wrote `03 05 34 12 03`: three decoded instructions, LDA immediate
argument 5, the JMP word `$1234`, and three offset-index entries.

The full un-stripped decode build keeps real symbol interning and compiles
the fail-message expressions.  It is 27,617 bytes and ends at `$8BDE`, so the
test uses a compiler-only layout: code may use the screen region, and the heap
sits at `$8C00-$9500`:

```sh
make -C selfhost test-decode-full-pass
# decode-full-pass: symbols, messages, 3 insns, offsets 5/2, 3/1
```

The 130XE wrote `03 01 05 01 34 12 01 03 05 02 01`: the LDA/JMP/RTS opcode
checks, `LDA #5`, the JMP word `$1234`, the first reversed offset entry
`(5 . 2)`, and an empty label index.  `fail` still halts rather than printing,
and `number->string` is a stub, but the interning and message-construction
paths are compiled rather than stripped.

Word `c…r` accessors (`cadr`, `caddr`, `cddddr`, and so on) now compile as
nested word `car`/`cdr`.  `KLUKJI_STATIC_ALL=1` assigns every procedure a
private static frame, removing zero-page let-arena exhaustion:

```sh
make -C selfhost test-cr-pass
# cr-pass: cadr 2, caddr 3, cddddr empty
```

The 130XE wrote `02 03 01`.

Target `case` now expands to `cond`/`eq?`, and chained comparisons such as
`(<= 1 2 3)` are expanded left-to-right:

```sh
make -C selfhost test-case-compare-pass
# case-compare: case 20/30, chains true/false, eq? true
```

The 130XE wrote `14 1E 01 00 01 01 01 01`.

Quasiquote now expands to target `cons`/`append` construction, including
`unquote` and `unquote-splicing`.  A two-argument target `append` procedure is
injected when needed, and word expressions are allowed as statements so
constructed lists can be evaluated for effect:

```sh
make -C selfhost test-qq-pass
# qq-pass: (1 2 3 4) from quasiquote and splicing
```

The 130XE wrote `01 02 03 04 01`.

One-list `map` and `for-each` with a lambda are lowered to generated static
word procedures with lexical captures; a target `reverse` is injected for
`map`.  Quoted symbols cause a target `string->symbol` interning runtime to be
injected automatically:

```sh
make -C selfhost test-map-pass
# map-pass: map 2/3/4, for-each sum 6
make -C selfhost test-sym-inject-pass
# sym-inject: quoted symbol interns, round-trips, length 5
```

The 130XE wrote `02 03 04 06` and `01 01 05`.

Named-procedure and multi-list `map`/`for-each` are also lowered, including
`(map car lst)` and two-list lambdas:

```sh
make -C selfhost test-map-general-pass
# map-general: named 1/3, two-list 11/22, for-each 33
```

The 130XE wrote `01 03 0B 16 21`.

`filter-list` is lowered for lambda and named predicates, with byte
predicates receiving the low byte and word predicates called directly:

```sh
make -C selfhost test-filter-list-pass
# filter-list: lambda and named predicate both 1/2
```

The 130XE wrote `01 02 01 01 02 01`.

Global word inference turns `define` variables with word initializers or
word assignments into `define-word`, and rewrites their `set!` calls to
`set-word!`.  Mixed byte/word expression contexts now coerce by low-byte or
zero-extension; `list?`, `integer?`, `platform-flonum?`, environment/string
number stubs, `number->string`, and `memv`/`assoc` injections are available:

```sh
make -C selfhost test-infer-coerce-pass
# infer-coerce: word global 1234, call 5, list? true/false
```

The 130XE wrote `12 34 05 01 00`.

Closure IDs are now assigned only to procedures actually used as first-class
values, not to every top-level procedure.  A 300-procedure program with one
lambda funcall compiles and runs:

```sh
make -C selfhost test-first-class-many-pass
# first-class-many: 300 procedures + lambda funcall = 3
```

The 130XE wrote `03`.

## Full compiler attempt

Compiling `atari/compiler.scm` itself as a target program now passes the whole
validator.  The full build needs both static-arena allocation and automatic
word-procedure inference for the front-end helper layer:

```sh
cd atari
KLUKJI_STATIC_ALL=1 KLUKJI_INFER_WORDS=1   ./build-game ../.opencode/tmp/empty-lib.scm compiler.scm OUT.xex
# 0 validation errors; code generation reaches $3ABA5
# ERROR: code overlaps reserved Atari memory: ends at $3aba5
```

The last validation blockers were raw calls inside `case` bodies, named lets
and word-valued helpers in normal definitions, variadic arithmetic,
non-tail named-loop calls, mutable let bindings misread as calls, and the
host `platform-*`/I/O surface.  These are now expanded or lowered before
validation:

- `case` expands before call and word rewriting.
- Named lets and procedures with wide word values are promoted to word
  procedures, and non-tail loop calls become recursive word calls.
- Automatic inference is gated by `KLUKJI_INFER_WORDS` so ordinary programs
  keep the strict byte/word diagnostics (the compiler and semantic suites
  remain 140/140 and 52/52).
- `platform-bitwise-*`, shifts, `char?`, `member`, `assv`, `max`/`min`,
  `list-ref`, `string->list`, `list->vector`, `apply` over list procedures,
  and `guard` are lowered to target forms/runtime helpers.
- DOS CIO output helpers and `platform-print1` are injected for the target.

At 0 validation errors the image is roughly 240 KB (`$3ABA5`).  That is
larger than the 130XE's entire 128 KB of RAM, so bank switching alone cannot
hold it.  The next required step is an overlay layout: keep the parser,
validator, symbol/table core, and bank switcher resident, and load colder
front-end/codegen/optimizer segments from disk on demand.  A major code-size
reduction would be needed before a purely banked image is possible.  Only
then can a native run and stage2/stage3 identity be retried.

Current target caveats: `platform-eval` and generic `apply` are stubs, so
user-defined `define-macro` transformers are not yet functional on the Atari;
`platform-print1` is a no-op, so compiler diagnostics are silent there; and
the injected DOS output helpers currently open a fixed `D2:OUTPUT.XEX` and
ignore the requested path.  These must be replaced before claiming full
self-hosting.

The three fixup resolvers are also compiled by the main compiler:

```sh
make -C selfhost test-fixup-resolvers-hw
# fixup-resolvers-hw: main compiler output 09/0a/20/14/20/0e/0a/14/20/20/00/00/00
```

The relative fixups resolve to 9/14, the absolute fixups to `$200A`/`$2014`
low and high bytes, and the byte fixups to `$0A/$14/$20/$20`; `err` is zero.
The same 13 bytes were written under DOS 2.5 on the 130XE.

## Closure values and dynamic funcall

`closure-runtime.scm` provides native closure objects (code id plus capture
slots) and mutable capture boxes.  `lower-filter-list.py` compiles the real
`filter-list` from `atari/compiler.scm` with `(pred x)` turned into a dynamic
`funcall1` dispatch.  The test passes two different closures through a vector,
so the selected predicate is not known until runtime:

```sh
make -C selfhost test-closure
# closure: filter-list, dynamic funcall, mutable capture, resident and bank 2
```

One predicate mutates a shared counter box on every call; the other captures a
read-only value.  `filter-list` returns `(1 2 3)` for the counting predicate
and `(2)` for the equality predicate, with the counter ending at 3.

The dispatch table is generated for the closure bodies in the compiled unit;
this is defunctionalized funcall, not a raw code-pointer call.

## Higher-order list operations

`lower-higher-order.py` lifts `map` and `for-each` lambdas into helper
procedures.  Captured variables become explicit word parameters, so a lambda
can read its enclosing values without a general closure object.  The test
lifts the real `emit-save-frame!` from `atari/compiler.scm` and checks a
capturing `map` lambda:

```sh
make -C selfhost test-higher-order
# higher-order: for-each lifted, map capture, resident and bank 2
```

Mutable captures and higher-order values that escape their call site still
need a real closure runtime.

## Native code emission

`lower-emit.py` extracts the compiler's `emit!`, `emit2!`, and `here` and maps
them to a native cons-updated code buffer.  `platform-native.scm` supplies the
native bitwise/shift subset used by `emit2!`:

```sh
make -C selfhost test-emit
# emit: 3 bytes 123434, resident and bank 2
```

The probe emits `$1234` after `$34`, checks the order, and exercises the
platform OR primitive.

## Native output port

`dos-output.scm` opens `D2:OUTPUT.XEX` through DOS CIO and writes it with the
same IOCB path the bootstrap compiler uses.  The probe writes `HELLO` and runs
resident and from bank 2:

```sh
make -C selfhost test-dos-output
# dos-output: HELLO written, resident and bank 2
```

## Native word equality

`w=` now emits `CMP` absolute for the high/low word bytes and preserves both
labels across the nested boolean helper.  The probe checks literal equality,
inequality, and a constructed word:

```sh
make -C selfhost test-word-eq
# word-eq: equal, unequal, and constructed-word comparisons
```

Expected bytes: `01 00 03`.

## Native static symbol table

`symbol-runtime.scm` provides reusable byte-sized symbol ids with a name
table.  `string->symbol` interns by pointer identity first, then by string
content; `sym-add` registers a name, `symbol?` validates an id, and
`symbol->string` returns its name.  The probe registers `BPL`, `BMI`, a
freshly allocated `BPL`, and `NOP`; the fresh `BPL` reuses id 1 and `NOP`
gets id 3:

```sh
make -C selfhost test-symbols
# symbols: runtime interning, ids/names, resident and bank 2
```

Expected bytes:

```text
01 02 01 01 03 00 01 01 01 00
03 4E 4F 50 03 42 50 4C
```

The DOS-built XEX matches the Python build byte-for-byte.

## Symbol lowering and branch inversion

`lower-invert.py` extracts `invert-branch-op` from `atari/compiler.scm`,
assigns the quoted opcode symbols stable numeric ids, rewrites the `case`
datums, and turns the host error path into an `err` flag.  The pass is compiled
resident and from bank 2:

```sh
make -C selfhost test-invert-branch
# invert-branch: BPL..BEQ inverted, resident and bank 2
```

The DOS-built XEX matches the Python build byte-for-byte and inverts
`BPL..BEQ` to `BMI,BPL,BVS,BVC,BCS,BCC,BEQ,BNE`, with `NOP` setting the error
flag.

`conditional-branch?` uses the compiler's quoted opcode list and native
`memv`.  The quoted names are interned at runtime with `string->symbol` and
the resulting ids form the membership list:

```sh
make -C selfhost test-cond-branch
# conditional-branch: runtime-interned symbol list, resident and bank 2
```

Both builds return 1 for `BPL..BEQ` and 0 for other ids.  The DOS-built XEX
matches the Python build byte-for-byte.

## Non-tail funcall frame preservation

The full compiler now saves the current procedure frame around a non-tail
`funcall` and lays out word parameters with the correct byte spacing.  Without
those fixes, dynamic calls could overwrite live word parameters, and adjacent
word procedures/globals could share zero-page bytes.  The probe uses the
compiler's actual `all?`/`any?` logic with both static and captured predicate
closures:

```sh
make -C selfhost test-closures
# closures: captured/static predicates through recursive all?/any?
```

Static and captured closures now traverse recursive word procedures
correctly.

## Named-let lowering

`lower-named-let.py` extracts the optimizer's `fixup-position-map` from
`atari/compiler.scm` and turns its tail-recursive named `let` into a native
loop with word globals.  The result reverses `(label . position)` pairs:

```sh
make -C selfhost test-named-let
# named-let: fixup-position-map reversed pairs, resident and bank 2
```

The DOS-built XEX matches the Python build byte-for-byte.  This is closure
elimination for the named-let form used throughout the compiler, not general
first-class closures.

## Native `case`

The bootstrap now compiles byte `case` with single or multiple datums and an
`else` clause.  The probe is compiled resident and partitioned:

```sh
make -C selfhost test-case
# case: 10/20/20/30, resident and bank 2
```

## Remaining gap to the full main compiler

The full `../atari/compiler.scm` is 5,409 lines and depends on the host Scheme
for file I/O, macro evaluation, and the optimizing back end.  It also uses
strings, lists, vectors, closures, floats, bank switching, and IRQ handlers.
Those features do not fit in the roughly 32 KB resident code window together
with the compiler core.  The next architectural step is a segmented
executable: keep parsing/validation/tables resident and place cold feature
code (macro expansion, strings/lists/vectors, closures, floats) in banked
overlays with fixed trampolines.  Until that linker/overlay layer exists,
`bcomp.scm` is the self-hosted core, and the full compiler remains the host
tool.
