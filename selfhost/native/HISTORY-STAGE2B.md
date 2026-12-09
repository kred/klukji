# Stage 2b layer 1: cond/case/when/unless, full begin, and/or

> Archived Stage 2b design/probe log. Current state:
> [`STATUS.md`](STATUS.md); full chronology: [`HISTORY.md`](HISTORY.md).


Goal: K0 source can use `when`, `unless`, `cond`, `case`, multi-form
`begin`, and `and`/`or` without the host lowerer.  Acceptance: an
emulator probe compiled by K0SELF, K0SELF self-host fixpoint, and
TETRIS.XEX regression.

## Why token expansion

K0 already has `if`, `while`, `begin`, `and`, `or`, `set!`, and the
existing expression/statement code generators.  Layer 1 needs no new
6502 code shapes; it only needs to rewrite the new surface forms into
those primitives before code generation.  A token-level expander is
therefore much smaller and safer than new branch/label generators.

## Expansions

```scheme
(when c b ...)        => (if c (begin b ...) 0)
(unless c b ...)      => (if c 0 (begin b ...))
(cond (t b ...) ...)  => nested (if t (begin b ...) rest)
(cond (else b ...))   => (begin b ...)
(case k (d ... b ...) ... (else b ...))
                      => nested (if (= k d) (begin b ...) rest)
```

`case` clauses with several datums expand to an `or` of `(= k d)`
tests, or nested `if`s.  The key expression is evaluated once for the
first comparison; later comparisons re-evaluate it unless the key is a
symbol.  Layer 1 documents this; a temp-binding version can come with
`let`.

`and`/`or` already short-circuit in K0 expression code.  "Full
`begin`" means any of the new forms may contain several body forms;
the expander wraps them in `begin`.

## Implementation shape

1. Add keyword matchers for `when`, `unless`, `cond`, `case`, `else`
   (IDs 32-36), called from `tclass`.
2. After a complete top-level form is tokenized and before `compf`,
   run `expand1`: a scan of the token array at `$7000/$7200/$7400`
   that rewrites the new keywords into existing tokens.  The scan is
   recursive over parentheses and uses the existing 255-token form
   budget.
3. The expander is a separate S0 module, `layer1.s0`, appended to K0.
   Its generated code size must stay <= 8 KB; the current resident is
   18,031 bytes, below the 32 KB resident budget.
4. Probes: `stage2b-when.s0`, `stage2b-cond.s0`, `stage2b-case.s0`,
   each poking a result to `$0900`; run under the K0 emulator and
   K0SELF.
5. Self-host: K0SELF recompiles `compiler.s0` byte-identically.
6. Tetris: rebuild `TETRIS.XEX` and rerun the 27 game probes.

## Overlay note

The layer is developed as a separately measured S0 module.  The current
resident has 14 KB of headroom, so the first landing is resident; the
module boundary leaves it movable to a banked/8 KB overlay once the
resident approaches the 32 KB budget.  A true banked overlay requires
the resident/trampoline split and a loaded-module format; that work is
tracked separately so it does not regress the proven compiler.

## Status (landed)

Layer 1's surface forms are now covered by the lowering front end:
`cond`, `when`, `unless`, `case` (single/multi datum plus `else`),
multi-form bodies wrapped in `begin`, and `and`/`or` left to K0's
short-circuit expression code.

Evidence:

```text
python3 selfhost/native/tests/run-stage2b-layer1.py
layer1 probe 623 bytes, $0900..$0903 = [20, 7, 9, 1]
PASS: cond/when/unless/case + multi-form begin + and/or
```

K0SELF self-host remains byte-identical (18,031 bytes, sha256
`5b53e0b4...`), and the Tetris lowering is unchanged (229 forms, 222
symbols); the core game probes pass.

## Layer 1 `$8000` overlay (landed)

The resident now loads and calls a real overlay module:

- At startup K0 opens `D1:LAYER1.BIN` on IOCB2 and copies it to
  `$8000`.  The copy trampoline is four bytes at `$B500`
  (`STA $8000; RTS`); the loader patches only the destination operand.
  It cannot live at `$0500` because K0 clears globals `$0400-$05FF`.
- Before each `compf`, K0 writes the current token count to `$B401`,
  calls `JSR $8000`, and reads the updated count back.  The token
  arrays are the existing `$7000/$7200/$7400` pages.
- `expander.scm` is compiled by the host compiler at origin `$8000`
  (`build-game -o 32768 -l 40960`), and `build-expander.py` extracts the
  raw image to `expander.bin`.  The module is **8,023 bytes**, well under
  the 8 KB overlay budget, with scratch tokens at `$B600-$B8FF`.
- It rewrites `when`, `unless`, `cond`, and `case` into K0's existing
  `if`/`begin`/`and`/`or`/`=` primitives, including multi-form bodies,
  nesting, complex `case` keys, and `cond` without `else`.

Evidence:

```text
python3 selfhost/native/build-expander.py
expander.bin 8023 bytes (origin $8000, limit $A000)

python3 selfhost/native/tests/run-stage2b-layer1-overlay.py
layer1 overlay probe 504 bytes, $0900 = 42 (want 42)
PASS: when/unless/cond/case + multi-form body + nesting through $8000

K0M4_LOADER.XEX 18,640 bytes
self-host cmp: IDENTICAL
sha256 d4e7c3c91122c2cd3529561fb359bbd4b87a40093e63b25cab5527c9f37a008a
m4-tests: 34/34 passed
TETRIS.XEX 23,993 bytes, $2000-$7DAC
sha256 e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
cmp with host TETRIS.XEX: IDENTICAL
DOS 2.5 compile: same TETRIS.XEX byte-identical
```

Stage 0 stays deliberately minimal: it builds the 18,044-byte base
K0, and that base K0 builds the 18,640-byte loader K0.  Expanding
Stage 0 to compile the loader image directly is not a goal; Tetris is
a Stage 2 regression target, not a Stage 0 target.


## Layer 2 status

`let*`, `letrec`, named `let`, and internal `define` are now lowered by
the real `$8000` overlay as well as by the host front end:

```text
python3 selfhost/native/tests/run-stage2b-layer2-overlay.py
layer2 overlay probe 223 bytes, $0900..$0903 = [5, 5, 10, 7]
PASS: let* + letrec + named let + internal define through $8000
```

Bindings lower to globals (`set!`); `letrec` zero-initializes first;
internal `define` becomes `set!`; named `let` lowers the standard
`(if test (loop args) base)` shape, including a `begin`-wrapped then
branch with statements before the recursive call, a base-less
`when`/inverted `unless` body, an inverted `if`, a `cond` body
(first clause loops/`else` base, exit clause(s) first with `else` or
tested loop clause via a cond-to-if transform), to a `while` with
reverse-order updates.  This is enough for the layer-2 probes but not
lexical scoping; closures are layer 3.  The combined layer-1/2 overlay
is 7,798 bytes.  `run-stage2b-layer2b-named.py` checks the begin
branch and `run-stage2b-layer2c-when.py` the base-less `when` body;
`run-stage2b-layer2d-unless.py` the inverted `unless` body (all give
`$0900 = 10`);
`run-stage2b-layer2f-inverted.py` checks the inverted `if` and
`run-stage2b-layer2g-cond.py` the `cond` body (`[10,110]`) and
`run-stage2b-layer2h-cond2.py` the exit-first `cond` and
`run-stage2b-layer2i-cond3.py` the tested-loop `cond` (both `[10,100]`).

K0 now stages call arguments on the stack and pops them into the
callee's slots in reverse, fixing recursive multi-argument calls
(`m4-retargs`: sum 5 0 = 15).  The byte-estimated splitter keeps
oversized data initializers under the 1 KB form buffer.  The full
27/27 game-probe suite passes with this compiler, and the complete
Tetris source compiles under DOS 2.5 to a byte-identical TETRIS.XEX.

Layer 1 now runs through the real `$8000` overlay described above;
layers 2+ still enter through the host lowering front end until their
overlay modules are written.


## Layer 3a status: named-procedure funcall

`funcall` on named procedures is lowered in the real overlay.  A
procedure symbol used directly becomes a call; a variable holding a
procedure symbol id becomes a static dispatch chain over the known
defuns.

```text
python3 selfhost/native/tests/run-stage3-funcall-overlay.py
layer3a funcall probe 153 bytes, $0900..$0901 = [7, 9]
PASS: dynamic named-procedure funcall through the overlay
```

This covers zero-argument named procedures only.  `lambda`, captures,
argument passing through `funcall`, and the `$0B00` closure table are
still layer 3b.


## Layer 3b status: named lambda slice

A top-level `(define name (lambda (params) body...))` is rewritten to
`(defun name (params) body...)`; a direct `(funcall name arg...)` is
rewritten to `(name arg...)`.

```text
python3 selfhost/native/tests/run-stage3b-lambda-overlay.py
layer3b lambda probe 89 bytes, $0900 = 7
PASS: (define f (lambda ...)) + (funcall f arg) through the overlay
```

This is not yet general closures.  Anonymous lambdas, captures,
argument-carrying dynamic `funcall`, and the `$0B00` closure table are
still open.


## Layer 3c status: dynamic funcall with arguments

The overlay now passes arguments through the dispatch chain for a
variable holding a procedure id.

```text
python3 selfhost/native/tests/run-stage3c-funcall-args-overlay.py
layer3c funcall-args probe 188 bytes, $0900 = 7
PASS: dynamic funcall with arguments through the overlay
```

Arguments are re-evaluated in each candidate branch; evaluating once,
anonymous lambdas, captures, and the closure table remain open.


## Layer 3d status: closure ABI runtime validated

A hand-written `$0B00` closure entry plus dispatcher is verified:

```text
python3 selfhost/native/tests/run-stage3d-closure-abi.py
layer3d closure ABI probe 269 bytes
entry $0B00 = [0, 27, 0, 1, 0], $0900 = 7
PASS: $0B00 code/PB/arity + argument dispatch + return
```

The compiler still has to generate these entries, lift anonymous
lambdas, and implement capture copy/writeback.


## Layer 3g status: generated closure entries

`(closure proc arity capture...)` is expanded by the overlay into a
real `$0B00` entry (code address, PB base, arity, capture count,
captures) and returns a static id.

```text
python3 selfhost/native/tests/run-stage3g-closure-generated.py
layer3g closure-generated probe 646 bytes
entry $0B00 = [3,32,0,1,1,7], $0900..$0902 = [8,9,7]
PASS: compiler-generated $0B00 entry + argument + capture writeback
```

This is a one-argument/one-capture slice; anonymous lambda lifting and
multi-capture/argument dispatch remain.


## Layer 3h status: nested closures

Explicit closure ids make nested closures distinct:

```text
python3 selfhost/native/tests/run-stage3h-nested-closure.py
layer3h nested-closure probe 678 bytes
entry0 [3,32,0,1,0], entry1 [37,32,1,1,1,5], $0900 = 8
PASS: nested closure capture/dispatch through generated $0B00 entries
```

Anonymous lambda lowering and general multi-argument/multi-capture
dispatch remain.


## Layer 3i status: anonymous lambda lifting

`lift-closures.py` lifts `lambda` forms to hidden defuns plus
`(closure id proc arity captures...)` entries.

```text
python3 selfhost/native/tests/run-stage3i-lambda-syntax.py
layer3i lambda-syntax probe 691 bytes, $0900 = 8
PASS: anonymous lambda + nested capture through K0 closures
```

The probe is a nested make-adder `((make-adder 5) 3)`, exercising
anonymous lambdas, capture creation, and closure dispatch.  General
multi-argument/multi-capture dispatch remains.


## Layer 3j status: multi-argument/multi-capture dispatch

The dispatcher loops over arity and capture count; `call1..call4`
helpers store evaluated arguments once in `$0AE0`.

```text
python3 selfhost/native/tests/run-stage3j-multi-closure.py
layer3j multi-closure probe 1054 bytes
entry0 [3,32,0,2,2,5,10,0], entry1 [43,32,4,2,0,0], $0900 = 18
PASS: two args + two captures through generated $0B00 entries
```

`((make-adder2 5 10) 1 2) = 18`.  Lambda lifting is still external
`lift-closures.py`; moving it into K0 remains.


## Layer 4a status: word arithmetic/compare

```text
python3 selfhost/native/tests/run-stage4-word.py
layer4 word probe 449 bytes
$0900..$0902 = [1, 30, 1]
PASS: 16-bit word add/compare in K0-compiled S0
```

Explicit byte pairs add/compare correctly (`0x1234 + 0x0BCD = 0x1E01`).
The `define-word`/`return-word` surface forms and word locals are still
open.


## Layer 4b status: define-word and return-word

```text
python3 selfhost/native/tests/run-stage4b-word-define.py
layer4b define-word probe 210 bytes
$0900..$0901 = [1, 30]
PASS: word params + w+ + return-word through K0
```

`define-word` word parameters lower to low/high byte parameters;
`return-word` leaves low in A and high in `wrh`.  Word-typed locals and
the rest of the word library remain.


## Layer 4c status: let-word locals

```text
python3 selfhost/native/tests/run-stage4c-word-local.py
layer4c word-local probe 309 bytes
$0900..$0901 = [2, 30]
PASS: word-typed let-word locals through K0
```

Word locals lower to fresh low/high globals; long forms are line-split
under K0's 200-character limit.  The full word library remains.


## Layer 4d status: word calls and comparisons

```text
python3 selfhost/native/tests/run-stage4d-word-calls.py
layer4d word-calls probe 749 bytes
$0900..$0903 = [0, 30, 1, 30]
PASS: word calls, subtraction, comparison, let-word through K0
```

`w+`, `w-`, `w<`, `w>`, `w=`, word calls, and `let-word` are supported.


## Layer 4e status: word multiply/shifts

```text
python3 selfhost/native/tests/run-stage4e-word-mul.py
layer4e word-mul probe 934 bytes
$0900..$0901 = [104, 36]
PASS: w* + wshl + wshr through K0 word lowering
```

`w*` is a repeated-addition loop; shifts use byte add/divide loops.


## Layer 4f status: word division/modulo

```text
python3 selfhost/native/tests/run-stage4f-word-div.py
layer4f word-div probe 999 bytes
$0900..$0903 = [18, 0, 52, 0]
PASS: w/ and wmod through K0 word lowering
```

Core word arithmetic (`+ - * / mod`), shifts, compares, calls, and
word locals are now covered.


## Layer 5a status: data runtime

```text
python3 selfhost/native/tests/run-stage5-data.py
layer5 data probe 303 bytes
$0900..$0903 = [6, 3, 3, 20]
PASS: string/vector length/ref through K0 data runtime
```

Length-prefixed strings/vectors and indirect ref routines work.
Compiler literals, quoted constants, and symbols remain.


## Layer 5b status: data literals

```text
python3 selfhost/native/tests/run-stage5b-data-literals.py
layer5b data-literals probe 456 bytes
$0900..$0907 = [3, 66, 3, 30, 3, 7, 3, 102]
PASS: string/vector/quoted data ids through K0
```

Strings, vectors, quoted lists, and symbols lower to data ids and
blobs; the lowerer remains external.


## Layer 6a status: quasiquote

```text
python3 selfhost/native/tests/run-stage6-quasiquote.py
layer6 quasiquote probe 315 bytes
$0900..$0903 = [3, 1, 3, 30]
PASS: quasiquote with runtime unquote through K0
```

Backquote/comma lowers to a data vector with runtime fills.  Splicing,
map/for-each, and macros remain.


## Layer 6b status: quasiquote splicing

```text
python3 selfhost/native/tests/run-stage6b-quasiquote-splice.py
layer6b quasiquote-splice probe 325 bytes
$0900..$0904 = [4, 1, 4, 5, 30]
PASS: quasiquote splicing + runtime unquote through K0
```

Constant `,@(list ...)` splices flatten; runtime-length splicing,
map/for-each, and macros remain.


## Layer 6c status: macros and map

```text
python3 selfhost/native/tests/run-stage6c-map-macro.py
layer6c map-macro probe 529 bytes
$0900..$0903 = [3, 2, 3, 4]
PASS: define-macro + map over data vector through K0
```

Quasiquote macros expand in the lowerer; map runs over data vectors
with dlen/dref/dset.  for-each and runtime splicing remain.


## Layer 6d status: for-each

```text
python3 selfhost/native/tests/run-stage6d-for-each.py
layer6d for-each probe 408 bytes
$0900 = 6
PASS: for-each over data vector through K0
```

for-each shares the map dlen/dref loop; runtime-length splicing remains.


## Layer 3 pending-form queue

```text
python3 selfhost/native/tests/run-bank-queue.py
bank-2 pending-form queue: drained=1, queued $0900=9, current $0901=7
PASS: bank-2 arms a queued form; K0 compiles it before the current form
```

The bank-2 `$4000` module self-relocates the `$BB00/$BB80` drain
service, arms `$B406` for the probe form, and K0 compiles the queued
tokens before the current form.  This is the hidden-definition channel
the in-bank lambda lifter will use.  New lifter symbol/token generation
remains.


## Layer 3 bank-2 lambda lifter

```text
python3 selfhost/native/tests/run-bank-lift.py
NESTED: OUT.XEX 1057 bytes, $0900 = 12 (want 12)
LETSTAR: OUT.XEX 1046 bytes, $0900 = 22 (want 22)
PASS: bank-2 lifter injects runtime, handles captures and let*
```

`lifter.scm` is compiled at `$4000` and loaded in bank 2.  It rewrites
lambdas to `(closure ...)`, queues hidden defuns, and captures
enclosing `lambda`, `defun`, and `let*` parameters.  The first lifted
lambda in each pass queues call1..call4, the trampoline, and the
dispatcher; the bank-0 prep copies each queued form to `$BC00-$BE00`
for K0.  Limits: fixed slots 206..217 reduce the usable symbol range,
plain `let` is not expanded by the overlay, named-let closures remain
unverified, and let initializer scoping is approximated.


## Layer 3 lifter runtime + layer 6e splicing

The bank-2 lifter now injects call1..call4, the trampoline, and the
dispatcher, and analyses enclosing let* bindings.  `run-bank-lift.py`
reports NESTED 12 and LETSTAR 22 with no runtime header lines.

`run-stage6e-runtime-splice.py` exercises runtime-length splicing:
`q = (1 ,@xs ,@(list 7 8) 9)` -> `[7,1,4,5,6,7,8,9]` (length plus
seven elements).  Plain `let` and named-let closures remain overlay
gaps; splicing capacity is one 32-byte data blob.


## Layer 2 plain let, layer 8 do

`expander.bin` 8,113 bytes (79 free).  Plain `let` now dispatches to the
let* expander; a named let whose loop name is unused falls back to plain
let.  `run-bank-lift.py`: NESTED 12, LETSTAR 22, LET 15, NAMED 14.
Layer-2 overlay probe remains `[5,5,10,7]`.

`run-stage8-do.py` lowers `do` to K0 define/set!/while/if and returns
106.  Layer 7 host-expanded macros remain covered by layer 6c;
self-hosted macro expansion is open.


## Layer 7 self-hosted templates

```text
python3 selfhost/native/tests/run-selfmacro.py
self-hosted macro probe 103 bytes, $0900 = 42
PASS: bank-2 define-macro template expansion

python3 selfhost/native/tests/run-selfmacro-unspaced.py
self-hosted macro probe 168 bytes, $0900..$0902 = [42, 42, 42]
PASS: bank-2 unspaced quasiquote and ,@ splicing
```

The lifter skips the leading backtick at store time and rewrites
unquoted parameters to markers: type 6 substitutes an argument token
range, type 7 splices it.  Spaced and glued forms are supported:
`,x`, `,@x`, `, x`, `,@ x`.  The second probe uses all four and
expands to `(add3 10 20 12)`, `(+ 20 22)`, and `(add3 1 2 39)`, each
42.  Limits: eight macros/256 tokens, unquote only a parameter symbol,
no plain substitution without `,`, textual splicing; `let`/`let*`/
`lambda` bound template names are renamed at store time in both
paths (host: `run-stage7-macro-hygiene.py` `[42,64]`; self-hosted:
`run-selfmacro-hygiene.py` `[42,64]`, `run-selfmacro-lambda.py`
`[42]`).
Lifter: 8,155 bytes (`$4000-$5FDA`), 37 bytes below the 8 KB limit.


## Layer 8 character literals

```text
python3 selfhost/native/tests/run-stage8-chars.py
layer8 chars probe 306 bytes, $0900..$0902 = [65, 1, 32]
PASS: character literals through K0
```

The host lowerers translate character literals to bytes; K0 expression
`if` remains unreliable, so the probe uses a statement `if`.


## Layer 8 exact-arity case-lambda

```text
python3 selfhost/native/tests/run-stage8-case-lambda.py
layer8 case-lambda probe 325 bytes, $0900..$0901 = [42, 42]
PASS: exact-arity case-lambda through K0
```

Clauses become `<name>0`, `<name>1`, ... defuns; direct calls are
rewritten to the first clause whose arity matches.  Rest clauses are routed through the varargs
lowering below; indirect calls remain unsupported.

## Layer 8 varargs

```text
python3 selfhost/native/tests/run-stage8-varargs.py
layer8 varargs probe 658 bytes, $0900..$0902 = [42, 7, 5]
PASS: varargs rest lists through K0

python3 selfhost/native/tests/run-stage8-case-varargs.py
layer8 case-lambda rest probe 441 bytes, $0900..$0902 = [42, 42, 42]
PASS: case-lambda rest clause through K0
```

Dotted formals become fixed procedures with a data-id rest parameter;
each direct call site packs its extra arguments into a static data blob.
`length`/`list-ref`/`null?`/`car` on the rest parameter lower to
`dlen`/`dref`.  Limits: static per-call-site blob (no re-entrant use of
one call site), rest is not a first-class list, no `apply`/`cdr`, and
`lower-to-s0.py` does not yet lower dotted formals.


## Layer 8 software binary floats

```text
python3 selfhost/native/tests/run-stage8-floats.py
layer8 floats probe 6364 bytes, $0900..$0919 = [224, 65, 176, 65, 64, 65, 128, 63, 1, 1, 3, 128, 62, 32, 193, 0, 0, 1, 1, 1, 0, 128, 65]
PASS: software binary floats through K0
```

`lower-floats.py` uses a two-byte binary float (8-bit mantissa, sign +
7-bit biased exponent) and a self-contained S0 runtime with add, sub,
mul, div, negate, comparisons, and int conversions.  It supports
`define-float` variables/functions, `set-float!`, `let-float`, and
`return-float`.  The probe covers exact fractional results, negative
values, zero, function parameters, and a `let-float` binding.  Limits:
about 2-3 decimal digits, no NaN/inf/subnormals, untrapped overflow,
reserved helper/scratch names, and the layer is standalone from the
Tetris pipeline.
