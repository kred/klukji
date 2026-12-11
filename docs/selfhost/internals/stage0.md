# Stage 0: the BASIC bootstrap

Stage 0 is the Atari BASIC compiler that starts the chain. It is not the
smallest compiler in the repository; it is the grown one. This page shows the
two rungs and the wall that separated them, then tours the grown listing.

Three names are easy to mix up:

| Name | What it really is |
| --- | --- |
| `selfhost/stage0/S0TINY.LST` | rung 0: a 50-line BASIC compiler for one `(poke addr value)` form |
| `selfhost/stage0/S0BAS.LST` | the grown Stage-0 compiler, written in BASIC |
| `selfhost/stage0/stage0.s0` | K0M1, the first Stage-1 compiler, written in S0 |

`stage0.s0` is not the Stage-0 compiler. Stage 0 is the BASIC listing. The
confusion is historical; the [Stage 1 page](stage1.md) follows `stage0.s0` as
the first rung of the next stage.

## Rung 0: `S0TINY.LST`

The first rung compiles exactly one form:

```scheme
(poke 1536 7)
```

It is 50 BASIC lines and 1,400 bytes. It has no symbol table, no expression
parser, no second pass, and no procedures. It opens `D1:STAGE0.S0`, reads one
line, skips `;` comments, scans for the `(`, checks the word `poke`, parses two
decimal numbers, emits 22 fixed bytes, and writes a 34-byte XEX.

The parser is deliberately plain:

```basic
100 I=1
110 IF I>LEN(L$) THEN 9000
120 IF L$(I,I)<>"(" THEN I=I+1:GOTO 110
130 I=I+1
140 IF L$(I,I)=" " THEN I=I+1:GOTO 140
150 IF L$(I,I)<>"p" THEN 9000
160 I=I+4
```

`1000` parses an unsigned decimal number one digit at a time. The code bytes
are the same 22 bytes the grown compiler produces:

```text
4C 03 20   JMP $2003
A9 00      LDA #0
A2 00      LDX #0
9D 00 04   STA $0400,X
9D 00 05   STA $0500,X
E8         INX
D0 F7      BNE $2007
A9 07      LDA #7
8D 00 06   STA $0600
60         RTS
```

The XEX framing is twelve `PUT` statements: load header
`FF FF 00 20 15 20`, then the 22 code bytes, then run segment
`E0 02 E1 02 00 20`. That is all 34 bytes.

```sh
python3 selfhost/tests/run-s0-tiny.py
# ok: tiny Stage 0 -> 34-byte hello XEX
```

This rung is the honest starting point: a human can read it, type it, and see
the whole path from source text to executable. It also proves the file I/O and
XEX format before any compiler theory gets in the way.

## The wall: 255 bytes was not enough

The grown listing began with a 255-byte form buffer:

```basic
30 DIM T(255),C$(255),SH$(255),KH$(255),MW(4)
...
3010 IF CP>255 THEN ER=3:GOTO 9100
```

That was enough for the early K0 sources. It is not enough for the current
`selfhost/stage1/compiler.s0`. The failure is concrete, not a guess:

```text
error 3 at compiler.s0 line 139: (defun compf ...)
```

`compf` is the top-level form dispatcher. Its generated body is longer than one
BASIC string page. A 255-byte buffer stops at that form with error 3 (code
buffer overflow); the rest of the source is never compiled. The line number is
from the source before the comments and pretty-printing; it is the `compf`
form, wherever it sits in the current file.

The fix is one line in each place:

```basic
30 DIM T(255),C$(319),SH$(255),KH$(255),MW(4)
...
3010 IF CP>319 THEN ER=3:GOTO 9100
```

319 bytes is enough for every form in the current Stage-1 source. A 1023-byte
buffer also compiles the source, but the extra string space is scarce once DOS
and the listing are in memory; with comments in the listing, 1023 runs out of
BASIC memory. The small value is the better engineering choice.

This is the moment the two rungs connect. Rung 0 proves the path with a fixed
22-byte form. The grown listing has to carry a real compiler's largest form
before it can build Stage 1. The buffer size is not a detail; it is the
difference between a toy and a bootstrap.

## The grown listing

`S0BAS.LST` is 651 lines and 20,473 bytes. It is still one BASIC program, but
it now has the full pipeline:

| BASIC lines | What lives there |
| --- | --- |
| 10-120 | dimensions, file names, keyword table setup, pass-1 start |
| 1100-1250 | keyword table and hash setup |
| 2000-2270 | line tokenizer: parentheses, numbers, names, keywords |
| 2400-2590 | symbol lookup and insertion |
| 3000-3400 | byte emitter, code-buffer flush, CIO put |
| 4000-4080 | top-level form dispatch |
| 4100-4280 | `defun`: parameters, slots, body, return |
| 4300-4398 | `define`: global allocation and literal initializer |
| 4400-4480 | first executable form: record body and emit startup |
| 4500-4990 | labels, branches, fixups, flush |
| 5000-5090 | zero the globals at program start |
| 6000-6770 | statement code generation |
| 7000-7520 | pass switch, TMP writer, XEX writer |
| 9000-9110 | error pokes and stop |
| 10000-10604 | expression code generation |
| 11300-15052 | variable lookup, call generation, helper routines |

The comments in the listing mark those blocks. The line numbers are the
program's control-flow labels, not source line numbers.

The listing is terse by modern standards: Atari BASIC line numbers are also
`GOTO`/`GOSUB` targets, so splitting one packed line means renumbering every
jump that points at it. The block comments, the tiny rung, and the prose below
are the readable layer; the packed lines are the machine's layer.

### The data structures

BASIC arrays are the whole compiler state. The important ones:

| Name | Size | Use |
| --- | --- | --- |
| `T(255)` | 256 | token type or value; negative values are keywords/parens |
| `N1`,`N2` | 224 each | symbol name packed into two 4-byte words |
| `KI`,`AD`,`PB`,`IC` | 224 each | symbol kind, address, parameter base, arity |
| `C$(319)` | 319 | one form's generated code |
| `K1`,`K2`,`KD` | 32 each | keyword hash buckets |
| `LP`,`FP`,`FT`,`FK` | 48 each | label positions and fixup records |
| `PN`,`PA` | 4 each | current procedure's parameter names and slots |

The limits fall directly out of those sizes:

- 224 symbols (error 11);
- 8-character names (error 1);
- 4 parameters per procedure (error 17);
- 48 labels and 48 fixups (error 9);
- 319 bytes of code per form (error 3);
- 512 global bytes and 256 parameter slots.

They are the cost of keeping every table in BASIC arrays while the compiler
itself runs in 64 KB. They are also why the Stage-1 source is wrapped at 200
columns and why the Tetris lowering splits large forms.

### Tokenizing a line

`GOSUB 2000` reads one line from `STAGE0.S0` one character at a time. It
handles three cases:

- `(` and `)` become `-1` and `-2` and change `DPTH`;
- a run of digits becomes a 16-bit number;
- everything else becomes a name, matched against the keyword table and then
  the symbol table.

A name is packed into `P1/P2`, four characters at a time, and hashed with
`H = (H * 31 + byte) mod 255`. `2400` walks the keyword bucket; `2500` walks
the symbol bucket, compares the packed words, and inserts a new symbol if
needed. Stage 0 uses a hash table because BASIC arrays are slow and the table
is rebuilt on every run. Stage 1 later uses a simpler linear table; at 224
entries, the difference is small.

The tokenizer is line-oriented, but a form can span lines. `DPTH` counts open
parentheses. The compiler only compiles when `DPTH` returns to 0 and at least
one token is present. That is how the reader hands one complete form at a time
to the code generator.

### The two passes

The shape is already the K0 shape:

```text
pass 1: read source, tokenize, emit into C$, record labels/proc addresses,
        but do not write TMP.S0
pass 2: read source again, tokenize, emit into C$, write each flushed form
        to TMP.S0
XEX:    wrap TMP.S0 in a load header and a run address
```

At line 120 Stage 0 sets `PASS=1` and `CA=8195`. The `8195` reserves three
bytes at `$2000` for the entry jump. Pass 2 sets `CA=8192` at line 7040 and
writes the three-byte `JMP body` at line 7070. Everything after that is the
same source read a second time.

Why two passes? Because a procedure body may call a procedure defined later,
and a branch may jump forward. Pass 1 records addresses; pass 2 can fill them.
The compiler never needs the whole program in memory: code is flushed to
`TMP.S0` in pass 2, and only the current form lives in `C$`.

### Emitting code

`GOSUB 3000` appends one byte to `C$`. When `C$` is full, `GOSUB 3200` writes
it with `PUT #2` in pass 2 and advances the code address. The 319-byte limit
is real: a single top-level form that generates more than 319 bytes fails with
error 3.

The expression generator at `10000` is a small recursive compiler:

- a number becomes `LDA #value`;
- a name becomes `LDA address` (or `LDA $0700+slot` for a parameter);
- `(+ a b)` evaluates `a`, pushes it, evaluates `b`, stores it in `$0600`,
  pops `a`, clears carry, adds `$0600`, and leaves the result in `A`;
- comparisons use `CMP` and a branch that materializes 0 or 1;
- `and`, `or`, `not`, and the bit operations build branches around the
  operands.

`6500` compiles `(poke addr value)`: evaluate the value, then `STA addr`. The
hello program is exactly that:

```scheme
(poke 1536 7)
```

```text
$2000  4C 03 20   JMP $2003        ; skip over nothing: body starts at $2003
$2003  A9 00      LDA #0           ; zero globals
$2005  A2 00      LDX #0
$2007  9D 00 04   STA $0400,X
$200A  9D 00 05   STA $0500,X
$200D  E8         INX
$200E  D0 F7      BNE $2007
$2010  A9 07      LDA #7
$2012  8D 00 06   STA $0600        ; 1536 = $0600
$2015  60         RTS
```

The XEX file is 34 bytes: a 6-byte load header, 22 bytes of code, and a 6-byte
run-address segment. The entry jump is at `$2000`; the body follows it.

K0 compiles the same source to the **same 34-byte file**. You can check it:

```sh
python3 selfhost/tests/run-s0-tiny.py
python3 selfhost/tests/trace-k0.py selfhost/tests/s0-tests/hello.s0
cmp atari/tests/tmp/s0tiny/OUT.XEX atari/tests/tmp/trace-k0/OUT.XEX
```

That identity is the point of the bootstrap: the rewrite preserves the target
ABI and the code shape for the small programs Stage 0 can compile.

### Procedures, calls, and the price of simplicity

A `defun` is compiled by `4100`. It records the procedure's symbol, counts
parameters, assigns a parameter base at `$0700`, and writes the body. A call
at `12000` evaluates each argument and stores it **immediately** into the
callee's parameter slot, then emits `JSR`.

That is simple, and it is why Stage 0 is a bootstrap rather than a production
compiler. Fixed slots plus immediate stores are fine when calls do not overlap
in a dangerous way, but they do not give you safe re-entrancy or a clean story
for nested calls to the same procedure. Stage 1 changes the call sequence:
arguments are staged on the 6502 stack and popped into slots only after every
argument has been evaluated.

### Labels, branches, and fixups

A forward branch needs an address that does not exist yet. Stage 0 handles
this with two tables:

- `LP(label)` stores the code offset where a label was placed;
- `FP/FT/FK` store a fixup position, target label, and kind.

`br` emits a worst-case long branch: an inverted conditional branch over a
three-byte `JMP`, with zero operands. `brs` emits a one-byte conditional branch
placeholder. At the end of the form, `4900` walks the fixups, computes the
target offset, and patches the bytes. Short branches are range-checked; long
branches always work because the `JMP` operand is 16 bits.

The code is not later optimized or relaxed. The compiler picks a branch shape
and lives with it. That is acceptable in a bootstrap; the important property
is that label resolution happens after the whole form is emitted.

### Writing the XEX

At the end of pass 2, `7000` closes the source and `7400` wraps the temporary
file:

```text
FF FF 00 20 <end>     load segment: start $2000, end = $2000 + length - 1
<code>                copied from TMP.S0
E0 02 E1 02 00 20     run address $2000
```

Then `7510` pokes `42` into `53760` and loops forever. The Python harnesses
read that marker; DOS users press Reset.

## Building Stage 1 from source

The strong test of Stage 0 is not hello. It is the current Stage-1 source:

```sh
python3 selfhost/stage0/build-k0-from-basic.py
```

On the checked-in tree it prints:

```text
K0STAGE0.XEX: 19792 bytes 4ae7db69465b4e29
K0M4_LOADER.XEX: 18640 bytes beb735ad7d75f6ff
fixpoint: IDENTICAL beb735ad7d75f6ff
```

The steps are:

1. `S0BAS.LST` compiles `compiler.s0` into `K0STAGE0.XEX` (19,792 bytes).
2. `K0STAGE0.XEX` compiles `compiler.s0` into the loader
   `K0M4_LOADER.XEX` (18,640 bytes, sha256 `beb735ad...`).
3. The loader compiles `compiler.s0` again and produces the same 18,640 bytes.

The checked-in `selfhost/stage1/K0SELF.XEX` is an older 18,044-byte seed kept
as a fast path. It is not the output of the current S0BAS; the current source
build is 19,792 bytes because the BASIC compiler emits a different code shape.
Both paths compile the same source to the same loader. The seed is a
convenience, not a missing step.

## What Stage 0 teaches

- **A bootstrap has rungs, not a single leap.** A fixed poke compiler proves
  the file and XEX path; the grown listing adds tokens, symbols, expressions,
  control flow, and procedures.
- **The next stage defines the wall.** The 255-byte buffer was fine until the
  compiler tried to compile `compf`; the error line names the exact form that
  forced the buffer to grow.
- **Tables are the compiler.** When memory is tight, the data structures
  decide what the language can support.
- **Two passes are a memory strategy.** You trade a second read for the ability
  to know forward addresses without holding the program in RAM.
- **A bootstrap only has to be good enough to build the next tool.** Stage 0's
  immediate call stores and missing re-entrancy are acceptable because Stage 1
  fixes them.

## Limits and quirks

- 224 symbols, 8-character names, 4 parameters, 48 labels/fixups.
- 319 bytes of code per top-level form; 255-character BASIC input strings.
- Globals live at `$0400-$05FF`; parameters at `$0700-$07FF`; the code starts
  at `$2000` and has no linker range check. Keep it below `$8000`.
- No re-entrant call handling. Recursive calls compile, but fixed parameter
  slots make them unsafe.
- It accepts the Stage-0 extras (`peek`, `screen!`, `band`, `bor`, `bxor`,
  `shl`, `shr`) that K0 later drops or moves to host lowerers.
- It writes `D1:OUT.XEX` and leaves `D1:TMP.S0` on the disk.

## Try it

```sh
python3 selfhost/stage0/build-stage0.py
# K0BASIC.XEX: 2376 bytes
# k0: XEX sets $0600 = 7 (expect 7)

python3 selfhost/tests/run-s0-tiny.py
# ok: tiny Stage 0 -> 34-byte hello XEX

python3 selfhost/tests/run-s0-tests.py
# s0-tests: 8/8 passed

python3 selfhost/stage0/build-k0-from-basic.py
# K0STAGE0.XEX: 19792 bytes ...
# fixpoint: IDENTICAL ...
```

Then change one byte in `hello.s0`, run `S0TINY` and `trace-s0` again, and
find the changed byte in the listing. That is the shortest way to see the
whole compiler in action.

Next: [Stage 1](stage1.md) follows K0M1 from a fixed poke parser to the
self-hosting resident compiler.
