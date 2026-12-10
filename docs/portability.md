# Compiler Portability

The project has two compilers: the host compiler in `atari/compiler.scm`,
written in CHICKEN Scheme and run on a PC, and **K0**, the smaller compiler
that runs on the Atari itself. This page describes the boundary between them
and what "portable" means for each.

## The host compiler is portable R7RS plus a platform layer

`atari/compiler.scm` imports only standard R7RS libraries:

```scheme
(import (scheme base)
        (scheme char)
        (scheme file)
        (scheme read)
        (scheme write)
        (scheme eval)
        (scheme process-context))
```

It includes [`atari/platform.scm`](../atari/platform.scm), which supplies the
host services the compiler needs under `platform-*` names:

- printing and byte output;
- bitwise operations and arithmetic shifts;
- exact-integer and flonum predicates;
- `eval` for user macros.

`atari/build-game.scm`, the driver that reads source files and writes an XEX,
is R7RS as well. A native platform can provide the same names from an Atari
allocator and DOS CIO layer, so the compiler body does not depend on CHICKEN
directly.

That host/native boundary was the original portability plan. The working
result is K0: a separate, smaller compiler written in S0 that runs on the
130XE. See [How K0 works](selfhost/internals.md) for its two-pass design,
overlays, and memory map.

## What runs where

| Piece | Host compiler | K0 on the Atari |
| --- | --- | --- |
| Reader, validator, macro expansion | Host Scheme | S0 reader and `$8000` expander |
| Code generation | Host Scheme | Resident 6502 compiler |
| Data types | Bytes, words, lists, strings, vectors, floats | Bytes; other types via host lowerers or overlays |
| Output | XEX at `$2000` | XEX at `$2000` |
| Compiler size | Host binary | 18,640-byte loader image |
| Self-hosting | — | Byte-identical fixpoint |

The two compilers share the output format and are checked against the same
game, but not the implementation. K0's PC-side, Atari, and DOS Tetris builds
are byte-identical. The CHICKEN host compiler produces its own 20,141-byte
Tetris: the same game, a different binary, because the code generators
differ.

## What remains host-only

K0 does not run the host compiler's full front end. These pieces stay on the
PC:

- user-macro evaluation for the *host* compiler (K0 has a separate
  self-hosted macro overlay);
- the host lowerers for strings, vectors, quoted data, quasiquote, words,
  floats, `do`, `case-lambda`, and varargs;
- CHICKEN itself, for rebuilding the overlay images from Scheme source.

The checked-in overlay images mean an end user does not need CHICKEN to
compile a program with K0 or to build Tetris. The build guide is
[Build K0](selfhost/build.md).

## History

The earlier `bcomp` partitioner and its portable passes were removed from the
tree when K0 superseded them. The old sources are preserved in git history;
the layer-by-layer record is in
[`selfhost/HISTORY.md`](../selfhost/HISTORY.md). The current self-hosting
documentation starts at [Self-Hosting (K0)](selfhost/README.md).
