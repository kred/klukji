# Stage 1: K0 in S0

Stage 1 is the compiler that runs on the Atari and compiles itself. It is
written in S0, the language Stage 0 accepts, and built by the checked-in seed
`K0SELF.XEX`. The result is the loader compiler
`K0M4_LOADER.XEX`: the resident K0 plus startup code that loads the `$8000`
expander overlay.

This page is the tour of `selfhost/stage1/compiler.s0`. The language is in the
[K0 Reference](../../reference/k0.md); the build is in
[Build K0](../build.md); the probes are in [Testing K0](../testing.md).

## Why this stage exists

Stage 0 can compile a small S0 program, but writing a production compiler in
BASIC would be painful: no procedures with many locals, no good tables, no
comfortable source. The way out is to write the compiler in the language it
compiles.

Stage 1 does that. The source is S0; the seed compiler builds it; the result is
a compiler that can compile the same source again. That second generation is
the fixpoint:

```sh
python3 selfhost/stage1/build-k0-loader.py
python3 selfhost/stage1/self-compile.py \
    atari/tests/tmp/k0loader/K0M4_LOADER.XEX \
    selfhost/stage1/compiler.s0 atari/tests/tmp/selfcheck
cmp atari/tests/tmp/selfcheck/OUT.XEX atari/tests/tmp/k0loader/K0M4_LOADER.XEX
```

The compiler also becomes the hand-off to Stage 2: the loader is the image that
loads `LAYER1.BIN` and compiles Tetris.

## The moving parts

`compiler.s0` is 466 lines and 29,705 bytes. It reads a line at a time from
`D1:IN.S0`, writes raw code to `D1:TMP.S0`, and wraps that file into
`D1:OUT.XEX`.

```text
D1:IN.S0
  -> read a line (up to 200 chars), tokenize
  -> when a top-level form is complete:
       pass 1: call the $8000 expander, record layout
       pass 2: call the expander again, emit bytes to TMP.S0
  -> wrap TMP.S0 in a load header + run address
```

The loader image is 18,640 bytes. When it runs, its address space contains:

| Range | Contents |
| --- | --- |
| `$2000-$68C3` | compiler code |
| `$7000-$75FF` | token type, value low, value high pages |
| `$7600-$79FF` | 1 KB code buffer (four pages) |
| `$8000-$9E75` | loaded expander overlay (`LAYER1.BIN`) |
| `$A000-$A6FF` | symbol names, 8 columns × 224 |
| `$A700-$B3FF` | kind, address, arity, parameter, fixup, label, line, file, XEX, and param tables |

The precise table addresses are in the source header. The important point is
the budget: the compiler, its token pages, its tables, and the overlay all fit
below `$A000`/`$B400`; the program it compiles uses `$2000-$7FFF` and `$B300`.

Source map:

| Functions | Area |
| --- | --- |
| `getc1`–`flush` (8-18) | CIO reads, code buffer, TMP writes |
| `tadd`–`tokenize` (19-68) | tokenizer and keyword matcher |
| `scmp1`–`symadd3` (69-80) | symbol lookup and insertion |
| `newlab`–`fin2` (81-93) | labels, branches, fixups |
| `genint`–`genab` (95-125) | expression code generation |
| `def1`–`compf` (126-139) | define, top-level dispatch, XEX |
| `xhdr1`–`xex` (140-151) | XEX writer |
| `kw7`–`statf` (152-178) | keyword tables and statement dispatch |
| `beginf`–`jmp` (179-195) | `begin`, `if`, `while`, `JMP` |
| `ec`–`stbody` (196-226) | errors, calls, defun layout |
| `ovl`–`runpass` (227-235) | overlay loader and pass driver |
| `ecv`–`abh` (236-305) | compiler globals |
| startup (416-466) | pass 1, pass 2, XEX, success marker |

## Tokenizing

`readln` reads through CIOB 1 until byte `$9B` or end of file, up to 200
characters. `tokenize` walks the line:

- `(` and `)` become token types 1 and 2 and adjust the form depth;
- a run of digits becomes a 16-bit number (`mul10`/`tdigit`);
- a name is scanned into `$B100`, at most 8 characters;
- `tclass` matches the name against the keyword table, then looks it up as a
  symbol.

The tokenizer is deliberately small. It does not know about forms; it produces
the same flat stream Stage 0 does:

| Type | Meaning |
| --- | --- |
| 1 | `(` |
| 2 | `)` |
| 3 | number (16-bit) |
| 4 | symbol (symbol-table id) |
| 5 | keyword (built-in id) |

`runpass` tokenizes each line. It only calls `compf` when the form depth is 0:
that is how a form can span several source lines while still being compiled as
one unit.

## Symbols

The symbol table is eight columns of 224 bytes at `$A000-$A6FF`. A name is
stored in the first free slot; lookup is a linear scan comparing the columns.
`sn` is the count. There is no separate namespace:

| Table | Address | Meaning |
| --- | --- | --- |
| names | `$A000-$A6FF` | 8 characters × 224 symbols |
| kind | `$A700` | 0 = global/undefined, 1 = `defun`, 2 = called procedure |
| address low/high | `$A7E0/$A8C0` | global or procedure address |
| arity | `$A9A0` | parameter count |
| parameter base low/high | `$AA80/$AB60` | `$B300 + slot` |

Every new symbol is first given a global byte at `$0400 + gbl`. A `defun`
later overwrites that address with its code address; a parameter is resolved
through the current procedure's parameter list, and its slot is at `$B300`.
The unused global slot remains reserved. That is a compact design: one symbol record, one
address field, context decides how to read it.

The trace tool shows the result:

```sh
python3 selfhost/tests/trace-k0.py
```

For the sample source

```scheme
(define score 0)
(defun bump (n) (+ n 1))
(poke 1536 (bump 7))
```

the symbol table contains:

```text
name       kind     address  arity  params
score      global   $0400     0    $0000
bump       defun    $2018     1    $B300
n          param    $B300     0    $0000
```

The `n` row is a parameter of `bump`; the trace tool labels it from the source
because the symbol table itself stores one address field, not a parameter
flag.

## The two passes

K0's pass structure is visible in the startup code at the bottom of
`compiler.s0`:

- Pass 1 sets `cll=3` (three bytes reserved for the entry `JMP`), clears the
  tables, loads `LAYER1.BIN`, opens `IN.S0`, and runs the source. It records
  procedure addresses, parameter slots, and body start but writes no code.
- After pass 1, if no executable form was seen, it emits the startup code; it
  always emits the final `RTS` and flushes.
- Pass 2 sets `cll=0`, opens `TMP.S0`, writes `JMP bodyl bodyh`, then runs the
  source again. Now `flush` writes each form to `TMP.S0`; the initial three
  bytes make the pass-2 offsets match the pass-1 layout.
- At the end, `xex` wraps `TMP.S0` into `OUT.XEX`.

The second pass re-checks the addresses recorded in pass 1. If a procedure
moved, or a body length changed, K0 stops with an internal error (codes 5, 10,
12, 13). Those checks are cheap insurance: a two-pass compiler that silently
disagrees with itself would produce a broken image.

## Layout: entry, body, and procedures

The compiler emits a fixed startup prologue:

```text
$2000  JMP body
body:  LDA #0
       LDX #0
loop:  STA $0400,X
       STA $0500,X
       INX
       BNE loop
       ... executable forms ...
       RTS
```

`stbody` records the body start in pass 1 and emits the zeroing loop in pass 2.
The entry jump goes over any procedure bodies that sit before the body; if a
`defun` appears after executable code, the body emits a `JMP` over that
procedure instead. Both layouts are valid; the compiler keeps one rule:

- procedures are emitted where they appear in the source;
- the entry jump always lands on the body;
- the body never falls into a procedure.

The trace sample shows the second layout because `define score` comes before
`bump`:

```text
$2000  4C 03 20   JMP $2003
$2003  A9 00      LDA #0          ; zero globals
...
$2010  A9 00      LDA #0
$2012  8D 00 04   STA $0400       ; score = 0
$2015  4C 27 20   JMP $2027       ; jump over bump
$2018  AD 00 B3   LDA $B300       ; bump body: n
...
$2027  A9 07      LDA #7
$2029  48         PHA
$202A  68         PLA
$202B  8D 00 B3   STA $B300       ; argument -> n's slot
$202E  20 18 20   JSR $2018
$2031  8D 00 06   STA $0600       ; poke target 1536
$2034  60         RTS
```

The full output is 65 bytes: 12 bytes of XEX framing and 53 bytes of code.
You can reproduce it with `selfhost/tests/trace-k0.py`.

## Expressions

`genexp` handles three shapes:

- a number becomes `LDA #value`;
- a symbol becomes `LDA address`; `gvar` chooses a parameter slot or a global;
- a form becomes `genform`, which dispatches keywords and calls.

The binary operator pattern is uniform:

```text
evaluate left
PHA
evaluate right
STA $0600
PLA
CLC
ADC $0600
```

That is exactly the `bump` body in the trace. `$0600` is the expression
temporary. There is no register allocator; expressions nest through the 6502
stack and the temporary. The code is not optimal, but it is predictable and
small.

`define` is compiled by `def1/definef`:

- if the initializer is a literal, emit `LDA #value; STA address`;
- if there is no initializer, the global already holds 0 from the startup
  zeroing;
- a non-literal initializer is not evaluated; it silently leaves the global
  at 0. This is a documented limit, not an accident.

## Statements

`statf`/`stat` is the statement dispatcher. The forms are in the reference;
the implementation pattern is worth seeing:

- `set!` evaluates the expression, then stores to the variable address.
- `if` compiles the condition, a long branch around the then branch, the then
  branch, an optional else branch, and joins the labels.
- `while` places a loop label, compiles the condition, branches out, compiles
  the body, jumps back, and places the exit label.
- `begin` compiles statements until the closing token.
- `poke` evaluates the value and emits `STA addr`.
- `aset!` evaluates the index and value and emits an indexed store.
- `mw` evaluates page, offset, and value, then uses the `$F0/$F1` pointer for
  an indirect indexed store.
- `ret` evaluates the value and emits `RTS`.
- `rt` is a tail call: it evaluates arguments, installs them, and emits `JMP`
  instead of `JSR`.
- `jsr` and `ldx` call a machine routine or set the X register.

`if` and `begin` are statements, not expression values. The expression
generator never treats them as values, which is why expression-position `if`
is not reliable in K0.

## Calls and recursion

A call is compiled by `cf1a`/`cf2c`/`cf2d`/`cf2b`:

```text
cf1a: evaluate each argument, PHA, count it
cf2c: pop arguments in reverse, STA into $B300 + slot
cf2d: check arity and procedure kind
cf2b: JSR target (or JMP for rt)
```

The reverse-order pop matters. Arguments are evaluated left to right and
pushed; parameter slots are written in reverse, so the last argument is
installed first. Nested calls can use the stack without clobbering an outer
call's staged values.

This is the main semantic improvement over Stage 0, which stores each argument
into its slot immediately. Stage 1's staging is what makes recursive calls such
as `(sum 5 0)` work; the `m4-retargs` probe checks exactly that.

`rt` sets the `tail` flag, installs the arguments, and emits `JMP`. The return
address of the original caller stays on the stack, so a tail call does not
grow it.

## Labels, branches, and fixups

`newlab` allocates a label; `place` records the current code offset. A forward
branch is emitted as a fixup record:

- `brs` writes a one-byte conditional branch and records a relative fixup;
- `br` writes an inverted branch over a three-byte `JMP` and records an
  absolute fixup;
- `jmp` writes a `JMP` placeholder and records an absolute fixup.

`fin1` resolves all fixups at the end of the form. For a relative branch it
computes `target - (position + 1)` and patches the low byte; for an absolute
branch it computes `cll + target` low and `clh + 32 + carry + target` high and
patches both bytes. Short branches are only used in shapes where the target is
kept close; there is no branch relaxation pass, so long branches handle the
cases where range is uncertain.

## The code buffer and the XEX writer

`emit` appends a byte to one of four 256-byte pages at `$7600-$79FF`. `cph` is
the page, `cp` the offset. More than four pages is error 21: one form cannot
produce more than 1 KB of code.

`flush` adds the buffered length to `cll/clh` and, in pass 2, calls `fput`.
`fput` uses CIOB 2 to write the buffer to `TMP.S0`. The code is never all in
RAM.

At the end, `xex` writes:

```text
FF FF 00 20 <end>     load header
<TMP.S0 contents>
E0 02 E1 02 00 20     run address $2000
00 00                 end of file
```

The XEX writer copies `TMP.S0` in 128-byte blocks through `$B200`.

## The overlay loader

The loader image is not just the resident compiler. At startup `ovl`:

1. copies the name `D1:LAYER1.BIN` into the filename buffer;
2. opens it and reads it into `$8000`, one byte at a time, through a small
   trampoline at `$B500`;
3. copies the name `D1:IN.S0` into the filename buffer;
4. opens the source.

Before each top-level form, `runpass` puts the token count at `$B401`, the
token pointer at `$B402`, and the symbol count at `$B403`, then calls `$8000`.
The overlay rewrites the token stream in place. Pass 1 and pass 2 both do this,
so the layout and emission see the same expanded form.

This is the Stage 2 hand-off: the resident compiler does not know what `when`
or `let` means. It only knows how to call a token rewriter.

## Self-hosting and the ABI shift

The seed `K0SELF.XEX` was built by Stage 0, so its own parameter slots are at
`$0700`. It compiles `compiler.s0` into the loader. The loader's code was
generated by K0, so its own parameter slots are at `$B300`. From that point
on, K0's compiler code and the programs it emits share the `$B300` ABI.

That is a subtle self-hosting property: the compiler's target calling
convention becomes the compiler's own runtime convention. The fixpoint check
(`cmp` after recompiling `compiler.s0`) proves the source, the seed-built
loader, and the loader-built loader all agree.

## What Stage 1 teaches

- **A compiler can be its own first customer.** Writing K0 in S0 is what makes
  the fixpoint possible.
- **Staging is semantics.** Putting arguments on the stack before installing
  them is the difference between a toy and a compiler that supports recursion.
- **Two passes are also a debugging tool.** Pass 2 checks pass 1's layout, so
  internal drift becomes an error code instead of a mysterious crash.
- **A stable ABI is a contract.** Once K0 emits `$B300` parameter slots, the
  compiler itself uses them.
- **Overlays need a stable interface.** The token call is small enough to be
  the boundary between the resident compiler and Stage 2.

## Limits and quirks

- 224 symbols, 8-character names, 200-character lines, 255 tokens per form,
  1 KB of code per form.
- Byte values only; no heap, strings, vectors, floats, or closures in the
  resident core.
- `if`/`begin` are statements; `+` and friends take exactly two operands;
  `define` initializers are literals.
- Undefined procedure names are not diagnosed; they compile to a default
  address and fail at run time.
- The loader needs `LAYER1.BIN`; without it, error 24.

The complete list is in the [K0 Reference](../../reference/k0.md#limits-at-a-glance).

## Try it

```sh
python3 selfhost/stage1/build-k0-loader.py
python3 selfhost/tests/trace-k0.py
```

Then edit `selfhost/tests/trace-sample.s0`:

1. remove `(define score 0)` and see the entry jump and body layout change;
2. add a second parameter to `bump` and watch the parameter base and call
   staging change;
3. replace the literal `7` with `score` and see the symbol load replace
   `LDA #7`.

The trace prints the token stream, the symbol table, and the first 64 bytes of
the output. That is enough to connect the source to the generated code.

Next: [Stage 2](stage2.md) adds forms without growing the resident compiler.
