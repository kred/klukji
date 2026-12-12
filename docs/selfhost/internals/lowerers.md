# The host lowerers

Some of K0's surface language never runs on the Atari. Strings, vectors,
quasiquote, words, software floats, `do`, `case-lambda`, varargs, and the
Tetris source's native shape are transformed into S0 by Python scripts on the
PC. This page explains why that boundary exists, what each pass does, and how
to see a transformation for yourself.

The scripts live in `selfhost/stage2/lowerers/`. They are not part of the
resident compiler and they are not loaded by the standard DOS compiler disk.

## Why lower on the host?

The resident compiler has 18 KB of code and 8 KB per overlay. It has bytes,
a token stream, a symbol table, and a fixed set of forms. It does not have
strings, growable lists, a parser for arbitrary Scheme, or room for a general
data runtime.

A host pass can use Python's strings, lists, regexes, and memory. It can:

- parse a larger source language;
- allocate data blobs and pointer tables;
- expand macros using host data structures;
- generate helper procedures once;
- split large forms before K0 sees them;
- print S0 that is guaranteed to fit K0's token and code limits.

The result is a clean boundary:

```text
host source (larger language)
  -> host lowerer(s)
  -> S0 source (K0 language)
  -> K0
  -> Atari binary load file
```

The boundary is explicit in the docs: the [K0 Reference](../../reference/k0.md)
lists the host-lowered forms separately from the on-target forms. A program
compiled directly on the Atari cannot use them.

## The passes

| Pass | Input forms | Output shape |
| --- | --- | --- |
| `lower-data.py` | strings, vectors, quoted data | static byte blobs, data ids, `dlen`/`dref`/`dset` helpers |
| `lower-quasi.py` | quasiquote, unquote, unquote-splicing | data vectors and runtime copy loops |
| `lower-map.py` | `define-macro` (host), `map`, `for-each`, `do`, chars, `case-lambda`, varargs | ordinary S0 loops and calls |
| `lower-words.py` | `define-word`, `let-word`, `return-word`, word arithmetic | low/high byte pairs passing through `A` and `wrh` |
| `lower-floats.py` | `f+`, `f-`, `f*`, `f/`, comparisons, `int->f`, `f->int` | two-byte software floats |
| `lower-to-s0.py` | the checked-in Tetris native source | the final S0 form list |

The passes are independent tools. The probes invoke the one they need; the
Tetris build invokes `lower-to-s0.py`. There is no single general host front
end that accepts arbitrary Scheme — that is a deliberate scope boundary, not
a hidden step.

## `lower-to-s0.py`: the Tetris pipeline

This is the pass behind `build-tetris.sh`. It reads
`selfhost/tetris-native.scm` and writes S0. On the current source it reports:

```text
lower-to-s0: 224 forms, 217 symbols, 0 forms >480 tokens
helpers used: ['divu', 'eif', 'modu', 'mulu', 'mw', 'ret', 'rt']
```

The output is `atari/tests/tmp/tetris/build/tetris.s0` (30,615 bytes). The
transformation is mechanical:

- `(define (f x) ...)` shorthand becomes `defun`;
- `(call f x)` becomes `(f x)`;
- `when`, `unless`, `cond`, `let`, `let*` are expanded;
- `zero?`, `<=`, `>=`, `eq?`, and literal `peek` are rewritten;
- `define-abs` variables become `abyte`/`aset!` accesses;
- `mem-write`, `return`, `return-t` become K0's `mw`, `ret`, `rt`;
- `band`, `bor`, multiplication, quotient, and modulo go through small
  helpers;
- the `u0076` word-op cell writer becomes row tables and byte arithmetic;
- large no-return functions are split into helpers under K0's token/code
  limits;
- definitions are emitted before executable main forms.

The script also reports the symbol count. K0 has 224 symbols, so crossing that
limit is a build failure, not a warning.

## `lower-data.py` and `lower-quasi.py`

String literals, vector literals, quoted lists, and quoted symbols become data
blobs. The emitted S0 starts with a fixed runtime prelude:

```text
$1C00  data length helper
$1C10  data ref helper
$1D00  data pointer table, low bytes
$1D80  data pointer table, high bytes
$1E00  blob storage
```

`lower-data.py` lowers `(define s "ABC")` to an id plus a static blob, and
`(dref s 1)` to a helper call. The helper reads a length byte and a pointer
from the tables. The test `stage5b-data-literals.scm` exercises strings,
vectors, quoted lists, and a quoted symbol; it passes with:

```text
layer5b data-literals probe 456 bytes, $0900..$0907 =
[3, 66, 3, 30, 3, 7, 3, 102]
```

`lower-quasi.py` handles quasiquote. Constant parts become static data;
non-constant unquotes are written at run time; `,@` copies a runtime-length
vector with `dlen`/`dref`/`dset`. That is why the lowered form has a loop even
though the source quasiquote looks static.

## `lower-map.py`

This pass handles the forms that need host compile-time work:

- `define-macro` is expanded on the host; the template hygiene rules are in
  the [K0 Reference](../../reference/k0.md);
- `(map f v)` and `(for-each f v)` become loops over a data vector;
- `do` becomes initialization, a `while`, and a result assignment;
- character literals become byte constants;
- `case-lambda` becomes dispatch on arity;
- varargs parameters become a data-id rest parameter with `length`,
  `list-ref`, `null?`, `pair?`, and `car` helpers.

This pass is tested by the `stage6c`–`stage8` probes. The exact output is
deliberately ordinary S0: loops, `set!`, `abyte`, and calls.

## `lower-words.py`

Words are explicit low/high byte pairs. A word procedure takes two byte
parameters per word and returns the low byte in `A` and the high byte in the
global `wrh`.

Source:

```scheme
(define-word (wadd a b)
  (return-word (w+ a b)))
```

Lowered output:

```scheme
(defun wadd (a-l a-h b-l b-h)
  (begin
    (set! t0-l (+ a-l b-l))
    (set! t0-h (+ a-h b-h))
    (if (< t0-l a-l) (set! t0-h (1+ t0-h)))
    (set! wrh t0-h)
    t0-l))
```

The carry check is the whole trick: a 16-bit add is a low-byte add, a
high-byte add, and a carry into the high byte. The probe verifies
`w+`, `w*`, `wshl`, `wshr`, `w/`, and `wmod` with concrete byte pairs.

## `lower-floats.py`

Float values are two bytes:

```text
low byte   8-bit mantissa fraction
high byte  sign bit + 7-bit biased exponent
```

A nonzero value is `(256 + low) / 256 * 2^(exponent - 64)`. Zero is two zero
bytes. The pass emits a self-contained runtime of `f+`, `f-`, `f*`, `f/`,
comparisons, `int->f`, `f->int`, and the `define-float`/`let-float` forms.
The result is about two to three decimal digits; there is no NaN, infinity, or
subnormal handling. It is a teaching float, not IEEE.

## What the lowerer boundary teaches

- **Not every compiler feature belongs in the compiler.** Some are source
  preparation. Choosing the boundary keeps the on-target tool small.
- **Mechanical output is testable.** Every pass has a probe with concrete
  bytes. The pass can be wrong, but it cannot hide behind "the compiler will
  figure it out."
- **Limits shape the pipeline.** K0's 224 symbols, 255 tokens, and 1 KB per
  form are checked by the lowerer and the build, not discovered at run time.
- **The host is part of the toolchain.** The Atari runs K0; the PC runs the
  passes that prepare larger programs. The documentation says which is which.

## Try it

```sh
python3 selfhost/stage2/lowerers/lower-words.py \
    selfhost/tests/stage4b-word-define.scm | head
python3 selfhost/stage2/lowerers/lower-data.py \
    selfhost/tests/stage5b-data-literals.scm | head
python3 selfhost/stage2/lowerers/lower-to-s0.py \
    selfhost/tetris-native.scm atari/tests/tmp/tetris.s0
```

Compare the output with the input. The interesting part is not the Python; it
is how much of the language can be expressed as ordinary S0 once the data and
control-flow shapes are made explicit.

Next: [Testing K0](../testing.md) shows the probes that check each pass, and
[Build K0](../build.md) shows where the passes fit in the full build.
