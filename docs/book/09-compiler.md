# 9. How the compiler works

You can use the compiler without knowing its internals. But understanding the
pipeline explains the diagnostics, the zero-page budget, the tail-call rules,
and why some programs are rejected.

This chapter is a guided tour. The [Compiler Internals](../compiler.md)
document has the full details and source references.

## The pipeline

The compiler processes a program in passes:

```text
read forms
  -> macro expansion
  -> initial analysis (pre-scan, closure IDs, call graph, slots, let arenas)
  -> validation
  -> whole-program dead procedure elimination
  -> second analysis on the live program
  -> code generation
  -> instruction-record second pass
  -> label/fixup resolution
  -> XEX writer
```

Each pass has one job. When something is wrong, the compiler tries to report it
before generating code, so you get a source-level diagnostic rather than a
crash in the emulator.

### 1. Read

The reader turns text into nested lists. Integers, characters, strings,
vectors, and floats are literals; symbols are names. Comments start with `;`.
The build driver accepts a sequence of top-level forms or one outer list
containing them.

### 2. Macro expansion

Top-level `define-macro` forms are evaluated in the host Scheme. Each macro
receives its unevaluated arguments and returns a replacement form, which is
expanded recursively. `when`, `unless`, `cond`, `and`, `or`, `list`, `quote`,
and the character forms are then expanded by the built-in layer. Quoted data is
not expanded.

### 3. Initial analysis and validation

The pre-scan, parameter coloring, and let-arena sizing in the next three
sections run before the validation checks, because validation needs the
procedure signatures. They are presented separately here for clarity.

The validator checks:

- known special forms and arities;
- literal ranges (`0..255` for bytes, `0..65535` for words/addresses);
- procedure existence and call arity, including `call-word`;
- duplicate labels, procedures, parameters, and `let` binding names;
- `set!`/`set-word!` targets;
- byte/word representation mismatches;
- first-class procedure limits;
- bank form placement;
- zero-page and heap availability;
- vector/string literal and literal-index limits;

The compiler never silently truncates an invalid literal. It fails with a
message.

### 4. Pre-scan

All byte and word procedure definitions are collected before code generation.
This allows forward calls and gives the compiler the call graph. The call graph
is used for three things:

1. finding recursion cycles;
2. coloring parameter slots so procedures that cannot be active at the same
   time share zero-page storage;
3. deciding which calls need frame save/restore.

### 5. Parameter slot coloring

Every procedure has a fixed set of parameter slots. The compiler builds a graph
where edges represent "these procedures can be active at the same time". A
greedy coloring assigns each parameter a slot, reusing slots when the graph
allows it. Word procedures reserve two bytes per parameter. Globals are never
assigned to parameter slots.

Procedures in a recursion cycle still use fixed slots, but calls that can
re-enter them save the target's parameter and `let` slots on the 6502 stack and
restore them after the call. Tail calls are special: when the target is not
recursively live, they reuse the current return address and jump, rather than
nesting another invocation.

### 6. Let arenas

`let` bindings are allocated in a per-procedure arena. The compiler stages the
initializers first, then allocates the new frame. Sibling and nested `let`
forms can reuse the same slots when their lifetimes do not overlap. This keeps
zero-page use low.

### 7. Code generation

The code generator walks the forms and emits 6502 bytes. It uses a small set of
temporaries in `$80-$83` and a direct style: evaluate an operand, put it in a
temporary or on the stack, evaluate the other, apply the operation.

For example, a constant expression is folded:

```scheme
(define x (+ 2 3))
```

becomes an immediate load and a store, not an addition at runtime. A variable
increment:

```scheme
(set! x (+ x 1))
```

becomes a load, a clear-carry, an add-immediate, and a store.

The compiler does **not** delete raw bytes without decoding them. An earlier
optimizer could delete immediate operands and address bytes; it was removed.
Safe structured reductions are applied while instructions are chosen, and a
later instruction-record pass relaxes branches, threads jumps, removes dead
tails, converts tail calls, and applies label-aware peepholes:

- literal `aset!`, `abyte`, and `screen!` use direct/absolute addressing;
- constant operands use immediate loads and comparisons;
- multiplication/division by powers of two use shifts and masks;
- `screen!` uses the shared screen pointer and clips coordinates;
- `screen-page!` preserves the pointer's low byte.

Word expressions use a separate 16-bit accumulator; byte operands are
zero-extended. Collections and floats are tagged heap objects, allocated by a
small bump allocator. A float literal is emitted as ASCII, parsed by the Atari
OS `AFP` routine, and stored on the heap. Float arithmetic copies the operands
into the OS `FR0`/`FR1` registers, calls `FADD`/`FSUB`/`FMUL`/`FDIV`, and
allocates a result object.

These optimizations are visible in the generated code and covered by tests.

### 8. Fixups and the XEX writer

Branches, jumps, and absolute addresses are emitted with placeholders. After
all code is generated, the compiler resolves label fixups and checks that
branches are in range. Then it writes an Atari executable:

- a load segment starting at `$2000`;
- a small trampoline at `$2000` that jumps over procedure bodies;
- all procedure bodies;
- the executable top-level forms in source order;
- an `RTS` after the forms;
- a run address of `$2000`.

The segment must end below `$8000`; heap-using programs must end below the
`$7000` heap base. The linker checks both.

## The zero-page ABI

The compiler's zero-page layout is part of the language's practical limits:

```text
$80-$83   expression temporaries
$84-$CE   user globals and let/parameter arenas
$CF/$D0   screen pointer (high byte, low byte always zero)
$D1-$D3   closure runtime
$D4-$E5   OS float registers FR0/FR1 (float programs)
$E6-$FF   OS float workspace (float programs)

page 6 scratch:
$0600-$0617 word/string scratch and heap pointer
$0618-$061A closure call state
$0620-$062B funcall argument block
```

The screen pointer is intentionally a high-byte page pointer because the
screen is page-aligned at `$8000` or `$8400`. `screen!` updates the pointer and
stores into it.

The closure runtime uses `$D1` for the next ID, `$D2/$D3` for the current
closure pointer, and `$0620-$062B` for the argument block. The compiler emits
the closure runtime and re-entrant wrappers only when needed.

Word expressions use `WACC`/`WOP` in the page-6 scratch area at `$0600-$0617`;
the OS FP registers at `$D4-$E5` stay free for floats. The heap pointer is at
`$060A/$060B`.

## The calling convention in one example

```scheme
(define (add a b)
  (return (+ a b)))

(define result (call add 20 22))
```

Conceptually:

1. load `20`, push it;
2. load `22`, push it;
3. the caller pops the staged values into the parameter slots for `a` and
   `b`, then executes `JSR add`;
4. load `a`, add `b`, return in `A`;
5. store `A` into `result`.

The actual generated bytes are slightly more careful about order and
temporaries, but the model is accurate.

## Tail calls

A tail call `(return (call f x))` does not use `JSR`. It stages the arguments,
then `JMP f`. The return address on the stack is still the original caller's,
so the stack does not grow.

The compiler detects tail calls by shape, not by a general tail-position
analysis. Only the direct forms are recognized:

```scheme
(return (call f x))
(return (funcall f x))
```

A call inside `+`, `if`, or `begin` is not a tail call. A tail call inside a
cycle that also contains a non-tail call is lowered to a normal call plus
`RTS`, because the older activation must be restored.

## Closures

Lambdas are lifted to hidden procedures. Captured variables become extra
parameters. At closure creation, the compiler copies the captured values into
the 16-byte table entry. `funcall` copies arguments to the shared block, loads
the closure's code pointer, and jumps.

Mutable captures are written back to the table on return. The table has 256
entries and no garbage collector. The code generator emits the closure runtime
only when a program uses first-class features.

Recursive procedures used as values, and hidden lambdas whose bodies call
`funcall`, get a re-entrant wrapper in the closure table. The wrapper saves the
static frame, copies arguments/captures into it, calls the body, restores the
frame, and returns the result.

## Banking

The compiler treats `bank!` as a special form. It refuses to emit a direct bank
switch at or above `$4000`, because the next instruction would be fetched from
the newly selected bank. The library's bank routines are placed first in
`hw-lib.scm` so they remain below `$4000`, and they restore the base bank
before returning.

`peek-page`, `poke-page`, and `mem-read`/`mem-write` are the low-level tools;
`bank-read`, `bank-write`, and `bank-fill` are the safe API.

## What the compiler does not do

- No garbage collection; the 4 KB heap is bump-only.
- No automatic boxing/type tags; byte/word/pointer representations are
  explicit.
- No string mutation/append or full vector library.
- No first-class word procedures.
- No binary IEEE floats; floats are Atari OS decimal FP.
- No unsound raw-byte peephole optimization.
- No register allocator beyond the simple expression temporaries and
  graph-colored parameter slots.

These are design choices, not unfinished features. The compiler is meant to be
read, tested, and extended.

## What you learned

- The compiler is a sequence of small passes, not a black box.
- Parameter slots are colored; `let` bindings use arenas.
- Recursion cycles save/restore frames; tail-only cycles still use jumps.
- User macros run in the host Scheme before validation.
- The XEX writer lays out a trampoline, procedures, executable forms, and an
  `RTS`; heap-using code must stay below `$7000`.
- Safe structured optimizations replace a risky peephole optimizer.

## Try it

1. Compile a tiny program and inspect the `.xex` bytes with `xxd`.
2. Change `(define x (+ 2 3))` to `(define x (+ a 3))` and compare the
   generated size.
3. Read `compile-expr` in `atari/compiler.scm` and find the constant-folding
   path.
4. Explain why a direct `bank!` above `$4000` is unsafe.
