# 4. Scheme in one sitting

This chapter is a fast but complete tour of the language the compiler accepts.
It is not a tour of all of Scheme. Think of it as a small, strict dialect with
8-bit values and no garbage collector.

You can read the exact rules in the [Language Reference](../reference/language.md).
This chapter is the friendly version.

## Forms and parentheses

A Scheme program is made of **forms**. A form is either:

- an integer literal, such as `42`;
- a symbol, such as `score`;
- a list, written with parentheses, such as `(+ 2 3)`.

The first element of a list is usually an operator or a special form. The rest
are its arguments. Whitespace and newlines do not matter. A semicolon starts a
comment that runs to the end of the line:

```scheme
(+ 2 3)        ; a procedure call
(define x 10)  ; a definition
```

The game source wraps all of its forms in one outer pair of parentheses. You
can also write a sequence of top-level forms without the outer wrapper; the
build driver accepts both styles.

## Values are bytes

The only numeric type is an unsigned byte, `0..255`.

```scheme
(define lives 3)
(define score 120)
```

Arithmetic is modulo 256:

```scheme
(+ 250 10)     ; 4
(- 3 5)        ; 254
(* 16 16)      ; 0
```

There are no negative numbers and no 16-bit arithmetic expressions. A 16-bit
address can be written as a literal in `peek`, `poke`, `abyte`, `aset!`, and
`screen!`, but it is not a general value.

Comparisons are unsigned:

```scheme
(= 3 3)        ; 1
(< 3 5)        ; 1
(> 3 5)        ; 0
(<= 3 3)       ; 1
(>= 4 5)       ; 0
(neq? 3 5)     ; 1
```

The truth convention is simple: **0 is false, any nonzero value is true**.
Comparison operators return `1` or `0`. Predicates such as `zero?`, `even?`,
and `odd?` do the same.

## Variables and assignment

```scheme
(define counter 0)
(set! counter (+ counter 1))
```

`define` creates a top-level variable. `set!` changes it. Variables live in
zero page; the compiler gives you a finite number of them and reports an error
if you run out.

## Arithmetic procedures

| Form | Meaning |
|---|---|
| `(+ a b)` | add modulo 256 |
| `(- a b)` | subtract modulo 256 |
| `(* a b)` | multiply modulo 256 |
| `(quotient a b)` | integer quotient |
| `(modulo a b)` | non-negative remainder |
| `(remainder a b)` | remainder (same as modulo for unsigned values) |
| `(band a b)` | bitwise AND |
| `(bor a b)` | bitwise OR |
| `(1+ n)` / `(1- n)` | increment / decrement |

Division by zero is defined: `quotient` returns 0 and the remainder returns the
dividend. That keeps the generated code deterministic instead of trapping.

Power-of-two division and multiplication are optimized by the compiler into
shifts and masks, so `(quotient x 8)` is cheap.

## Conditionals

```scheme
(if (> score 100)
    (set! level 2)
    (set! level 1))
```

`if` takes a condition, a then-branch, and an optional else-branch. If the
condition is zero, the else-branch runs. If there is no else, nothing happens.

`when` and `unless` are convenience forms:

```scheme
(when (> lines 10)
  (set! level 1))

(unless (zero? gameover)
  (call draw-over))
```

`cond` is useful for multi-way decisions:

```scheme
(cond
  ((= piece 0) (call draw-o))
  ((= piece 1) (call draw-i))
  (else (call draw-other)))
```

`and`, `or`, and `not` work as you expect and short-circuit:

```scheme
(when (and (> x 0) (< x 9))
  (call move-left))
```

Only `or` is explicitly variadic; write `and` with two arguments when in
doubt.

## Loops

The simplest loop is `while`:

```scheme
(define i 0)
(while (< i 10)
  (aset! 2048 i 0)
  (set! i (+ i 1)))
```

`while` checks the condition before each iteration. There is no `break`; use a
flag or structure the condition so the loop ends naturally.

For low-level control flow, the compiler supports labels and `goto`:

```scheme
(label AGAIN)
(call draw-frame)
(goto AGAIN)
```

Labels are ordinary symbols. `START` is not special; it is just the label the
game uses at its entry point. The compiler's entry trampoline jumps over
procedure bodies to the top-level executable forms, so `START` is a convenient
marker for readers.

## Procedures

A procedure is defined at top level:

```scheme
(define (square x)
  (* x x))

(define (clamp n low high)
  (if (< n low)
      (return low))
  (if (> n high)
      (return high))
  (return n))
```

Call a procedure with `call`:

```scheme
(define area 0)
(set! area (call square 7))
```

`return` leaves the current procedure and supplies its result. A procedure may
have several `return` forms; the first one reached wins. Code after a `return`
in the same branch is unreachable but the compiler does not complain.

There is no implicit return value. If a procedure falls off its last form, the
result is whatever the last expression produced, but explicit `return` is
clearer and is the project style.

### Forward calls

Procedures are pre-scanned, so you can call a procedure defined later in the
file:

```scheme
(define (a) (return (call b)))
(define (b) (return 42))
```

This is why the game can organize its source by topic rather than by dependency
order.

### No non-tail recursion

A procedure may not call itself (directly or indirectly) unless the call is in
tail position:

```scheme
;; accepted: tail call
(define (count n)
  (if (zero? n)
      (return 0)
      (return (call count (- n 1)))))

;; rejected: the call is not in tail position
(define (bad n)
  (if (zero? n)
      (return 0)
      (+ 1 (call bad (- n 1)))))
```

The compiler rejects non-tail recursion because procedures are non-reentrant:
their parameters live in fixed slots, not on a growable stack frame. Tail calls
are compiled into jumps, so they use constant stack space. See
[Chapter 6](06-procedures.md) for the details.

## `let` and local names

`let` introduces local bindings with lexical scope:

```scheme
(define (distance dx dy)
  (let ((ax (if (< dx 128) dx (- 256 dx)))
        (ay (if (< dy 128) dy (- 256 dy))))
    (return (+ ax ay))))
```

`let` can be used as a statement or as an expression. Initializers are
evaluated before the bindings are installed. The compiler assigns `let`
bindings to per-procedure arenas, so sibling and nested `let` forms can reuse
the same storage. This is covered in Chapter 6.

## `begin`

`begin` groups forms where a single form is expected:

```scheme
(if paused
    (begin
      (call draw-pause)
      (return 0))
    (call update-game))
```

It is also useful at top level to group initialization.

## Procedures as values

A procedure name can be used as a value, and `lambda` creates an anonymous
procedure:

```scheme
(define add5 (call make-adder 5))
(poke 1536 (funcall add5 3))   ; 8
```

This is the first-class-function feature. It has its own chapter
([Chapter 8](08-closures.md)) because it changes how you think about
procedures and memory.

## Comparison with a familiar language

If you know Python or JavaScript, the biggest differences are:

| This dialect | Python/JavaScript |
|---|---|
| all numbers are bytes | arbitrary integers |
| 0 is false | 0 is false in Python, falsy in JS |
| `(define (f x) ...)` | `def f(x): ...` |
| explicit `return` | implicit last expression |
| no lists or strings | built-in collections |
| no exceptions | compile-time diagnostics only |
| fixed parameter slots | stack frames |

The restrictions are real. They are also what make the generated 6502 small
enough to fit and simple enough to debug.

## Common errors

- **Unknown variable** — a typo or a variable used before its `define`.
- **Wrong number of arguments** — `call` checks the procedure signature.
- **Literal out of range** — an integer literal outside 0..255, or an address
  outside 0..65535 in a memory primitive.
- **Non-tail recursion** — rewrite as a loop or a tail call.
- **Zero-page exhausted** — too many globals/parameters; see the compiler
  report.
- **Duplicate label/procedure/parameter** — names must be unique in their
  scope.

The compiler reports these before writing an executable. Read the first error
first; later errors are often consequences.

## What you learned

- The language is made of forms, and only integers are values.
- Arithmetic is modulo 256; comparisons are unsigned; 0 is false.
- `if`, `when`, `unless`, `cond`, `and`, `or`, and `not` cover decisions.
- `while` and `label`/`goto` cover loops and low-level jumps.
- Procedures use `define`, `call`, and `return`; non-tail recursion is rejected.
- `let`, `begin`, and `lambda` are available.

## Try it

1. Write `(define (min a b) ...)` and `(define (max a b) ...)` using `if`.
2. Write `(define (clamp n low high) ...)` and test it with `make` or the
   compiler test runner.
3. Rewrite a `while` countdown as a tail-recursive procedure.
4. Explain why `(- 3 5)` is 254, not -2.
