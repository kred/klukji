# Compiler Internals

`atari/compiler.scm` is a single-file Scheme → 6502 compiler written in
CHICKEN Scheme. This document explains its architecture, its calling
convention, and the constraints that leak into the language.

The compiler is intentionally small and readable. It is not a production
optimizer; it is a teaching implementation with explicit diagnostics and a
test suite.

## Files and entry points

```text
atari/compiler.scm       compiler implementation
atari/build-game.scm     host driver: read files, compile, write XEX
atari/compiler-tests.scm byte/negative tests
atari/Makefile           build/test targets
```

`build-game.scm` accepts one or more source files and an output path:

```sh
./build-game [-m MODEL] source... output.xex
```

It reads every form from every file, appends them, and calls the compiler.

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
(define ARG-BASE #x0AE0)
```

The code segment starts at `$2000` and must end below `$8000`. The screen
pointer is a page pointer in `$CF/$D0`; the low byte is always zero. The
closure table is 256 entries × 16 bytes at `$0B00-$1AFF`.

## State

The compiler keeps straightforward global state:

- `code`, `code-len`: emitted bytes.
- `labels`, `fixups`, `abs-fixups`, `low-fixups`, `high-fixups`: label and
  address resolution.
- `variables`, `zp-next`: global zero-page allocation.
- `procedures`, `procedure-params`, `procedure-let-arena`,
  `procedure-let-size`: signature/ABI data.
- `lambda-defs`, `lambda-info`, `lambda-counter`: lifted lambdas and captures.
- `user-procedure-ids`, `used-procedure-ids`, `user-procedure-order`: static
  closure IDs for named procedures used as values.
- `current-procedure`, `let-base`, `let-next`, `let-limit`: codegen context.
- `memory-model`: `xl`, `xe`, `rambo`, or `320xe`.
- `errors`: accumulated diagnostics.

The compiler is a batch tool. It does not expose an interactive API.

## Pipeline

### 1. Read forms

The reader accepts either a legacy single outer list or a normal sequence of
top-level forms. `build-game.scm` reads all files and passes the combined form
list to `compile-program`.

### 2. Macro expansion

`expand-forms!` rewrites the derived forms:

- `not`, `<=`, `>=`, `neq?`, `zero?`, `even?`, `odd?`, `1+`, `1-`;
- `and` (variadic, short-circuit);
- `cond`;
- `when`, `unless`.

The expansion is recursive and happens before validation, so the validator and
code generator only see core forms. There are no user macros.

### 3. Validation

`validate-forms!` walks the expanded forms and checks:

- integer literal ranges (bytes, addresses);
- form shapes and arities;
- procedure existence and call arity;
- duplicate procedures, parameters, and labels;
- `set!` targets;
- `let` shape and lexical binding;
- first-class procedure limits;
- bank form placement;
- `dli!` handler existence.

Validation errors call `fail`, which records a message and aborts the build with
a nonzero exit code.

### 4. Procedure pre-scan

`pre-scan-procedures!` collects every top-level `(define (name ...) ...)`,
records its parameter names, checks duplicates, and builds the call graph. It
also identifies non-tail recursion cycles.

Forward calls are allowed because the signatures are known before code
generation.

### 5. Parameter slot coloring

Every procedure's parameters need addresses. `assign-parameter-slots!` performs
graph coloring: procedures that can be active at the same time cannot share a
slot; procedures that cannot overlap can. Globals and parameters are kept in
separate address ranges.

The result is stored in `procedure-params`. This is what makes the fixed-slot
calling convention possible.

### 6. Let arenas

`assign-let-arenas!` computes a per-procedure arena for `let` bindings. It
stages initializers before installing bindings and colors sibling/nested lets
so their slots can be reused. `main-let-demand` handles top-level `let` forms.

The arena is a finite zero-page region; `compile-let` checks the next slot
against `let-limit`.

### 7. Code generation

`compile-program` emits:

1. the entry trampoline at `$2000`;
2. procedure bodies via `compile-procedure!`;
3. executable top-level forms in source order;
4. an `RTS`;
5. closure entries and static data as needed.

Statements are compiled by `compile-stmt`; expressions by `compile-expr` and
`compile-value`. `compile-value` guarantees a value in `A`; `compile-expr` may
leave an expression result in `A` for statement use.

### 8. Fixups and XEX

Relative branches use `long-branch!`, which emits an inverted branch over a
`JMP` when the target is far. `resolve-relative-fixups!` and
`resolve-absolute-fixups!` patch the bytes after code generation.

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
wraps modulo 256, so `(+ 250 10)` folds to `4`.

Safe structured reductions:

- literal RHS `+`, `-`, `*`, `band`, `bor`, `=`, `<`, `>` use immediate forms;
- `aset!`/`abyte` with a literal or variable index use absolute indexed
  addressing;
- `screen!` with literal coordinates uses the screen pointer directly;
- power-of-two `*` uses `ASL`;
- power-of-two `quotient` uses `LSR`;
- power-of-two `modulo`/`remainder` uses `AND`.

There is no raw-byte peephole optimizer. An earlier optimizer could delete
immediate operands; it was removed. The current optimizations are applied while
the instruction is selected, so their semantics are explicit.

## Statement code generation

`compile-stmt` handles:

- `define`, `set!`;
- `if`, `begin`, `while`;
- `return` and tail calls;
- `call`, `funcall`;
- `let`;
- labels and `goto`;
- memory primitives (`peek`, `poke`, `abyte`, `aset!`, `screen!`,
  `mem-write`, `poke-page`);
- low-level register/interrupt forms;
- `bank!`, `bank-base!`, `dli!`;
- `screen-page!`.

`return` is special. If the expression is a direct call/funcall, the compiler
uses `emit-tail-call!`; otherwise it evaluates the value and emits `RTS`.

## The calling convention

A normal call:

```text
evaluate args left-to-right
push each arg
JSR procedure
procedure pops staged args into its parameter slots
body runs
return value in A
RTS
```

The caller does not clean up a frame because there is no frame; the callee
copies arguments into fixed slots and uses `RTS`.

A tail call:

```text
evaluate args
stage them
JMP target
```

The original return address remains on the stack. The target returns directly
to the original caller.

Non-tail recursion is rejected because the fixed parameter slots would be
overwritten. The call-graph analysis checks direct and mutual cycles.

## Parameter slots and globals

`allocate-variable!` assigns globals from `ZP-START` upward and fails at
`ZP-LIMIT`. `assign-parameter-slots!` colors parameter slots in the same range,
but the graph guarantees that a parameter slot is not used by a procedure that
can be active concurrently. Globals are never assigned to parameter slots.

The current game reaches 204 of 206 bytes. Adding a global or a parameter can
push the build over; the compiler reports the name of the allocation that
failed.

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

Mutable captures are written back to the entry on return. There is no GC and
no shared by-reference environment. The table has 256 entries.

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
- `run_semantic_tests.py` executes 31 programs with a 6502 interpreter.
- `run_game_tests.py`/`run_hw_tests.py` exercise the generated code on
  atari800.
- `run_mutation_tests.py` mutates the compiler and checks that the suite
  catches it.

When changing code generation, add a byte test and a semantic test. When
changing a hardware register, add an emulator probe.

## Extending the compiler

Good extension points:

- 16-bit arithmetic/comparisons;
- lists/vectors and a small heap;
- user macros;
- shared closure environments with a GC;
- reentrant procedures with stack frames;
- a register allocator beyond `$80-$83`;
- more structured optimizations (branch folding, argument staging).

Each extension needs a precise semantic rule, a negative test, and a semantic
execution test. Keep the existing zero-page and code-size budgets in mind.
