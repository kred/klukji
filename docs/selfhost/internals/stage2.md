# Stage 2: the expander and the bank-2 lifter

Stage 2 is how the language grows without making the resident compiler bigger.
The resident K0 is about 18 KB and must stay in low memory while it compiles.
Instead of adding code for every new form, Stage 2 puts compiler extensions in
overlays:

- a **token expander** at `$8000` (7,798 bytes) rewriting derived forms into
  core forms;
- a **bank-2 lifter** at `$4000` (8,155-byte program) handling anonymous
  lambdas, closures, queued hidden definitions, and self-hosted macros.

Both are ordinary Scheme programs compiled by the host compiler. They are not
interpreters: they run on the 6502 and manipulate K0's token arrays directly.
This page explains how that is possible and where the seams are. The host
lowerers are in [The host lowerers](lowerers.md).

## Why overlays?

The resident compiler already has a tokenizer, symbol table, two-pass driver,
expression generator, statement generator, and load-file writer. Adding `cond`,
`let*`, named `let`, closures, and macros to it would cost more code, more
tables, and more risk of self-hosting drift.

An overlay has a much better trade:

- it is loaded only when K0 runs;
- it can be written in Scheme with host-compiled procedures, loops, and
  lists, because it does not have to be S0;
- it can be developed and tested independently;
- it can rewrite the token stream before the resident compiler sees it.

The price is an interface, a load step, and an 8 KB budget per layer. The
resident compiler does not know what `when` means; it only knows that a
function at `$8000` may rewrite the current form.

### The layer ladder

Stage 2 is a ladder, not one big pass. Each row was added to a working compiler
and checked by its own probe before the next row:

| Layer | Source | What it adds | Probe |
| --- | --- | --- | --- |
| 1 | `expander.scm` | `when`, `unless`, `cond`, `case` | `run-stage2b-layer1-overlay.py` |
| 2 | `expander.scm` | `let`, `let*`, `letrec`, named `let` | `run-stage2b-layer2*.py` |
| 3 | `lifter.scm` | `lambda`, closures, `funcall` | `run-stage3*.py` |
| 4 | `lifter.scm` | `define-macro`, hygiene | `run-selfmacro*.py` |
| host | `lowerers/` | strings, quasiquote, `map`, words, floats | `run-stage4`–`run-stage8` |

The resident compiler did not change for any of these rows. That is the point
of the ladder: the language grows, the code that must fit in low memory does
not. The source looks compact because each layer has to fit an 8 KB budget.
The layer order in the source and the probe names is the design history; it is
not a single pass that was optimized after the fact.

## The expander at `$8000`

### Interface

K0 calls the expander before compiling each top-level form:

| Address | Meaning |
| --- | --- |
| `$B401` | number of tokens in the form (in/out) |
| `$7000` | token type page |
| `$7200` | token value low page |
| `$7400` | token value high page |
| `$B600/$B700/$B800` | scratch token pages used by the expander |

The expander reads `nt` from `$B401`, walks the token stream, builds a new
stream in the scratch pages, and copies it back with `replace-range`. It finally
stores the new length back into `$B401`. The resident compiler is unchanged.

The source is `selfhost/stage2/expander.scm` (849 lines, 24,041 bytes). The
binary is `expander.bin` (7,798 bytes, 394 bytes free under the 8 KB limit).

Source map:

| Functions | Area |
| --- | --- |
| `tt`–`replace-range` (63-245) | token helpers and scratch-stream copy |
| `expand-when`/`expand-unless` (269-300) | `when` / `unless` |
| `expand-cond`, `expand-case` (304-399) | clause expansion |
| `expand-letstar` (400-435) | `let`, `let*`, `letrec` |
| `expand-named-let` (436-714) | named `let` shapes and accumulator |
| `expand-funcall` (716-753) | direct call or id dispatch |
| `expand-define-lambda` (755-768) | shorthand lambda definition |
| `expand-closure` (786-812) | closure table entry |
| `expand-all` (813-849) | walk the token stream |

### Token-level rewriting

There is no AST. Helpers do the structural work:

- `tt p` reads the token type at position `p`;
- `find-close start` scans to the matching `)`;
- `find-open end start` scans back to the matching `(`;
- `copy-range from to` copies a token range to the scratch area;
- `o-emit` appends a token to the scratch area;
- `replace-range start end` writes the scratch stream back and adjusts the
  length.

The scratch area is why a rewrite can grow or shrink a form safely. A
replacement is built completely before the original range is overwritten.

### `when`, `unless`, `cond`, `case`

The simplest rewrites are source-to-source:

```scheme
(when test body ...)      => (if test (begin body ...) 0)
(unless test body ...)    => (if test 0 (begin body ...))
(cond (t b ...) ...)      => nested if / and / or
(case key ((d ...) b ...) ... (else b ...))
                          => = tests joined by or, then if
```

The implementation inserts and deletes tokens rather than building strings.
For `when`, `expand-whenunless` changes the head to the `if` keyword, inserts
`(begin` before the body, inserts `0` for the missing else branch, and fixes
the closing parentheses. `unless` swaps those branches.

`cond` and `case` share `expand-clauses`: it walks each clause, emits an `if`,
copies the test/body range, and nests the rest. `case` emits `=` comparisons
for a datum or a list of datums and joins them with `or`.

This is a good example of a compiler pass whose input and output are the same
data structure. It has no symbol-table side effects for these forms.

### `let`, `let*`, `letrec`

The expander turns local bindings into globals:

```scheme
(let ((a 1) (b 2)) body)  => (begin (set! a 1) (set! b 2) body)
(let* ((a 1) (b a)) body) => (begin (set! a 1) (set! b a) body)
(letrec ((a 1) (b a)) ...) => zero a and b first, then assign
```

`expand-letstar` finds the binding list, emits `(begin ...)`, emits one
`set!` per binding, copies the body, and closes. `letrec` emits zero
assignments before the real bindings.

This is cheap and predictable, and it explains a documented limitation: these
bindings are globals, not stack frames. A recursive procedure that uses `let`
does not get a fresh binding per call. The expander is a source-to-source
rewrite, not a closure converter.

### Named `let`

A named `let` is a loop written in Scheme clothing:

```scheme
(let loop ((i 0) (acc 0))
  (if test
      (loop new-i new-acc)
      base))
```

is lowered to:

```scheme
(begin
  (set! i 0)
  (set! acc 0)
  (while test
    (set! acc new-acc)
    (set! i new-i))
  base)
```

`expand-named-let` validates the shape, finds the recursive call and the base
case, emits the initial assignments, emits the `while`, and copies the body
updates in reverse order so dependencies work in the common case. It accepts
several tested shapes: a plain `if`, a `begin`-wrapped then branch, `when` or
inverted `unless`, an inverted `if`, a `cond` body, and the additive
accumulator pattern `(+ expr (loop ...))` via a temporary accumulator. If the
body never uses the loop name, the named let falls back to a plain `let`.

The full algorithm is `expand-named-let` at lines 593-714 of
`expander.scm`.

### `funcall` and closures

`(funcall f)` where `f` is a known procedure symbol becomes a direct call.
Where `f` is a variable holding a procedure id, the expander emits a dispatch
chain over every defined procedure: compare the id, call the matching
procedure, otherwise fall through to 0.

Closure creation is the other direction. The lifter rewrites a lambda to

```scheme
(closure id hidden arity captures...)
```

and the expander's `expand-closure` writes the closure table entry at
`$0B00 + id*16`:

```text
+0/+1  code address
+2     parameter base
+3     arity
+4     capture count
+5...  captured byte values
```

The expression yields the closure id. At run time, `call1`–`call4` and
`funcall` read this entry and jump to the code.

### `define` + lambda

`(define (f x) body)` is a shorthand for a defun. The expander recognizes

```scheme
(define f (lambda (x) body))
```

and rewrites the `define` to `defun`, removes the `lambda` wrapper, and closes
the form. A plain `(define x ...)` inside a body is rewritten to `set!`,
because the expander has no local binding frames.

## The bank-2 lifter at `$4000`

The expander handles forms that can be rewritten without knowing the whole
program. Lambdas need more: a hidden procedure definition must be added and
compiled before the closure that refers to it. That is a job for the bank-2
lifter. Its source is `selfhost/stage2/lifter.scm` (914 lines, 24,682 bytes).

### Why bank 2?

The 130XE has banked 16 KB windows at `$4000-$7FFF`. K0 runs in the base
bank. The lifter is loaded into bank 2 at `$4000`; when K0 calls it, the bank
window contains the lifter, not the resident compiler's code above `$4000`.
A small bank-0 trampoline switches `PORTB`, calls `$4000`, and restores the
base bank. K0's code below `$4000` and its fixed low RAM remain available for
the call/return path.

The probes in `selfhost/tests/run-bank-*.py` build a loader image that:

1. copies `bank-lifter.bin` into bank 2 through CIO;
2. installs the `$B900` trampoline and the token mirror;
3. calls the lifter through the trampoline.

The standard DOS compiler disk does **not** load the lifter. Closures and
macros are an extension surface; the plain loader is enough for Tetris.

### The token mirror and the queue

The lifter reads a mirror in low RAM rather than K0's `$7000` token pages
directly. This keeps the bank-2 side simple and gives the bank loader one
place to copy:

```text
K0 token pages $7000/$7200/$7400
        -> mirrored to $B600/$B700/$B800 by the bank loader
lifter reads the mirror, builds output in $B600/$B700/$B800
        -> hidden defuns are queued in bank 2 at $6000/$6800/$7000
        -> one queued form is copied to $BC00/$BD00/$BE00
K0 compiles the queued form with the normal token path
```

The queue is length-prefixed: `[nt][token triples...]`, with a 16-bit
read/write cursor at `$B430`. The prep service at `$BB00` saves the current
token context; the finish service at `$BF00` restores it. The drain loop in
K0 compiles all queued forms before the current form. That ordering is what
makes a closure's hidden procedure exist before the closure is created.

### Lifting a lambda

`lift-at` does the work:

1. find the lambda's closing parenthesis;
2. collect its parameters;
3. build the lexical environment from enclosing defun parameters, `let`
   bindings, and enclosing lambdas;
4. find free variables not bound by the lambda or its environment; those are
   captures;
5. queue a hidden definition
   `(defun hidden (params captures) body)`;
6. replace the lambda with
   `(closure id hidden arity captures...)`.

The hidden definition is compiled by K0 in the same pass, before the form that
creates the closure. The closure table at `$0B00` is written by
`expand-closure`; the call path is the dispatcher and `call1`–`call4`.

The program is 8,155 bytes, 37 bytes under the 8 KB budget. That is the hard
limit that shapes the design: no room for a general-purpose runtime, so
closures use a fixed table and a small dispatcher.

Lifter source map:

| Functions | Area |
| --- | --- |
| token/queue helpers (73-212) | tokens, packed queue, `aset!` forms |
| `queue-runtime` (266-282) | `call1`–`call4`, trampoline, dispatcher |
| `build-hidden` (283-301) | hidden defun for one lambda |
| `build-env`, `lift-at` (337-457) | captures, environment, lambda rewrite |
| macro store and expansion (458-782) | template, rename, alias, substitute |
| `reset-pass`–`copy-queue` (838-896) | per-pass state and queue copy |
| services (897-914) | relocatable prep/finish |

### Self-hosted macros

The same overlay stores and expands `define-macro` templates. The storage is
small and explicit:

| Storage | Use |
| --- | --- |
| `$0F00` | active flag |
| `$0F01` | macro name symbol |
| `$0F02...` | parameter symbols |
| `$0F0B` | template length |
| `$1000/$1100/$1200` | template token types/values |
| `$0F20/$0F28` | argument ranges |

`store-macro` validates the template, renames template-bound names to fresh
symbols, and aliases free identifiers. `alias-free` copies the original
symbol's kind, address, and arity into a fresh alias, so the macro's reference
resolves like the definition-site variable but cannot be captured by a
same-named parameter at the use site. That is the hygiene story:

- bound names (`let`, `let*`, `lambda` parameters) are renamed at store time;
- free identifiers are aliased to fresh symbols;
- a referenced global or procedure must be defined **before** the macro that
  uses it, because the alias copies its table entry at store time.

The macro expander substitutes arguments at use time. Plain parameters without
`,` are literal; `, x` and `,x` unquote; `,@ x` and `,@x` splice. The tests
`run-selfmacro*` exercise spaced and glued syntax, free identifiers, lambda
hygiene, and the template store.

### What the probes show

```text
bank-2 trampoline:   K0 marker 42, overlay marker $0900=42, target 7
bank-2 queue:        drained=1, queued $0900=9, current $0901=7
bank-2 lifter:       LET 1011 bytes, NAMED 1000 bytes, values 15/14
self-hosted macro:   103 bytes, $0900=42
free-identifier:     [41, 99]
hygiene:             [42, 64]
```

These are not just feature demos. They prove that the bank switch, the token
mirror, the queue, the hidden definition, and the macro expansion all survive
a real compilation.

## What Stage 2 teaches

- **A compiler can expose a small, stable IR and let plugins do the rest.**
  The token stream is enough for both derived forms and lambda lifting.
- **Token rewriting is a real technique.** It is not as convenient as an AST,
  but it is compact and keeps the resident compiler untouched.
- **Bank switching is a memory-management tool.** The 130XE's window gives an
  overlay 16 KB of address space without shrinking the resident compiler.
- **Queued compilation solves ordering.** Hidden definitions can be compiled
  before the form that needs them without an AST or a second source file.
- **Hygiene is doable at token level.** Rename bound names and alias free
  identifiers; the tests show the difference between a naive template and a
  safe one.

## Limits and quirks

- Each overlay is under 8 KB: expander 7,798 B, lifter 8,155-B program.
- The expander cannot fix everything: bindings are globals, `if` is a
  statement, and token forms are limited to 255 tokens.
- The lifter is optional and not loaded by the standard DOS compiler disk.
  Closures and macros are exercised by probes; Tetris does not need them.
- The closure table is fixed at `$0B00`, with a small dispatcher; there is no
  general heap or garbage collector.
- Macros are top-level, bounded (8 macros, 256 template tokens), and must be
  defined before use; free identifiers must resolve before the macro is stored.
- Bank-2 code cannot call resident code above `$4000` while bank 2 is
  selected; the trampoline and queue exist to cross that boundary safely.

## Try it

```sh
python3 selfhost/stage2/build-expander.py
python3 selfhost/tests/run-stage2b-layer1-overlay.py
python3 selfhost/tests/run-stage2b-layer2-overlay.py
python3 selfhost/tests/run-bank-queue.py
python3 selfhost/tests/run-bank-lift.py
python3 selfhost/tests/run-selfmacro.py
```

Then read `expand-when` and `expand-letstar` next to the token helpers. The
functions are short because the token model does most of the work. The lifter
is the opposite: `lift-at`, `build-env`, and the macro store are where the
complexity lives, and the probes are the best way to see each step.

Next: [The host lowerers](lowerers.md) handle the forms that would not fit in
either overlay.
