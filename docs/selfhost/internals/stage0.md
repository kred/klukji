# Stage 0: the compiler in Atari BASIC

Stage 0 is the only tool in the chain that can start on a bare 130XE. It is a
single Atari BASIC listing that reads S0 source, compiles it, and writes a
runnable Atari XEX. Everything after it is built by a compiler that Stage 0
built.

This page is a guided tour of `selfhost/stage0/S0BAS.LST`: what the program is
doing, why it is written the way it is, and where each part lives. The language
is in the [K0 Reference](../../reference/k0.md); the build is in
[Build K0](../build.md).

## A note on the old `S0TINY.LST`

An earlier version of this repository had a 50-line `S0TINY.LST` that compiled
exactly one `(poke addr value)` form. It was a bring-up test, not a bootstrap
rung: it did not build the next stage, and a programmer can write those 34
bytes directly. It has been removed. The real Stage-0 construction history is
the milestone record in [`selfhost/HISTORY.md`](../../../selfhost/HISTORY.md),
and the checked-in listing is the grown result.

The listing is not small, but it is not a machine dump either. It uses the
techniques an Atari BASIC programmer would use: block comments, `DATA` tables,
line-numbered subroutines, and an opcode reference at the top.

## What the program does

```text
D1:STAGE0.S0  -> tokenize -> pass 1: symbols, labels, procedure addresses
                           -> pass 2: emit bytes to D1:TMP.S0
D1:TMP.S0     -> wrap in a load header + run address -> D1:OUT.XEX
```

Run it on a real 130XE or in an emulator:

1. `ENTER "D1:S0BAS.LST"` and press RETURN.
2. `RUN` and press RETURN.
3. When the marker is poked, `OUT.XEX` is on the disk.

The Python build harness does the same thing with a host directory:

```sh
python3 selfhost/stage0/build-stage0.py
# K0BASIC.XEX: 2376 bytes
# k0: XEX sets $0600 = 7 (expect 7)
```

`build-stage0.py` compiles `stage0.s0` (K0M1, a fixed poke compiler) and runs
the result. The stronger test compiles the current Stage-1 source from scratch:

```sh
python3 selfhost/stage0/build-k0-from-basic.py
# K0STAGE0.XEX: 19792 bytes 4ae7db69465b4e29
# K0M4_LOADER.XEX: 18640 bytes beb735ad7d75f6ff
# fixpoint: IDENTICAL beb735ad7d75f6ff
```

## How to read the listing

The listing is 674 lines and 22,359 bytes. Its line numbers are control-flow
labels, not source line numbers; a `GOTO` or `GOSUB` target is a line number.
With the comments and `DATA` tables in place, it runs with 141 bytes of BASIC
memory free. That is why the comments name blocks and byte sequences rather
than every individual `V=...`.

The comments mark the blocks:

| BASIC lines | What lives there |
| --- | --- |
| 1-39 | header, memory map, limits, 6502 opcode reference |
| 70-120 | file names, dimensions, pass-1 start |
| 1100-1250 | keyword table: 31 built-ins, hashed into `KH$` |
| 2000-2270 | tokenizer: parens, numbers, names, keywords |
| 2400-2590 | symbol lookup and insertion |
| 3000-3400 | byte emitter, code-buffer flush, CIO put |
| 4000-4080 | top-level form dispatch |
| 4100-4280 | `defun`: parameters, slots, body, return |
| 4300-4398 | `define`: global allocation and literal initializer |
| 4400-4480 | first executable form: record body, emit startup |
| 4500-4990 | labels, branches, fixups, flush |
| 5000-5030 | startup bytes from a DATA line |
| 6000-6770 | statement code generation |
| 7000-7520 | pass switch, TMP writer, XEX writer |
| 8000-8090 | end of source: emit RTS, write XEX |
| 9000-9110 | error pokes and stop |
| 10000-10604 | expression code generation |
| 11300-15006 | variable lookup, calls, helper routines, ASET pointer |

The top of the listing contains a compact 6502 reference:

```basic
35 REM 6502 BYTES USED BELOW: 169 LDA #  173 LDA  141 STA  157 STA,X
36 REM 162 LDX #  232 INX  76 JMP  32 JSR  96 RTS  72 PHA  104 PLA
37 REM 24 CLC  56 SEC  109 ADC  237 SBC  205 CMP  208 BNE  240 BEQ
38 REM 176 BCS  144 BCC  170 TAX  138 TXA  10 ASL  46 ROL  105 ADC #
39 REM 233 SBC #  160 LDY #  145 STA (zp),Y  189 LDA abs,X  74 LSR
```

Every `V=...:GOSUB 3000` below that table emits one byte. The comments before
each expression case name the sequence. For example, addition is:

```basic
10099 REM ADD: LEFT, PHA, RIGHT, STA $0600, PLA, CLC, ADC $0600.
10100 GOSUB 10000:V=72:GOSUB 3000:GOSUB 10000
10102 V=141:GOSUB 3000:V=0:GOSUB 3000:V=6:GOSUB 3000
10104 V=104:GOSUB 3000:V=24:GOSUB 3000
10106 V=109:GOSUB 3000:V=0:GOSUB 3000:V=6:GOSUB 3000
10108 GOSUB 14000:RETURN
```

Read it as: evaluate the left operand, `PHA` (72), evaluate the right operand,
`STA $0600` (141 0 6), `PLA` (104), `CLC` (24), `ADC $0600` (109 0 6), then
consume the closing `)`.

## DATA tables

Two fixed byte sequences are stored in `DATA` and emitted by a loop. This is
the old BASIC-assembler style: the bytes live in a table, not in a long run of
assignments.

The startup zero loop:

```basic
5000 REM STARTUP: ZERO $0400-$05FF, THEN FALL INTO BODY
5010 DATA 13
5020 DATA 169,0,162,0,157,0,4,157,0,5,232,208,247
5030 RESTORE 5010:READ N:FOR I=1 TO N:READ V:GOSUB 3000:NEXT I:RETURN
```

The `ASET!` pointer code:

```basic
15000 REM ASET! POINTER: $F0/$F1 = BASE + 40*ROW + COL
15001 DATA 76
15002 DATA 170,169,0,141,208,0,138,10,46,208,0,10,46,208,0,10,46,208,0,10,46,208,0,10
15003 DATA 46,208,0,141,2,6,138,10,10,10,24,109,2,6,141,207,0,173,208,0,105,0,141,208
15004 DATA 0,173,207,0,24,109,3,6,141,207,0,173,208,0,105,0,141,208,0,173,208,0,24,105
15005 DATA 128,141,208,0
15006 RESTORE 15001:READ N:FOR I=1 TO N:READ V:GOSUB 3000:NEXT I:RETURN
```

The keyword table at `1220-1250` is also `DATA`; `1100` reads it into the hash
tables at startup.

## Tokenizing a line

`GOSUB 2000` reads one line from `STAGE0.S0` one character at a time. It
handles three cases:

- `(` and `)` become `-1` and `-2` and change `DPTH`;
- a run of digits becomes a 16-bit number;
- everything else becomes a name, matched against the keyword table and then
  the symbol table.

A name is packed into `P1/P2`, four characters at a time, and hashed with
`H = (H * 31 + byte) mod 255`. `2400` walks the keyword bucket; `2500` walks
the symbol bucket, compares the packed words, and inserts a new symbol if
needed. Stage 0 uses a hash table because the compiler would otherwise spend
too much time scanning 224 names for every token.

The tokenizer is line-oriented, but a form can span lines. `DPTH` counts open
parentheses. The compiler only compiles when `DPTH` returns to 0 and at least
one token is present.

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
run-address segment.

K0 compiles the same source to the same 34-byte file:

```sh
python3 selfhost/stage0/trace-s0.py
python3 selfhost/tests/trace-k0.py selfhost/tests/s0-tests/hello.s0
cmp atari/tests/tmp/trace-s0/OUT.XEX atari/tests/tmp/trace-k0/OUT.XEX
```

## Procedures, calls, and the price of simplicity

A `defun` is compiled by `4100`. It records the procedure's symbol, counts
parameters, assigns a parameter base at `$0700`, and writes the body. A call
at `12000` evaluates each argument and stores it **immediately** into the
callee's parameter slot, then emits `JSR`.

That is simple, and it is why Stage 0 is a bootstrap rather than a production
compiler. Fixed slots plus immediate stores are fine when calls do not overlap
in a dangerous way, but they do not give you safe re-entrancy. Stage 1 changes
the call sequence: arguments are staged on the 6502 stack and popped into
slots only after every argument has been evaluated.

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

The tables hold **31 labels and 31 fixups**. That is a 1980s memory choice:
the current compiler sources fit, and the smaller arrays leave room for the
comments and the 319-byte form buffer.

## The 255-byte wall

The first version of this listing used `DIM T(255),C$(255),...` and stopped
with error 3 when a form generated more than 255 bytes. That was enough for
the early K0 sources but not for the current `compiler.s0`: `compf` needs more
than one BASIC string page.

The failure was concrete (the line number is from the source of that time):

```text
error 3 at compiler.s0 line 139: (defun compf ...)
```

The fix was to raise the form buffer to 319 bytes:

```basic
30 DIM T(255),C$(319),SH$(255),KH$(255),MW(4)
...
3010 IF CP>319 THEN ER=3:GOTO 9100
```

319 is enough for every form in the current Stage-1 source. A 1023-byte buffer
also compiles the source, but the extra string space is scarce once DOS and
the listing are in memory; with comments in the listing, 1023 runs out of
BASIC memory. The small value is the better engineering choice.

## Writing the XEX

At the end of pass 2, `7000` closes the source and `7400` wraps the temporary
file:

```text
FF FF 00 20 <end>     load segment: start $2000, end = $2000 + length - 1
<code>                copied from TMP.S0
E0 02 E1 02 00 20     run address $2000
```

Then `7510` pokes `42` into `53760` and loops forever. The Python harnesses
read that marker; DOS users press Reset.

## Limits and quirks

- 224 symbols, 8-character names, 4 parameters, 31 labels/fixups.
- 319 bytes of code per top-level form; 200-character BASIC input lines.
- Globals live at `$0400-$05FF`; parameters at `$0700-$07FF`; the code starts
  at `$2000` and has no linker range check. Keep it below `$8000`.
- No re-entrant call handling. Recursive calls compile, but fixed parameter
  slots make them unsafe.
- It accepts the Stage-0 extras (`peek`, `screen!`, `band`, `bor`, `bxor`,
  `shl`, `shr`) that K0 later drops or moves to host lowerers.
- It writes `D1:OUT.XEX` and leaves `D1:TMP.S0` on the disk.

The full list is in the [K0 Reference](../../reference/k0.md#limits-at-a-glance).

## Try it

```sh
python3 selfhost/stage0/build-stage0.py
# K0BASIC.XEX: 2376 bytes
# k0: XEX sets $0600 = 7 (expect 7)

python3 selfhost/tests/run-s0-tests.py
# s0-tests: 8/8 passed

python3 selfhost/stage0/build-k0-from-basic.py
# K0STAGE0.XEX: 19792 bytes ...
# fixpoint: IDENTICAL ...

python3 selfhost/stage0/trace-s0.py
# OUT.XEX: 34 bytes, run $2000
```

Then read the comments in `S0BAS.LST` next to the trace. The start of the
listing gives the memory map and the opcode numbers; the block comments name
what each `V=...` sequence is emitting.

Next: [Stage 1](stage1.md) follows K0M1 from a fixed poke parser to the
self-hosting resident compiler.
