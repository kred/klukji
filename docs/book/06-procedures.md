# 6. Procedures, the stack, and tail calls

Procedures are where a high-level language meets the 6502. This chapter
explains what the compiler does with a call, why some kinds of recursion are
rejected, and how to write loops that use constant stack space.

## A call in Scheme

```scheme
(define (add a b)
  (return (+ a b)))

(define result 0)
(set! result (call add 20 22))
```

The compiler must:

1. evaluate the arguments `20` and `22`;
2. transfer control to `add`;
3. make the values visible as `a` and `b`;
4. run the body;
5. return the result to the caller.

On a modern machine this is routine. On a 6502 with no relocatable stack
frames, it needs a convention.

## The compiler's calling convention

The compiler uses a simple, fast convention:

1. Arguments are evaluated left to right and pushed on the 6502 stack.
2. The caller executes `JSR` to the procedure.
3. The procedure copies the staged arguments into its **parameter slots** in
   zero page.
4. The body runs, reading parameters from those fixed slots.
5. `return` produces a value in `A` and executes `RTS`.

The parameter slots are not on the stack. They are fixed zero-page addresses,
chosen by a graph-coloring pass. Two procedures can share a slot if they can
never be active at the same time. Globals and parameters never share slots.

This is why procedures are **non-reentrant**: if a procedure is active again
before the first invocation returns, the second invocation would overwrite the
first one's parameters. The compiler rejects non-tail recursion so this cannot
happen accidentally.

## Why non-tail recursion is rejected

This is accepted:

```scheme
(define (countdown n)
  (if (zero? n)
      (return 0)
      (return (call countdown (- n 1)))))
```

This is rejected:

```scheme
(define (factorial n)
  (if (zero? n)
      (return 1)
      (* n (call factorial (- n 1)))))
```

In the second version, the call to `factorial` must return before the
multiplication can finish. That requires a new frame — or, in this compiler,
would overwrite `n` and the return address. Rejecting it is safer than
generating code that mysteriously fails.

The rule is about the call graph, not just direct self-calls. If `a` calls `b`
and `b` calls `a`, and either call is not in tail position, the compiler
rejects the cycle.

## Tail calls

A tail call is a call whose result is immediately returned:

```scheme
(return (call f x))
(return (funcall f x))
```

The compiler does not use `JSR` for these. It stages the new arguments and
then executes a `JMP` to the target. The current procedure's return address is
still on the stack, so when the target eventually returns, it returns directly
to the original caller. Stack depth does not grow.

This makes tail recursion a loop:

```scheme
(define (count n acc)
  (if (zero? n)
      (return acc)
      (return (call count (- n 1) (+ acc 1)))))
```

Even mutual tail recursion works:

```scheme
(define (even-loop n)
  (if (zero? n)
      (return 1)
      (return (call odd-loop (- n 1)))))

(define (odd-loop n)
  (if (zero? n)
      (return 0)
      (return (call even-loop (- n 1)))))
```

The game uses this for its state machine: `title-loop`, `game-loop`,
`over-loop`, and `over-wait` are zero-argument procedures connected by tail
calls. The 6502 stack does not grow when the game changes state.

### What counts as a tail call?

Only a call that is the direct argument of `return`:

```scheme
(return (call f x))          ; tail
(return (funcall f x))       ; tail
(return (+ 1 (call f x)))    ; not tail
(call f x)                   ; not tail; result ignored
```

The compiler recognizes the exact shapes. If you need a call followed by more
work, use a loop or restructure the procedure.

## Forward references and call graphs

The compiler pre-scans all procedure definitions before generating code, so
you can call a procedure defined later:

```scheme
(define (draw) (return (call draw-frame)))
(define (draw-frame) (return 0))
```

The pre-scan also builds the call graph used for parameter slot coloring and
for rejecting non-tail recursion. This is why source order is a matter of
readability, not dependency order.

## `let` and the arena

`let` creates local names:

```scheme
(define (mix a b)
  (let ((t (+ a b))
        (u (- a b)))
    (return (bor t u))))
```

The compiler allocates `let` bindings in a per-procedure **arena** in zero
page. It uses a conflict-coloring pass so sibling `let` forms can reuse the
same slots. Initializers are evaluated before the new bindings are installed,
which is what Scheme requires.

The arena is finite. If a procedure needs more locals than the allocator can
provide, the build fails with a zero-page exhaustion diagnostic. The game's
hot paths are written to use a small shared scratch set (`si`, `sj`, `bx`,
`by`, `t0`-`t7`) instead of allocating many locals.

## Labels and `goto`

`label` and `goto` are available for low-level control flow:

```scheme
(label AGAIN)
(if (zero? done)
    (begin
      (call step)
      (goto AGAIN)))
```

They are useful in generated code and in small state machines, but they bypass
the structure of procedures. Avoid jumping into or out of a procedure body.
The game uses `goto` only inside the top-level entry and a few tightly scoped
loops.

## A practical example: a state machine

The title screen and gameplay are separate states, but they share the same
hardware. Instead of a giant nested `if`, the game uses tail calls:

```scheme
(define (title-loop)
  (when (not (zero? (call title-input)))
    (call start-game)
    (return (call game-loop)))
  (call present!)
  (return (call title-loop)))

(define (game-loop)
  ...
  (return (call game-loop)))
```

Each procedure runs one frame and jumps to the next. The stack stays flat.
This pattern is a good template for menus, pause screens, and game-over
screens.

## What you learned

- Arguments are staged on the stack and copied into fixed parameter slots.
- Procedures are non-reentrant; non-tail recursion is rejected.
- `(return (call ...))` compiles to a jump and keeps stack depth constant.
- Tail calls can form self or mutual recursion cycles.
- `let` bindings live in a per-procedure zero-page arena.
- The game's state machine is built from zero-argument tail-called loops.

## Try it

1. Rewrite a `while` loop as a tail-recursive procedure.
2. Write `even-loop`/`odd-loop` as mutual tail recursion and test it.
3. Explain why `(return (+ 1 (call f x)))` is not a tail call.
4. Find the four state loops at the bottom of `tetris-atari.scm`.
