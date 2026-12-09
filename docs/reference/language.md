# Language Reference

This document defines the language accepted by the Klukji compiler. It is the
authoritative reference. When it conflicts with the book or a tutorial, this
document and the compiler source win.

Klukji is not a full Scheme. It combines a small byte-oriented core with
explicit 16-bit words, heap-allocated lists/strings/vectors, characters,
Atari OS floating-point numbers, compile-time macros, non-tail recursion, and
re-entrant procedures. The additions are deliberately explicit: byte
arithmetic and word arithmetic are separate, and a value's representation is
the programmer's responsibility.

## Source format

- Source is a sequence of top-level forms, optionally wrapped in one outer pair
  of parentheses. The game uses the outer wrapper.
- Whitespace and newlines are insignificant.
- `;` starts a comment to the end of the line.
- Identifiers are symbols. Case is significant.
- Exact integer literals are decimal or Scheme hexadecimal (`#xD200`);
  `$D200` is documentation notation, not source syntax. `0x` is not part of
  the reader.
- Character literals use the host Scheme syntax: `#\A`, `#\Space`, `#\Newline`.
  Their code must be `0..255`.
- String literals are double-quoted: `"HELLO"`. Each character code must be
  `0..255`.
- Vector literals use `#(...)`: `#(1 2 3)`. Elements must be exact integers or
  characters.
- Flonum literals use a decimal point or exponent: `1.5`, `-2.25`, `1.0`.
  They are compiled to Atari decimal floating-point values.
- Proper lists may be quoted: `'(1 2 3)` or `(quote (1 2 3))`. Symbols inside a
  quoted form are not supported as data.

Example:

```scheme
(
 (define answer 42)
 (define-word total 1000)
 (define (double x) (return (* x 2)))
 (poke 1536 (call double answer))
 (define-word sum (w+ total 234))
)
```

## Values and representations

The compiler has several distinct value representations:

| Representation | Range / shape | Stored in |
|---|---|---|
| byte | unsigned `0..255` | one zero-page byte, or `A` during evaluation |
| word | unsigned `0..65535` | two consecutive zero-page bytes |
| character | byte code `0..255` | a byte |
| string pointer | 16-bit pointer to a tagged object | a word |
| vector pointer | 16-bit pointer to a tagged object | a word |
| list pointer | 16-bit pointer to a cons cell, or `0` for the empty list | a word |
| float pointer | 16-bit pointer to a tagged object | a word |
| closure ID | unsigned `0..255` | a byte |

Byte arithmetic is modulo 256:

```scheme
(+ 250 10)   ; 4
(- 3 5)      ; 254
(* 16 16)    ; 0
```

There are no negative byte values. `<`, `>`, `<=`, and `>=` are unsigned for
bytes.

Word arithmetic is modulo 65536. It is written with `w`-prefixed operators and
kept separate from byte arithmetic:

```scheme
(define-word a 1000)
(define-word b 234)
(set-word! a (w+ a b))       ; 1234
(set-word! a (w* a b))       ; modulo 65536
```

Characters are byte codes. They are not a distinct tagged type: `char?` is not
provided. Comparisons and predicates operate on the byte code.

Strings, vectors, and floats are pointers to tagged heap or code objects. A
pointer is only valid for the object it came from. Passing a raw integer to
`car`, `vector-ref`, `f+`, and similar operations is undefined behavior.

## Truth

- `0` is false.
- Any nonzero value is true.
- Comparisons and predicates return `1` or `0`.

## Core byte forms

### Integer and symbol

An exact integer is a byte value in byte context. A symbol resolves to a
variable, parameter, procedure value, or label depending on context.

### `(if cond then [else])`

Evaluates `cond`; if nonzero, evaluates `then`; otherwise `else` (or nothing).
`if` can be used as a statement or as an expression. As an expression, a
missing else yields `0`.

```scheme
(if (> score 100) (set! level 2) (set! level 1))
```

### `(begin form...)`

Evaluates forms in order. In statement position the result is discarded; in
expression position the result is the last form's value. Empty `begin` yields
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

Returns a byte from the current byte procedure. In a procedure, `return`
produces the value in `A` and executes `RTS`. At top level it returns from the
executable entry sequence.

A tail call must have the exact shape `(return (call ...))` or
`(return (funcall ...))`; see [Tail calls](#tail-calls).

### `(return-t proc arg...)`

Explicit tail call.  The arguments are evaluated and placed in `proc`'s
parameter slots, then control jumps to `proc` instead of executing a
`JSR`/`RTS` pair.  This keeps the 6502 stack constant for state-machine loops
such as `game-loop`, and is used by the native Tetris source.  The target must
be a byte procedure; the form is only valid inside a procedure.  It is
equivalent to the automatic `(return (call proc ...))` tail-call shape but does
not depend on the compiler's cycle analysis.

### `(return-word expr)`

Returns a 16-bit word from a word procedure. The word expression is evaluated
in `WACC`, then the procedure executes `RTS`. `return-word` is only valid
inside a procedure declared with `define-word`.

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

## Byte arithmetic and comparison

Core binary forms:

| Form | Result |
|---|---|
| `(+ a b)` | sum modulo 256 |
| `(- a b)` | difference modulo 256 |
| `(* a b)` | product modulo 256 |
| `(quotient a b)` | integer quotient; `b=0` -> 0 |
| `(modulo a b)` | remainder; `b=0` -> `a` |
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

## 16-bit words

Words are explicit. They are not interchangeable with bytes: use `wlow` and
`whigh` to extract bytes, or `wbytes` to combine them.

### Word expressions

| Form | Result |
|---|---|
| `(w+ a b)` | sum modulo 65536 |
| `(w- a b)` | difference modulo 65536 |
| `(w* a b)` | product modulo 65536 |
| `(w/ a b)` | unsigned quotient; `b=0` -> 0 |
| `(wmod a b)` | unsigned remainder; `b=0` -> `a` |
| `(wband a b)` | bitwise AND |
| `(wbor a b)` | bitwise OR |
| `(wxor a b)` | bitwise exclusive OR |
| `(wshl a n)` | shift left by the low byte of `n` |
| `(wshr a n)` | logical shift right by the low byte of `n` |
| `(wbytes lo hi)` | word with low byte `lo` and high byte `hi` |
| `(wlow w)` | low byte of a word |
| `(whigh w)` | high byte of a word |
| `(call-word f arg...)` | call a word procedure |

Word comparisons are byte expressions:

| Form | Result |
|---|---|
| `(w= a b)` | 1 if equal |
| `(w< a b)` | 1 if unsigned less |
| `(w> a b)` | 1 if unsigned greater |
| `(w<= a b)` | 1 if less or equal |
| `(w>= a b)` | 1 if greater or equal |
| `(w<> a b)` | 1 if not equal |

A word expression may contain word variables, word literals, byte expressions
(zero-extended to a word), and other word expressions.

```scheme
(define-word x 1000)
(define-word y (w+ x 234))
(poke 1536 (wlow y))
(poke 1537 (whigh y))
```

### Word variables

```scheme
(define-word name expr)
(set-word! name expr)
(let-word ((name expr) ...) body...)
```

`define-word` allocates two zero-page bytes. `set-word!` assigns both bytes.
`let-word` is a statement with parallel bindings; initializers are evaluated in
the outer environment. A `let-word` binding occupies two slots in the
per-procedure let arena.

A word variable used in a byte context is a compile-time error; use `wlow` or
`whigh`. A byte variable used in a word context is zero-extended.

### Word procedures

```scheme
(define-word (name arg...) body...)
```

All parameters are words. The result is returned with `return-word` and is a
word. Calls use `call-word` in a word expression:

```scheme
(define-word (wsum a b)
  (return-word (w+ a b)))

(define-word total (call-word wsum 300 400))
```

Word procedures may recurse. Their parameters occupy two zero-page bytes each,
and recursive calls preserve the older activation through the same frame
mechanism as byte procedures. Word procedures are not first-class values; use
a byte procedure and a `funcall` when dynamic dispatch is required.

## Variables and definitions

### `(define-abs name expr)` and `(define-abs-word name expr)`

Static-placement variants of `define`/`define-word`.  The host compiler
allocates them in the absolute arena at `$9500`; the native bootstrap places
its own compiler state above its code instead.  They are intended for
self-hosting code, where zero page is needed for compiler temporaries.  A
procedure definition with `(define-abs (name args...) body...)` likewise gets a
private static frame.  These forms are rewritten to ordinary definitions before
macro expansion, so the optimizer and validators see normal `define` forms.

### `(define name expr)`

Creates a global byte variable and initializes it. A `define` inside a
procedure does not create a new local binding: if the name already resolves to
a parameter or `let` slot it assigns that slot; otherwise it allocates a global.
Use `let` for new locals. Global byte variables live in zero page and are a
finite resource.

`define` with a word initializer is an error; use `define-word`.

### `(set! name expr)`

Assigns to an existing global byte variable, a parameter, or a mutable captured
variable. `set!` on an unknown name or a word variable is a compile-time error.

### `(let ((name init) ...) body...)`

Creates lexical byte bindings. `let` is available in statement and expression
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
nested `let` forms reuse slots when lifetimes do not overlap.

## Procedures

### Definition

```scheme
(define (name arg...) body...)
```

Byte procedure definitions are top-level only. The body is a sequence of
statements. Use `return` to produce a byte result.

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

### Recursion and re-entrancy

The compiler builds a call graph. Procedures in a recursion cycle no longer
share a single unprotected frame. Around a call whose target can be active
again, the compiler saves the target's parameter and let slots on the 6502
stack, performs the call, and restores the slots. This makes direct and mutual
recursion, including non-tail recursion, correct.

```scheme
(define (fact n)
  (if (zero? n)
      (return 1)
      (return (* n (call fact (- n 1))))))
```

A cycle that consists only of tail calls still uses `JMP`, so tail recursion
and mutual tail recursion use constant stack space. A tail call inside a
non-tail cycle is compiled as a normal call followed by `RTS`, preserving the
older activation at the cost of stack space.

Recursive procedures used as first-class values receive a re-entrant wrapper
in the closure table. A recursive closure that calls itself through `funcall`
also receives a wrapper, so its captured and let values survive the recursive
call.

The hardware stack is still only 256 bytes. Very deep non-tail recursion can
overflow it; the compiler does not insert a stack check.

### Tail calls

Only these forms are compiled as tail calls:

```scheme
(return (call f arg...))
(return (funcall f arg...))
```

They stage the arguments and `JMP` to the target instead of `JSR` when it is
safe. The current return address stays on the stack, so tail recursion and
mutual tail recursion use constant stack space.

```scheme
(define (count n acc)
  (if (zero? n)
      (return acc)
      (return (call count (- n 1) (+ acc 1)))))
```

A call inside `+`, `if`, or `begin` is not a tail call; it is compiled as a
normal call with frame preservation when needed.

## Derived control forms

These are built-in macros:

```scheme
(when cond body...)
(unless cond body...)
(cond (test body...)... (else body...))
```

`cond` clauses must be proper lists; `else` must be last. `when` and `unless`
require at least one body form.

## First-class functions

### `(lambda (arg...) body...)`

Creates an anonymous byte procedure. The compiler lifts it to a hidden
top-level procedure. Lexical variables mentioned in the body become captures.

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
- Mutable captures are written back to the closure entry before every return,
  including a tail call or fallthrough.
- No shared by-reference environments and no garbage collector.
- Recursive procedures and recursive closures receive re-entrant wrappers.

The closure table is at `$0B00-$1AFF` (16 bytes per entry). The shared argument
block is `$0AE0`; `$D1` holds the next ID; `$D2/$D3` hold the current closure
pointer.

Caveats:

- `funcall` performs no runtime arity or type check. Wrong argument counts use
  stale argument-block bytes; an invalid ID jumps to arbitrary memory.
- Because a `funcall` can reach any procedure used as a value, those
  procedures are treated conservatively for parameter-slot coloring and
  recursion/frame analysis.
- Dynamic IDs wrap after 256 allocations; there is no garbage collector.
- A named procedure used as a value is recognized only when the program uses
  first-class features somewhere (a lambda or `funcall`); otherwise the symbol
  is diagnosed as an unknown variable.

## Characters

Character literals are bytes. The following forms are byte expressions:

| Form | Result |
|---|---|
| `(char->integer c)` | character code |
| `(integer->char n)` | character with code `n` |
| `(char=? a b)` | equality |
| `(char<? a b)` | unsigned less |
| `(char>? a b)` | unsigned greater |
| `(char<=? a b)` | less or equal |
| `(char>=? a b)` | greater or equal |
| `(char-alphabetic? c)` | 1 for ASCII letters |
| `(char-numeric? c)` | 1 for ASCII digits |
| `(char-upper-case? c)` | 1 for ASCII uppercase |
| `(char-lower-case? c)` | 1 for ASCII lowercase |

```scheme
(poke 1536 #\A)                 ; 65
(poke 1537 (char->integer #\A)) ; 65
(poke 1538 (char-alphabetic? #\z)) ; 1
```

Character codes are byte codes, not Atari screen codes. Use the library's font
and screen helpers when you need screen codes.

## Lists

Lists are heap-allocated cons cells. The empty list is the word `0`.

| Form | Result |
|---|---|
| `(cons car cdr)` | new cons cell |
| `(list expr...)` | proper list (expands to nested `cons`) |
| `(car p)` | car word |
| `(cdr p)` | cdr word |
| `(pair? p)` | 1 if `p` points at a cons cell |
| `(null? p)` | 1 if `p` is `0` |
| `(set-car! p v)` | mutate car |
| `(set-cdr! p v)` | mutate cdr |

```scheme
(define-word p (list 1 2 3))
(poke 1536 (wlow (car p)))                 ; 1
(poke 1537 (wlow (car (cdr p))))           ; 2
(set-car! p 9)
```

Quoted proper lists of constants are supported:

```scheme
(define-word q '(1 2 (3 4)))
```

`quote` expands to `list` and constant literals. Quoted symbols are not
supported. A quoted list is allocated on the heap at run time.

## Strings

String literals are tagged objects in the code segment. They are immutable.

| Form | Result |
|---|---|
| `(string-length s)` | low byte of the length |
| `(string-ref s i)` | byte at index `i` |
| `(string=? a b)` | 1 if equal |
| `(string? x)` | 1 if `x` points at a string |

```scheme
(define-word s "hello")
(poke 1536 (string-length s))       ; 5
(poke 1537 (string-ref s 1))        ; 101, 'e'
(poke 1538 (string? s))             ; 1
(poke 1539 (string=? s "hello"))    ; 1
```

String lengths are stored as 16-bit values, but `string-length` and `string=?`
use the low byte. String literals are limited to 252 bytes and literal
`string-ref` indices to 251; the index is added to an 8-bit Y offset. Dynamic
indices are not bounds-checked, so keep them in 0..251.

There is no string mutation, `string-append`, or string-to-list conversion yet.

## Vectors

Vector literals are tagged objects in the code segment and are immutable.
`(vector ...)` allocates a mutable vector on the heap.

| Form | Result |
|---|---|
| `(vector expr...)` | new heap vector |
| `#(1 2 3)` | static vector literal |
| `(vector-ref v i)` | word element |
| `(vector-set! v i x)` | mutate element |
| `(vector-length v)` | low byte of the length |
| `(vector? x)` | 1 if `x` points at a vector |

```scheme
(define-word v (vector 10 20 30))
(poke 1536 (vector-length v))        ; 3
(poke 1537 (wlow (vector-ref v 1)))  ; 20
(vector-set! v 1 99)
(poke 1538 (wlow (vector-ref v 1)))  ; 99
```

Vector literals and `(vector ...)` constructors are limited to 126 elements;
literal `vector-ref`/`vector-set!` indices are limited to 125 because the
element offset is an 8-bit Y value. Dynamic indices are not bounds-checked, so
keep them in 0..125. `vector-set!` on a static `#(...)` literal writes into the
code segment; only mutate vectors created with `(vector ...)`.

## Floating point

Floats use the Atari OS decimal floating-point package. The compiler emits
calls to the ROM routines at `$D800-$DB28`; this requires the Atari OS (real
hardware or atari800). The unit-test CPU does not contain the FP ROM, so float
programs are tested with the emulator suite.

A float is a pointer to a tagged heap object. Float literals are parsed by the
OS at run time and stored on the heap.

| Form | Result |
|---|---|
| `(f+ a b)` | sum |
| `(f- a b)` | difference |
| `(f* a b)` | product |
| `(f/ a b)` | quotient |
| `(int->f n)` | word integer to float |
| `(f->int x)` | float to word integer (rounds to nearest) |
| `(float? x)` | 1 if `x` points at a float |
| `(f= a b)` | equality |
| `(f< a b)` | less |
| `(f> a b)` | greater |
| `(f<= a b)` | less or equal |
| `(f>= a b)` | greater or equal |
| `(f<> a b)` | not equal |

```scheme
(define-word x (f+ 1.5 2.25))   ; 3.75
(define-word y (f* 2.0 3.5))    ; 7.0
(poke 1536 (wlow (f->int x)))   ; 4 (FPI rounds)
(poke 1537 (f< 1.5 2.25))       ; 1
```

Float operations require float operands. Passing a raw integer word to `f+`
treats the integer as a pointer and is undefined behavior. Use `int->f` first.

`f->int` uses the OS conversion, which rounds to the nearest integer. Floating
point values outside the 16-bit integer range are not checked.

## User macros

Top-level macros are defined with `define-macro`:

```scheme
(define-macro (name arg...) body...)
```

The body is evaluated at compile time in the host Scheme. It receives the
unevaluated argument forms and returns a form. The result is expanded again,
recursively.

```scheme
(define-macro (twice x) `(+ ,x ,x))
(define-macro (my-when test . body) `(if ,test (begin ,@body)))

(poke 1536 (twice 5))       ; 10
(my-when 1 (poke 1537 7))   ; 7
```

Rules:

- `define-macro` is top-level only and must appear before its first use.
- Macro expansion is unhygienic: generated identifiers can capture user names.
- A macro body may use the host Scheme; it is not restricted to the compiled
  subset.
- `quote` data is not macro-expanded.
- Procedure parameter lists, `lambda` parameters, and `let` binding names are
  not macro-expanded; initializers and bodies are. This means a procedure
  parameter may share a name with a macro without being mistaken for a call.
- The expansion limit is 10,000 macro calls per program.

## Memory primitives

### Literal-base forms

```scheme
(peek address)
(poke address value)
(abyte base index)
(aset! base index value)
```

- `peek`/`poke` require a literal address `0..65535`.
- `abyte`/`aset!` require a literal base `0..65535`; `index` is a byte
  expression. They use absolute indexed addressing.
- `poke`/`aset!` do not bounds-check; writing outside a table corrupts memory.

### Screen

```scheme
(screen! row col code)
```

Computes `$8000 + row*40 + col` using the shared screen pointer in
`$CF/$D0`. Rows 0..23 and columns 0..39 are valid; invalid coordinates are
clipped (the write is ignored). `code` is a byte expression.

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

Builds the address `page*256 + offset` from two byte expressions. `mem-read`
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
| `(lda address)` / `(sta address)` | load/store A at an absolute address |
| `(ldx address)` / `(ldy address)` | load X/Y from an absolute address |
| `(stx address)` / `(sty address)` | store X/Y to an absolute address |
| `(sei)` / `(cli)` | disable/enable interrupts |
| `(brk)` | breakpoint; enters the emulator monitor with `-bbrk` |
| `(jsr address)` | call a literal 6502 address |
| `(dli! handler)` | install a display-list interrupt handler at `$0200` |
| `(vector! address handler)` | install a 16-bit handler vector |
| `(rti)` | return from interrupt |

`dli!` takes a procedure name; the handler must end with `rti`. `vector!` takes
a literal address (0..65534) and a procedure name; it writes the handler's
low/high bytes to `address` and `address+1`. Use it for POKEY timer vectors
such as `$0212` (timer 2) or an OS vector you have saved. The write is two
separate stores, so mask the interrupt source (or disable interrupts) while
installing it. The handler must be a non-recursive byte procedure with no
parameters; it should preserve A/X/Y and any compiler temporaries it uses. Avoid `let`/word
expressions in handlers unless their slots cannot alias the interrupted
mainline. The library's `music-irq`
is a worked example. See the [Atari Reference](atari.md) and the library's
DLI examples.
`jsr` is an escape hatch for OS routines and hand-written assembly; it does not
save or restore compiler frames.

## Heap and static data

Heap allocation is used by `cons`, `list`, `vector`, quoted lists, and float
literals. The heap occupies `$7000-$7FFF` (4 KB). There is no garbage
collector; allocations persist for the life of the program.

- The heap pointer is a 16-bit value in `$1B0A/$1B0B`.
- Allocation returns `0` when the heap would reach `$8000`.
- When heap features are used, generated code must end below `$7000`; the
  compiler checks this.
- String and vector **literals** are emitted in the code segment, not the heap.
- The heap is initialized at program start before top-level executable forms.

## Compiler model

### Zero page

```text
$80-$83     expression temporaries
$84-$CE     user globals, byte/word parameters, let arenas
$CF/$D0     screen pointer
$D1-$D3     closure runtime
$D4-$E5     Atari OS FP registers FR0/FR1 (float programs)
$E6-$FF     OS FP workspace (float programs)
$1B00-$1B0B word/heap scratch
```

The compiler reports zero-page exhaustion as a compile-time error. The current
game uses 73 of 75 user bytes (`$84-$CC`; two free). Word variables and word
procedures consume two bytes per binding/parameter.

### Entry and XEX

Generated code is linked at `$2000`:

1. a trampoline at `$2000` jumps over procedure bodies;
2. procedure bodies follow (plus `%%alloc` when heap features are used);
3. re-entrant wrappers and closure-entry initialization follow;
4. executable top-level forms run in source order;
5. an `RTS` follows them;
6. the XEX run address is `$2000`.

Literal data is emitted inline where it is used. The segment must end below the
`$7000` heap when heap features are used, or below `$8000` otherwise. The
current game ends at `$6E74`, 395 bytes below the heap.

### Optimization

Safe structured reductions are applied during code selection:

- literal `aset!`/`abyte`/`screen!` addressing;
- immediate operands for constants;
- shifts/masks for power-of-two `*`, `quotient`, `modulo`;
- `screen!` pointer stores and clipping;
- constant folding modulo 256;
- direct byte loads for word/string/vector literals.

Two late passes then run over the whole program:

- **Dead procedure elimination** removes definitions that no executable form,
  call, procedure value, `dli!`/`vector!` handler, or shared-global user can
  reach. This
  is a whole-program optimization: if an external caller enters an unused
  procedure by a hard-coded address, it will not be present.
- **The second pass** decodes instructions with symbolic labels and relaxes
  branches, threads jumps, converts tail calls, removes dead tails, and applies
  flag-safe local peepholes. Inline string/vector/float data is kept opaque and
  byte-exact. The pass does not reorder basic blocks, use liveness analysis, or
  touch hardware registers.

The current Tetris build uses these passes to fit in 20,085 bytes instead of
23,379 (3,294 bytes saved). See [Compiler Internals](../compiler.md) for the exact rules.

## Diagnostics

The compiler reports:

- unknown variables and procedures;
- wrong arity;
- invalid form shapes, including dotted/improper lists;
- literal/address range errors, including `vector!` above `$FFFE`;
- duplicate labels, procedures, parameters, and `let` binding names;
- vector/string literal and literal-index limits;
- unknown or invalid `set!`/`set-word!` targets;
- byte/word representation mismatches;
- first-class procedure limits;
- zero-page exhaustion;
- code/heap overlap;
- direct bank switches whose 24-byte PORTB sequence would cross `$4000`;
- malformed macros and macro-expansion loops.

The build exits nonzero on the first failed program; fix the first error before
reading later ones.

## Known limitations

- Lists/vectors use 16-bit elements; there is no uniform boxed value type.
- No garbage collector; heap allocations persist.
- Heap is 4 KB and must coexist with code below `$7000`.
- Strings are immutable; there is no `string-append`, `string-set!`, or
  string-to-list conversion.
- `string-length`/`string=?`/`vector-length` expose only the low length byte.
- No bounds checks in `string-ref`, `vector-ref`, or `vector-set!`.
- `vector-set!` on a static `#(...)` literal writes into the code segment.
- `(vector ...)` stages two stack bytes per element. The 126-element limit is
  the 8-bit-index format limit, not a guarantee that a deeply nested
  constructor fits the 256-byte 6502 stack.
- Floats require the Atari OS FP ROM and are decimal, not IEEE binary floats.
- `f->int` rounds; there is no overflow check.
- Word procedures are not first-class values.
- Macros are unhygienic and top-level only.
- No exceptions or runtime error handling.
- No relocatable code; the XEX is linked at `$2000`.
- The 6502 stack is 256 bytes; deep non-tail recursion can overflow.
- Zero page, code space, and heap space are finite and checked at build time.

## Quick grammar

```text
program   := form*
form      := integer | flonum | character | string | vector | symbol | (form*)
define    := (define name expr) | (define (name arg*) stmt*)
           | (define-word name expr) | (define-word (name arg*) stmt*)
stmt      := form
           | (if expr stmt [stmt])
           | (begin stmt*)
           | (while expr stmt*)
           | (return expr) | (return-word expr)
           | (label name) | (goto name)
           | (define ...) | (set! name expr)
           | (define-word ...) | (set-word! name expr)
           | (let ((name expr)*) stmt*) | (let-word ((name expr)*) stmt*)
           | (call name expr*) | (return (call name expr*))
           | (set-car! expr expr) | (set-cdr! expr expr)
           | (vector-set! expr expr expr)
           | (screen! expr expr expr)
           | (dli! name) | (vector! addr name)
           | (lda addr) | (sta addr) | (ldx addr) | (ldy addr)
           | (stx addr) | (sty addr)
           | (php) | (plp) | (pha) | (pla) | (rti) | (sei) | (cli)
           | ...
expr      := integer | flonum | character | string | vector | symbol
           | (if expr expr [expr]) | (begin expr*)
           | (let ((name expr)*) expr*) | (call name expr*)
           | (funcall expr expr*) | (lambda (arg*) stmt*)
           | (quote datum)
           | (+ expr expr) | ... | (peek addr) | (abyte base idx)
           | (w+ expr expr) | ... | (wlow expr) | (whigh expr)
           | (cons expr expr) | (car expr) | (cdr expr)
           | (vector expr*) | (vector-ref expr expr)
           | (string-length expr) | (string-ref expr expr) | (string=? expr expr)
           | (f+ expr expr) | ... | (int->f expr) | (f->int expr)
           | (call-word name expr*) | (mem-read expr expr) | ...
macro     := (define-macro (name arg*) body*)
```

The braces are illustrative; the compiler validates exact arities.

## Self-hosted K0 subset

The on-target compiler built by `selfhost/SELFHOST-PLAN.md` (the 18,640-byte
loader K0 plus banked overlays) accepts a smaller byte-oriented subset than
the host compiler above. It runs on a 130XE under DOS 2.5 and self-hosts
byte-identically. The forms below are the additional surface forms it
handles beyond its S0 core (`define`, `defun`, `if`, `while`, `begin`,
`set!`, `+ - 1+ 1- < > = and or not`, `peek poke aset! abyte jsr ldx`,
`mw ret rt`).

### `$8000` overlay (`expander.bin`, 8,176 bytes)

- Derived forms: `when`, `unless`, `cond`, `case`, multi-form `begin`.
- `let`, `let*`, `letrec` (bindings lower to globals with sequential
  `set!`; `letrec` zero-initializes first), internal `define`.
- Named `let` in these shapes, lowered to a `while` with reverse-order
  updates: `(if test (loop args) base)`, a `begin`-wrapped then branch,
  a base-less `when` or inverted `unless` body, an inverted `if`
  (base first), a `cond` body (first clause loops, `else` is the base;
  exit clause(s) first with `else` or tested loop clause; and the
  additive non-final pattern `(+ EXPR (loop args...))` via an
  accumulator variable). A named let
  whose body does not use the loop name falls back to plain `let`.
- `(funcall f)` for procedure symbols and first-class dispatch slices.

### Bank-2 lifter (`bank-lifter.bin`, 8,155 bytes)

- Anonymous `lambda` lifting with lexical captures (hidden defuns queued
  through the bank-2 pending-form queue), `(closure id proc arity
  captures...)`, and `call1`–`call4`/`funcall` argument dispatch.
- Self-hosted `define-macro`: up to 8 macros and 256 template tokens;
  spaced (`, x`, `,@ x`) and glued (`,x`, `,@x`) unquote/splicing;
  `let`/`let*`/`lambda`-bound template names are renamed to fresh
  symbols at store time, and free template identifiers are aliased
  to fresh symbols copying the original table entries (define the
  referenced global/procedure before the macro). Plain parameters
  without `,` are literal; unquote accepts a parameter symbol only.

### Host lowerers (mechanical passes feeding K0)

- `lower-data.py` / `lower-quasi.py`: string/vector/quoted data literals
  to length-prefixed blobs; quasiquote with runtime unquote and
  runtime-length `,@` splicing; `append`/`length`/`list-ref` via the
  data runtime (`dlen`/`dref`/`dset`).
- `lower-map.py`: `define-macro` (host-expanded, hygienic for template
  `let`/`let*`/`lambda` names), `map`/`for-each` over data vectors,
  `do`, character literals (`#\A`, `#\Space`, …), exact-arity and
  rest-clause `case-lambda` (direct calls dispatched by arity), and
  varargs dotted formals lowered to a data-id rest parameter
  (`length`/`list-ref`/`null?`/`pair?`/`car` on the rest parameter;
  one static blob per call site, no `apply`/`cdr`).
- `lower-words.py`: `define-word`, `let-word`, `return-word`, word
  arithmetic/compare/shift/multiply/divide (`w+ w- w* w/ wmod wshl wshr
  w< w> w=`).
- `lower-floats.py`: self-contained two-byte binary floats (8-bit
  mantissa, sign + 7-bit biased exponent) with `f+ f- f* f/ fneg`,
  `f= f< f> f<= f>= f<>`, `int->f`, `f->int`, `define-float`
  variables/functions, `set-float!`, `let-float`, `return-float`.
  About 2–3 decimal digits; no NaN/infinity/subnormals; division by
  zero returns zero.

### K0 limits

224 symbols with 8-character names, 200-character source lines, at most
255 tokens per form and 1 KB of code per form. Bindings from the overlay
are globals (sequential `set!` semantics), expression-position `if`
returns the condition operand in some contexts, and closures must be
created as body statements. Each probe under `selfhost/native/tests/run-*.py`
exercises its form on the emulator; the DOS 2.5 Tetris build
(`run-dos25-tetris.sh`) is byte-identical to the host build.
