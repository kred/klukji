# Compact bootstrap plan

## Why the native full compiler is not the bootstrap path

Compiling `atari/compiler.scm` to native 6502 was measured with the target
entry point reachable.  The release image (validation stripped) is
**1,117,837 bytes across 682 procedures**, before startup data.  That is more
than eight times the 130XE's entire 128 KB RAM, so neither stripping nor a
16 KB bank window can make it fit.

The measured accumulation is:

| Category | Bytes | Share |
| --- | ---: | ---: |
| front-end rewriting | 287,242 | 32.6% |
| code generation/emission | 177,278 | 20.1% |
| other compiler helpers | 162,221 | 18.4% |
| generated `map` loops | 117,128 | 13.3% |
| generated named-let loops | 94,438 | 10.7% |
| 6502 emission primitives | 20,762 | 2.4% |
| driver/analysis | 10,820 | 1.2% |
| runtime helpers | 7,453 | 0.8% |
| validation | 3,966 | 0.5% |

The generated loops alone are 211 KB.  The architecture pays native-code
cost for every rewritten form and every lifted loop.  The lesson is not to
strip the 1 MB image; it is to keep the compiler small by construction.

## Compact base

`bcomp.scm` is the compact, general, self-hosting core.  It is 63,928 bytes
of source, produces a 27,200-byte stage1, and self-hosts to a 37,858-byte
stage2.  The stage2 and stage3 hashes are stable:

```text
9f321f402717c32564cb25fdf97a8d7e2bb99c36  bcomp-stage1.xex
6ab84529e80b763f323c343e86e961d95e7fac35  stage2/stage3
```

The compact path extends this core feature by feature.  The main compiler
stays the host-side full compiler until the compact core can take over.

## Budgets

The current gate is:

```text
stage1 <= 28,672 bytes   (currently 27,200)
stage2 <= 39,936 bytes   (currently 37,858)
```

After the resident budget is exhausted, cold features must move into a bank-2
overlay.  The overlay budget is one 16 KB bank; the resident code must stay
below `$B3D5` as in the bcomp memory map.

Every feature lands with:

1. a hardware or emulator test,
2. a bcomp self-host (stage2/stage3 identity),
3. a size report against these budgets.

### Naming rule

bcomp compares identifiers in an eight-character name field.  Two
procedures whose names share the same first eight characters collide in
stage2 even if the host compiler accepts them.  New names must be at most
eight characters or have a unique eight-character prefix.  Run
`rename_long.py` and reject its `collisions` report before adding a feature.
The first `let-word` attempt failed exactly this way: `stmt-let-word`
collided with `stmt-let`; renaming it to `stmt-lw` restored stage2/stage3
identity.

## Feature ladder

Start with the smallest missing language concepts and keep each step
reversible:

1. general word `let`/`let*` bindings,
2. named `let` with tail loop calls,
3. quoted atoms and list data,
4. macro expansion,
5. floats and mixed numeric coercion,
6. type inference/lowering from the portable source dialect,
7. optimizer/codegen features.

Do not add a feature whose code cannot fit the resident budget or a single
bank-2 overlay.  If a feature needs more, first compact the representation
(e.g. bytecode/table-driven lowering) rather than growing native code.
