# K0 status

> Archived layer-by-layer development log (Stages 0-8). For the current
> state see [`STATUS.md`](STATUS.md); for orientation see
> [`README.md`](README.md). Entries below are historical and may describe
> superseded sizes and shapes.

Stage 0 (`selfhost/stage0/S0BAS.LST`) now implements the S0 subset documented
in `S0.md`:

- tokenizer, symbol table, two-pass codegen, XEX writer
- `define`, `defun`, parameters, calls
- `set!`, `if`, `while`, `begin`
- `+ - 1+ 1- < > = and or not band bor bxor shl shr`
- `peek`, `poke`, `aset!`, `abyte`, `screen!` (read/write), `jsr`
- globals `$0400-$05FF`, expression temp `$0600`, parameter slots
  `$0700-$07FF`, code `$2000-$7FFF`

Evidence:

```text
python3 selfhost/native/tests/run-cio-probe.py
cio-probe: first source byte = $3B (expect $3B)
```


```text
python3 selfhost/native/tests/run-s0-tests.py
ok   beginproc
ok   core
ok   forward
ok   hello
ok   memory
ok   procs
ok   screen
s0-tests: 7/7 passed
```

Open items, in order:

1. Confirm Stage 0 under DOS 2.5. The code buffer and hash tables are
   now BASIC strings; free memory is 8,620 bytes without DOS, which
   should leave roughly 3 KB after DOS. Remaining ideas if needed:
   fewer symbols, name pools, compact listing lines.
2. Write K0 in S0 (`selfhost/native/stage0.s0`): reader, symbol table, codegen,
   XEX writer, driver. K0 must stay under 24 KB of generated code.
3. Bootstrap K0 with the BASIC compiler and verify K0-compiles-K0
   byte identity.
4. Add the DOS/hardware run.


## K0 minimal milestone

K0 now has its own CIO reader, integer parser, poke emitter and XEX writer.
Built by the BASIC compiler, it compiles `hello.s0`:

```text
python3 selfhost/native/build-stage0.py
K0BASIC.XEX: 2376 bytes
k0: hello XEX sets $0600 = 7 (expect 7)
```

The next step is the full S0 front end in K0 (keywords, symbols, two passes,
procedures, control flow), then K0 compiling `stage0.s0` itself.


## M2: tokenizer, symbols, expressions, define/set!/poke

`selfhost/native/history/k0m2.s0` replaces the fixed poke parser with:

- a token scanner (keywords, integers, symbols, comments),
- a 128-entry column-major symbol table (global addresses),
- expression codegen for `+ - 1+ 1- < > = and or not`,
- branch fixups, `define`, `set!`, `poke`.

Stage 0 was extended to multi-line forms, 160 symbols, 48 labels, and a
nested-`abyte` base stack.

```text
python3 selfhost/native/tests/run-s0-tests.py
s0-tests: 8/8 passed

K0M2.XEX: 9349 bytes
m2-core.s0 -> pokes $0900..$0909 = [8,6,9,7,1,0,1,1,1,1]
```

Next: `if`/`while`/`begin`, then `defun`/parameters/calls with the
two-pass procedure layout.


## M3a: control flow

K0M2 now tokenizes and compiles `if`, `while`, `begin`, with relative
branches plus 16-bit `JMP` fixups. Stage 0 is at 192 symbols; S0 8/8.

```text
K0M3.XEX: 11921 bytes
m3-test.s0 -> $0900 = 12   (if 7, while to 10, begin +2)
```

Next: `defun`/parameters/calls and the two-pass procedure layout.


## M3b: procedures, two-pass layout, self-compile

`selfhost/native/compiler.s0` is the current K0.  It adds:

- `defun`, parameters (static per-procedure slots), calls, forward calls,
  entry JMP + zero loop + `RTS`,
- two passes with pass-1 procedure addresses checked in pass 2,
- multi-line forms (paren-balanced accumulation across input lines),
- `aset!`, `abyte`, `jsr`, `ldx`,
- keyword matchers for `aset! abyte jsr ldx`,
- nested `if/else` dispatch for `genop1/genop2/st1/st2/misc` so nested
  compiles cannot retrigger an outer keyword branch.

Stage 0 is at 224 symbols.  K0M4 built by Stage 0 is 16,517 bytes and
222 symbols.

Evidence:

```text
python3 selfhost/native/tests/run-s0-tests.py
s0-tests: 8/8 passed

python3 selfhost/native/tests/run-m4-tests.py atari/tests/tmp/k4/K0M4.XEX
m4-tests: 23/23 passed

python3 selfhost/native/self-compile.py ...
OK: atari/tests/tmp/self/OUT.XEX 16550 bytes, steps 74000000
```

The self-compiled image (`K0SELF.XEX`, 15,682 bytes) now reads source
input, but still fails.  Instrumenting each form (windowed to 255 forms
because `lg` is a byte) showed that pass-1 and pass-2 form sizes match;
the earlier "drift" was the window wrapping and overwriting the first
entries.  Two real bugs were fixed while chasing it:

- `genab` used `tal/tah`, the same scratch as `setf`/`pokef` targets, so
  `(set! ch (abyte 2048 0))` stored into `$0800` (the CIO byte buffer)
  instead of `ch`.  `genab` now uses `ml/mh`.
- `if1b`/`if2b` consulted the global `he`, which nested `if`s overwrite;
  they now read the saved `HE[ip]`.

That else-join bug is fixed.  The cause was the global `st` flag:
nested `statf` calls clear it, so the outer `statf` fell through to
`genexp` and consumed the else's `(begin` header.  `statf` now decides
expression-vs-statement from `sop` before dispatching and no longer uses
`st3`.  `m4-elsebegin.s0` now returns 9 and the suite is 26/26.

### Self-host fixpoint reached

`K0SELF` (the compiler built by K0M4) now passes the same 26/26 suite.
Self-compiling with K0SELF produces a byte-identical compiler:

```text
-rw-r--r--  16550  atari/tests/tmp/self/K0SELF.XEX
-rw-r--r--  16550  atari/tests/tmp/self2/OUT.XEX
042d585f2dff692d49843289bbe1e6146d41e59c8b69b63a99285599723e5da7  both
cmp ... IDENTICAL
```

The last bug was nested `abyte`: `fin3` uses
`(abyte 6640 (abyte 6544 j))`; the inner `genab` clobbered the outer
base scratch, so the lookup read FT (`$1990`) instead of LP (`$19F0`).
`genab` now saves bases on a depth stack (`gbd`, `$1BC0`/`$1BD0`).

Next stages: Tetris lowering through K0, DOS 2.5 verification, and the
Stage 2b generality overlays.


Key fixes found on the way to the self-compile:

- `symadd2` stored name columns 4-7 at the wrong offsets (>4-char names),
- keyword dispatch checked only token values, so symbols with ids 2/3/etc.
  were compiled as `set!`/`poke`,
- `beginf`/`wh2` shared the `go` flag, so nested control stopped the outer
  loop,
- `defun` code was flushed before fixups were applied,
- `genexp` chained independent `if`s on a moving `tp`,
- `and`/`or`/`not` labels were stored in `nlab`/`bn` and clobbered by
  nested expressions (now a small label stack at `$1BA8`),
- `misc` ran after a nested `begin`, recompiling the inner keyword,
- `if` with an else sent the false path to the then label,
- `br` never stored fixup kind 1, so branches were patched as absolute
  16-bit addresses (the direct cause of the first broken K0SELF).

Next: finish the self-built compiler (store after `if` in `begin`, then
byte-identical second generation), then Tetris lowering and DOS 2.5.


## Tetris lowering, first pass

`selfhost/native/lowerers/lower-to-s0.py` consumes the host-expanded
`selfhost/tetris-native.scm` and performs the source-level rewrites that
need no new K0 primitives: `define` shorthand/multi-body -> `defun` +
`begin`, `call` -> direct call, `when/unless/cond` -> `if`,
`let/let*` -> `set!` globals, `zero?/<=/>=/eq?`, literal `peek` ->
`abyte`, `label`, and large no-return functions split into helpers.

Measured on the current game:

```text
native input: 154 top-level forms, 183 unique symbols,
              6 definitions >160 tokens
first lowering: 181 forms, 230 generated symbols,
                9 forms still >150 tokens
needs K0 support: define-abs 51, band 25, mem-write 44,
                  return 72, return-t 12, bor 1,
                  only u0076 uses word ops (set-word!/w+/wshl/wbytes/wlow/whigh)
```

So the remaining work is concrete:

1. return-aware splitting for `u0073`/`u0013` (and a few 150-250 token
   functions); the no-return splitter already handles five of the six
   original large definitions,
2. K0 primitives `define-abs`, `band/bor`, `mem-write`, `return`,
   `return-t`, and a `u0076` word-op lowering (or word pairs),
3. keep generated symbols <=224 or expand the name table within the
   8 KB table budget.


## Tetris lowering and the code-buffer limit

K0 now also provides `mw` (dynamic page/offset write), `ret`, and `rt`
(tail `JMP`), and its token arrays hold 512 tokens at
`$7000/$7200/$7400`.  Tests are 29/29 and the self-host fixpoint is
17,320 bytes (sha256 `a5993643...`).

`lower-to-s0.py` now implements the real mechanical lowering:

- `define-abs` is an ordinary definition (initial value, not address),
- `when/cond/let` expansion, local-define alpha-renaming,
- `band/bor/*/quotient/modulo` through `divu/modu/mulu`,
- literal `peek`, `mw/ret/rt` spelling,
- three expression-position `if`s rewritten to arithmetic,
- deep/if-chain splitting to <=242 tokens,
- `u0076` rewritten from word ops to row tables + byte math.

Result: 225 forms, 218 symbols, max 242 tokens.  K0SELF compiles it to
`TETRIS.XEX` (11,943 bytes).  That XEX crashes at startup because K0's
code buffer is only 256 bytes: a guard `(if (> cp 250) (ec 20))` in
`emit` trips at source offset 1095 while compiling Tetris.  Token-based
splitting is insufficient because a 242-token function can still emit
several hundred bytes.

Next: enlarge the code buffer (paged 9/10-bit `cp` or 16-bit `cp`) and
the fixup/label arrays, or split by estimated emitted bytes and compress
the large font/data initializer.  Then rerun the game probes.

## Stage 2a reached: Tetris builds and game probes pass

K0's code buffer is now four 256-byte pages at `$7600-$79FF` with a
16-bit `cp`/`cph`, 16-bit fixup and label positions, and 64-entry
fixup/label tables.  Conditional branches are long (`Bxx +3; JMP`) so
branch reach no longer limits form size; the small expression branches
(`=`, `not`, `and`/`or` tails, `while` exit) use the short `brs` path.
Literal `aset!`/`abyte` now emit absolute addressing, collapsing the
font initializer from ~14 to 5 generated bytes per byte.

K0 fixes found by the Tetris compile and startup:

- `misw` emitted an extra `00` after `STA ($F0),Y`, a hidden `BRK`
  after every `mw`.  The old `m4-memwrite` test masked it by poking 0
  immediately after; `m4-memwrite2.s0` now checks continued execution.
- the literal `genab` path reused `abl/abh`, which the dynamic `aset!`
  path keeps live across `genexp`; it now uses the tokenizer-only
  `ml/mh` scratch.
- `lower-to-s0.py` kept only the first body form of a multi-form
  `while`, dropping increments and most loop bodies.  It now wraps the
  whole body in `begin`.
- general expression-position `if`s lower through one shared
  `(eif c a b)` helper; the lowered game has no expression `if`s left.

Evidence (current images):

```text
python3 selfhost/native/tests/run-m4-tests.py atari/tests/tmp/k4/K0M4_STAGE2.XEX
m4-tests: 34/34 passed

K0M4_STAGE2.XEX (Stage 0 build): 18,719 bytes
K0SELF.XEX (K0-built):       18,044 bytes (stack-staged calls)
sha256 d89720a5957b9b844ae2e618a7824da8af2aef7a04b4b6df7fb13b199419e264
K0SELF recompiles compiler.s0 byte-identically (cmp IDENTICAL)
```

Tetris lowering: 229 forms, 222 symbols, max 242 tokens.  Build:

```text
./selfhost/native/build-tetris.sh
OK: .../build/OUT.XEX 22587 bytes, steps 100000000
TETRIS.XEX 23993 bytes, segment $2000-$7DAC
PASS: code fits below $8000
```

K0-built native probes (head of `tetris-native.scm` + probe main,
lowered and compiled by K0SELF):

```text
bounds:     POKEY [0, 1, 0, 1, 1, 0]  == expected [0, 1, 0, 1, 1, 0]
clear-two: POKEY [30, 2, 0, 0, 0]     == expected [30, 2, 0, 0, 0]
```

The full `TETRIS.XEX` renders the title screen in the CPU emulator:
`$8000` contains the frame and TETRIS wordmark block codes.  The next
work is the remaining `make test-emulator` probes against the K0 image,
DOS 2.5 boot verification, and the Stage 2b generality layers.


## Real Atari OS CIO (DOS prerequisite)

K0 used `ldx 1`/`ldx 2` before CIOV.  Real CIOV wants X to be the IOCB
**byte offset** (16 for IOCB1, 32 for IOCB2), not the channel number.
The Python harness had hidden this by computing `$0340 + 16*X`.  K0 now
uses `ldx 16`/`ldx 32`, and both `runk0lib.py` and `run-k0.py` compute
`$0340 + X` like the OS.

Evidence under atari800's real OS (no Python CIO hook):

```text
Stage-0 CIO probe, H1:IN.S0:
  OPEN status 1, GET status 1, first byte 40

K0SELF with H1: filenames, atari800 -xl -nobasic -H1 ... -hreadwrite:
  TMP.S0 22 bytes, OUT.XEX 34 bytes, marker 42
  target: LDA #7; STA $0900; RTS, so $0900 = 7
```

This is the DOS 2.5 prerequisite: K0 now talks to the real OS CIO
handler table.  The remaining DOS step is putting the files on a DOS 2.5
ATR and booting it.

## General lowering and probe harness

`lower-to-s0.py` now:

- preserves all `while` body forms (the old splitter kept only the first,
  dropping loop increments),
- lowers expression `if`s through one shared `eif(c,a,b)` helper,
- lowers `neq?`,
- detects the word-op writer by its body instead of the hard-coded name
  `u0076` (host renaming can change that name),
- registers helper dependencies for `band`/`bor` and the arithmetic
  expression-if rewrites, so pruned probes still emit `divu/modu/mulu`.

`run-k0-game-probes.py` builds each `run_game_tests.py` case through the
host expander, `make-native.py` (which prunes to the probe's reachable
procedures), the K0 lowering, K0SELF, and atari800 POKEY capture.
Music probes are skipped because `make-native.py` deliberately NOPs the
native music engine; `title-prompts` is covered by `title-layout` and
`hud-labels` for its non-music checks.

## Full K0 game-probe parity

`run-k0-game-probes.py` (host expander -> make-native pruning -> K0
lowering -> K0SELF -> atari800 POKEY) passes all 27 non-music probes:

```text
bounds clear-two gravity-curve gravity-frames level-up soft-drop-hold
hard-drop hard-drop-after-move keyboard-map ghost-state hold-state
well-mask next-preview pause-state bag-permutation rotation-kicks
edge-reach shape-sanity hud-labels board-layout block-bevel ghost-landing
lock-bevel counter-saturate title-layout hard-drop-clean lock-slide
k0-game-probes: 27/27 passed
```

Music probes (`music-state`, `tone-sfx`, and the music-state assertions
in `title-prompts`) are outside the native image because
`make-native.py` deliberately NOPs the music engine; title layout and
HUD text are covered by `title-layout`, `hud-labels`, and `board-layout`.

## DOS 2.5 verified

DOS 2.5 owns `$0800-$1FFF`.  K0's resident tables now live above `$2000`:

```text
symbol names      $A000-$A6FF (8 columns x 224)
KI/AD/IC/PB       $A700-$AC3F
HDR/fixups/labels $AC40-$ADCF
SEQ               $ADD0-$AE2F
if/while stacks   $AE40-$AF3F (48-byte arrays)
param/call stacks $AF00-$AFA0
line buffer       $B000-$B0C7
filenames         $B0D0-$B0FA (explicit EOLs)
token name        $B100-$B107
CIO byte          $B110
XEX buffer        $B200-$B27F
param slots       $B300-$B3FF (high byte $B3)
tokens            $7000-$75FF
code buffer       $7600-$79FF
```

The Stage-0-built K0 is 18,725 bytes; K0SELF is 18,031 bytes
(sha256 `d89720a5957b9b844ae2e618a7824da8af2aef7a04b4b6df7fb13b199419e264`),
32/32 tests, byte-identical self-host.

Booting `selfhost/dos25.atr` with K0SELF as `AUTORUN.SYS` and
`IN.S0` on the disk now works:

```text
DOS 2.5 boot -> marker 42
atr ls: out.xex 34 bytes (load 2000-2015), tmp.s0 22 bytes
target: LDA #7; STA $0900; RTS  ->  $0900 = 7
```

The earlier failure was not just the table overlap: `set!` tokens were
split because the address relocation lengthened some source lines past
the 200-character reader limit.  The K0 source is now wrapped at 200
columns.


## Stage 2b layer 1 (cond/case/when/unless, begin, and/or)

The current lowering front end covers all layer-1 surface forms:
`cond`, `when`, `unless`, `case` (single/multi datum plus `else`),
multi-form bodies wrapped in `begin`, and `and`/`or`.

```text
python3 selfhost/native/tests/run-stage2b-layer1.py
layer1 probe 623 bytes, $0900..$0903 = [20, 7, 9, 1]
PASS: cond/when/unless/case + multi-form begin + and/or
```

Regression: K0SELF still self-hosts byte-identically (18,031 bytes,
sha256 `5b53e0b4...`); the Tetris lowering is unchanged (229 forms,
222 symbols) and the core probes pass.

The banked <=8 KB overlay packaging is still open.  A resident IOCB3
loader prototype for a `$8000` module was attempted but exceeded
Stage 0's 224-symbol/256-byte per-function limits and broke startup, so
it was reverted.  The next step is the true overlay module/trampoline
with a host-built expander.


## Stage 2b layer 2 (let*/letrec/named let/internal define)

The lowering front end now handles `let*`, `letrec`, named `let`,
and internal `define` (the latter alpha-renamed by the existing
hoist pass).  Named `let` becomes a top-level helper with the loop
variables as parameters; `letrec` zero-initializes all names before
the initializers.

K0 call arguments are now staged on the 6502 stack and popped into the
callee's parameter slots in reverse.  This fixes recursive multi-argument
calls, which previously overwrote the caller's parameters left-to-right.
The new `m4-retargs.s0` fixture (`sum 5 0 = 15`) covers it.

## Capacity: byte-estimated splitting

Stack staging made one large Tetris data initializer exceed K0's 1 KB
code buffer.  `lower-to-s0.py` now estimates emitted bytes (including
5 bytes per staged argument) and splits only forms above an 800-byte
budget, keeping the first chunk in the original symbol and adding one
helper per additional chunk.  The regenerated Tetris uses 224 forms and
217 symbols; TETRIS.XEX is 23,993 bytes and still fits below `$8000`.

Evidence:

```text
python3 selfhost/native/tests/run-stage2b-layer2.py
layer2 probe 479 bytes, $0900..$0903 = [5, 5, 10, 7]
PASS: let* + letrec + named let + internal define

34/34 K0 tests
K0SELF 18,044 bytes, cmp IDENTICAL
sha256 d89720a5957b9b844ae2e618a7824da8af2aef7a04b4b6df7fb13b199419e264
fresh TETRIS.XEX 23,993 bytes, segment $2000-$7DAC
full 27/27 game probes rerun with the stack-staged compiler (selfstage1):
bounds [0,1,0,1,1,0], clear-two [30,2,0,0,0], gravity-curve
[30,28,26,20,12,10,1,30], next-preview [0,6,1], lock-slide
[3,0,4,0,7,0,0,1], and the other 22 cases.
```


## Full TETRIS.XEX under DOS 2.5

A DOS 2.5 ATR containing the stack-staged K0SELF as `AUTORUN.SYS` and
the full 30,615-byte lowered Tetris source as `IN.S0` compiles the game
under emulated DOS 2.5:

```text
DOS 2.5 marker 42
D1:OUT.XEX 23,993 bytes (load $2000-$7DAC)
sha256 e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
cmp with host TETRIS.XEX: IDENTICAL
```

The nonessential DOS utilities were removed from the ATR to make room;
the compiler deletes `AUTORUN.SYS` after loading, freeing space for
`TMP.S0`/`OUT.XEX`.  `selfhost/native/tests/run-dos25-tetris.sh` reproduces the
run.

Real 130XE hardware boot/photo remains unverified: no physical machine
is available in this environment; deferred by user decision
(2026-12-09) — emulator validation is accepted for now.  The emulated
DOS 2.5 path is byte-identical to the host build.


## Stage 2b layer 1: real `$8000` overlay

K0 now loads `D1:LAYER1.BIN` into `$8000` at startup and calls it before
each form.  The four-byte trampoline lives at `$B500` because K0 clears
globals at `$0400-$05FF`; the loader patches the trampoline's operand.
The overlay receives the token count at `$B401` and rewrites the token
pages `$7000/$7200/$7400`.

`expander.scm` is host-compiled at origin `$8000` with
`build-game -l 40960 -o 32768`; `build-expander.py` extracts
`expander.bin`.  It is 8,023 bytes and implements `when`, `unless`,
`cond`, and `case` (multi-form bodies, nesting, complex `case` keys,
and `cond` without `else`).  Scratch tokens use `$B600-$B8FF`.

```text
python3 selfhost/native/build-expander.py
expander.bin 8023 bytes (origin $8000, limit $A000)

python3 selfhost/native/tests/run-stage2b-layer1-overlay.py
layer1 overlay probe 504 bytes, $0900 = 42 (want 42)
PASS: when/unless/cond/case + multi-form body + nesting through $8000

K0M4_LOADER.XEX 18,640 bytes
self-host cmp: IDENTICAL
sha256 d4e7c3c91122c2cd3529561fb359bbd4b87a40093e63b25cab5527c9f37a008a
m4-tests: 34/34 passed
TETRIS.XEX 23,993 bytes, segment $2000-$7DAC
sha256 e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
cmp with host TETRIS.XEX: IDENTICAL
DOS 2.5 compile: same TETRIS.XEX byte-identical
```

Stage 0 remains minimal by design: it builds the 18,044-byte base K0,
which then builds the 18,640-byte loader K0.  Stage 0 is not expected
to build the overlay image or Tetris.

## Host compiler: macro bodies and local word assignments

The host compiler now preserves `define-macro` bodies from target
rewrites (`expand-empty-quotes`, `expand-cases-early`,
`lower-target-primitives`, `expand-let-stars`, `inline-local-defines`).
Macro transformers are host code evaluated by `platform-eval`; lowering
them turned `'()` into `0` and `let` into `let-word`, which broke the
`song` and `display-list` macros.  Local `set-word!` bindings are no
longer collected as inferred globals, so byte `set!` sites inside
normal procedures are not rewritten.

Evidence:

```text
cd atari && make test
semantic: 52 passed, 0 failed

cd atari && make test-emulator
game: 30 passed, 0 failed
hardware: 28 passed, 0 failed
host TETRIS build: 20,129 bytes, zero page 73/75
```


## Final-stage showcase: screen

`selfhost/native/tests/showcase/screen.s0` is a second program built by K0SELF +
the `$8000` overlay.  It uses a `while` loop and a multi-token `when`
condition to draw a border and `SCHEME` on screen.

```text
python3 selfhost/native/tests/run-showcase-screen.py
showcase 263 bytes
row0 [1, 3, ..., 3, 1]
row4 [1, 3, ..., 3, 1]
row2 [19, 3, 8, 5, 13, 5]
PASS: K0SELF + $8000 overlay drew border and SCHEME
```

The showcase also exposed a defun-layout bug: a top-level `define`
before later `defun`s started the body early, so control fell through
procedure code.  K0 now emits a jump over each defun compiled after
the body start and records the procedure entry after that jump
(`cll+cp`).  Regression `m4-defskip.s0` checks a `define` before a
`while`-bearing `a` followed by `b`; the suite is now 34/34.  Tetris
grows to 23,993 bytes (`$2000-$7DAC`) but still fits and passes 27/27.

## Stage 2b layer 2: real `$8000` lowering

The layer-1 overlay now also lowers layer-2 surface forms:

- `let*` and `letrec` become a `begin` of `set!` forms.  `letrec`
  zero-initializes every binding first.
- Internal `define` becomes `set!`.
- Named `let` of the standard shape
  `(let loop (bindings) (if test (loop args) base))` becomes a
  `begin` of initial `set!` forms, a `while` with reverse-order
  binding updates, and `base`.

Evidence:

```text
python3 selfhost/native/tests/run-stage2b-layer2-overlay.py
layer2 overlay probe 223 bytes, $0900..$0903 = [5, 5, 10, 7] (want [5, 5, 10, 7])
PASS: let* + letrec + named let + internal define through $8000

K0M4_LOADER.XEX 18,640 bytes; self-host cmp IDENTICAL
TETRIS.XEX 23,993 bytes; cmp with host build IDENTICAL
K0 tests 34/34; game probes 27/27
```

Limitations of this first layer-2 lowering: bindings are globals, not
lexical locals (closures are layer 3), and named `let` supports the
tail-recursive `if`/base shape with updates applied in reverse binding
order.  The combined layer-1/2 overlay is 8,023 bytes, under 8 KB.

## Layer 3a: first-class named procedures / funcall

The overlay now handles `funcall` on named procedures with zero
arguments.  It uses each procedure's symbol id as its function value:

- `(funcall proc)` where `proc` is a procedure symbol becomes `(proc)`.
- `(funcall v)` where `v` is a variable expands to a static dispatch
  chain over all known procedures, comparing `v` with each symbol id.

Evidence:

```text
python3 selfhost/native/tests/run-stage3-funcall-overlay.py
layer3a funcall probe 153 bytes, $0900..$0901 = [7, 9] (want [7, 9])
PASS: dynamic named-procedure funcall through the overlay

K0M4_LOADER.XEX 18,640 bytes; self-host cmp IDENTICAL
sha256 beb735ad7d75f6ffa0e055712a4fb3c526328c3180d2b3984e820e160ffc7e99
K0 tests 34/34; TETRIS.XEX 23,993 bytes cmp IDENTICAL
layer1 probe 42; layer2 probe [5,5,10,7]
```

This is deliberately a first slice: no `lambda`, no captures, no
arguments, and no dynamic closure allocation yet.  The combined
layer-1/2/3a overlay is 8,023 bytes.  Lambda lifting and the closure
table/runtime are the next step.

## Layer 3b: named lambda slice

The overlay also rewrites a top-level `(define name (lambda (params)
body...))` into `(defun name (params) body...)`, and a direct
`(funcall name arg...)` into `(name arg...)`.  This adds lambda syntax
and argument-carrying direct calls without a closure table yet.

```text
python3 selfhost/native/tests/run-stage3b-lambda-overlay.py
layer3b lambda probe 89 bytes, $0900 = 7 (want 7)
PASS: (define f (lambda ...)) + (funcall f arg) through the overlay
```

Still missing for full layer 3: anonymous lambdas in arbitrary
expression positions, lexical captures, argument-carrying dynamic
`funcall`, and the `$0B00` closure table/runtime.  The combined
overlay is 8,023 bytes.

## Layer 3c: dynamic funcall with arguments

The dispatch-chain branch now copies the argument tokens into every
candidate call, so a variable holding a procedure ID can call a named
procedure with arguments.

```text
python3 selfhost/native/tests/run-stage3c-funcall-args-overlay.py
layer3c funcall-args probe 188 bytes, $0900 = 7 (want 7)
PASS: dynamic funcall with arguments through the overlay
```

Caveat: argument expressions are re-evaluated in each candidate branch
until the matching procedure is found.  This is acceptable for the
probe (constants) but full layer 3 must evaluate arguments once, add
lexical captures, and use the `$0B00` closure table.  The combined
overlay is 8,023 bytes.

## Layer 3d: validated $0B00 closure ABI runtime

A hand-written closure entry/runtime probe now proves the ABI K0 must
emit: entry at `$0B00` holds code address, PB base, arity, and capture
count; a dispatcher copies the argument into the callee's PB slot,
loads the code address, and indirect-JMPs to it.

```text
python3 selfhost/native/tests/run-stage3d-closure-abi.py
layer3d closure ABI probe 269 bytes
entry $0B00 = [0, 27, 0, 1, 0], $0900 = 7 (want 7)
PASS: $0B00 code/PB/arity + argument dispatch + return
```

This validates the runtime side.  K0 still needs to emit the entries,
lift anonymous lambdas, copy/write back captures, and evaluate dynamic
arguments once at each funcall site.

## Layer 3g: compiler-generated closure entries + capture writeback

The overlay now expands `(closure proc arity capture...)` into a
`$0B00` entry containing the procedure code address, PB base, closure
arity, capture count, and capture values.  A one-argument/one-capture
dispatcher copies the argument and capture into the callee's PB slots,
calls the procedure, and writes the capture back.

```text
python3 selfhost/native/tests/run-stage3g-closure-generated.py
layer3g closure-generated probe 646 bytes
entry $0B00 = [3,32,0,1,1,7], $0900..$0902 = [8,9,7]
PASS: compiler-generated $0B00 entry + argument + capture writeback
```

The procedure is still named explicitly and the dispatcher is
specialized to one argument/one capture.  Anonymous-lambda lifting,
multi-capture dispatchers, and dynamic argument blocks remain.

## Layer 3h: nested closures with captures

The overlay now supports explicit closure ids, so nested closures no
longer overwrite each other.  This probe creates an outer closure,
calls it to create an inner closure capturing `n=5`, then calls the
inner closure with 3:

```text
python3 selfhost/native/tests/run-stage3h-nested-closure.py
layer3h nested-closure probe 678 bytes
entry0 [3,32,0,1,0], entry1 [37,32,1,1,1,5], $0900 = 8
PASS: nested closure capture/dispatch through generated $0B00 entries
```

The closure source form is explicit `(closure id proc arity capture...)`
and the dispatcher is specialized to one argument/one capture.
Anonymous `lambda` lifting and general argument/capture blocks remain.
The combined overlay is 8,023 bytes, under 8,192.

## Layer 3i: anonymous lambda lifting

`lift-closures.py` mechanically lifts anonymous lambdas into hidden
defuns and explicit `(closure id proc arity captures...)` entries.  A
nested make-adder probe now runs with real lambda syntax:

```text
python3 selfhost/native/tests/run-stage3i-lambda-syntax.py
layer3i lambda-syntax probe 691 bytes, $0900 = 8 (want 8)
PASS: anonymous lambda + nested capture through K0 closures
```

The generated S0 uses hidden `defun`s, compiler-generated `$0B00`
entries, and the one-argument/one-capture dispatcher.  The lifter is
mechanical; general multi-argument/multi-capture dispatch and full
generalization remain.  The overlay stays at 8,023 bytes.

## Layer 3j: multi-argument/multi-capture dispatch

The generated dispatcher now loops over the entry arity and capture
count instead of copying exactly one argument/capture.  The lifter
emits `call1..call4` helpers so dynamic arguments are evaluated once
into the `$0AE0` block.

```text
python3 selfhost/native/tests/run-stage3j-multi-closure.py
layer3j multi-closure probe 1054 bytes
entry0 [3,32,0,2,2,5,10,0], entry1 [43,32,4,2,0,0], $0900 = 18
PASS: two args + two captures through generated $0B00 entries
```

Probe: `((make-adder2 5 10) 1 2) = 18`, with captures 5 and 10.
Lambda lifting is still the mechanical `lift-closures.py`; moving it
into K0 and layers 4-8 remain.

## Layer 4a: explicit 16-bit word arithmetic/compare

K0-compiled S0 now has a word runtime probe using explicit byte pairs
for low/high halves.  It computes 0x1234 + 0x0BCD = 0x1E01 and compares
the operands.

```text
python3 selfhost/native/tests/run-stage4-word.py
layer4 word probe 449 bytes
$0900..$0902 = [1, 30, 1]
PASS: 16-bit word add/compare in K0-compiled S0
```

This validates the word arithmetic/compare runtime.  The source-level
`define-word`/`return-word` forms and word-typed locals are still to be
lowered; the overlay remains at 8,023 bytes.

## Layer 4b: define-word / return-word lowering

`lower-words.py` lowers `define-word` with word-typed parameters,
`w+` arithmetic, and `return-word`.  Low byte returns in A; high byte
returns in global `wrh`.

```text
python3 selfhost/native/tests/run-stage4b-word-define.py
layer4b define-word probe 210 bytes
$0900..$0901 = [1, 30]
PASS: word params + w+ + return-word through K0
```

Probe: 0x1234 + 0x0BCD = 0x1E01.  Word-typed locals/let-word and the
full word library remain.

## Layer 4c: word-typed let-word locals

`lower-words.py` now lowers `let-word` bindings to fresh word low/high
pairs and environments.  The long generated form is split across
multiple balanced source lines to stay under K0's 200-character limit.

```text
python3 selfhost/native/tests/run-stage4c-word-local.py
layer4c word-local probe 309 bytes
$0900..$0901 = [2, 30] (want [2, 30])
PASS: word-typed let-word locals through K0
```

Probe: ((0x1234 + 0x0BCD) + 1) = 0x1E02.  The full word library and
K0-native lifting remain.

## Layer 4d: word calls, subtraction, comparisons

`lower-words.py` now supports word calls, `w-`, `w<`, `w>`, and `w=`,
with word results returned as low/high pairs.  The probe nests calls
and `let-word` bindings.

```text
python3 selfhost/native/tests/run-stage4d-word-calls.py
layer4d word-calls probe 440 bytes
$0900..$0903 = [0, 30, 1, 30]
PASS: word calls, subtraction, comparison, let-word through K0
```

Two evaluations of `(wtest a b)` produce 0x1E00 and 0x1E01 as expected.


## Layer 4d: word calls, subtraction, comparisons

`lower-words.py` now supports word calls, `w-`, `w<`, `w>`, and `w=`,
with word results returned as low/high pairs.  The probe nests calls
and `let-word` bindings.

```text
python3 selfhost/native/tests/run-stage4d-word-calls.py
layer4d word-calls probe 749 bytes
$0900..$0903 = [0, 30, 1, 30]
PASS: word calls, subtraction, comparison, let-word through K0
```

Two evaluations of `(wtest a b)` produce 0x1E00 and 0x1E01 as expected.

## Layer 4e: word multiply and shifts

`lower-words.py` now supports `w*`, `wshl`, and `wshr` using only
K0-supported add/subtract/compare loops (K0 has no expression-level
`band`/`shl`/`shr`).  The probe multiplies, shifts left, then right.

```text
python3 selfhost/native/tests/run-stage4e-word-mul.py
layer4e word-mul probe 934 bytes
$0900..$0901 = [104, 36]
PASS: w* + wshl + wshr through K0 word lowering
```

0x1234 * 2 = 0x2468, shift left = 0x48D0, shift right = 0x2468.

## Layer 4f: word division/modulo

`lower-words.py` now supports `w/` and `wmod` via a 16-bit
repeated-subtraction loop using only K0-supported operations.

```text
python3 selfhost/native/tests/run-stage4f-word-div.py
layer4f word-div probe 999 bytes
$0900..$0903 = [18, 0, 52, 0]
PASS: w/ and wmod through K0 word lowering
```

0x1234 / 0x0100 = 0x0012, remainder 0x0034.

## Layer 5a: string/vector data runtime

A fixed data area holds a length-prefixed string and vector.  Small
indirect routines at `$1C00` implement length and indexed reference;
K0 calls them through helper procedures.

```text
python3 selfhost/native/tests/run-stage5-data.py
layer5 data probe 303 bytes
$0900..$0903 = [6, 3, 3, 20]
PASS: string/vector length/ref through K0 data runtime
```

String "1..6" length/ref and vector [10,20,30] length/ref are correct.
Compiler literal syntax, quoted constants, and symbols remain.

## Layer 5b: string/vector/quoted data literals

`lower-data.py` parses strings, vectors, quoted lists, and quoted
symbols, assigns data ids, emits length-prefixed blobs plus a pointer
table, and lowers them through the data runtime.

```text
python3 selfhost/native/tests/run-stage5b-data-literals.py
layer5b data-literals probe 456 bytes
$0900..$0907 = [3, 66, 3, 30, 3, 7, 3, 102]
PASS: string/vector/quoted data ids through K0
```

Results: "ABC" len3/ref B; vector len3/ref 30; quoted list len3/ref 7;
symbol foo len3/ref f.  The lowerer is still external.

## Layer 3 capacity measurement

The overlay is 8,023 bytes (limit 8,192).  A trial build with the
superseded layer-3a/b/proc branches removed (`sym-proc`/`expand-proc`,
`sym-lambda`/`expand-define-lambda`, `sym-funcall`/`expand-funcall`)
is **6,219 bytes**, freeing **1,804 bytes** and leaving **1,973 bytes**
of headroom.  A full token-level lambda lifter still needs more than
that.  Moving lifting into the compiler therefore needs a second
banked overlay (or retiring more layer-1/2 behavior), not just this
trim.  The external `lift-closures.py` remains the working path.

## Layer 6a: quasiquote with runtime unquote

`lower-quasi.py` parses backquote/comma, allocates a data vector,
stores constant fields at load, and fills unquoted fields at runtime
with K0 expressions.

```text
python3 selfhost/native/tests/run-stage6-quasiquote.py
layer6 quasiquote probe 315 bytes
$0900..$0903 = [3, 1, 3, 30]
PASS: quasiquote with runtime unquote through K0
```

`(1 ,(+ 1 2) ,x)` becomes `[1,3,x]`.  Splicing, map/for-each, and
macros remain.

## Layer 6b: quasiquote splicing

`lower-quasi.py` now handles `,@` for constant `(list ...)` splices,
flattening them into the data vector while runtime `,expr` fills remain.

```text
python3 selfhost/native/tests/run-stage6b-quasiquote-splice.py
layer6b quasiquote-splice probe 325 bytes
$0900..$0904 = [4, 1, 4, 5, 30]
PASS: quasiquote splicing + runtime unquote through K0
```

`(1 ,@(list 4 5) ,x)` becomes `[1,4,5,30]`.  Runtime-length splicing,
map/for-each, and macros remain.

## Layer 6c: macros and map

`lower-map.py` expands `define-macro` quasiquote templates and lowers
`map` over a data vector into a K0 loop using `dlen`/`dref`/`dset`.

```text
python3 selfhost/native/tests/run-stage6c-map-macro.py
layer6c map-macro probe 529 bytes
$0900..$0903 = [3, 2, 3, 4]
PASS: define-macro + map over data vector through K0
```

Probe: `(map (lambda (x) (inc x)) #(1 2 3))` with `inc` macro -> `[2,3,4]`.
Runtime-length splicing and for-each remain.

## Layer 3 banked-overlay trampoline

A separate K0 image installs a $B900 trampoline that switches PORTB to
bank 2, calls `$4000`, and restores bank 0.  The 6-byte bank-2 proof
module writes `$0900=42`; K0 then continues compiling normally.

```text
python3 selfhost/native/tests/run-bank-overlay.py
bank-2 trampoline: K0 marker 42, overlay marker $0900=42, target $0900=7
PASS: PORTB bank-2 call/restore trampoline
```

This validates the banked call/restore mechanism.  The bank-2 module is
preloaded by the emulator in this proof; a DOS loader and the actual
lambda-lifting module remain.

## Layer 3 bank-2 CIO loader

A separate K0 image opens `D1:LAYER2.BIN`, installs a `$B900` loader
that switches PORTB to bank 2, reads one byte at a time through IOCB2,
writes sequential bytes to `$4000+`, restores bank 0, and then calls the
module through `$B980`.

```text
python3 selfhost/native/tests/run-bank-loader.py
bank-2 CIO loader: K0 marker 42, overlay marker $0900=42, target $0900=7
PASS: D1:LAYER2.BIN loaded into bank 2 via CIO
```

The loaded module is still the 6-byte proof module; the lambda-lifting
module and DOS ATR boot test remain.

### Bank-2 loader under DOS 2.5

The loader-enabled K0 image was copied to a DOS 2.5 ATR with
`LAYER1.BIN`, `LAYER2.BIN`, and `IN.S0`.  It boots and produces
`D1:OUT.XEX`:

```text
DOS 2.5 final POKEY frame [42, 0, 2, ...]
D1:OUT.XEX 66 bytes; target $0900 = 7
```

The bank-2 module is still the 6-byte proof marker; the lambda lifter
module remains.

## Layer 3 bank-0 token service

The `$BA00` mirror service now works.  Its loop originally used
`CPX absolute`, which the project emulator does not implement; replacing
it with `TXA; CMP absolute` fixed the apparent bank-2 crash.

The service copies the current form tokens from `$7000/$7200/$7400` to
`$B600/$B700/$B800`, calls the bank-2 module through `$B980`, and copies
the returned tokens back.  A bank-2 token-proof module reads the
mirrored token count/first token.

```text
python3 selfhost/native/tests/run-bank-token.py
bank-2 token service: K0 marker 42, nt=5, token0=1, target=7
PASS: wrapped runpass token mirror through bank 2
```

This is the bank-0 token interface needed for the in-bank lambda
lifter.  The pending-form queue and actual lifter module remain.

## Layer 6d: for-each

`lower-map.py` now lowers `for-each` over a data vector into the same
K0 dlen/dref loop shape as `map`, executing the lambda body without an
output vector.

```text
python3 selfhost/native/tests/run-stage6d-for-each.py
layer6d for-each probe 408 bytes
$0900 = 6
PASS: for-each over data vector through K0
```

`(for-each (lambda (x) (set! sum (+ sum x))) #(1 2 3))` sums to 6.
Runtime-length splicing remains.

## Layer 3 bank-0 pending-form queue

The token bridge now feeds a pending-form queue.  A bank-2 module at
`$4000` (`bank-queue.s`, 219 bytes) relocates the bank-0 drain service
to `$BB00/$BB80`, inspects the mirrored tokens, and sets `$B406` when it
sees the probe form.  `bank-drain-prep.s` (removed; superseded by
`bank-lift-prep.bin`) saved the current tokens
(`$7000/$7200/$7400` to `$5A00/$5B00/$5C00`) plus `nt/tp/sn`, loads the
queued tokens from `$5000/$5100/$5200`, and replaces `$B401` with the
queued `nt` from `$B408`.  The small inline `runpass` drain then calls
the overlay at `$8000` and `compf`, and `bank-drain-finish.s` (likewise
removed) restored
the current form before its normal compile.

Two K0 ceilings shaped the design:

- a `drain` defun would be symbol 225 in the 224-symbol table, so the
  drain sequence is inlined in `runpass` instead;
- copying the 163 drain bytes as startup `aset!` forms pushed the
  compiled K0 past `$7000` into the token buffers, so the bank-2 module
  self-relocates the service while it runs in bank 2.

The probe treats the queued form like a hidden defun: it must compile
before the current form.

```text
python3 selfhost/native/tests/run-bank-queue.py
bank-2 pending-form queue: drained=1, queued $0900=9, current $0901=7
PASS: bank-2 arms a queued form; K0 compiles it before the current form
```

Input `(poke 2305 7)`, queued `(poke 2304 9)`: the queued form writes
`$0900=9` first and the current form writes `$0901=7` second.  The
bank-2 lifter can now emit hidden definitions through this queue; the
token-id generation for new lifter symbols remains.

The queue image is 19,729 bytes and ends at `$6D04`, 763 bytes below the
`$7000` token buffers.  The resident compiler and overlay are unchanged:

```text
python3 selfhost/native/tests/run-m4-tests.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX
m4-tests: 34/34 passed

python3 selfhost/native/self-compile.py atari/tests/tmp/k0loader/K0M4_LOADER.XEX     selfhost/native/compiler.s0 atari/tests/tmp/selfcheck
K0M4_LOADER.XEX recompiles itself: 18,640 bytes,
sha256 beb735ad7d75f6ffa0e055712a4fb3c526328c3180d2b3984e820e160ffc7e99

./selfhost/native/build-tetris.sh
TETRIS.XEX 23,993 bytes, segment $2000-$7DAC,
sha256 e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2,
cmp IDENTICAL
```

The build scripts previously defaulted to the 18,044-byte bootstrap
K0SELF, which produces a 23,683-byte Tetris image.  They now prefer the
verified 18,640-byte loader K0, so the default Tetris build reproduces
the documented image.

```text
python3 selfhost/native/tests/run-k0-game-probes.py
k0-game-probes: 27/27 passed
```

That probe run used the bootstrap K0SELF before the default changed;
the compiler, overlay, and game sources are unchanged, and the loader
K0 build is byte-identical to the verified Tetris image.  The DOS 2.5
byte-identical run remains valid for the same reason.

## Layer 3 bank-2 lambda lifter

`lifter.scm` is a token-level lambda lifter compiled by `build-game`
into bank 2 at `$4000` (3,804 bytes, `$4000-$4EDB`).  It is loaded as
`D1:LAYER2.BIN`; `bank-lift-prep.s`/`bank-lift-finish.s` live at
`$7F00/$7F90` in bank-2 memory and the module relocates them to
`$BB00/$BF00` on its first call.

The lifter runs during the `$BA00` token mirror.  It scans the current
form right-to-left, finds `lambda`, collects its parameters, builds the
lexical environment from enclosing `lambda` and `defun` parameter
lists, computes captures, queues hidden defuns in bank 2, and rewrites
each lambda to:

```text
(closure <id> <hidden> <arity> <captures...>)
```

The K0 pending-form queue was extended to drain all queued forms: the
`$BB00` prep calls the bank-2 module in copy mode, the module copies
the next hidden defun into `$BC00/$BD00/$BE00`, and `runpass` compiles
it through the `$8000` overlay and `compf` before restoring the current
form with `$BF00`.  Queue entries use bank-2 `$6400-$6FFF`.

Reserved symbol-table slots are 217 (`closure`) and 218 upward
(hidden defuns).  This fits programs that use at most 217 symbols
(Tetris uses 217), giving six hidden lambdas; broader use needs more
free slots.

The bank-0 save area is now `$0C00-$0EFF`.  The earlier `$5A00-$5CFF`
area overlapped K0's own code; the simple queue probe survived, but
compiling a closure form called the overwritten code and crashed.

Probe: `run-bank-lift.py` compiles `(defun make (n) (begin (lambda (m)
(lambda (x) (+ (+ n m) x)))))`, assigns `(make 5)` to `f`, calls the
outer closure with 3, and calls the returned inner closure with 4.

```text
python3 selfhost/native/tests/run-bank-lift.py
lifter program 3804 bytes ($4000-$4EDB)
bank-lifter.bin 16337 bytes; prep $7F00/137, finish $7F90/57
bank-2 lambda lift: OUT.XEX 973 bytes, $0900 = 12 (want 12)
PASS: bank-2 lifter emits nested hidden defuns and captured closures
```

The two queued forms are `(defun 218 (x n m) (begin (+ (+ n m) x)))`
and `(defun 219 (m n) (begin (closure 0 218 1 n m)))`; the current form
becomes `(defun make (n) (begin (closure 1 219 1 n)))`.

K0 limitations found while wiring the probe:

- an inline `(begin ...)` cannot be a call argument (the closure
  expansion is a `begin`); closures must be created as body statements
  or returned through a procedure, as in the probe;
- `(+ a b c)` miscompiles in K0, so the probe uses `(+ (+ n m) x)`.

The earlier lifter did not inject the runtime; that gap is closed in
the runtime-injection section below.  `closure_runtime.py` now holds the
shared trampoline/dispatcher bytes.

Regressions after the lifter:

```text
m4-tests: 34/34 passed
K0M4_LOADER.XEX self-compile: 18,640 bytes, cmp IDENTICAL,
sha256 beb735ad7d75f6ffa0e055712a4fb3c526328c3180d2b3984e820e160ffc7e99
TETRIS.XEX 23,993 bytes, cmp IDENTICAL,
sha256 e7f0c933cdd50eb6fbe5a21dfb16aebcc7affcc731f26d904da7a778b7d3e9e2
run-bank-queue.py: queued $0900=9, current $0901=7
run-stage3i-lambda-syntax.py: $0900=8 (external lifter still works)
```

## Layer 3 bank-2 lifter: runtime injection and let*

The lifter now injects its own runtime, so probes no longer contain the
`call1..call4` definitions or the `$0AD0`/`$1B40` dispatcher header.
Function slots are fixed: 206..209 = `call1..call4`, 211..215 =
call parameters, 217 = `closure`, 218+ = hidden defuns.  Source
`call1..call4` symbol tokens are rewritten to 206..209 before
compilation, so pass 1 and pass 2 agree even when the name is interned
later in the file.

The queue is now a packed length-prefixed stream in bank 2: token
type/lo/hi at `$6000/$6800/$7000` (2048 tokens), read/write cursors at
`$B430-$B433`, dispatcher bytes at `$7E00`.  The first lifted lambda in
each pass queues `call1..call4`, the trampoline, and all 141 dispatcher
`aset!` forms before the hidden defuns.  The bank-0 prep copies one form
at a time to `$BC00/$BD00/$BE00`.

`let`/`let*` binding analysis:

- `collect-lets` builds the let-bound set for a lambda body;
- `build-env` adds enclosing `let`/`let*` bindings (and a named-let loop
  name) to the lexical environment, so inner lambdas capture let-bound
  variables;
- captures are suppressed for symbols bound by a let in the current
  lambda body.

Probe `run-bank-lift.py` now runs two cases without any runtime header
lines:

```text
NESTED: OUT.XEX 1057 bytes, $0900 = 12 (want 12)
LETSTAR: OUT.XEX 1046 bytes, $0900 = 22 (want 22)
PASS: bank-2 lifter injects runtime, handles captures and let*
```

`LETSTAR` is:

```scheme
(defun make (n)
  (begin (let* ((m (+ n 1)) (k (+ m 1)))
    (lambda (x) (+ (+ n m) (+ k x))))))
```

The inner lambda captures `n`, `m`, and `k`; `(call1 f 4)` returns
5+6+7+4 = 22.

Limits found:

- plain `let` is not expanded by the current `$8000` overlay (only
  `let*`, named let, and letrec); a plain-let closure probe fails with
  K0 error 7;
- named let containing a closure compiled but returned 0, so it remains
  untested;
- let initializer scoping is approximated: all let bindings are treated
  as bound throughout the body, which can miss a capture in a shadowed
  initializer;
- fixed slots 206..217 reduce the usable program symbol range while
  lifting (about 205 symbols), and the injected callN assumes the user
  did not define them.

## Layer 6e: runtime-length quasiquote splicing

`lower-quasi.py` now handles a non-constant `,@expr` by building the
result vector at runtime:

- the spliced vector's length comes from `(dlen expr)` at runtime;
- elements are copied with `(dref expr i)` / `(dset q (+ qp i) ...)`;
- the result's length byte is set to the final `qp`;
- a `dset` helper was added alongside `dlen`/`dref`.

```text
python3 selfhost/native/tests/run-stage6e-runtime-splice.py
layer6e runtime-splice probe 754 bytes, $0900..$0907 =
[7, 1, 4, 5, 6, 7, 8, 9] (want [7, 1, 4, 5, 6, 7, 8, 9])
PASS: runtime-length quasiquote splicing through K0
```

Source:

```scheme
(define xs `(4 5 6))
(define q `(1 ,@xs ,@(list 7 8) 9))
```

The result has runtime length 7 and elements `[1,4,5,6,7,8,9]`.
Capacity is the existing 32-byte data blob (31 elements); larger
results need dynamic allocation.

Regression after these changes:

```text
m4-tests: 34/34 passed
K0M4_LOADER.XEX self-compile: 18,640 bytes, cmp IDENTICAL
TETRIS.XEX 23,993 bytes, cmp IDENTICAL
run-bank-queue.py: queued $0900=9, current $0901=7
run-stage6-quasiquote.py: [3,1,3,30]
run-stage6b-quasiquote-splice.py: [4,1,4,5,30]
run-stage3i-lambda-syntax.py: $0900=8
```

## Layer 2: plain let and non-recursive named let

The `$8000` overlay now distinguishes binding-list `let` from named
`let` by the token at `p+2`:

- plain `let` dispatches to `expand-letstar i 0`;
- named let first tries the existing tail-recursive `if` expander; if
  that fails and the body does not depend on the loop name, the loop
  name is deleted and the form is expanded as a plain let.

Verified:

```text
python3 selfhost/native/build-expander.py
expander.bin 7798 bytes (origin $8000, limit $A000; 394 bytes free)

python3 selfhost/native/tests/run-stage2b-layer2-overlay.py
layer2 overlay probe 223 bytes, $0900..$0903 = [5, 5, 10, 7]
PASS: let* + letrec + named let + internal define through $8000

python3 selfhost/native/tests/run-stage2b-layer2b-named.py
layer2 overlay probe 134 bytes, $0900 = [10] (want [10])
PASS: named let begin branch through $8000

python3 selfhost/native/tests/run-stage2b-layer2c-when.py
layer2 overlay probe 132 bytes, $0900 = [10] (want [10])
PASS: named let when body through $8000

python3 selfhost/native/tests/run-stage2b-layer2d-unless.py
layer2 overlay probe 146 bytes, $0900 = [10] (want [10])
PASS: named let unless body through $8000

python3 selfhost/native/tests/run-stage2b-layer2f-inverted.py
layer2 overlay probe 254 bytes, $0900..$0901 = [10, 110] (want [10, 110])
PASS: named let inverted if through $8000

python3 selfhost/native/tests/run-stage2b-layer2g-cond.py
layer2 overlay probe 222 bytes, $0900..$0901 = [10, 110] (want [10, 110])
PASS: named let cond body through $8000

python3 selfhost/native/tests/run-stage2b-layer2h-cond2.py
layer2 overlay probe 236 bytes, $0900..$0901 = [10, 100] (want [10, 100])
PASS: named let cond exit-first through $8000

python3 selfhost/native/tests/run-stage2b-layer2i-cond3.py
layer2 overlay probe 372 bytes, $0900..$0901 = [10, 100] (want [10, 100])
PASS: named let cond tested-loop through $8000

python3 selfhost/native/tests/run-stage2b-layer2j-cond4.py
layer2 overlay probe 436 bytes, $0900..$0901 = [103, 10] (want [103, 10])
PASS: named let cond multi-exit through $8000

python3 selfhost/native/tests/run-stage2b-layer2k-accum.py
layer2 overlay probe 274 bytes, $0900..$0901 = [5, 57] (want [5, 57])
PASS: named let accumulator through $8000

python3 selfhost/native/tests/run-bank-lift.py
NESTED: $0900 = 12
LETSTAR: $0900 = 22
LET: $0900 = 15
NAMED: $0900 = 14
PASS: bank-2 lifter injects runtime, handles let, let*, named let
```

Plain `let` still lowers through the sequential `set!` path, so
initializers that refer to earlier bindings get `let*` semantics.  The
recursive branch may now be a `begin` with statements before the
`(loop args...)` call; the body may be a base-less `when` or inverted
`unless`; an inverted `if` with the base branch first is accepted
(emitted as `while (not test)` with the base copied after the loop),
a `cond` body whose first clause is the loop clause and whose
`else` clause is the base, whose first clause is an exit clause and
whose `else` or tested clause is the loop clause, or with multiple
exit clauses before the loop clause (the latter via a cond-to-if
transform: `while (and (not exit-test1) ... [loop-test])` with a
nested-if base over all non-loop clauses):

```scheme
(let loop ((i 0))
  (if (< i 5)
      (begin (set! acc (+ acc i)) (loop (1+ i)))
      0))

(let loop ((i 0))
  (when (< i 5)
    (begin (set! acc (+ acc i)) (loop (1+ i)))))

(let loop ((i 0))
  (unless (> i 4)
    (begin (set! acc (+ acc i)) (loop (1+ i)))))
```

Space for the transform came from trading away the body-`begin`
prelude shape (its scan and copy sites were removed; a body `begin`
before the conditional is now unsupported and falls back).  The size
headroom came from compacting the
eleven exact symbol-name matchers (`sym-when`, `sym-unless`,
`sym-cond`, ...) into one shared `sym-match` helper; `sym-proc` keeps
its prefix semantics.  Further headroom for the exit-first shape
came from sharing the cond/case clause skeleton (`expand-clauses`)
and the named-let begin detection (`detect-begin`).  A recursive call that is not the last form is supported for the
additive pattern `(+ EXPR (loop args...))` (EXPR evaluated per
iteration into a fresh accumulator variable interned by the overlay
in the reserved `$0500` page, base added after the loop); other
non-final shapes remain unsupported.  The transform needed roughly 380 bytes gross; it fits
after the compaction rounds documented above (shared `copy-token`,
`emit-eq1`, `expand-whenunless`, `emit-closes`, `clause-test`, the
`expand-all` dispatch restructure, and `emit-if-open` factoring).

## Layer 8: do

`lower-map.py` lowers `do` to K0 `define`/`set!`/`while`/`if` code.  A
unique done flag terminates the loop; the termination clause's result
forms run once before the flag is set.

```text
python3 selfhost/native/tests/run-stage8-do.py
layer8 do probe 401 bytes, $0900 = 106 (want 106)
PASS: do loop body + termination result through K0
```

Probe: body sums `0+1+2+3`, termination adds 100, result 106.

Layer 7 status: `define-macro` host expansion (with map) is covered by
`run-stage6c-map-macro.py`; self-hosted macro expansion is still open.

## Layer 7: self-hosted macro templates

The bank-2 lifter consumes raw `define-macro` forms before K0 sees
them.  K0 truncates the name to eight characters (`define-m`), which the
lifter matches.  Up to eight macros are stored in bank-0 compile memory:

- count/template pointer at `$0F00/$0F01`;
- names at `$0F10`, parameter counts at `$0F18`;
- parameter sids at `$0F20` (8 per macro);
- template start/length at `$0F60/$0F68`;
- template token type/lo/hi at `$1000/$1100/$1200` (256 tokens total).

At store time a leading spaced backtick is skipped, and unquoted
parameter references are rewritten to internal marker types:

- type 6: substitute the argument token range;
- type 7: splice the argument token range, stripping the outer
  parentheses when the argument is a list form.

Both spaced markers (`, x`, `,@ x`) and glued markers (`,x`, `,@x`)
are recognized.  A glued marker is matched against the stored
parameter names with the `$7800` symbol-column table and the combined
`param-match` matcher.

```text
python3 selfhost/native/tests/run-selfmacro.py
self-hosted macro probe 103 bytes, $0900 = 42 (want 42)
PASS: bank-2 define-macro template expansion

python3 selfhost/native/tests/run-selfmacro-unspaced.py
self-hosted macro probe 168 bytes, $0900..$0902 = [42, 42, 42] (want [42, 42, 42])
PASS: bank-2 unspaced quasiquote and ,@ splicing
```

The second probe is fed directly to K0, without `lower-map.py`:

```scheme
(define-macro callf (f xs) `(,f ,@xs))
(define-macro add2 (a b) `(+ ,a ,b))
(define-macro callg (f xs) `(, f ,@ xs))
(defun add3 (a b c) (begin (+ a (+ b c))))
(poke 2304 (callf add3 (10 20 12)))
(poke 2305 (add2 20 22))
(poke 2306 (callg add3 (1 2 39)))
```

It covers glued `,f`, glued `,@xs`, unspaced `,a`/`,b`, spaced `, f`,
and spaced `,@ xs`; all three results are 42.  `,@xs` expands
`(10 20 12)` to `10 20 12` before copying.

Limits: at most eight macros and 256 template tokens; unquote only
accepts a parameter symbol (not an arbitrary expression); plain
parameters without `,` are stored literally; splicing is textual and
expects a list-shaped argument; `let`/`let*` bound template names are
renamed at store time (self-hosted hygiene, below).
The host `lower-map.py` quasiquote macro path remains for standard
syntax and does hygienic renaming (see below).

## Layer 7: host macro hygiene

`lower-map.py` renames template-bound `let`/`let*`/`lambda` names to
fresh per-expansion symbols (`name$hN`, unique in the file, ≤8 chars)
before substitution.  Caller argument tokens are untouched, so an
argument that mentions a caller variable with the same name as a
template temporary is no longer captured.

```text
python3 selfhost/native/tests/run-stage7-macro-hygiene.py
layer7 hygiene probe 307 bytes, $0900..$0901 = [42, 64] (want [42, 64])
PASS: host macro hygiene (bound template names renamed)
```

Probe: `(let ((t 10)) (poke addr (+ t <caller t>)))` with caller
`t=32` gives 42 (naive expansion: 20); `(let ((t <val>)) (poke addr
(+ t t)))` gives 64.

## Layer 7: self-hosted macro hygiene

The bank-2 lifter now also hygienizes at store time.  Before a macro
template is copied to the pool, `let`/`let*`/`lambda` forms in the
template (the form token arrays are scanned directly) have their
binding names renamed to fresh symbols: `fresh-sid` interns a new
symbol (`<name>#NN` mangling, counter cell at `$0F18`), initializes
its K0 table entries (kind/address `$0500+counter`/arity/argbase),
and bumps the symbol count at `$B403`.  The binding token and body
occurrences (`let`: body only; `let*`: from after each binding;
`lambda`: body after the parameter list) are rewritten.  Caller
argument tokens (unquote markers) are untouched.

```text
python3 selfhost/native/tests/run-selfmacro-hygiene.py
self-hosted macro probe 117 bytes, $0900..$0901 = [42, 64] (want [42, 64])
PASS: bank-2 self-hosted macro hygiene
```

Naive expansion of `(probe-ten 2304 t)` with caller `t=32` would give
20 (captured template `t`); hygienic expansion gives 42.  A second
probe covers a template `lambda` parameter: `(make-adder t)` with
`(lambda (q) (+ q ,n))` shape gives 42 (naive: 20).  Free template identifiers are aliased at store time
(`alias-free`): each distinct free symbol (not a parameter, not
template-bound, not a `let`/`lambda` head) is renamed to a fresh
symbol copying the original kind/address/arity table entries, so it
resolves to the definition-site global/procedure and cannot be
captured by a same-named use-site parameter.  The alias entries are
copied when the macro is stored, so define the referenced
global/procedure before the macro.  Probe: global `zz`=41, template
`(poke ,addr zz)` expanded inside `(defun leak (zz) ...)` called
with 99 gives 41 (naive: 99) and the parameter stays 99.

```text
python3 selfhost/native/tests/run-selfmacro-lambda.py
self-hosted macro probe 982 bytes, $0900 = [42] (want [42])
PASS: bank-2 self-hosted lambda hygiene
```

```text
python3 selfhost/native/tests/run-selfmacro-freeid.py
self-hosted macro probe 94 bytes, $0900..$0901 = [41, 99] (want [41, 99])
PASS: bank-2 self-hosted macro free-identifier hygiene
```

Lifter image: 8,155 bytes (`$4000-$5FDA`), 37 bytes below the 8 KB
bank-2 limit (queue at `$6000`).  Getting hygiene v3 to fit took the
compactions above plus `collect4`/`add-name`/`pput`/`inc16`/`clear4`
factoring, queue accessor inlining, and single-use helper inlining;
zero-page is 68/75 with no new globals or parameters.

Lifter regression:

```text
run-bank-lift.py: NESTED 12, LETSTAR 22, LET 15, NAMED 14
run-bank-queue.py: queued $0900=9, current $0901=7
run-stage6e: [7,1,4,5,6,7,8,9]
run-stage8-do: 106
run-stage3i: 8
```

Regression:

```text
run-bank-lift.py: NESTED 12, LETSTAR 22, LET 15, NAMED 14
run-bank-queue.py: queued $0900=9, current $0901=7
run-stage6e: [7,1,4,5,6,7,8,9]
run-stage8-do: 106
run-stage3i: 8
m4-tests: 34/34
K0M4_LOADER self-compile: cmp IDENTICAL
TETRIS.XEX 23,993 bytes, cmp IDENTICAL
DOS 2.5 POKEY frame 42; DOS-built OUT.XEX byte-identical
```

## Layer 8: character literals

`lower-map.py`, `lower-quasi.py`, and `lower-data.py` translate
character literals to byte integers before K0:

- `#\A` -> 65, `#\Space` -> 32, `#\Newline` -> 10, `#\Tab` -> 9,
  `#\Return` -> 13, `#\Backspace` -> 8, `#\Escape` -> 27,
  `#\Delete` -> 127.

```text
python3 selfhost/native/tests/run-stage8-chars.py
layer8 chars probe 306 bytes, $0900..$0902 = [65, 1, 32] (want [65, 1, 32])
PASS: character literals through K0
```

The probe uses a statement `if` because K0's expression-position `if`
still returns the condition operand in this context.

## Layer 8: exact-arity case-lambda

`lower-map.py` lowers `case-lambda` definitions with exact formal lists:

- each clause becomes a separate K0 `defun` named `<name>0`,
  `<name>1`, ...;
- direct calls are rewritten to the first clause whose arity matches
  the actual argument count; a rest clause matches every argument count
  at or above its required count.

```text
python3 selfhost/native/tests/run-stage8-case-lambda.py
layer8 case-lambda probe 325 bytes, $0900..$0901 = [42, 42] (want [42, 42])
PASS: exact-arity case-lambda through K0
```

Probe:

```scheme
(define f
  (case-lambda
    ((x) (+ x 1))
    ((x y) (+ x y))))
(poke 2304 (f 41))
(poke 2305 (f 20 22))
```

becomes `(defun f0 (x) ...)`, `(defun f1 (x y) ...)`, `(f0 41)`, and
`(f1 20 22)`.

Limits: calls are rewritten only where the callee is the literal
`case-lambda` name; using the name as a value or through `funcall` is
unsupported; the generated names must fit eight characters and may
collide with source names.

## Layer 8: varargs and case-lambda rest clauses

`lower-map.py` now lowers dotted formals to a fixed K0 procedure whose
last parameter is a data id.  A direct call site gets a hidden helper
that copies the extra arguments into a static data blob and passes its
id.  Inside the body, `length`, `list-ref`, `vector-length`,
`vector-ref`, `null?`, `pair?`, and `car` on the rest parameter are
rewritten to `dlen`/`dref`.  `case-lambda` rest clauses use the same
path after arity dispatch.

```text
python3 selfhost/native/tests/run-stage8-varargs.py
layer8 varargs probe 658 bytes, $0900..$0902 = [42, 7, 5] (want [42, 7, 5])
PASS: varargs rest lists through K0

python3 selfhost/native/tests/run-stage8-case-varargs.py
layer8 case-lambda rest probe 441 bytes, $0900..$0902 = [42, 42, 42] (want [42, 42, 42])
PASS: case-lambda rest clause through K0
```

The varargs probe defines `(sum first . rest)` and `(count . xs)`:
`(sum 10 20 12)` = 42, `(sum 7)` = 7 with an empty rest list, and
`(count 1 2 3 4 5)` = 5.  The case-lambda probe dispatches `(f 41)`
and `(f 20 22)` to exact clauses and `(f 40 1 2)` to the rest clause.

Limits: each call site has one static 32-byte rest blob, so a call site
must not be re-entered before its rest list is consumed; rest is a data
id, not a first-class Scheme list; `apply` and `cdr` are unsupported.
Dotted formals require `lower-map.py`; the Tetris pipeline
(`lower-to-s0.py`) does not yet handle them.

## Layer 8: software binary floats

`lower-floats.py` is a self-contained S0 floating-point layer; it does
not call the Atari OS FP ROM.  A float is two bytes:

- low byte: 8-bit mantissa fraction;
- high byte: bit 7 sign, bits 6..0 biased exponent.

A nonzero value is `(256 + low) / 256 * 2 ** (exponent - 64)`; zero is
two zero bytes.  Float values pass low byte first; arithmetic returns
the low byte in A and the high byte in global `frh`.

Supported forms:

- `f+ f- f* f/ fneg`
- `f= f< f> f<= f>= f<>`
- `int->f`, `f->int`
- `define-float` variables and functions, `set-float!`, `let-float`,
  `return-float`.

```text
python3 selfhost/native/tests/run-stage8-floats.py
layer8 floats probe 6364 bytes, $0900..$0919 = [224, 65, 176, 65, 64, 65, 128, 63, 1, 1, 3, 128, 62, 32, 193, 0, 0, 1, 1, 1, 0, 128, 65]
PASS: software binary floats through K0
```

The probe covers:

- `1.5 + 2.25 = 3.75` -> `224,65`
- `1.5 * 2.25 = 3.375` -> `176,65`
- `3.75 / 1.5 = 2.5` -> `64,65`
- `2.25 - 1.5 = 0.75` -> `128,63`
- comparisons -> `1,1,1,0`
- `f->int 3.375` -> `3`
- a float function `favg` -> `0.375` (`128,62`)
- `fneg 2.25` -> `-2.25` (`32,193`)
- `0.0 + 0.0` -> `0,0`
- `let-float` + `fscale` -> `3.0` (`128,65`)

The runtime uses 21 small S0 defuns.  K0 limits a form to 255 tokens
and 1 KB of code, so `fadd`, `fmul`, `fdiv`, and `flt` are split into
smaller helpers; `lower-floats.py` rejects any emitted form above 255
tokens.

Limits: 8-bit mantissa (about 2-3 decimal digits), no NaN/infinity/
subnormal support, exponent range 1..127; overflow is not trapped and
division by zero returns zero.  The runtime reserves the helper names
(`fadd`, `fmul`, ...) and scratch globals (`frh`, `fmaL`, `p0`, ...);
user code must not reuse them.  The layer is standalone:
`lower-to-s0.py`/Tetris do not use floats yet.
