# Language Reference

This document defines the Scheme subset accepted by the compiler. It is the
authoritative language reference. When it conflicts with the book or a
tutorial, this document and the compiler source win.

The compiler is deliberately **not** a full Scheme. It supports unsigned bytes,
procedures, lexical `let`, tail calls, first-class functions, closures, and
direct memory access. It does not support lists, strings, vectors,
floating-point numbers, user macros, or non-tail recursion.

## Source format

- Source is a sequence of top-level forms, optionally wrapped in one outer pair
  of parentheses. The game uses the outer wrapper.
- Whitespace and newlines are insignificant.
- `;` starts a comment to the end of the line.
- Identifiers are symbols. Case is significant.
- Integer literals are decimal or Scheme hexadecimal (`#xD200`); `$D200` is
  documentation notation, not source syntax. `0x` is not part of the reader.
- No strings, characters, vectors, or dotted pairs.

Example:

```scheme
(
 (define answer 42)
 (define (double x) (return (* x 2)))
 (poke 1536 (call double answer))
)
```

## Values

There is one value type: an unsigned 8-bit integer, `0..255`. Address literals
in memory primitives may be `0..65535`, but they are not general values. Source
literals may be decimal (`53760`) or Scheme hexadecimal (`#xD200`).

Arithmetic is modulo 256:

```scheme
(+ 250 10)   ; 4
(- 3 5)      ; 254
(* 16 16)    ; 0
```

There are no negative numbers. A comparison such as `<` is unsigned.
`(< 200 10)` is false.

## Truth

- `0` is false.
- Any nonzero value is true.
- Comparison and predicate forms return `1` or `0`.

## Core forms

### Integer and symbol

An integer literal is a value. A symbol resolves to a variable, parameter,
procedure value, or label depending on context.

### `(if cond then [else])`

Evaluates `cond`; if nonzero, evaluates `then`; otherwise `else` (or nothing).
`if` can be used as a statement or as an expression. As an expression, a
missing else yields `0`.

```scheme
(if (> score 100) (set! level 2) (set! level 1))
```

### `(begin form...)`

Evaluates forms in order. In statement position, the result is discarded; in
expression position, the result is the last form's value. Empty `begin` yields
`0`.

### `(while cond body...)`

Repeats the body while `cond` is nonzero. There is no `break`; use a flag.

```scheme
(define i 0)
(while (< i 10)
  (aset! 2048 i 0)
  (set! i (+ i 1)))
```

### `(return expr)`

Returns from the current procedure. In a procedure, `return` produces the
value in `A` and executes `RTS`. At top level, it returns from the executable
entry sequence.

A tail call must have the exact shape `(return (call ...))` or
`(return (funcall ...))`; see [Tail calls](#tail-calls).

### `(label name)` and `(goto name)`

`label` defines a local/global label; `goto` jumps to it. Labels are ordinary
symbols and must be unique in their scope. `START` is not special; it is a
conventional entry label used by the game.

```scheme
(label AGAIN)
(call step)
(goto AGAIN)
```

Avoid jumping into or out of a procedure body. The compiler does not model
stack frames for `goto`.

## Arithmetic and comparison

Core binary forms:

| Form | Result |
|---|---|
| `(+ a b)` | sum modulo 256 |
| `(- a b)` | difference modulo 256 |
| `(* a b)` | product modulo 256 |
| `(quotient a b)` | integer quotient; `b=0` → 0 |
| `(modulo a b)` | remainder; `b=0` → `a` |
| `(remainder a b)` | same as `modulo` for unsigned values |
| `(band a b)` | bitwise AND |
| `(bor a b)` | bitwise OR |
| `(= a b)` | 1 if equal |
| `(< a b)` | 1 if unsigned `a < b` |
| `(> a b)` | 1 if unsigned `a > b` |

Derived forms (expanded by the compiler):

| Form | Meaning |
|---|---|
| `(<= a b)` | `(< b a)` inverted |
| `(>= a b)` | `(< a b)` inverted |
| `(neq? a b)` | not equal |
| `(zero? n)` | `n = 0` |
| `(even? n)` | bit 0 clear |
| `(odd? n)` | bit 0 set |
| `(1+ n)` | `n + 1` |
| `(1- n)` | `n - 1` |
| `(not x)` | `x = 0` |

`and` and `or` are short-circuiting and variadic. `and` with no arguments is
true (1); `or` with no arguments is false (0).

```scheme
(when (and (> x 0) (< x 9))
  (call move-left))
```

Division by zero is defined: `quotient` returns 0, `modulo`/`remainder`
returns the dividend. This avoids a hardware trap and makes generated code
deterministic.

## Variables and definitions

### `(define name expr)`

Creates a global variable and initializes it. A `define` inside a procedure
does not create a new local binding: if the name already resolves to a
parameter or `let` slot it assigns that slot; otherwise it allocates a global.
Use `let` for new locals. Global variables live in zero page and are a finite
resource.

### `(set! name expr)`

Assigns to an existing global or a mutable captured variable. `set!` on an
unknown name is a compile-time error.

### `(let ((name init) ...) body...)`

Creates lexical bindings. `let` is available in statement and expression
position. Initializers are evaluated before the bindings are installed.
Bindings are visible in the body, shadow outer names, and are not visible in
their own initializers.

```scheme
(define (mix a b)
  (let ((sum (+ a b))
        (diff (- a b)))
    (return (bor sum diff))))
```

`let` bindings are allocated in a per-procedure zero-page arena. Sibling and
nested `let` forms can reuse slots when lifetimes do not overlap.

## Procedures

### Definition

```scheme
(define (name arg...) body...)
```

Procedure definitions are top-level only. The body is a sequence of statements.
Use `return` to produce a result.

```scheme
(define (clamp n low high)
  (if (< n low) (return low))
  (if (> n high) (return high))
  (return n))
```

### Calls

```scheme
(call name arg...)
```

Arguments are evaluated left to right, staged on the 6502 stack, and copied
into the callee's parameter slots. Arity is checked at compile time. Forward
calls are allowed because all procedures are pre-scanned.

A call in statement position discards the result; a call in expression position
can be used as a value.

### Non-reentrancy

Procedures use fixed parameter slots. A procedure may not be active more than
once at the same time. Non-tail recursion is rejected at compile time.

### Tail calls

Only these forms are compiled as tail calls:

```scheme
(return (call f arg...))
(return (funcall f arg...))
```

They stage the arguments and `JMP` to the target instead of `JSR`. The current
return address stays on the stack, so tail recursion and mutual tail recursion
use constant stack space.

```scheme
(define (count n acc)
  (if (zero? n)
      (return acc)
      (return (call count (- n 1) (+ acc 1)))))
```

A call inside `+`, `if`, or `begin` is not a tail call and may create a
non-tail recursion cycle that the compiler rejects.

## Derived control forms

These are built-in macros, not user macros:

```scheme
(when cond body...)
(unless cond body...)
(cond (test body...)... (else body...))
```

`cond` clauses must be proper lists; `else` must be last. `when` and `unless`
require at least one body form.

## First-class functions

### `(lambda (arg...) body...)`

Creates an anonymous procedure. The compiler lifts it to a hidden top-level
procedure. Lexical variables mentioned in the body become captures.

```scheme
(define add5 (lambda (x) (+ x 5)))
(funcall add5 3)
```

### `(funcall fn arg...)`

Calls a procedure value. `fn` must be an expression evaluating to an 8-bit
closure ID. Named procedure symbols can be used as values; only procedures
actually used as values receive static closure entries.

### Limits

- Function values are 8-bit IDs; the closure table has 256 entries.
- Up to 12 arguments/captures per closure.
- Captures are copied by value at creation.
- Mutable captures are written back to the closure entry on return.
- No shared by-reference environments and no garbage collector.
- Procedures remain non-reentrant.

The closure table is at `$0B00-$1AFF` (16 bytes per entry). The shared argument
block is `$0AE0`; `$D1` holds the next ID; `$D2/$D3` hold the current closure
pointer.

Caveats:

- Mutable captures are written back on a normal `return` or fallthrough, but
  **not** when the closure exits via a tail call.
- `funcall` performs no runtime arity or type check. Wrong argument counts use
  stale argument-block bytes; an invalid ID jumps to arbitrary memory.
- Dynamic IDs wrap after 256 allocations; there is no garbage collector.
- A named procedure used as a value is recognized only when the program uses
  first-class features somewhere (a lambda or `funcall`); otherwise the symbol
  is diagnosed as an unknown variable.

## Memory primitives

### Literal-base forms

```scheme
(peek address)
(poke address value)
(abyte base index)
(aset! base index value)
```

- `peek`/`poke` require a literal address `0..65535`.
- `abyte`/`aset!` require a literal base `0..65535`; `index` is an 8-bit
  expression. They use absolute indexed addressing.
- `poke`/`aset!` do not bounds-check; writing outside a table corrupts memory.

### Screen

```scheme
(screen! row col code)
```

Computes `$8000 + row*40 + col` using the shared screen pointer in
`$CF/$D0`. Rows 0..23 and columns 0..39 are valid; invalid coordinates are
clipped (the write is ignored). `code` is an 8-bit expression.

```scheme
(screen-page! page)
```

Sets the high byte of the screen pointer and clears the low byte. Used by
`draw-buffer!`/`draw-screen!` for double buffering. `page` is 128 (`$8000`) or
132 (`$8400`) in this project.

### Computed addresses

```scheme
(mem-read page offset)
(mem-write page offset value)
```

Builds the address `page*256 + offset` from two 8-bit expressions. `mem-read`
is an expression and returns a byte; `mem-write` is a statement and its
accumulator result is unspecified.

### Banked pages

```scheme
(peek-page page offset)
(poke-page page offset value)
(bank! n)
(bank-base!)
```

`peek-page`/`poke-page` access `$4000 + page*256 + offset`. `bank!` selects
bank `n`; `bank-base!` restores the base bank. Direct `bank!` is rejected at or
above `$4000` because it would switch out the running code. Use the library's
`bank-read`/`bank-write`/`bank-fill` API instead.

`peek-page` is a low-level expression primitive with a narrow dispatch path:
prefer it in explicit expression positions (arguments, initializers, return
values), not as a standalone statement or a generic value branch.

## Low-level forms

These are intended for library/DLI work and advanced code:

| Form | Meaning |
|---|---|
| `(php)` / `(plp)` | push/pull processor status |
| `(pha)` / `(pla)` | push/pull accumulator |
| `(tax)` / `(tay)` / `(txa)` / `(tya)` | transfer registers |
| `(sei)` / `(cli)` | disable/enable interrupts |
| `(brk)` | breakpoint; enters the emulator monitor with `-bbrk` |
| `(dli! handler)` | install a display-list interrupt handler |
| `(rti)` | return from interrupt |

`dli!` takes a procedure name; the handler must end with `rti`. See the
[Atari Reference](atari.md) and the library's DLI examples.

## Compiler model

### Zero page

```text
$80-$83   expression temporaries
$84-$CE   user globals, parameters, let arenas
$CF/$D0   screen pointer
$D1-$D3   closure runtime
```

The compiler reports zero-page exhaustion as a compile-time error. The current
game uses 204 of 206 available bytes.

### Entry and XEX

Generated code is linked at `$2000`:

1. a trampoline at `$2000` jumps over procedure bodies;
2. procedure bodies follow;
3. executable top-level forms run in source order;
4. an `RTS` follows them;
5. the XEX run address is `$2000`.

The segment must end below `$8000`. The current game ends at `$6C2E`.

### Optimization

The compiler does not use a raw-byte peephole optimizer. Safe structured
reductions are applied during code selection:

- literal `aset!`/`abyte`/`screen!` addressing;
- immediate operands for constants;
- shifts/masks for power-of-two `*`, `quotient`, `modulo`;
- `screen!` pointer stores and clipping;
- constant folding modulo 256.

## Diagnostics

The compiler reports:

- unknown variables and procedures;
- wrong arity;
- invalid form shapes;
- literal/address range errors;
- duplicate labels, procedures, parameters;
- unknown or invalid `set!` targets;
- non-tail recursion;
- first-class procedure limits;
- zero-page exhaustion;
- bank switches at/above `$4000`.

The build exits nonzero on the first failed program; fix the first error before
reading later ones.

## Known limitations

- No lists, strings, vectors, characters, floats, or user macros.
- No general 16-bit arithmetic expressions.
- No non-tail recursion.
- Procedures are non-reentrant.
- No garbage collection or shared by-reference closures.
- No exceptions or runtime error handling.
- No relocatable code; XEX is linked at `$2000`.
- Zero page and code space are finite and checked at build time.

## Quick grammar

```text
program   := form*
form      := integer | symbol | (form*)
define    := (define name expr) | (define (name arg*) stmt*)
stmt      := form
           | (if expr stmt [stmt])
           | (begin stmt*)
           | (while expr stmt*)
           | (return expr)
           | (label name) | (goto name)
           | (define ...) | (set! name expr)
           | (let ((name expr)*) stmt*)
           | (call name expr*)
           | (screen! expr expr expr)
           | ...
expr      := integer | symbol | (if expr expr [expr]) | (begin expr*)
           | (let ((name expr)*) expr*) | (call name expr*)
           | (funcall expr expr*) | (lambda (arg*) stmt*)
           | (+ expr expr) | ... | (peek addr) | (abyte base idx)
           | (mem-read expr expr) | ...
```

The braces are illustrative; the compiler validates exact arities.
