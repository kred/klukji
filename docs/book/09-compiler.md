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
  -> validation
  -> procedure pre-scan
  -> parameter slot coloring
  -> let arena allocation
  -> code generation
  -> label/fixup resolution
  -> XEX writer
```

Each pass has one job. When something is wrong, the compiler tries to report it
before generating code, so you get a source-level diagnostic rather than a
crash in the emulator.

### 1. Read

The reader turns text into nested lists. Integers are byte literals; symbols
are names. Comments start with `;`. The build driver accepts a sequence of
top-level forms or one outer list containing them.

### 2. Macro expansion

`when`, `unless`, `cond`, `and`, `or`, and some `let` forms are expanded into
the core forms (`if`, `begin`, `while`, etc.). This is a fixed, built-in
macro layer; user-defined macros are not supported.

### 3. Validation

The validator checks:

- known special forms and arities;
- literal ranges (`0..255`, and `0..65535` for memory addresses);
- procedure existence and call arity;
- duplicate labels, procedures, and parameters;
- `set!` targets;
- first-class procedure limits;
- bank form placement;
- zero-page availability.

The compiler never silently truncates an invalid literal. It fails with a
message.

### 4. Pre-scan

All procedure definitions are collected before code generation. This allows
forward calls and gives the compiler the call graph. The call graph is used for
two things:

1. rejecting non-tail recursion;
2. coloring parameter slots so procedures that cannot be active at the same
   time share zero-page storage.

### 5. Parameter slot coloring

Every procedure has a fixed set of parameter slots. The compiler builds a graph
where edges represent "these procedures can be active at the same time". A
greedy coloring assigns each parameter a slot, reusing slots when the graph
allows it. Globals are never assigned to parameter slots.

This is why procedures are non-reentrant: a procedure's parameters are fixed
addresses, not a new stack frame. Tail calls are special because they reuse the
current return address and jump, rather than nesting another invocation.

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

The compiler does **not** run a raw-byte peephole optimizer. An earlier
optimizer could delete immediate operands and address bytes; it was removed.
Instead, safe structured reductions are applied while the instruction is being
chosen:

- literal `aset!`, `abyte`, and `screen!` use direct/absolute addressing;
- constant operands use immediate loads and comparisons;
- multiplication/division by powers of two use shifts and masks;
- `screen!` uses the shared screen pointer and clips coordinates;
- `screen-page!` preserves the pointer's low byte.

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

The segment must end below `$8000`; the linker checks this.

## The zero-page ABI

The compiler's zero-page layout is part of the language's practical limits:

```text
$80-$83   expression temporaries
$84-$CE   user globals and let/parameter arenas
$CF/$D0   screen pointer (high byte, low byte always zero)
$D1-$D3   closure runtime
```

The screen pointer is intentionally a high-byte page pointer because the
screen is page-aligned at `$8000` or `$8400`. `screen!` updates the pointer and
stores into it.

The closure runtime uses `$D1` for the next ID, `$D2/$D3` for the current
closure pointer, and `$0AE0` for the argument block. These addresses are
reserved even when a program does not use first-class functions? The compiler
only emits the closure runtime when needed, but the zero-page reservation is
part of the layout.

## The calling convention in one example

```scheme
(define (add a b)
  (return (+ a b)))

(define result (call add 20 22))
```

Conceptually:

1. load `20`, push it;
2. load `22`, push it;
3. `JSR add`;
4. inside `add`, pop the staged values into the parameter slots for `a` and
   `b`;
5. load `a`, add `b`, return in `A`;
6. store `A` into `result`.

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

A call inside `+`, `if`, or `begin` is not a tail call.

## Closures

Lambdas are lifted to hidden procedures. Captured variables become extra
parameters. At closure creation, the compiler copies the captured values into
the 16-byte table entry. `funcall` copies arguments to the shared block, loads
the closure's code pointer, and jumps.

Mutable captures are written back to the table on return. The table has 256
entries and no garbage collector. The code generator emits the closure runtime
only when a program uses first-class features.

## Banking

The compiler treats `bank!` as a special form. It refuses to emit a direct bank
switch at or above `$4000`, because the next instruction would be fetched from
the newly selected bank. The library's bank routines are placed first in
`hw-lib.scm` so they remain below `$4000`, and they restore the base bank
before returning.

`peek-page`, `poke-page`, and `mem-read`/`mem-write` are the low-level tools;
`bank-read`, `bank-write`, and `bank-fill` are the safe API.

## What the compiler does not do

- No lists, strings, vectors, or user macros.
- No general 16-bit integer arithmetic.
- No non-tail recursion.
- No reentrant procedures.
- No garbage collection or shared by-reference closures.
- No raw-byte peephole optimization.
- No register allocator beyond the simple expression temporaries and
  graph-colored parameter slots.

These are design choices, not unfinished features. The compiler is meant to be
read, tested, and extended.

## What you learned

- The compiler is a sequence of small passes, not a black box.
- Parameter slots are colored; `let` bindings use arenas.
- Tail calls are jumps; non-tail recursion is rejected.
- The XEX writer lays out a trampoline, procedures, executable forms, and an
  `RTS`.
- Safe structured optimizations replace a risky peephole optimizer.

## Try it

1. Compile a tiny program and inspect the `.xex` bytes with `xxd`.
2. Change `(define x (+ 2 3))` to `(define x (+ a 3))` and compare the
   generated size.
3. Read `compile-expr` in `atari/compiler.scm` and find the constant-folding
   path.
4. Explain why a direct `bank!` above `$4000` is unsafe.
