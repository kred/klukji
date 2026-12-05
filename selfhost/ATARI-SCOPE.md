# Scoped Atari compiler subset

This project has two compilers with different jobs:

| Compiler | Runs on | Scope |
| --- | --- | --- |
| `atari/compiler.scm` | host CHICKEN/R7RS | full compiler: macros, closures, floats, strings, vectors, banks, optimizer, XEX output |
| `selfhost/bcomp-overlay2.scm` | Atari 130XE | compact core compiler for the documented subset below |

The full compiler is **not** built for the 130XE.  Its native image is
1,117,837 bytes, and bcomp's byte/word model cannot consume the untyped main
source without a type/return lowering layer.  The Atari side is therefore a
scoped compiler: it is general for the core language, but it does not claim
the full host feature set.

## Supported on Atari

Source forms:

- top-level `define`, `define-word`, `define-abs`, `define-abs-word`
- byte and word procedures with fixed parameters
- `let`, `let*`, `let-word` (statement position)
- `if`, `cond`, `case`, `begin`, `when`, `unless`, `while`
- `set!`, `set-word!`, `label`, `goto`, `return`, `return-word`
- `call`, `call-word`, `poke`, `aset!`, `mem-write`, `ldx`, `sty`, `jsr`
- byte arithmetic/comparison, word arithmetic/comparison
- quoted integers/symbols/strings/vectors through the constant blob
- `map` and `for-each` with one or more lists, lowered by the host front-end
- list, string, and vector runtime procedures in the prelude files
- bank-2 cold procedures through the fixed `$B770` trampoline

Runtime preludes:

- `native-runtime.scm`: cons/list cells, strings, vectors, `memv`, `assoc`,
  `reverse`
- `symbol-runtime.scm`: `llen`, `length`, `seq`, `sfl`, `vfl`, `s2y`, `y2s`
- `make-vector-runtime.scm`: `make-vector`

Host-side normalization (`selfhost/desugar-named-let.scm`) also provides:

- named-let desugaring, including simultaneous loop arguments
- local procedure-define inlining
- quasiquote lowering
- static symbol IDs and a binary constant blob
- `map`/`for-each` helper generation
- alpha-renaming of definitions, locals, and labels to unique eight-character
  names, leaving quoted data unchanged

## Not supported on Atari

- CHICKEN `import`/`include` and `platform-eval`/exception handling
- user macros and the full macro expander
- automatic byte/word inference for unannotated main-compiler source
- implicit word returns; word procedures must use `return-word`
- expression-position `let`/`let-word`/`cond` in bcomp's expression parser
- the native 1.1 MB image or its full optimizer/closure/bank feature set
- compiling `atari/compiler.scm` itself

## Workflow

Host builds the Atari stage 0:

```sh
cd atari
./build-game -l 40960 tests/empty.scm ../selfhost/bcomp-overlay2.scm \
  ../selfhost/.layers-stage0.xex
```

Atari self-hosts and runs the scoped tests:

```sh
make -C selfhost test-cold-overlay-selfhost
make -C selfhost test-runtime-layers
```

Verified results:

```text
cold-overlay-selfhost: stage2 == stage3, 38113 bytes, overlay 3098 bytes
cold-overlay-selfhost: sha1 4b9c856010c32c837459b15a632df8b3b9aa5a73
runtime-layer host-ho-test -> [7, 0, 6, 0]
runtime-layer scoped-atari-test -> [63, 0, 222, 0, 3, 0]
```

`scoped-atari-test.scm` is a non-Tetris end-to-end program: it maps a list,
sums it with `for-each`, looks up an association-list entry, and measures a
list with `length`.

## Next scoped milestones

1. Serialize the native reader/expander's tagged form so the Atari front-end
   can hand expanded source to the host compiler.
2. Add expression-position word `let` and explicit returnization to the host
   normalizer, so more than statement-oriented programs can be compiled.
3. Grow the prelude (`append`, `list-ref`, string/vector utilities) and add a
   feature-gap report for main-source forms that are outside this subset.
