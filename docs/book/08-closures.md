# 8. First-class functions and closures

Most 6502 languages stop at procedures with fixed arguments. This compiler goes
one step further: a procedure can be a value, and a `lambda` can capture local
variables. The implementation is deliberately small, but it is enough for
callbacks, factories, and state machines.

## Function values

A procedure name can be used as a value:

```scheme
(define f draw-frame)
(funcall f)
```

A function value is an **8-bit closure ID**. `funcall` looks up that ID in a
table and jumps to the associated code. Named procedures used as values get
fixed IDs; anonymous procedures get dynamic IDs.

Only procedures actually used as values receive static closure entries. The
rest are ordinary `call` targets with no table overhead. This keeps the closure table small; only procedures that are genuinely used
as values need entries.

## `lambda`

A `lambda` creates an anonymous procedure:

```scheme
(define add5 (lambda (x) (+ x 5)))
(poke 1536 (funcall add5 3))   ; 8
```

The compiler **lifts** the lambda to a hidden top-level procedure. If the
lambda mentions a local variable, that variable becomes an extra parameter:

```scheme
(define (make-adder n)
  (lambda (x) (+ x n)))

(define add5 (call make-adder 5))
(define add7 (call make-adder 7))
```

`make-adder` creates two closures. Each closure stores its own copy of `n`.
Calling `add5 3` returns 8; calling `add7 3` returns 10.

## Captures are by value

When a closure is created, its captured variables are copied into the closure
table entry. Later changes to the original variable do not affect the closure:

```scheme
(define (make-reader n)
  (lambda () n))

(define r (call make-reader 10))
;; changing n here would not change r
```

This is simple and predictable, and it avoids a garbage collector. The
trade-off is that closures do not share a mutable environment by reference.

## Mutable captures

A captured variable that is changed with `set!` is written back to the closure
entry when the lambda returns. That makes independent counters work:

```scheme
(define (make-counter)
  (let ((n 0))
    (lambda ()
      (set! n (+ n 1))
      n)))

(define c1 (call make-counter))
(define c2 (call make-counter))
(funcall c1)   ; 1
(funcall c1)   ; 2
(funcall c2)   ; 1
```

Each closure has its own copy of `n`. The write-back happens before every
return, including a tail call or fallthrough, so the next call sees the
updated value. Two closures created by the same factory do not share the
counter; that is the documented limitation.

## The closure runtime

The compiler reserves:

| Address | Use |
|---|---|
| `$0618-$061A` | closure call ID and saved pointer |
| `$0620-$062B` | shared argument block for `funcall` |
| `$0B00-$1AFF` | 256 closure entries, 16 bytes each |
| `$D1` | next closure ID |
| `$D2/$D3` | current closure pointer |

An entry stores the code pointer, the number of parameters, and captured
values. `funcall` copies arguments into the page-6 shared block, looks up the
entry, and jumps. A lambda call and a named-procedure call go through the
same dispatcher.

The table has 256 entries. IDs are bytes, so the limit is part of the type.
There is no garbage collector: a closure stays in the table for the life of the
program.

## Limits

- At most **12 arguments and captures** per procedure/closure.
- At most **256 closure IDs**, including named procedures used as values.
- Captures are copied at creation; mutable captures are written back on return.
- No shared by-reference environments and no garbage collection.
- A non-recursive closure is not safe to re-enter from an interrupt. Recursive
  closures receive a re-entrant wrapper; ordinary non-reentrancy rules still
  apply to their parameter slots.

These limits are checked at compile time where possible. If a lambda captures
too many variables, the build fails with a diagnostic.

## When to use closures

Closures are a good fit for:

- a callback invoked by an animation or menu;
- a factory that returns a configured procedure, such as `make-adder`;
- a small state machine with a private counter;
- a function value stored in a table of behaviors.

They are a poor fit for per-cell drawing or other hot loops. A `funcall` costs
a table lookup and an indirect jump; a direct `call` is smaller and faster. The
game no longer uses closures: the audio sequencer runs from the timer
interrupt, and the state loops are ordinary tail calls.

## Tail calls through `funcall`

A tail call can go through a function value:

```scheme
(define (run f)
  (return (funcall f)))
```

The same tail-call rules apply: the call must be the direct argument of
`return`. Mutable captures are written back before the indirect jump, so a
tail-called closure still sees updated state.

## A small dispatch example

For a handful of operations, a `cond` is still the clearest dispatch table:

```scheme
(define (apply-op op a b)
  (cond
    ((= op 0) (return (+ a b)))
    ((= op 1) (return (- a b)))
    ((= op 2) (return (band a b)))
    (else (return 0))))
```

If you need a dynamic table of procedures, a vector or list of closure IDs
works; select an ID and `funcall` it. Keep the table small and the IDs stable.
Recursive procedures used as values, and recursive closures that call
themselves through `funcall`, receive a re-entrant wrapper that preserves
their static frame.

## What you learned

- A function value is an 8-bit closure ID; `funcall` dispatches through a table.
- `lambda` is lifted to a hidden procedure; captures become extra parameters.
- Captures are copied by value; mutable captures are written back on return.
- The runtime has a 256-entry table and no garbage collector.
- Recursive closures get a re-entrant wrapper so their captures and lets
  survive the recursive call.
- Closures are useful for callbacks and factories, not hot per-cell loops.

## Try it

1. Write `make-adder` and test two adders with different captured values.
2. Write `make-counter` and verify that two counters are independent.
3. Use a closure as a per-frame callback in a small loop.
4. Explain why a closure capture is not a shared reference.
