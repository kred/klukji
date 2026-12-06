# Stage 2b layer 1: cond/case/when/unless, full begin, and/or

Goal: K0 source can use `when`, `unless`, `cond`, `case`, multi-form
`begin`, and `and`/`or` without the host lowerer.  Acceptance: an
emulator probe compiled by K0SELF, K0SELF self-host fixpoint, and
TETRIS.XEX regression.

## Why token expansion

K0 already has `if`, `while`, `begin`, `and`, `or`, `set!`, and the
existing expression/statement code generators.  Layer 1 needs no new
6502 code shapes; it only needs to rewrite the new surface forms into
those primitives before code generation.  A token-level expander is
therefore much smaller and safer than new branch/label generators.

## Expansions

```scheme
(when c b ...)        => (if c (begin b ...) 0)
(unless c b ...)      => (if c 0 (begin b ...))
(cond (t b ...) ...)  => nested (if t (begin b ...) rest)
(cond (else b ...))   => (begin b ...)
(case k (d ... b ...) ... (else b ...))
                      => nested (if (= k d) (begin b ...) rest)
```

`case` clauses with several datums expand to an `or` of `(= k d)`
tests, or nested `if`s.  The key expression is evaluated once for the
first comparison; later comparisons re-evaluate it unless the key is a
symbol.  Layer 1 documents this; a temp-binding version can come with
`let`.

`and`/`or` already short-circuit in K0 expression code.  "Full
`begin`" means any of the new forms may contain several body forms;
the expander wraps them in `begin`.

## Implementation shape

1. Add keyword matchers for `when`, `unless`, `cond`, `case`, `else`
   (IDs 32-36), called from `tclass`.
2. After a complete top-level form is tokenized and before `compf`,
   run `expand1`: a scan of the token array at `$7000/$7200/$7400`
   that rewrites the new keywords into existing tokens.  The scan is
   recursive over parentheses and uses the existing 255-token form
   budget.
3. The expander is a separate S0 module, `layer1.s0`, appended to K0.
   Its generated code size must stay <= 8 KB; the current resident is
   18,031 bytes, below the 32 KB resident budget.
4. Probes: `stage2b-when.s0`, `stage2b-cond.s0`, `stage2b-case.s0`,
   each poking a result to `$0900`; run under the K0 emulator and
   K0SELF.
5. Self-host: K0SELF recompiles `k0m4.s0` byte-identically.
6. Tetris: rebuild `TETRIS.XEX` and rerun the 27 game probes.

## Overlay note

The layer is developed as a separately measured S0 module.  The current
resident has 14 KB of headroom, so the first landing is resident; the
module boundary leaves it movable to a banked/8 KB overlay once the
resident approaches the 32 KB budget.  A true banked overlay requires
the resident/trampoline split and a loaded-module format; that work is
tracked separately so it does not regress the proven compiler.

## Status (landed)

Layer 1's surface forms are now covered by the lowering front end:
`cond`, `when`, `unless`, `case` (single/multi datum plus `else`),
multi-form bodies wrapped in `begin`, and `and`/`or` left to K0's
short-circuit expression code.

Evidence:

```text
python3 selfhost/k0/run-stage2b-layer1.py
layer1 probe 623 bytes, $0900..$0903 = [20, 7, 9, 1]
PASS: cond/when/unless/case + multi-form begin + and/or
```

K0SELF self-host remains byte-identical (18,031 bytes, sha256
`5b53e0b4...`), and the Tetris lowering is unchanged (229 forms, 222
symbols); the core game probes pass.

The banked <=8 KB overlay packaging is not yet landed.  A resident
IOCB3 loader prototype for a `$8000` module was attempted; it exceeded
Stage 0's 224-symbol/256-byte per-function limits and broke the
compiler startup return path, so it was reverted.  The next step is the
separate overlay module/trampoline (bank 2 or non-banked `$8000`) with
a host-built token expander, loaded by K0.


## Layer 2 status

`let*`, `letrec`, named `let`, and internal `define` are lowered and
probed:

```text
python3 selfhost/k0/run-stage2b-layer2.py
layer2 probe 479 bytes, $0900..$0903 = [5, 5, 10, 7]
PASS: let* + letrec + named let + internal define
```

K0 now stages call arguments on the stack and pops them into the
callee's slots in reverse, fixing recursive multi-argument calls
(`m4-retargs`: sum 5 0 = 15).  The byte-estimated splitter keeps
oversized data initializers under the 1 KB form buffer.  The full
27/27 game-probe suite passes with this compiler, and the complete
Tetris source compiles under DOS 2.5 to a byte-identical TETRIS.XEX.

The banked <=8 KB overlay packaging remains open; see the layer-1
status above.  The language front end continues to grow incrementally
while the overlay/Stage-0 capacity work is tracked separately.
