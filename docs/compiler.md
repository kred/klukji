# Compiler Internals

`atari/compiler.scm` is a single-file Scheme → 6502 compiler written in
CHICKEN Scheme. This document explains its architecture, its calling
convention, and the constraints that leak into the language. The compiler
that runs on the Atari itself is K0; its architecture is in
[How K0 works](selfhost/internals.md).

The compiler is intentionally small and readable. It is not a full Scheme
implementation or a research optimizer, but it now has two real late passes:
whole-program dead procedure elimination and an instruction-record second
pass. Both are conservative, measured, and covered by executable tests.

## Files and entry points

```text
atari/compiler.scm       compiler implementation
atari/build-game.scm     host driver: read files, compile, write XEX
atari/compiler-tests.scm byte/negative tests
atari/Makefile           build/test targets
```

`build-game.scm` accepts one or more library sources, a program source, and
an output path:

```sh
./build-game [-m MODEL] [-l LIMIT] [-a ABS-LIMIT] library.scm [library2.scm ...] program.scm output.xex
```

`-l` sets the code limit, `-a` sets the static-arena limit, and
`KLUKJI_ABS_BASE` sets the static-arena base. It reads the library files and
the program in order and calls the compiler. Scribe uses this to combine
`hw-lib.scm` and `text-lib.scm`; Scribe v2 builds with
`KLUKJI_ABS_BASE=39168 ./build-game -l 23936 -a 40448 ...` so its static
arena cannot grow into its font or bitmap tables. The build prints both the
zero-page and static-arena usage.

## Memory layout constants

The compiler's most important constants are at the top of `compiler.scm`:

```scheme
(define ORG #x2000)
(define CODE-LIMIT #x8000)
(define SCREEN-BASE #x8000)
(define SCREEN-LO #xCF)
(define SCREEN-HI #xD0)
(define TEMP1 #x80)
(define TEMP2 #x81)
(define TEMP3 #x82)
(define TEMP4 #x83)
(define ZP-START #x84)
(define ZP-LIMIT #xCE)
(define CLOSURE-BASE #x0B00)
(define CLOSURE-NEXT #xD1)
(define CLOSURE-PTR-LO #xD2)
(define CLOSURE-PTR-HI #xD3)
(define ARG-BASE #x0620)
(define CALL-ID #x0618)
```

The code segment starts at `$2000` and must end below `$8000`. The screen
pointer is a page pointer in `$CF/$D0`; the low byte is always zero. The
closure table is 256 entries × 16 bytes at `$0B00-$1AFF`.

16-bit expression scratch, string/symbol runtime scratch, and the heap pointer
live in page 6 at `$0600-$0617`, which the Atari OS leaves free for user
programs and DOS 2.5 does not touch (`$0700-$1CFB` is DOS memory). Closure call
state is at `$0618-$061A`; the `funcall` argument block is `$0620-$062B`. The
Atari OS FP registers at `$D4-$E5` stay reserved for float programs. The heap
is `$7000-$7FFF`; heap-using programs must end below `$7000`. Floats are 7-byte
heap objects holding the OS 6-byte decimal FP value.

## State

The compiler keeps straightforward global state:

- `code`, `code-len`: emitted bytes.
- `data-ranges`: byte ranges of inline string/vector/float data, kept opaque
  by the second pass.
- `labels`, `fixups`, `abs-fixups`, `low-fixups`, `high-fixups`: label and
  address resolution.
- `second-pass-*`, `dead-procedures`: optimization counters reported by the
  build.
- `variables`, `zp-next`: global zero-page allocation.
- `procedures`, `procedure-params`, `procedure-let-arena`,
  `procedure-let-size`: signature/ABI data.
- `word-procedures`, `variable-kinds`, `env-kind-stack`: byte/word typing.
- `lambda-defs`, `lambda-info`, `lambda-counter`: lifted lambdas and captures.
- `user-procedure-ids`, `used-procedure-ids`, `user-procedure-order`: static
  closure IDs for named procedures used as values.
- `call-graph`, `cyclic-procedures`, `tail-only-cycles`: re-entrancy analysis.
- `macro-defs`, `macro-expansions`: user macros.
- `heap-used?`, `HEAP-PTR`: heap allocation.
- `current-procedure`, `current-word-procedure?`, `let-base`, `let-next`,
  `let-limit`: codegen context.
- `memory-model`: `xl`, `xe`, `rambo`, or `320xe`.
- `errors`: accumulated diagnostics.

The compiler is a batch tool. It does not expose an interactive API.

## Pipeline

### 1. Read forms

The reader accepts either a legacy single outer list or a normal sequence of
top-level forms. `build-game.scm` reads the library source file(s) and the program and passes the
combined form list to `compile-program`.

### 2. Macro expansion

`expand-macros!` processes top-level `define-macro` forms. A macro transformer
is evaluated in the host Scheme, applied to the unevaluated argument forms, and
the result is expanded again. Quoted data is not expanded. Macros are
unhygienic and must be defined before use.

`expand-forms!` then rewrites the built-in derived forms:

- `not`, `<=`, `>=`, `neq?`, `zero?`, `even?`, `odd?`, `1+`, `1-`;
- `and` (variadic, short-circuit);
- `cond`;
- `when`, `unless`;
- `list`, `quote`, and the character predicates/conversions.

The expansion is recursive and happens before validation, so the validator and
code generator only see core forms.

### 3. Initial analysis and validation

`analyze-program!` runs before `validate-forms!`: it pre-scans procedures,
assigns closure IDs, builds the call graph, colors parameter slots, and sizes
let arenas. Validation then walks the expanded forms and checks:

- integer literal ranges (bytes, addresses);
- form shapes and arities;
- procedure existence and call arity;
- duplicate procedures, parameters, labels, and `let` binding names;
- `set!` targets;
- `let` shape and lexical binding, including improper lists;
- vector/string literal and literal-index limits;
- first-class procedure limits;
- bank form placement;
- `dli!` and `vector!` handler existence, zero-parameter non-recursive
  byte-procedure shape, and vector addresses.

Validation errors call `fail`, which records a message and aborts the build with
a nonzero exit code.

### 4. Whole-program dead procedure elimination

After validation, `remove-unused-procedures!` computes reachability from the
executable top-level forms. Roots include direct calls, procedure values, `dli!`/`vector!` handlers, and
the definers of shared global variables. Procedure-local
`define` forms allocate global zero-page slots in this compiler, so a procedure
that defines a variable used elsewhere is a dependency even if it is never
called.

Every definition is validated before anything is removed. After pruning, the
compiler resets the analysis state and recomputes procedure signatures,
parameter slot coloring, let arenas, first-class closure IDs, and recursion
cycles for the live program only. The current Tetris build drops 59 definitions this way before code generation.

### 5. Procedure pre-scan and re-entrancy analysis

`pre-scan-procedures!` collects every top-level `(define (name ...) ...)` and
`(define-word (name ...) ...)`, records parameter names (byte or word), checks
duplicates, and marks word procedures. The compiler builds a call graph from
both `call` and `call-word` edges, then finds recursion cycles. Procedures in a
cycle are re-entrant: calls to them save and restore their static parameter and
`let` slots. Cycles made only of tail calls keep the `JMP` tail-call path;
other tail calls are lowered to a normal call plus `RTS`.

Forward calls are allowed because the signatures are known before code
generation.

### 6. Parameter slot coloring

Every procedure's parameters need addresses. `assign-parameter-slots!` performs
graph coloring: procedures that can be active at the same time cannot share a
slot; procedures that cannot overlap can. Globals and parameters are kept in
separate address ranges. Word procedures reserve two bytes per parameter.

The result is stored in `procedure-params`. This is what makes the fixed-slot
calling convention possible; recursion cycles add explicit save/restore around
calls that can re-enter the same slots.

### 7. Let arenas

`assign-let-arenas!` computes a per-procedure arena for `let` bindings. It
stages initializers before installing bindings and colors sibling/nested lets
so their slots can be reused. `main-let-demand` handles top-level `let` forms.

The arena is a finite zero-page region; `compile-let` checks the next slot
against `let-limit`.

### 8. Code generation

`compile-program` emits:

1. the entry trampoline at `$2000`;
2. procedure bodies via `compile-procedure!` (and the `%%alloc` heap routine
   when heap features are used);
3. re-entrant wrappers for recursive first-class procedures;
4. initialization, closure-entry setup, and static data as needed;
5. executable top-level forms in source order;
6. an `RTS`.

Literal string/vector data is emitted inline where it is used.

Statements are compiled by `compile-stmt`; byte expressions by `compile-expr`
and `compile-value`; word expressions by `compile-word-expr` and
`compile-word-operand`. `compile-value` guarantees a byte in `A`;
`compile-word-expr` leaves a 16-bit result in `WACC`. Word procedures return in
`WACC`; byte procedures return in `A`.

### 9. Second-pass instruction optimizer

After code generation, `optimize-code!` decodes the emitted bytes into
instruction records. Each record keeps a symbolic opcode name (`LDA-IMM`,
`JMP-ABS`, `RTS`, ...), an operand (numeric or symbolic), attached labels, and
its original offset. The numeric opcode byte exists only in `opcode-table` and
at the decode/encode boundary. Inline string, vector, and float data is
recorded in `data-ranges` during emission and is copied through as opaque
blobs; it is never decoded as instructions.

The pass runs to a fixed point:

1. **Peepholes**: `PHA`/`PLA` removal, redundant `LDA` reloads after `STA` or
   after a materialized constant, `LDA m`/`STA m` round-trip removal, and
   `CMP`/`CPX`/`CPY #0` → `SEC`. Each rule preserves A, the stack pointer, or
   the needed flag state; an instruction is only deleted when no label enters
   it (including labels carried over deleted instructions).
2. **Branch relaxation**: the generator always emits a conditional branch as
   `inverse-branch skip; JMP target; skip`. When `target` fits in the signed
   eight-bit range, the branch is inverted again and the `JMP` is deleted.
   Layout is recomputed until no branch changes, so shrinking one branch can
   bring another into range.
3. **Jump cleanup**: thread `JMP` chains, remove `JMP` to the next instruction,
   replace `JMP` to a bare `RTS`/`RTI` with that return, and turn
   `JSR target; RTS` into `JMP target`.
4. **Dead tails**: after `JMP`, `RTS`, or `RTI`, delete unlabeled instructions
   up to the next label.

Labels move with their instruction records. A deleted instruction's label is
carried to the next live instruction. Relative, absolute, low-byte, and
high-byte fixups are then rebuilt from the new layout, and branch displacements
are range-checked. If no pattern matches, the original fixup tables are left
untouched.

At the optimizer milestone: 508 branches relaxed, 29 jump-to-return
rewrites, 22 tail calls, 231 peepholes, and 21 dead instructions, saving 2,037
bytes after dead procedure elimination. The current feature build reports 825
branches relaxed, 37 jumps threaded, 1 jump removed, 24 tail calls, 78
jump-to-return rewrites, 349 peepholes, and 29 dead instructions, saving 3,294
bytes (23,423 -> 20,129). The optimizer does not use liveness analysis or
reorder basic blocks; patterns that need either (for example
`LDA; CLC; ADC #1; STA` → `INC`) are deliberately left alone. See
[Optimization](optimization.md) for the research background and the remaining
opportunities.

### 10. Fixups and XEX

Relative branches use `long-branch!`, which emits an inverted branch over a
`JMP` as a worst-case form. The second-pass optimizer relaxes these to short
branches where possible. `resolve-relative-fixups!`,
`resolve-absolute-fixups!`, and `resolve-byte-fixups!` patch the remaining
bytes after layout; if the optimizer changed nothing, the original fixup
tables are used unchanged.

`write-xex` writes:

- `$FF $FF` header;
- a load segment at `$2000`;
- code bytes;
- a RUNAD segment pointing to `$2000`.

## Expression code generation

The compiler uses `A` as the main result register and `$80-$83` as temporaries.
For a binary operation it typically:

1. evaluate the left operand;
2. push it or store it in a temporary;
3. evaluate the right operand;
4. pop/load the left into `A` or a temporary;
5. emit the operation;
6. leave the result in `A`.

Constant folding happens in `compile-expr` before instruction selection. It
wraps modulo 256, so `(+ 250 10)` folds to `4`. Word expressions use a separate
`WACC`/`WOP` pair; byte operands are zero-extended. Heap allocation goes
through `%%alloc`, which takes a 16-bit size in `WOP` and returns the old heap
pointer in `WACC`.

Floats call the Atari OS FP package. A float literal is emitted as ASCII in the
code stream, parsed by `AFP`, and stored as a tagged heap object. `f+`, `f-`,
`f*`, and `f/` copy the two float payloads into `FR0`/`FR1`, call the OS
routine, and allocate a new heap float for the result. Comparisons subtract and
inspect zero and the sign bit. `int->f`/`f->int` use `IFP`/`FPI`.

Safe structured reductions:

- literal RHS `+`, `-`, `*`, `band`, `bor`, `=`, `<`, `>` use immediate forms;
- `aset!`/`abyte` with a literal or variable index use absolute indexed
  addressing;
- `screen!` with literal coordinates uses the screen pointer directly;
- power-of-two `*` uses `ASL`;
- power-of-two `quotient` uses `LSR`;
- power-of-two `modulo`/`remainder` uses `AND`.

An earlier raw-byte peephole optimizer could delete immediate operands and was
removed. It is not back: the current late pass decodes complete instruction
records and changes layout only through symbolic labels and fixups. Inline data
is tracked separately and copied verbatim. The pass is described in
[Second-pass instruction optimizer](#9-second-pass-instruction-optimizer).

## Statement code generation

`compile-stmt` handles:

- `define`, `set!`, `define-word`, `set-word!`;
- `if`, `begin`, `while`;
- `return`, `return-word`, and tail calls;
- `call`, `call-word`, `funcall`;
- `let`, `let-word`;
- `set-car!`, `set-cdr!`, `vector-set!`;
- labels and `goto`;
- memory primitives (`peek`, `poke`, `abyte`, `aset!`, `screen!`,
  `mem-write`, `poke-page`);
- low-level register/interrupt forms: `jsr`, `php`/`plp`, `pha`/`pla`,
  `tax`/`tay`/`txa`/`tya`, `lda`/`sta`/`ldx`/`ldy`/`stx`/`sty`, `rti`;
- `bank!`, `bank-base!`, `dli!`, `vector!`;
- `screen-page!`.

`return` is special. If the expression is a direct call/funcall, the compiler
uses `emit-tail-call!`; otherwise it evaluates the value and emits `RTS`.

## The calling convention

A normal call:

```text
evaluate non-constant args left-to-right
push those args
write all parameter slots in reverse order
  (constants use LDA #k / STA; staged args use PLA / STA)
JSR procedure
body runs
return value in A (byte) or WACC (word)
RTS
```

Deferring every slot write until after argument evaluation matters for nested
calls: an inner call to the same procedure may reuse the callee's slots. A
constant argument therefore avoids a `PHA`/`PLA` pair but is still installed
only after all argument expressions have run.

For a call whose target is in a recursion cycle, the caller first saves the
target's parameter and let slots on the 6502 stack, then evaluates the
arguments, then calls. After the call, the caller restores the saved slots
(keeping the result in a temporary). This is what makes non-tail recursion and
mutual recursion safe.

A safe tail call:

```text
evaluate args
install them
JMP target
```

The original return address remains on the stack. The target returns directly
to the original caller. Tail-only cycles use this path. A tail call inside a
cycle containing a non-tail call is lowered to a normal JSR plus `RTS`, so the
older activation can be restored; this uses stack space but preserves
semantics.

The compiler does not insert a stack-depth check. The 6502 stack is 256 bytes,
so very deep non-tail recursion can overflow.

## Parameter slots and globals

`allocate-variable!` assigns globals from `ZP-START` upward and fails at
`ZP-LIMIT`. `assign-parameter-slots!` colors parameter slots in the same range,
but the graph guarantees that a parameter slot is not used by a procedure that
can be active concurrently. Globals are never assigned to parameter slots.

The current game uses 73 of 75 user bytes (`$84-$CE`, last byte `$CC`).
Adding a global or a parameter can push the build over; the compiler reports
the name of the allocation that failed.

## First-class functions

`expand-lambdas!` lifts `lambda` expressions to hidden procedures. Capture
analysis adds captured variables as extra parameters. `compile-make-closure!`
copies captured values into a 16-byte table entry.

Static IDs are assigned only to named procedures that are actually used as
values (`used-procedure-ids`). A function value is an 8-bit ID. `funcall`:

1. evaluates the ID and arguments;
2. stores the ID in `CALL-ID`;
3. copies arguments into `ARG-BASE`;
4. looks up the table entry at `CLOSURE-BASE + id*16`;
5. loads the code pointer and jumps.

Mutable captures are written back to the entry before every return, including
a tail call. There is no GC and no shared by-reference environment. The table
has 256 entries.

Because a `funcall` can reach any procedure used as a value, those procedures
are conservatively connected to every `funcall`-containing procedure in the
conflict graph. Their parameter slots do not alias unrelated procedures, and
the extra edges make recursion/frame-save analysis safe.

A named recursive procedure used as a value, or a hidden lambda whose body
calls `funcall`, gets a re-entrant wrapper. The wrapper saves the static frame,
copies arguments/captures into it, `JSR`s the body label, restores the frame,
and returns the body's result. Hidden lambdas that do not need a wrapper point
directly at their closure-entry code.

## Word values, collections, and the heap

Byte values use `A`; word values use `WACC`/`WOP` (16-bit scratch) and two
zero-page bytes per variable. `compile-word-expr` emits 16-bit arithmetic,
comparisons, and word-procedure calls. `compile-word-operand` accepts a byte
expression and zero-extends it, so `(w+ x 1)` is valid.

Lists, strings, vectors, and floats are pointers to tagged objects:

```text
tag 0  cons:    tag, car lo/hi, cdr lo/hi
tag 1  string:  tag, length lo/hi, bytes...
tag 2  vector:  tag, length lo/hi, elements (2 bytes each)...
tag 3  float:   tag, 6-byte Atari FP value
```

`cons`, `(vector ...)`, quoted lists, and float literals allocate on the heap.
String and `#(...)` literals are emitted directly in the code segment and are
immutable. `%%alloc` is a bump allocator: it advances `HEAP-PTR`, checks the
`$8000` limit, and returns 0 on failure. There is no free or GC.

## Banking

`compile-bank!` emits PORTB writes for the selected model. It refuses a direct
`bank!` when the current code address is `>= $4000`, because the next
instruction would be fetched from the new bank.

The library's bank routines are deliberately first in `hw-lib.scm`, so their
code stays below `$4000`. They call `bank!`, perform the access, and call
`bank-base!` before returning.

## XEX layout

A compiled program is a sequence of Atari load segments:

- `$FF $FF`: XEX header marker;
- start/end address, little-endian;
- data;
- more segments or end-of-file.

The code segment starts at `$2000`. The RUNAD segment points to `$2000`. The
entry trampoline jumps over procedures to the executable forms, so a procedure
body is never accidentally executed.

## Testing the compiler

- `compiler-tests.scm` checks emitted bytes, fixups, validation, and codegen
  shapes.
- `run_semantic_tests.py` executes 50 cases with a 6502 interpreter.
  Float tests run under atari800 instead, because they need the OS FP ROM.
- `run_game_tests.py`/`run_hw_tests.py` exercise the generated code on
  atari800.
- `run_mutation_tests.py` mutates the compiler and checks that the suite
  catches it.

When changing code generation, add a byte test and a semantic test. When
changing a hardware register, add an emulator probe.

## Extending the compiler

Good extension points:

- a garbage collector for the 4 KB heap;
- string mutation/append and a string/vector library;
- first-class word procedures;
- signed/binary floating point or a fixed-point numeric tower;
- a software stack larger than the 256-byte hardware stack;
- a register allocator beyond `$80-$83`;
- more late passes: basic-block reordering, branch islands for far targets,
  carry/flag liveness, and `INC`/`DEC` conversion for load-add-store idioms.

Each extension needs a precise semantic rule, a negative test, and a semantic
execution test. Keep the existing zero-page and code-size budgets in mind.
