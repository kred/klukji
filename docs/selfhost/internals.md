# Inside K0: a bootstrap ladder

K0 is not one compiler and it is not three finished compilers. It is a
bootstrap ladder:

- **Stage 0** is the Atari BASIC compiler: one grown listing with a block map,
  an opcode reference, `DATA` tables, and comments before each code-generation
  case.
- **Stage 1** starts with a fixed poke parser written in S0 and grows into the
  resident K0 that compiles itself.
- **Stage 2** adds language features in overlays and host passes without
  growing the resident compiler.

This page is the map. The deep dives go into each rung's source, data
structures, and code generation:

- [Stage 0: the BASIC bootstrap](internals/stage0.md)
- [Stage 1: K0 in S0](internals/stage1.md)
- [Stage 2: the expander and the bank-2 lifter](internals/stage2.md)
- [The host lowerers](internals/lowerers.md)

The language is in the [K0 Reference](../reference/k0.md); the build steps are
in [Build K0](build.md); the probes are in [Testing K0](testing.md).

## Root cause: why the stages used to look finished

The code in this repository is the endpoint of a bootstrap, not a first draft.
That is the root cause of a real documentation problem:

- Stage 0 was written to compile the final K0 source, so its BASIC listing has
  the full tokenizer, symbol table, two passes, expression generator, and binary-load
  writer from the beginning. It does not look like a learner's first BASIC
  program because it is not one.
- Stage 1 was written for the 64 KB target, so `compiler.s0` uses compact
  tables, raw opcode bytes, and unrolled keyword matchers. It does not look
  like a first Scheme compiler because it is not one.
- The checked-in Stage-0 listing had a 255-byte form buffer. The current
  `compiler.s0` outgrew it: `compf` needs more than one BASIC string page.
  The bootstrap chain was therefore carried by a checked-in seed binary, not by
  a reproducible Stage-0 build.
- The docs described the final internals but not the rungs. A reader saw three
  polished stages with no visible construction path, which is exactly the
  wrong impression.

The rework fixes the chain and makes the rungs explicit:

- The Stage-0 listing now has a block map, an opcode reference, `REM`
  comments for every code-generation case, and `DATA` tables for the fixed
  startup and `ASET!` pointer sequences.
- The form buffer grew from 255 to 319 bytes, enough for `compf`. Stage 0 now
  builds the current Stage-1 source from scratch.
- A 50-line `S0TINY` toy that compiled one `(poke)` form was removed: it did
  not build the next stage, so it was a bring-up test, not a rung.
- Stage 1 is documented as three rungs: `stage0.s0` (fixed poke parser),
  `history/k0m3.s0` (tokens, symbols, expressions, control flow), and
  `compiler.s0` (procedures, two passes, overlay loader).
- Stage 2 is documented as a layer ladder, with a probe for each layer.

The checked-in `K0SELF.COM` is still useful as a fast path, but it is no longer
the only way to start. The from-source path is
`python3 selfhost/stage0/build-k0-from-basic.py`.

## The ladder at a glance

| Stage | Rung | Source | Written in | Built by | Result |
| --- | --- | --- | --- | --- | --- |
| 0 | — | `stage0/S0BAS.LST` | Atari BASIC | hand-typed | full S0 compiler |
| 1 | 1 | `stage0/stage0.s0` | S0 | Stage 0 | K0M1, 2,376 B |
| 1 | 2 | `stage1/history/k0m3.s0` | S0 | Stage 0 | M3-era source, 11,921 B |
| 1 | 3 | `stage1/compiler.s0` | S0 | seed or Stage 0 | loader, 20,478 B |
| 2 | 1 | `stage2/expander.scm` | Scheme | host compiler | `$8000` overlay, 7,798 B |
| 2 | 2 | `stage2/lifter.scm` | Scheme | host compiler | bank-2 overlay, 8,155-B program |
| host | — | `stage2/lowerers/` | Python | host | S0 source |

Stage 1 rung 2 is an archive. The current build uses rung 3; the from-source
build uses the Stage-0 compiler to compile Stage 1 rung 3 directly. The archive
is kept because the jump from rung 2 to rung 3 is the most important lesson in
the stage: procedures, call staging, and the second pass are what make
self-hosting possible.

## The shape every compiler shares

Both compilers use the same architecture:

```text
source text
  -> token stream
  -> pass 1: read, expand, lay out (no output)
  -> pass 2: read, expand, emit bytes
  -> TMP.S0 (raw code)
  -> OUT.COM (header + code + run address)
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
| `$9C00` | parameter slots (current K0 loader and later) |
| `$8000` | screen memory |

Stage 0 puts parameter slots at `$0700`; the first K0 loaders used `$B300`, and the current loader uses `$9C00`. Both
are fixed-slot calling conventions. Arguments are evaluated, saved, and copied
into the callee's slots; the result comes back in `A`. There is no stack frame
in the C sense, no heap, and no hidden allocation.

Once a compiler compiles itself, its own calling convention becomes part of
the language it emits. That is why the parameter move matters: the loader K0
is compiled by the seed, and from then on K0's own procedures use `$9C00`, the
same slots it gives to the programs it compiles.

The from-source `K0STAGE0.COM` is a Stage-0 build, so its own parameters are at
`$0700`. The checked-in `K0SELF.COM` is a Stage-0 image patched to emit
`$9C00` parameter slots; rebuilding the loader with it reproduces the same
20,478-byte image.

### Code is a stream, not a buffer

Each form is generated into a small buffer: 319 bytes in the grown Stage 0,
1 KB in Stage 1. When the form is complete, the buffer is flushed to `TMP.S0`;
the file, not RAM, holds the whole program.

After pass 2, the load-file writer puts a load header in front, copies `TMP.S0`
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

## Read the sources in this order

If you want to learn compiler construction from this repository, read the
rungs in order:

1. **`selfhost/stage0/S0BAS.LST`** for the base. It is one BASIC file with a
   block map, an opcode reference, `DATA` tables, and comments before every
   code-generation case. Follow `(poke 1536 7)` from line to file.
2. **`selfhost/stage0/stage0.s0`** for K0M1. It is small enough to read in one
   sitting and shows the same ABI on the target.
3. **`selfhost/stage1/compiler.s0`** for the resident compiler. Compare the
   tokenizer, the two passes, and the expression generator with Stage 0. The
   code is longer, but the skeleton is the same.
4. **`selfhost/stage2/expander.scm`** for token-level rewriting. It is a
   compiler pass whose input and output are both token streams.
5. **`selfhost/stage2/lifter.scm`** for the ambitious part: lexical capture,
   hidden definitions, a queued compiler, bank switching, and macro hygiene.

The trace tools print what the compilers actually produced:

```sh
python3 selfhost/stage0/trace-s0.py   # BASIC compiler -> hello load bytes
python3 selfhost/tests/trace-k0.py    # K0 -> tokens, symbols, load bytes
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

- Start at the base: [Stage 0](internals/stage0.md).
- Follow the rungs to self-hosting: [Stage 1](internals/stage1.md).
- See how the language grows without growing the compiler:
  [Stage 2](internals/stage2.md).
- See what runs on the PC: [Host lowerers](internals/lowerers.md).
