# Building the example apps with K0

K0, the compiler that runs on the Atari, now builds and runs Scribe, Scribe
v2, Abacus, and Easel.  This page records the verified builds, the commands
that reproduce them, and the one remaining limitation.

The app build uses the same pipeline as the self-hosted Tetris build:

```text
host compiler front end  ->  lower-app.py  ->  K0  ->  link-data.py
```

`selfhost/stage2/build-app.sh` runs every step for one app and writes the
binary load file to `atari/tests/tmp/k0app/APP/APP.com`.

```sh
# Build the K0 loader once.
make k0

# Build an app with the on-target compiler.
./selfhost/stage2/build-app.sh scribe
./selfhost/stage2/build-app.sh scribe2
./selfhost/stage2/build-app.sh abacus
./selfhost/stage2/build-app.sh easel
```

## Verified builds

Every K0 form in these builds is at most 240 tokens, below K0's 255-token
limit.  Each app also passes its full headless runtime test when the test is
pointed at the K0 binary:

| App | S0 forms | Lowerer names | Code ends | Limit | Result |
| --- | ---: | ---: | --- | --- | --- |
| Scribe | 158 | 131 | `$5292` | `$6000` | **runs** |
| Scribe v2 | 200 | 166 | `$6562` | `$6600` | **runs** |
| Easel | 224 | 210 | `$7AA1` | `$8000` | **runs** |
| Abacus | 246 | 248 | `$9821` | `$9900` | **runs** |
| Tetris | — | — | `$7DAC` | `$8000` | builds; boot still fails at `$041D` |

```sh
K0APP=atari/tests/tmp/k0app/scribe/scribe.com \
    python3 atari/tests/run_scribe_tests.py
K0APP=atari/tests/tmp/k0app/scribe2/scribe2.com \
    python3 atari/tests/run_scribe2_tests.py
K0APP=atari/tests/tmp/k0app/abacus/abacus.com \
    python3 atari/tests/run_abacus_tests.py
K0APP=atari/tests/tmp/k0app/easel/easel.com \
    python3 atari/tests/run_easel_tests.py
```

The tests inject keys through `CH`/`ATACHR` and read back the screen,
document buffer, spreadsheet values, and saved files.  `K0APP` skips the
host build and uses the K0 binary instead.

## App memory maps

The K0 builds place their working data above the lowerer's static arena
(`$9900-$9DFF`) and below the K0 parameter area where possible:

| App | Screen or bitmap | Working data | Linked data |
| --- | --- | --- | --- |
| Scribe | `$8000` | `$6000-$94FF` | `$9E00` |
| Scribe v2 | `$A000-$BE0F` | document `$6600-$95FF`, tables `$9600-$9FFF` | `$1E00`, font `$BF00` |
| Easel | `$A000-$B90F` bitmap, `$BA00` text | flood stack `$8500-$88FF` | `$C000` |
| Abacus | screen `$9E00-$A1BF` | display list `$A200`, cells `$A300-$ABFF` | `$AC00` |

K0 procedure parameters live at `$9C00-$9CFF`.  `lower-app.py` passes only
the parameters a helper actually uses, which keeps Easel's many split
helpers inside that 256-byte area.

## Tetris

Tetris still builds to a 23,993-byte file ending at `$7DAC`.  Its current
SHA-256 is
`188bebd62f731807a6a19759ffd0a7e4020c4036e7eb1d72aca45465639e0a07`.

The K0 Tetris build does not boot yet: it reaches a call whose target
becomes `$041D`, then executes an invalid opcode.  The same failure occurs
with the checked-in K0 compiler from before the app lowering work, so it is
not a regression in `lower-app.py`.  The build remains useful as a code-size
and self-hosting check.

## What the lowerer does

`lower-app.py` lowers the host compiler's expanded app forms to S0.  It
keeps procedure locals and expression temporaries in the static byte arena
at `$9900-$9DFF`, so only procedure names, parameters, top-level word
variables, and helpers occupy K0's 224-symbol table.  Strings and vectors
become separate data segments linked by `link-data.py`.

Large procedures are split recursively:

- a large `if` branch or `while` body becomes a helper call;
- a `while` test that needs emitted statements is rewritten as a
  continuation flag so the test runs on every iteration;
- large conditions are spilled into byte temporaries;
- helpers receive only the parameters they reference;
- early `return`s share the procedure's result-flag slots, and every helper
  call propagates them to the original function.

The net effect is that every app procedure, including its generated helpers,
stays below K0's token limit without changing the source programs into
assembly-like code.

## Remaining work

- Tetris boot (`$041D`) is still unresolved.
- Real 130XE hardware verification is deferred; the emulator and DOS 2.5
  evidence above is the current acceptance path.

The loader image and its self-compile fixpoint are recorded in
[Building K0](../selfhost/build.md).
