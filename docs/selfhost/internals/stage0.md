# Stage 0: a compiler in Atari BASIC

Stage 0 is the smallest complete compiler in the project: a single Atari BASIC
listing that reads S0 source, compiles it, and writes a runnable Atari XEX.
It exists to break the bootstrap dependency. The 130XE has BASIC, so BASIC
writes the first compiler; that compiler can then build a compiler written in
S0.

This page is a guided tour of `selfhost/stage0/S0BAS.LST`, not a language
reference. The forms are in the [K0 Reference](../../reference/k0.md); the build
is in [Build K0](../build.md).

```sh
python3 selfhost/stage0/trace-s0.py
# OUT.XEX: 34 bytes, run $2000
# $2000: 4C 03 20 A9 00 A2 00 9D 00 04 ...
```

That command compiles `selfhost/stage0/hello.s0` with the real BASIC compiler
under atari800 and prints the executable. The rest of this page explains where
those 34 bytes come from.

## Why this stage exists

A self-hosting compiler needs a first compiler. Starting from 6502 assembly or
from a typed-in BASIC program are the two realistic options on a machine with
no development tools. BASIC is easier to inspect and change, and Atari BASIC is
already in ROM.

Stage 0 is deliberately not the final compiler. Its job is to be small enough
to type, simple enough to debug, and correct enough to compile the Stage 1
source. It proves three things at once:

1. S0 source can be read from a DOS file.
2. The language can be compiled to correct 6502 code.
3. A valid Atari XEX can be written from BASIC.

Once those are true, the compiler can be rewritten in the language it accepts.

## What the listing contains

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

The listing is 633 lines and 19,563 bytes. The BASIC program is the compiler;
`K0BASIC.XEX` (2,376 bytes) is what it produces from `stage0.s0`.

## The data structures

BASIC arrays are the whole compiler state. The important ones:

| Name | Size | Use |
| --- | --- | --- |
| `T(255)` | 256 | token type or value; negative values are keywords/parens |
| `N1`,`N2` | 224 each | symbol name packed into two 4-byte words |
| `KI`,`AD`,`PB`,`IC` | 224 each | symbol kind, address, parameter base, arity |
| `C$(255)` | 255 | one form's generated code |
| `K1`,`K2`,`KD` | 32 each | keyword hash buckets |
| `LP`,`FP`,`FT`,`FK` | 48 each | label positions and fixup records |
| `PN`,`PA` | 4 each | current procedure's parameter names and slots |

The limits fall directly out of those sizes:

- 224 symbols (error 11);
- 8-character names (error 1);
- 4 parameters per procedure (error 17);
- 48 labels and 48 fixups (error 9);
- 255 bytes of code per statement (error 3);
- 512 global bytes and 256 parameter slots.

They are not arbitrary numbers. They are the cost of keeping every table in
BASIC arrays while the compiler itself runs in 64 KB.

## Tokenizing a line

`GOSUB 2000` reads one line from `STAGE0.S0` one character at a time. It
handles three cases:

- `(` and `)` become `-1` and `-2` and change `DPTH`;
- a run of digits becomes a 16-bit number;
- everything else becomes a name, matched against the keyword table and then
  the symbol table.

A name is packed into `P1/P2` four characters at a time and hashed with
`H = (H * 31 + byte) mod 255`. `2400` walks the keyword bucket; `2500` walks
the symbol bucket, compares the packed words, and inserts a new symbol if
needed. Stage 0 uses a hash table because BASIC's linear search over 224 names
would be painful. Stage 1 later uses a simpler linear table; at 224 entries,
the difference is small.

The tokenizer is line-oriented, but a form can span lines. `DPTH` counts open
parentheses. The compiler only compiles when `DPTH` returns to 0 and at least
one token is present. That is why the top-level reader can hand one complete
form at a time to the code generator.

## The two passes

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

## Emitting code

`GOSUB 3000` appends one byte to `C$`. When `C$` is full, `GOSUB 3200` writes
it with `PUT #2` in pass 2 and advances the code address. The 255-byte limit
is real: a single top-level form that generates more than 255 bytes fails with
error 3. This is why the Tetris lowering splits large procedures.

The expression generator at `10000` is a small recursive compiler:

- a number becomes `LDA #value`;
- a name becomes `LDA address` (or `LDA $0700+slot` for a parameter);
- `(+ a b)` evaluates `a`, pushes it, evaluates `b`, stores it in `$0600`,
  pops `a`, clears carry, adds `$0600`, and leaves the result in `A`;
- comparisons use `CMP` and a branch that materializes 0 or 1;
- `and`, `or`, `not`, and the bit operations build branches around the
  operands.

`6500` compiles `(poke addr value)`: evaluate the value, then `STA addr`.
The hello program is exactly that:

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
run-address/end segment. The entry jump is at `$2000`; the body follows it.

K0 compiles the same source to the **same 34-byte file**. You can check it:

```sh
python3 selfhost/stage0/trace-s0.py selfhost/stage0/hello.s0
python3 selfhost/tests/trace-k0.py selfhost/tests/s0-tests/hello.s0
cmp atari/tests/tmp/trace-s0/OUT.XEX atari/tests/tmp/trace-k0/OUT.XEX
```

That identity is the point of the bootstrap: the rewrite preserves the target
ABI and the code shape for the small programs Stage 0 can compile.

## Procedures, calls, and the price of simplicity

A `defun` is compiled by `4100`. It records the procedure's symbol, counts
parameters, assigns a parameter base at `$0700`, and writes the body. A call
at `12000` evaluates each argument and stores it **immediately** into the
callee's parameter slot, then emits `JSR`.

That is simple, and it is why Stage 0 is a bootstrap rather than a production
compiler. Fixed slots plus immediate stores are fine when calls do not overlap
in a dangerous way, but they do not give you safe re-entrancy or a clean story
for nested calls to the same procedure. Stage 1 changes the call sequence:
arguments are staged on the 6502 stack and popped into slots only after every
argument has been evaluated. That is one of the concrete improvements that
makes K0 able to compile itself.

## Labels, branches, and fixups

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

## Writing the XEX

At the end of pass 2, `7000` closes the source and `7400` wraps the temporary
file:

```text
FF FF 00 20 <end>     load segment: start $2000, end = $2000 + length - 1
<code>                copied from TMP.S0
E0 02 E1 02 00 20     run address $2000
00 00                 end of file
```

Then `7510` pokes `42` into `53760` and loops forever. The Python harnesses
read that marker; DOS users press Reset.

## What Stage 0 teaches

- **A compiler is a pipeline, not magic.** Read, tokenize, generate, fix up,
  wrap. Every later stage has the same shape.
- **Tables are the compiler.** When memory is tight, the data structures
  decide what the language can support.
- **Two passes are a memory strategy.** You trade a second read for the ability
  to know forward addresses without holding the program in RAM.
- **A bootstrap only has to be good enough to build the next tool.** Stage 0's
  immediate call stores and missing re-entrancy are acceptable because Stage 1
  fixes them.
- **Byte identity is a strong test.** The same 34-byte hello XEX from two
  different compilers says the rewrite preserved the ABI.

## Limits and quirks

- 224 symbols, 8-character names, 4 parameters, 48 labels/fixups.
- 255 bytes of code per top-level form; 255-character BASIC input strings.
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

python3 selfhost/tests/run-s0-tests.py
# s0-tests: 8/8 passed

python3 selfhost/stage0/trace-s0.py selfhost/stage0/hello.s0
```

Then change one byte in `hello.s0`, run the trace again, and find the changed
byte in the listing. That is the shortest way to see the whole compiler in
action.

Next: [Stage 1](stage1.md) rewrites this compiler in S0 and makes it
self-hosting.
