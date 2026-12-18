# Building the example apps with K0

K0, the compiler that runs on the Atari, now builds and runs Scribe, Scribe
v2, Abacus, and Easel. This page records the verified builds, the commands
that reproduce them, the memory maps, and the one remaining limitation.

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
limit. Each app passes its headless runtime test when the test is pointed at
the K0 binary, and all four pass the real keyboard/DOS 2.5 playback test:

| App | S0 forms | Symbols | Code ends | Limit | Result |
| --- | ---: | ---: | --- | --- | --- |
| Scribe | 158 | 131 | `$52F0` | `$6000` | **runs** |
| Scribe v2 | 212 | 171 | `$6556` | `$6600` | **runs** |
| Easel | 224 | 210 | `$7AFF` | `$8000` | **runs** |
| Abacus | 246 | 248 | `$987F` | `$9900` | **runs** |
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

The headless tests inject raw Atari key codes into `CH` and let `CioFiles`
emulate the OS `K:` GETCH translation through the XL/XE KEYDEF tables; they
read back the screen, document buffer, spreadsheet values, and saved files.
`K0APP` skips the host build and uses the K0 binary instead.

The real-hardware path boots the actual K0 `.com` files as `AUTORUN.SYS`
under DOS 2.5 in atari800 with Atari keyboard event playback and verifies the
saved files and clean DOS filesystem:

```sh
make test-real-k0-apps
# PASS: all real-world K0 app scenarios
```

The K0 builds are slower than the host-compiler builds, so the test paces
their keystrokes with longer gaps (25 frames for Scribe v2, 40 for Abacus,
and so on). `make test-real-apps` runs the same scenarios against the host
builds at 10–12-frame human typing spacing.

`build-app.sh` checks every linked binary as well as compiling it:

- the code segment must fit below the app's app-memory limit;
- linked data must stay out of DOS 2.5 memory below `$1CFC` and out of the
  XL/XE OS ROM window at `$C000-$CFFF`;
- no two linked segments may overlap.

## App memory maps

K0 expression temporaries are `$0600-$0601`. The dynamic `screen!` helper's
24-entry row-offset tables live in page 6 at `$0680-$0697` (low bytes) and
`$06A0-$06B7` (high bytes), the same safe page-6 area the Tetris K0 lowerer
uses. `lower-app.py` lowers procedure locals and top-level byte variables into
the static arena starting at `$9900`; K0 procedure parameters use the
`$9C00-$9CFF` reservation. The tables below give the actual per-app use:

| App | Screen or bitmap | Working data | Linked data | Code |
| --- | --- | --- | --- | --- |
| Scribe | screen `$8000-$83BF` | document `$6000-$73FF`, line tables/free stack `$5D80-$5F7F`, display list `$8C00`, arena `$9900-$9A35` | `$9E00-$9F89` (394 B) | `$2000-$52F0` (13,041 B) |
| Scribe v2 | bitmap `$A000-$AFEF` and `$B000-$BE0F` | document `$6600-$8FFF` (168×64), font `$9000-$92FF`, line tables `$9300-$95FF`, shift/row/mask tables `$9600-$98FF` and `$9F00-$9FFF`, line cache/columns `$9E00-$9EBF`, arena `$9900-$9A61`, display list `$BE10-$BED9` | `$1E00-$1FB1` (434 B strings), `$9000-$92FF` (768 B font) | `$2000-$6556` (17,751 B) |
| Easel | bitmap `$A000-$AFEF` and `$B000-$B90F`, text rows `$BA00-$BA9F` | flood stack `$8500-$88FF`, PMG base `$8000` (player 0 `$8400`), display list `$8C00-$8CAF`, arena `$9900-$9ABC` | `$7B00-$7D63` (612 B) | `$2000-$7AFF` (23,296 B) |
| Abacus | screen `$9E00-$A1BF` | display list `$A200-$A21F`, cell text `$A300-$ABFF`, arena `$9900-$9AC4` | `$AC00-$ACFC` (253 B) | `$2000-$987F` (30,848 B) |

Scribe v2's font segment at `$9000-$92FF` doubles as the font source for the
startup copy into the same area. Easel's linked data was moved from `$C000`
(OS ROM on XL/XE) to `$7B00-$7D63`, between its code end and the `$7E00` area
the host build uses for absolute variables.

K0 procedure parameters live at `$9C00-$9CFF`. `lower-app.py` passes only
the parameters a helper actually uses, which keeps Easel's many split helpers
inside that 256-byte area.

## Tetris

Tetris still builds to a 23,993-byte file ending at `$7DAC`. Its current
SHA-256 is
`188bebd62f731807a6a19759ffd0a7e4020c4036e7eb1d72aca45465639e0a07`.

The K0 Tetris build does not boot yet: it reaches a call whose target
becomes `$041D`, then executes an invalid opcode. The same failure occurs
with the checked-in K0 compiler from before the app lowering work, so it is
not a regression in `lower-app.py`. The build remains useful as a code-size
and self-hosting check.

## What the lowerer does

`lower-app.py` lowers the host compiler's expanded app forms to S0. It keeps
procedure locals and expression temporaries in the static byte arena at
`$9900-$9DFF`, so only procedure names, parameters, top-level word variables,
and helpers occupy K0's 224-symbol table. Strings and vectors become separate
data segments linked by `link-data.py`.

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
- Real 130XE hardware verification is deferred; the emulator, DOS 2.5 file
  checks, and real-keyboard playback evidence are the current acceptance path.

The loader image and its self-compile fixpoint are recorded in
[Building K0](../selfhost/build.md).
