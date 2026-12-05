# Compact bootstrap plan

## Why the native full compiler is not the bootstrap path

Compiling `atari/compiler.scm` to native 6502 was measured with the target
entry point reachable.  The release image (validation stripped) is
**1,117,837 bytes across 682 procedures**, before startup data.  That is more
than eight times the 130XE's entire 128 KB RAM, so neither stripping nor a
16 KB bank window can make it fit.

The measured accumulation is:

| Category | Bytes | Share |
| --- | ---: | ---: |
| front-end rewriting | 287,242 | 32.6% |
| code generation/emission | 177,278 | 20.1% |
| other compiler helpers | 162,221 | 18.4% |
| generated `map` loops | 117,128 | 13.3% |
| generated named-let loops | 94,438 | 10.7% |
| 6502 emission primitives | 20,762 | 2.4% |
| driver/analysis | 10,820 | 1.2% |
| runtime helpers | 7,453 | 0.8% |
| validation | 3,966 | 0.5% |

The generated loops alone are 211 KB.  The architecture pays native-code
cost for every rewritten form and every lifted loop.  The lesson is not to
strip the 1 MB image; it is to keep the compiler small by construction.

## Compact base

`bcomp.scm` is the compact, general, self-hosting core.  It is 63,928 bytes
of source, produces a 27,200-byte stage1, and self-hosts to a 37,858-byte
stage2.  The stage2 and stage3 hashes are stable:

```text
9f321f402717c32564cb25fdf97a8d7e2bb99c36  bcomp-stage1.xex
6ab84529e80b763f323c343e86e961d95e7fac35  stage2/stage3
```

The compact path extends this core feature by feature.  The main compiler
stays the host-side full compiler until the compact core can take over.

## Budgets

The current gate is:

```text
stage1 <= 28,672 bytes   (currently 27,200)
stage2 <= 39,936 bytes   (currently 37,858)
```

After the resident budget is exhausted, cold features must move into a bank-2
overlay.  The overlay budget is one 16 KB bank; the resident code must stay
below `$B3D5` as in the bcomp memory map.

Every feature lands with:

1. a hardware or emulator test,
2. a bcomp self-host (stage2/stage3 identity),
3. a size report against these budgets.

### Naming rule

bcomp compares identifiers in an eight-character name field.  Two
procedures whose names share the same first eight characters collide in
stage2 even if the host compiler accepts them.  New names must be at most
eight characters or have a unique eight-character prefix.  Run
`rename_long.py` and reject its `collisions` report before adding a feature.
The first `let-word` attempt failed exactly this way: `stmt-let-word`
collided with `stmt-let`; renaming it to `stmt-lw` restored stage2/stage3
identity.

## Feature ladder

Start with the smallest missing language concepts and keep each step
reversible:

1. general word `let`/`let*` bindings,
2. named `let` with tail loop calls,
3. quoted atoms and list data,
4. macro expansion,
5. floats and mixed numeric coercion,
6. type inference/lowering from the portable source dialect,
7. optimizer/codegen features.

Do not add a feature whose code cannot fit the resident budget or a single
bank-2 overlay.  If a feature needs more, first compact the representation
(e.g. bytecode/table-driven lowering) rather than growing native code.

## Resident ceiling and first overlay

Stage2 currently ends at `$B6E7`; compiler globals begin at `$B7A7`.
That leaves **192 bytes** of resident headroom.  A word-`<`/`>` prototype
added 598 bytes and produced stage2 code ending at `$B93D`; it crashed at
`$B7C5` when it overwrote compiler globals.  The budget gate now enforces the
real code-end boundary, not just file size.

The next feature must therefore move cold code to bank 2.  Measured
procedure sizes from the bcomp map include:

| Procedure | Bytes |
| --- | ---: |
| `stmt-cas` | 676 |
| `sl-add` | 661 |
| `c-wvar` | 602 |
| `c-colp` | 549 |
| `stmt-let` | 567 |
| `c-colv` | 509 |
| `word-bin` | 486 |
| `word-lt` (prototype) | 541 |

Moving `stmt-cas` and `stmt-let` would free roughly 1.2 KB before loader and
trampoline costs, enough for word comparisons and the next named-let attempt.
The existing `partition.py`/`bcomp-overlay.scm` tooling is the starting point;
it must be ported to the current bcomp.

## Bank-2 cold-overlay prototype

`bcomp-overlay2.scm` ports the overlay loader to the current compact core
(word `let`, loader, DOS overlay open, bank-2 copy).  `partition.py` moves
`stmt-cas` and `stmt-let` out of the resident image:

```sh
make -C selfhost test-cold-overlay
# cold-overlay: partitioned stmt-cas, stmt-let
#   (1411 file-backed bytes at $4000, 1243 resident bytes saved)
# cold-overlay: partitioned stage1 compiled word-let -> 7
# cold-overlay: overlay 1412 bytes, stage2 raw 39297 bytes (needs linkage)
```

The partitioned stage1 executes both cold procedures from bank 2 and compiles
a real program.  The unpartitioned stage2 with the loader is 39,297 bytes and
crashes at `$B7C5`, confirming that the next step is not another language
feature but stage2 overlay linkage.

The raw stage2 still needs a fixed trampoline/runtime segment shared by
stage2 and stage3 (the `test-cond-overlay.py` pattern).  Once that linkage is
in place, stage2/stage3 byte identity can be checked again, and only then
should `w<`/`w>` or named `let` be added to the compact core.

## Overlay self-host and hardware identity

`test-cold-overlay-selfhost.py` now closes the overlay loop:

- builds stage0 from `bcomp-overlay2.scm`;
- replaces `stmt-case`/`stmt-let` with bank-2 stubs in the self-source;
- compiles the two real bodies as `cas-ext`/`let-ext`;
- links them at `$4000` with trampolines to the shared `$B770` RC segment;
- compiles stage2, runs it on the same source, appends the same RC segment,
  and compares stage3.

```sh
make -C selfhost test-cold-overlay-selfhost
# cold-overlay-selfhost: stage2 == stage3, 38194 bytes, overlay 1411 bytes
# cold-overlay-selfhost: sha1 e888e4d895058e5507330af03df11b6e43ca856c
# cold-overlay-selfhost: stage2 compiled word-let -> 7
```

The 130XE ran the same partitioned stage2 with `D:OVERLAY.BIN`; it wrote a
stage3 raw image that, after the identical RC append, matches stage2
byte-for-byte:

```text
stage2   38194 e888e4d895058e5507330af03df11b6e43ca856c
stage3hw 38194 e888e4d895058e5507330af03df11b6e43ca856c
IDENTICAL
```

The hardware build also compiled `word-let-test.scm` to a program that
returned `7`.  This is the first verified bank-2 self-host identity for the
compact core.

## Word comparisons and expanded cold overlay

The overlay now contains eight parameterless statement builders:

```text
stmt-case, stmt-let, stmt-lw, stmt-if,
stmt-while, stmt-begin, stmt-when, stmt-unless
```

`compile-word` remains resident, but the overlay is 3,098 bytes and stage2
still self-hosts with unsigned word `<` and `>`:

```text
cold-overlay-selfhost: stage2 == stage3, 38113 bytes, overlay 3098 bytes
cold-overlay-selfhost: sha1 22a1b34b38796db8f461978ba43eb2efc4d50b00
cold-overlay-selfhost: stage2 compiled word-let -> 7
cold-overlay-selfhost: stage2 compiled w</w> -> 1/0/1/0
```

Hardware reproduced both the comparison results and identity:

```text
hardware w</w>: [1, 0, 1, 0]
stage2   38113 22a1b34b38796db8f461978ba43eb2efc4d50b00
stage3hw 38113 22a1b34b38796db8f461978ba43eb2efc4d50b00
IDENTICAL
```

Named word `let` was attempted in this overlay.  Its binding setup, one-shot
body, and label generation work, but tail-loop arguments still evaluate to
zero, so it is not committed.  The next step is to fix the loop-call
argument/local lookup (or move `stmt-lc` and its state into the overlay with
an explicit ABI), then retry named let.

## Host-side named-let desugaring

The target named-let ABI remains broken, but the front-end can desugar named
loops before the compact compiler sees them.  `desugar-named-let.scm` rewrites

```scheme
(let-word loop ((i init) (acc init)) ...)
```

into an explicit `let-word` + label/goto loop.  Loop calls evaluate all
arguments into fresh word temporaries, assign the loop variables only after
all arguments are evaluated, and jump back.  This preserves simultaneous
assignment without target named-let support.

```sh
make -C selfhost test-named-let-desugar
# named-let-desugar: host lowering compiled 0..4 sum = 10
```

The compact overlay self-host is unchanged:

```text
cold-overlay-selfhost: stage2 == stage3, 38113 bytes, overlay 3098 bytes
cold-overlay-selfhost: sha1 22a1b34b38796db8f461978ba43eb2efc4d50b00
cold-overlay-selfhost: stage2 compiled word-let -> 7
cold-overlay-selfhost: stage2 compiled w</w> -> 1/0/1/0
```

The next step is to broaden this host lowering (expression-position named
lets, list/vector/string forms, type annotations) and run it over the main
compiler source before feeding the compact compiler.

## Main-source desugaring attempt

The host desugarer now handles both explicit-return and value-return named
lets.  Running it over `atari/compiler.scm` rewrites 73 named loops and
produces a 220 KB source with no reader errors.

Feeding that source to the compact compiler gets past collection but stops
with the first unsupported forms:

```text
err 8, token "define" (length 6)   ; local define inside a procedure body
err 6, token "make..." (length 11) ; make-vector/make-string in byte context
```

Both desugared named-let cases compile and return 10:

```text
named-let-desugar: explicit return -> 10
named-let-desugar: value return -> 10
```

The next browser blockers are therefore local-define lowering and `make-*`
word construction/type inference, not named let.

## Local-define lowering and main-source retry

The host desugarer now inlines non-recursive local procedure defines: it
collects `(define (f args) body)` inside a body, removes the definitions,
and replaces calls with `let-word` bindings for the arguments.

```sh
make -C selfhost test-named-let-desugar
# explicit return -> 10
# value return -> 10
# local define -> 7
```

Running the desugarer over `atari/compiler.scm` still lowers 73 named loops
and now removes the three known local helper defines.  The compact build
still reports `err 8` on a `define` token and `err 6` on a `make-*` token, so
there is at least one additional nested define/generated form and the
`make-vector`/word-construction gap remains.

The overlay self-host and stage2/stage3 identity are unchanged.

## Quote/list and make-vector runtime layers

The host desugarer now lowers proper quoted lists of integers, booleans, and
characters into explicit `cons` chains, and lowers `(make-vector n init)` to
a word runtime helper built on `vector-alloc`/`vector-set!`.

```sh
make -C selfhost test-runtime-layers
# runtime-layer quote-list-test -> 2
# runtime-layer make-vector-test -> 9
```

The Makefile test prepends `native-runtime.scm`; `make-vector` additionally
uses `make-vector-runtime.scm`.

Still missing for the main compiler source: quoted symbols, strings, vectors,
quasiquote, and runtime symbol interning.  Local defines and value-returning
named lets are already handled by the host pass.

## Static symbols and quasiquote

Quoted symbols are assigned stable integer IDs by the host desugarer, and
basic quasiquote expands to `cons`/quote forms before lowering.  A probe with
`'(foo 1 bar)` and `` `(baz 2 quux) `` returns `1/1` for the two symbol
comparisons.

```sh
make -C selfhost test-runtime-layers
# runtime-layer quote-list-test -> 2
# runtime-layer make-vector-test -> 9
# runtime-layer symbol-quote-test2 -> 257
```

Still missing: dynamic `string->symbol`/`symbol->string` interning, quoted
strings and vectors, and non-static quasiquote splicing.  The main compiler
source needs the dynamic symbol table in addition to these static IDs.

## Dynamic symbols, strings, and vector constants

The target prelude now has a runtime symbol table:

- `sfl` builds a string from a list of character codes.
- `s2y` interns a string and returns a numeric symbol ID.
- `y2s` maps an ID back to its string.
- `seq` compares strings.
- `vfl` builds a vector from a list.

Host lowering now rewrites quoted symbols and quoted/bare strings and
vectors to these runtime calls.  Runtime-layer probes pass:

```text
runtime-layer quote-list-test -> [2, 0]
runtime-layer make-vector-test -> [9, 0]
runtime-layer symbol-quote-test2 -> [1, 1]
runtime-layer string-vector-quote-test -> [98, 9, 104]
runtime-layer symbol-runtime-test -> [97, 98, 1, 1, 1, 1]
```

Retrying `atari/compiler.scm` with the native, symbol, and make-vector
preludes now crashes the compact compiler at `$38F3` with no output/error
byte, rather than reaching the earlier `err 8`.  The remaining blocker is no
longer quote/string/vector constants; it is a compiler-capacity or
unsupported-main-source-form limit (tables, macros, include forms, or code
generation).

## Main-source $38F3 diagnosis

Instrumenting the compact compiler on the desugared main source with runtime
preludes shows:

```text
def-count 60, proc-count 170, glob-count 146
compile-pass markers: 1 (start), 2 (after compile-defs), 3 (after glob-init)
marker 4 (finished) not reached
pc $3ADC after 300M steps, output 0, err 0
```

So the earlier `$38F3` is a stall/step-limit in **top-level code emission**,
not a table overflow.  The host lowering expands quoted compiler data into
large runtime `cons`/string/vector constructor expressions, making top-level
initialization enormous.  The next step is a static data/quote representation
or module-by-module loading, not more runtime constructors.

## Static symbol-table initialization

Quoted symbols now lower to compile-time IDs, and the dynamic runtime symbol
table is initialized once per unique symbol:

```text
runtime-layer symbol-quote-test2 -> [1, 1]
runtime-layer symbol-runtime-test -> [97, 98, 1, 1, 1, 1]
```

The generated initialization is placed after all definitions and before
executable forms, preserving bcomp's definition-first convention.

Retrying the full desugared main source with this static symbol table still
stalls during top-level code emission:

```text
pc $3D05 after 300M steps, output 0, err 0
```

Per-occurrence strings/vectors and the remaining large tables still expand
into runtime constructors.  A true static data representation or modular
loading is still required before the main source can finish.

## Static constant table (`kcv`)

Quoted lists, strings, and vectors are now interned into one runtime constant
vector:

- each unique constant is initialized once after definitions;
- occurrences become `(vector-ref kcv id)`;
- symbol names reuse the same string constants.

Runtime-layer probes all pass:

```text
quote-list [2, 0], make-vector [9, 0], symbol-quote [1, 1],
string-vector [98, 9, 104], symbol-runtime [97, 98, 1, 1, 1, 1]
```

The full main source still stalls in top-level emission:

```text
desugared source 359817 bytes
pc $7AD9 after 300M steps, output 0, err 0
```

The constant table reduces per-occurrence constructors, but the compact
compiler must still compile every initialization form.  A binary data segment
or module loader is required to move the constant table out of source code.

## Binary constant blob

Quoted constants are now serialized into a native-layout blob instead of
source initialization forms:

- `kcv` points at a vector of constant pointers;
- lists use the runtime cons layout, strings tag 1, vectors tag 2;
- the test harness loads the blob into target memory at `$A000`.

All runtime probes pass with the blob:

```text
quote-list [2, 0], make-vector [9, 0], symbol-quote [1, 1],
string-vector [98, 9, 104], symbol-runtime [97, 98, 1, 1, 1, 1]
```

Main-source retry:

```text
desugared source 217974 bytes, constant blob 85174 bytes
1B steps: pc $7ADF, output 0, err 0
```

So the source-level constructor explosion is gone, but the compact compiler
still stalls during top-level emission.  The next requirement is module
splitting/loading or larger compiler tables, not more constant lowering.

## Host higher-order lowering and alpha-renaming

The host front-end now lowers `map`/`for-each` to generated helper
procedures and alpha-renames every source definition, local binding, and
label to a unique eight-character name.  Quoted data is left untouched.

A probe with deliberately long, colliding procedure names plus `map`,
`for-each`, and multiple labels returns:

```text
runtime-layer host-ho-test -> [7, 0, 6, 0]
```

All earlier runtime-layer probes still pass.  Running the host pass over
`atari/compiler.scm` now produces a 215,477-byte source with:

```text
defs 617  unique-prefixes 617  collision-groups 0
```

This removes the eight-character table collisions that previously collapsed
the main source to a much smaller procedure count.

## Larger global table

The compact core had 128 global table entries at `$5000-$5800`; the main
source needs 147 globals.  The local table moved from `$5800` to `$5A00`,
giving the global table `$5000-$5A00` (160 entries) and leaving
`$5A00-$6000` (96 entries) for locals.

The overlay self-host still closes:

```text
cold-overlay-selfhost: stage2 == stage3, 38113 bytes, overlay 3098 bytes
cold-overlay-selfhost: sha1 4b9c856010c32c837459b15a632df8b3b9aa5a73
cold-overlay-selfhost: stage2 compiled word-let -> 7
cold-overlay-selfhost: stage2 compiled w</w> -> 1/0/1/0
```

The main source still does not compile.  After the table fix, the compact
compiler reaches top-level emission and stops with `err 4`; the first
unresolved `call` token is `vector-ref`.  This is not a constant-data or
table-capacity problem:

- bcomp treats `(define ...)` procedures and globals as byte-sized, but the
  main source uses `define` for word procedures and word initializers.
- bcomp word procedures require explicit `return-word`; the main source relies
  on implicit value returns.
- bcomp supports `let`/`let-word` only in statement position; the main source
  has word `let` initializers at top level and in expressions.
- bcomp does not understand `caar`/`cadr`/`caddr`, `append`, `length`,
  `assoc`, `null?`, and similar R7RS calls without a host lowering.

The main compiler already infers word procedures, word globals, and return
conventions in `analyze-program!`/`word-procedure-body?`/`returnize-word`.
The next real step is to feed that inferred type/return information into the
host lowering so it emits `define-word`/`call-word`/`return-word` and
word-`let` where required, rather than treating the main source as an
untyped bcomp program.

## Scoped Atari subset decision

The full main compiler is not built for the 130XE.  The Atari side is the
documented core subset in `ATARI-SCOPE.md`: byte/word procedures, statement
lets, conditionals, loops, lists/strings/vectors, quoted data, host-lowered
`map`/`for-each`, and bank-2 cold procedures.  The full compiler remains the
host build in `atari/compiler.scm`.

`make -C selfhost test-scoped-atari` verifies:

```text
runtime-layer scoped-atari-test -> [63, 0, 222, 0, 3, 0]
cold-overlay-selfhost: stage2 == stage3, 38113 bytes, overlay 3098 bytes
cold-overlay-selfhost: sha1 4b9c856010c32c837459b15a632df8b3b9aa5a73
scoped-atari: core subset and overlay self-host verified
```

## Typed lowered-source dump

The host compiler already infers word procedures, word globals, and return
conventions.  `selfhost/dump-lowered.scm` exposes those lowered forms so the
compact pipeline does not have to guess byte/word types:

```sh
make -C selfhost test-lowered-main
# lowered-main: 868 definitions, 652 define-word, 5423 call-word,
#               1492 return-word, ...
# lowered-main: compile-stmt/compile-expr are word procedures
```

The dump prints two sections:

- `LOWERED-BEGIN`: the full typed/lowered source (869 definitions).
- `LIVE-BEGIN`: the forms left after whole-program dead-code elimination.

Without a target entry point the live section is only constants and runtime
helpers (138 definitions), because `compile-program` itself is not called by
the input program.  A self-hosting image therefore needs an Atari driver that
calls the compiler; otherwise dead-code elimination removes the compiler
pipeline.  The full lowered source still contains closures (`make-closure`/
`funcall`) and exceeds bcomp's 256-procedure table, so an entry-point driver,
closure lowering, and a larger or modular procedure table are the remaining
full-compiler prerequisites.

## Full compiler capacity measurement

The typed lowered source has 869 definitions.  A 768-procedure table is
large enough, but the **reachable** compiler is 671 procedures (from
`compile-program` plus top-level calls), still far above the current
256-entry table:

```text
total-defs 869
reachable 671
top-calls 1
```

A 768-entry prototype was built by splitting procedure entries across bank 1
(0-255) and bank 3 (256-767).  It validates and compiles small programs after
reverting the lbase helper to the byte ABI, but the full overlay extension
still jumps into data at `$80E3`.  The prototype is not committed to `main`;
the remaining work is the enlarged table's label/lbase/branch ABI or a
module split that keeps each image under 256 procedures.

The reusable type/return dump is committed: `dump-lowered.scm`,
`reach-lowered.scm`, and `test-lowered-main.py`.
