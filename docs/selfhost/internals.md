# How K0 works

This page explains the compiler that runs on the Atari: how it reads a
source file, how the two passes fit together, where its tables live, and how
the overlays extend it. The language itself is in the
[K0 Reference](../reference/k0.md); the build steps are in
[Build K0](build.md).

K0 is deliberately small. It is a byte-only compiler with no heap, no
garbage collector, and no host runtime. That is what lets it fit on a 130XE
and compile itself.

## Files and images

| File | Role |
| --- | --- |
| `selfhost/stage0/S0BAS.LST` | Atari BASIC bootstrap compiler |
| `selfhost/stage1/compiler.s0` | Resident compiler source, written in S0 |
| `selfhost/stage1/K0SELF.XEX` | Seed compiler: the verified image that builds the loader |
| `selfhost/stage2/expander.scm` | `$8000` token expander source |
| `selfhost/stage2/lifter.scm` | Bank-2 lambda/macro lifter source |
| `selfhost/stage1/build-k0-loader.py` | Builds the loader image from the seed |
| `selfhost/stage1/self-compile.py` | Runs any K0 image on a source file |
| `selfhost/compile.py` | User-facing driver: compile an S0 program |

The loader compiler is 18,640 bytes and loads at `$2000`. At startup it
reads `D1:LAYER1.BIN` into `$8000`, then compiles `D1:IN.S0` to
`D1:OUT.XEX`. The seed is 18,044 bytes; it is the starting tool that builds
the loader, not the final DOS compiler.

## The pipeline

```text
D1:IN.S0
  -> read one line (up to 200 characters), tokenize it
  -> when a top-level form is complete:
       pass 1: call the $8000 expander, record sizes and addresses
       pass 2: call the expander again, emit code to D1:TMP.S0
  -> wrap TMP.S0 into D1:OUT.XEX (header, data, run address, EOF)
```

K0 is a two-pass compiler. Pass 1 walks the source and records where each
`defun` body will be and how long each form is. Pass 2 walks it again and
emits bytes. The second pass re-checks the addresses and lengths recorded in
pass 1; a mismatch is an internal error (codes 3, 5, 10, 12, 13). This is how
a compiler running in 64 KB can support forward calls without keeping the
whole program in memory: it reads the source twice, once to lay it out and
once to emit it.

The generated code is accumulated in `D1:TMP.S0`; only the current form is
buffered in the 1 KB code buffer in RAM. After pass 2, the XEX writer copies
the raw code into `D1:OUT.XEX` between the load header and the run-address
trailer. On DOS the disk needs room for the source, `TMP.S0`, and `OUT.XEX`.

## Tokens and tables

The tokenizer stores up to 512 tokens, but a form uses at most 255 because
the token pointer is a byte. Three pages hold the stream:

| Page | Contents |
| --- | --- |
| `$7000` | Token type: `1` `(`, `2` `)`, `3` number, `4` symbol, `5` keyword |
| `$7200` | Token value low byte |
| `$7400` | Token value high byte |

Symbols are stored in eight columns of 224 bytes at `$A000-$A6FF`. A name is
truncated to eight characters when it is stored. Names are case-sensitive.
The compiler's other tables sit above the symbol table:

| Address | Contents |
| --- | --- |
| `$A700-$AC3F` | Symbol kind, address, arity, and parameter base tables |
| `$AC40` | XEX header buffer |
| `$AC50-$AF9F` | Fixup, label, and stack tables |
| `$B000` | Current source line (200 bytes) |
| `$B0D0` | File name buffers (`IN.S0`, `TMP.S0`, `OUT.XEX`, `LAYER1.BIN`) |
| `$B100` | Current token name |
| `$B110` | CIO status byte |
| `$B200` | XEX copy buffer |
| `$B300` | Parameter slots for the compiler's own procedures |

The compiler's code occupies `$2000-$68C3` in the loader image. Above it are
the token pages at `$7000-$75FF` and the 1 KB code buffer at `$7600-$79FF`,
then the `$8000` overlay, then the compiler tables at `$A000-$B3FF`.

## The expander interface

The loader calls the `$8000` overlay before compiling each top-level form.
The interface uses these addresses:

| Address | Meaning |
| --- | --- |
| `$B401` | Number of tokens in the form (in/out) |
| `$B402` | Token pointer (out) |
| `$B403` | Symbol count (out) |
| `$B500` | Trampoline: `JSR $8000`, patched at startup |

The overlay reads the token stream, rewrites derived forms into core forms,
and writes the new stream back into the same token arrays. Its scratch area
is `$B600-$B8FF`. The expander is 7,798 bytes, so it fits below `$A000`.

This design keeps the resident compiler small: `when`, `cond`, `let*`, named
`let`, and the rest are not in the resident code at all. They are a separate
program loaded only when the loader runs.

## The bank-2 lifter

The 130XE has RAM banks under the `$4000-$7FFF` window. The optional lifter
uses bank 2 for a second overlay at `$4000`. It watches the token stream,
queues hidden procedure definitions produced by lambda lifting, and expands
self-hosted macros before K0 sees them. The prep and finish services at
`$BB00` and `$BF00` save and restore the token context around a queued form.

The lifter is not loaded by the standard DOS compiler disk. The closure and
macro probes build a small bank loader image and serve
`bank-lifter.bin` as `D1:LAYER2.BIN`. See the
[K0 Reference](../reference/k0.md#the-bank-2-lifter-closures-and-macros) for
the forms it adds.

## Generated programs

K0 emits a standard Atari executable at `$2000`:

```text
FF FF 00 20 <end>        load segment header
<code>                   trampoline, procedure bodies, top-level statements
E0 02 E1 02 00 20        run address $2000
00 00                    end of file
```

The entry trampoline at `$2000` jumps over the procedure bodies to the
top-level statements. The top-level code first zeroes `$0400-$05FF`, then
runs the program's executable forms in order, then returns.

| Address | Use |
| --- | --- |
| `$0100-$01FF` | 6502 hardware stack; call arguments are staged here |
| `$0400-$05FF` | Globals, in definition order |
| `$0600-$0601` | Expression temporaries |
| `$F0-$F1` | `mw` page/offset pointer |
| `$2000` | Entry and generated code |
| `$B300` | Parameter slots |
| `$8000` | Screen memory |

Generated code must end below `$8000`; the Tetris build and
`selfhost/compile.py` check this. There is no heap in the resident subset, so
there is nothing to place above the code.

## Why byte-only

The host compiler is a full teaching language with words, lists, strings,
vectors, floats, closures, and a heap. K0's resident core has none of those.
That is not an accident: every feature costs tables, code, and a runtime that
must itself fit in the 64 KB machine. The resident compiler is 18,640 bytes;
the rest of the address space holds its token pages, tables, and overlays.

Features return as overlays or host passes:

- `$8000` overlay: derived forms and `let` family, still byte-only;
- bank-2 lifter: closures and macros;
- host lowerers: strings, vectors, quasiquote, words, floats, `do`,
  `case-lambda`, varargs — transformed to S0 before K0 runs.

The tradeoff is explicit. K0 on the Atari compiles the byte-oriented S0
language and the overlay forms. The host lowerers are not part of the
on-target compiler; they prepare sources for it.

## Real Atari I/O

K0 uses the Atari OS CIO vector (`$E456`, called with `JSR 58454`) and the
real IOCB byte offsets: X=16 for IOCB 1 and X=32 for IOCB 2. It opens
`D1:IN.S0`, `D1:TMP.S0`, `D1:OUT.XEX`, and `D1:LAYER1.BIN` by name. That is
why the same image works under DOS 2.5 and under the Python harness: the
harness implements CIO calls and maps the names to host files.

This is also why the input must use Atari `$9B` line endings and why the
compiler can run with BASIC disabled.

## Where to look in the source

- `selfhost/stage1/compiler.s0` — the resident compiler, laid out as small
  `defun`s: tokenizer, symbol table, expression generator, statement
  generator, two-pass driver, XEX writer.
- `selfhost/stage2/expander.scm` — token-level rewrites, one function per
  derived form.
- `selfhost/stage2/lifter.scm` — bank-2 lambda lifting and macro expansion.
- `selfhost/stage1/runk0lib.py` — the CIO harness used by the PC-side builds.
- `selfhost/stage1/self-compile.py` — the driver that runs a K0 image on a
  source file.

The source comments at the top of `compiler.s0` repeat the memory map; when
they and this page disagree, the source wins.
