# Building the example apps with K0

K0, the compiler that runs on the Atari, now accepts the primitives the
example applications need.  This page records what is verified today, how
to reproduce each build, and the one remaining limitation.

The app build uses the same three steps as the self-hosted Tetris build:

```text
host compiler front end  ->  lower-app.py  ->  K0  ->  link-data.py
```

`selfhost/stage2/build-app.sh` runs all four steps for one app.  It writes
the binary load file to `atari/tests/tmp/k0app/APP/APP.com`.

```sh
# Build the K0 compiler once (if the loader is not already present).
make k0

# Build an app with the on-target compiler.
./selfhost/stage2/build-app.sh scribe
./selfhost/stage2/build-app.sh scribe2
./selfhost/stage2/build-app.sh easel
```

## Verified builds

| App | S0 forms | Symbols | Code ends | Result |
| --- | ---: | ---: | --- | --- |
| Scribe | 156 | 130 | `$4F44` | **runs**: boots, edits, redraws |
| Scribe v2 | 196 | 163 | `$5FE6` | boots; glyph drawing still wrong |
| Easel | 190 | 177 | `$6E53` | builds; boot still hits a bad call |
| Abacus | 213 | 217 | `$8402` | build stops above `$8000` |
| Tetris | — | 217 | `$7DAC` | builds; boot issue is pre-existing |

Scribe is the end-to-end reference.  `build-app.sh` produces
`atari/tests/tmp/k0app/scribe/scribe.com`; a headless run boots to

```text
 SCRIBE   D1:NOTES.TXT
LINE 001 COL 001 INS
```

and typing `HI!` followed by RETURN writes `HI!` into the document buffer.
That is the same screen and buffer layout as the host-compiler build.

Scribe v2 builds below its document at `$6500`.  The display list at
`$BE10`, the font at `$BF00`, the 192-line line map at `$C200`, and the
shift tables at `$9500`/`$9600` are all correct at run time.  Its glyph
plotting still produces wrong 5-bit patterns, so the screen text is not
readable yet.

Easel builds below `$7000` and links its data at `$C000`, but its boot
still jumps to a global address.  Abacus lowers to 217 symbols and fits the
symbol and arena limits, but its generated code reaches `$8402`; Abacus
requires code below `$7100`, so it needs a smaller lowering before it can
run.

Tetris still builds to a 23,993-byte file ending at `$7DAC`.  Its current
SHA-256 is
`156ab799f4f1f0b9216bd0492220a9b8c4412b8954d8f92d61c59ad55baa2b4f`.
The K0 Tetris boot hits a call to a helper whose symbol address was never
resolved; the same boot failure occurs with the original checked-in K0
compiler, so this is not an app-lowering regression.  The Tetris build is
still useful as a code-size and self-hosting check.

## What the compiler gained

The loader K0 image now accepts four forms that the apps need:

| Form | Meaning |
| --- | --- |
| `(mread page offset)` | read `page*256+offset` through a patched absolute load |
| `(bitop op a b)` | `op` 0/1/2 selects AND/ORA/EOR; the apps use constants or hoisted temporaries |
| `(sty addr)` | store Y at a literal address, for the DOS CIO status |
| `(ldxa addr)` | load X from a literal address |

`lower-app.py` lowers the host compiler's expanded app forms to S0.  It
keeps procedure locals and expression temporaries in a static byte arena
at `$9900-$9DFF`, so only procedure names, parameters, top-level word
variables, and helpers occupy K0's 224-symbol table.  Strings and vectors
are emitted as separate data segments and linked by `link-data.py`.

## Limits

The compiler's tokenizer still stores at most 255 tokens in one top-level
form.  Large app procedures are split by the lowerer.  A few very large
forms are still over the limit; that is why the Scribe v2, Easel, and
Abacus runtime work above is not complete.  The next lowering step is to
split the condition and loop bodies of those remaining procedures, not to
change the K0 source language.

The loader image and the expected Tetris hash are recorded in
[Building K0](../selfhost/build.md).
