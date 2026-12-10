# Inside K0: three compilers, one design

K0 is not one compiler. It is three compilers that solve the same problem at
three levels: a BASIC program that proves the path, a resident Scheme compiler
that can compile itself, and a pair of overlays that teach the resident
compiler new forms without making it bigger. This page is the map. The deep
dives go into each stage's source, data structures, and code generation:

- [Stage 0: a compiler in Atari BASIC](internals/stage0.md)
- [Stage 1: K0 in S0](internals/stage1.md)
- [Stage 2: the expander and the bank-2 lifter](internals/stage2.md)
- [The host lowerers](internals/lowerers.md)

The language is in the [K0 Reference](../reference/k0.md); the build steps are
in [Build K0](build.md); the probes are in [Testing K0](testing.md).

## Why three compilers?

You cannot write a Scheme compiler on a machine that has no Scheme compiler.

The 130XE has Atari BASIC in ROM and a DOS that can run programs. That is
enough to start:

1. **Stage 0** is a compiler written in BASIC. It accepts a small language
   called S0 and emits an Atari XEX. It is slow and limited, but it breaks the
   dependency: now the machine can compile a program.
2. **Stage 1** is a compiler written in S0, compiled by Stage 0. This is the
   compiler usually called **K0**. Once it exists, it can compile its own
   source. The self-compile fixpoint proves the source and the binary agree.
3. **Stage 2** is not a replacement compiler. It is a set of overlays and host
   passes that extend K0: derived forms, `let`, named `let`, closures, macros,
   data, words, floats. The resident compiler stays small; the features arrive
   when a program asks for them.

Each stage is a complete tool, not a sketch. Stage 0 really compiles, Stage 1
really self-hosts, and Stage 2 really builds Tetris. The chain is the proof.

## The shape every stage shares

All three compilers use the same architecture:

```text
source text
  -> token stream
  -> pass 1: read, expand, lay out (no output)
  -> pass 2: read, expand, emit bytes
  -> TMP.S0 (raw code)
  -> OUT.XEX (header + code + run address)
```

The details change, the shape does not.

### The token stream is the intermediate representation

K0 does not build an abstract syntax tree. It turns each form into a flat array
of tokens:

| Byte | Meaning |
| --- | --- |
| `1` | `(` |
| `2` | `)` |
| `3` | integer literal (16-bit value) |
| `4` | symbol (symbol-table id) |
| `5` | keyword (built-in form id) |

Three parallel pages hold type, low byte, and high byte. A token stream is
compact, easy to copy, and easy for an overlay to rewrite in place. It is also
the interface between the resident compiler and Stage 2: an overlay receives
the current form as tokens and returns replacement tokens. No shared AST, no
allocator, no object model.

The cost is that some questions are awkward: matching a form means scanning
parentheses, and a rewrite must copy token ranges carefully. Stage 2 shows how
far that trade can be pushed.

### Two passes, because memory is small

A one-pass compiler would need to know the address of every procedure before
it sees the call. K0 instead reads the source twice:

- **Pass 1** walks the forms, counts tokens, records procedure addresses and
  parameter slots, and computes the length of the code. It does not write the
  final file.
- **Pass 2** walks the same source again, now with every forward reference
  known, and writes the bytes to `TMP.S0`.

The second pass re-checks the layout it recorded in pass 1. A mismatch is an
internal error, not a silent wrong address. This is the central memory trick:
the source lives on disk, the tables live in RAM, and the generated code is
streamed to a temporary file instead of being held in memory.

### The target ABI is fixed

Generated programs use the same addresses at every stage:

| Address | Use |
| --- | --- |
| `$0400-$05FF` | globals |
| `$0600` | expression temporary |
| `$2000` | entry trampoline and code |
| `$B300` | parameter slots (Stage 1 and later) |
| `$8000` | screen memory |

Stage 0 puts parameter slots at `$0700`; Stage 1 moved them to `$B300`. Both
are fixed-slot calling conventions. Arguments are evaluated, saved, and copied
into the callee's slots; the result comes back in `A`. There is no stack frame
in the C sense, no heap, and no hidden allocation.

Once a compiler compiles itself, its own calling convention becomes part of
the language it emits. That is why the parameter move matters: the loader K0
is compiled by the seed, and from then on K0's own procedures use `$B300`, the
same slots it gives to the programs it compiles.

### Code is a stream, not a buffer

Each form is generated into a small buffer (255 bytes in Stage 0, 1 KB in
Stage 1). When the form is complete, the buffer is flushed to `TMP.S0`; the
file, not RAM, holds the whole program.
After pass 2, the XEX writer puts a load header in front, copies `TMP.S0`
through a small buffer, appends the run address, and closes the file. This is
why a 64 KB machine can compile a 24 KB program: only one form is in the code
buffer at a time.

### Overlays are compiler plugins

The resident compiler has a stable token interface. Stage 2 uses it:

- the `$8000` expander rewrites a form before code generation;
- the bank-2 lifter rewrites lambdas and macros, queues hidden definitions,
  and lets K0 compile them before the form that needs them.

The resident code does not grow when a new derived form appears. It pays a
fixed call per top-level form and an 8 KB overlay budget. The price is
indirection, bank switching, and a second place to debug.

### Some work belongs on the host

Strings, vectors, quasiquote, words, software floats, `do`, `case-lambda`,
and varargs are lowered to S0 by Python scripts before K0 runs. They need host
data structures, large token tables, or compile-time expansion that would not
fit in the resident 18 KB and its 8 KB overlays. The boundary is explicit:
K0 accepts S0 plus the overlay forms; everything else is prepared on the PC.

## The stages at a glance

| Stage | Written in | Built by | Main artifact | Deep dive |
| --- | --- | --- | --- | --- |
| 0 | Atari BASIC | hand-typed listing | `K0BASIC.XEX`, 2,376 B | [Stage 0](internals/stage0.md) |
| 1 | S0 | Stage 0 → seed → loader | `K0M4_LOADER.XEX`, 18,640 B | [Stage 1](internals/stage1.md) |
| 2a | Scheme | host compiler | `expander.bin`, 7,798 B | [Stage 2](internals/stage2.md) |
| 2b | Scheme | host compiler | `bank-lifter.bin`, 8,155-B program | [Stage 2](internals/stage2.md) |
| host | Python | — | lowered `.s0` | [Lowerers](internals/lowerers.md) |

The chain in command form is in
[Build K0](build.md#the-chain-in-one-view).

## Read the sources in this order

If you want to learn compiler construction from this repository, read:

1. **`selfhost/stage0/S0BAS.LST`** for the smallest complete compiler. It has
   no abstractions to hide behind: one BASIC file, arrays, `GOSUB`s, and a
   working XEX writer. Follow one `(poke 1536 7)` from line to file.
2. **`selfhost/stage1/compiler.s0`** for the same ideas in S0. Compare the
   tokenizer, the two passes, and the expression generator with Stage 0. The
   code is longer, but the skeleton is the same.
3. **`selfhost/stage2/expander.scm`** for token-level rewriting. It is a
   compiler pass whose input and output are both token streams.
4. **`selfhost/stage2/lifter.scm`** for the ambitious part: lexical capture,
   hidden definitions, a queued compiler, bank switching, and macro hygiene.

The two trace tools print what the compilers actually produced:

```sh
python3 selfhost/stage0/trace-s0.py   # BASIC compiler -> hello XEX bytes
python3 selfhost/tests/trace-k0.py    # K0 -> tokens, symbols, XEX bytes
```

## What the design deliberately does not do

- **No AST.** Tokens are the IR. This keeps the compiler small and the overlay
  interface stable, but pattern matching is positional.
- **No optimizer.** K0 emits straightforward code. The host compiler has a
  late optimizer; K0 spends its budget on fitting on the machine instead.
- **No heap in the resident language.** Bytes only. Collections arrive through
  host-lowered data blobs.
- **No general macro system in the resident core.** Macros are a bank-2
  extension with a bounded template store.
- **No garbage collector, no closures in the resident core, no word type.**
  Those are Stage 2 or host-pass features.

These are choices, not missing polish. The next pages show what each choice
buys and what it costs.

## Where to go next

- Start at the smallest compiler: [Stage 0](internals/stage0.md).
- See how K0 compiles itself: [Stage 1](internals/stage1.md).
- See how the language grows without growing the compiler:
  [Stage 2](internals/stage2.md).
- See what runs on the PC: [Host lowerers](internals/lowerers.md).
