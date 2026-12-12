# Self-hosting plan, v2 (restart)

> Historical planning document, kept for the acceptance criteria and the
> development record. Current usage, build, language, and test documentation
> starts at [`../docs/selfhost/README.md`](../docs/selfhost/README.md).
> The `.XEX` names in this plan were later changed to the DOS convention,
> `.COM`, including the seed and loader artifacts.

Goal: a general, extensible Scheme compiler that runs on a 130XE with
DOS 2.5 and on a host under CHICKEN/R7RS. Compiling `hw-lib` +
`tetris-atari` is the minimum acceptance, not the ceiling: after Tetris
works, grow the language layer by layer toward the maximum Scheme coverage
that fits the machine. Not a shrunk `atari/compiler.scm`.

## Why restart

- `atari/compiler.scm`: 7844 lines, 287 KB source, 1.1 MB native image,
  869 live defs entry-linked (773 pruned). Compact build crashes at
  def 561, `lbase` 3166 > 3072-label max, SP 0, PC `$B002` after
  683M steps. Bank-3 `$5000` = reloc/proc conflict, bank-2 `$7000` =
  overlay-loader conflict. Dead end: do not prune/enlarge further.
- `bcomp-overlay2.scm`: 2380 lines, self-hosts (stage2==stage3, 36529 B +
  9847 B overlay, sha1 `dcfda777…`) but is Tetris-scoped and needs the host
  desugarer. Not the goal.
- Tetris needs little: `define`, `if/cond/begin/when/while`, `let/let*`,
  `set!`, 8-bit `+ - 1+ 1- < > =`, `peek/poke/aset!/abyte/screen!`,
  ~238 defines, no macros/closures/floats/optimizer. That is the core
  floor. Everything in Stage 2b builds on top without breaking it.

## The 3 stages

### Stage 0 — BASIC bootstrap (`selfhost/stage0/S0BAS.LST`)

A typed-in Atari BASIC program, < 8 KB listing, that reads S0 source from
`D1:*.S0` (DOS 2.5) and writes `D1:*.XEX` directly. Single-pass codegen only.
No macros, no optimizer, no inference. Fixed map: code `$2000-$5FFF`,
labels max 1024, procs max 256, vars = 1-byte globals + proc params.

Supports exactly (and nothing else):
`define`, `defun (name args)`, `if`, `while`, `begin`, `set!`,
`+ - 1+ 1- < > = and or not`, `peek poke aset! abyte screen!`.

Acceptance:
1. Listing loads from DOS 2.5 ATR under atari800, no extensions.
2. Compiles `selfhost/stage0/hello.s0` (`poke 1536,7`) in < 2 min emulated;
   resulting XEX sets `0x600=7` (probe via `emu-bcomp.py`/Cio).
3. Source lives in repo, no `/tmp`, edited only under `selfhost/stage0/`.

### Stage 1 — K0 core (`selfhost/stage0/stage0.s0`)

Minimal but extension-ready compiler written in the S0 subset itself,
≤ 1500 lines, ≤ 64 KB source, CHICKEN-clean (R7RS base only). Codegen must
be table-driven so new forms are data, not redesign.
Modules in order, each landed with size report:
1. `read.s0` — S-expr reader from DOS file (ints 0-255, symbols, lists).
2. `gen.s0` — single-pass emitter for the Stage-0 form list above.
3. `xex.s0` — XEX writer (`$2000` trampoline + `RTS`, fixups).
4. `drv.s0` — DOS driver: read `D1:IN.S0`, write `D1:OUT.XEX`, error byte
   to `53760`.

Acceptance:
1. Built on emulator by Stage-0 BASIC: `K0BASIC.XEX` produced.
2. Self-host: `K0BASIC.XEX` compiles `stage0.s0` → `K0SELF.XEX`;
   `K0SELF.XEX` recompiles `stage0.s0` → byte-identical XEX
   (`sha1sum` equal, via `selfhost/stage1/self-compile.py`).
3. Resident size ≤ 32 KB code + ≤ 8 KB tables; no banks, no overlay.
4. `cd atari && make test` stays green on host.

### Stage 2a — Tetris on hardware (`selfhost/stage2/build-tetris.sh`)

Use `K0SELF.XEX` on a 130XE (or atari800 with 128 KB + DOS 2.5 ATR) to
compile `atari/hw-lib.scm` + `atari/tetris-atari.scm` after a mechanical
lowering to S0 (host script `selfhost/stage2/lowerers/lower-to-s0.sh`, checked in;
no hand edits to game sources).

Acceptance:
1. `TETRIS.XEX` built on emulated 130XE boots to title, fire starts game
   (existing `make test-emulator` probes pass against it).
2. Host parity: `TETRIS.XEX` from K0 vs from `atari/compiler.scm` are
   semantically equal per game probes (exact bytes may differ, behavior
   must not).
3. Real-hardware note: boots on 130XE + DOS 2.5 (photo/monitor dump in PR).
   Deferred by user decision (2026-12-09): emulator validation is
   accepted for now; the real-machine boot/photo remains pending.

### Stage 2b — generality layers (K1..Kn, the actual goal)

Tetris passing unlocks expansion, not completion. Each layer is a banked
overlay module (≤ 8 KB each, resident stays ≤ 32 KB + 8 KB tables), landed
in order, each with emulator test + self-host re-verify + size report.
Tetris must still compile after every layer (regression gate).
Order by value/cost (stop only when the overlay budget is exhausted):

1. `cond/case/when/unless`, full `begin`, `and/or`.
2. `let*/letrec`, named-`let`, internal `define` (lowered in K0, zero
   runtime cost).
3. `lambda` + closures: 256-entry table at `$0B00-$1AFF`, ≤ 12
   params/captures, `funcall` dispatch (proven design, copy it).
4. Words: `define-word`, word arith/compare, `return-word`
   (explicit; no inference).
5. Data: strings, vectors, symbols, quoted constants via blob
   (copy `native-runtime`/`symbol-runtime` preludes, do not reinvent).
6. `quasiquote`, `map/for-each` lowering, `append/list-ref/length/assoc`.
7. `define-macro` (hygiene-free, host-expanded first, then self-hosted).
8. Whatever fits next: `do`, `case-lambda`/`varargs`, chars, floats
   (software), `eval` excluded.

Explicit non-goals (host-only): CHICKEN `import/include`, `platform-eval`,
exceptions, full optimizer, 1.1 MB image features. Everything else is
in scope if it fits an 8 KB overlay module.

Acceptance per layer: new-feature probe passes on emulator AND on
`K0SELF.XEX` self-compiled output; `build-tetris.sh` still passes;
`docs/` language reference updated for the newly supported forms.

## Execution rules (for the implementer)

1. One stage at a time; do not touch the next stage until acceptance passes.
2. Every change: `cd atari && make test`; game/hw change also
   `make test-emulator`. No new XEX expectation files.
3. Work under the tree (`selfhost/stage0/`, `selfhost/stage1/`, `selfhost/stage2/`); never `/tmp`;
   delete scratch files. Never `pkill atari800`; own PID/files only.
4. Budgets are hard: S0 listing < 8 KB, K0 source ≤ 64 KB, K0 resident
   ≤ 32 KB + 8 KB tables, each generality layer ≤ 8 KB overlay. If the
   resident overflows, move code to overlays — never enlarge resident
   tables, and never regress Tetris or self-host identity.
5. Keep `main` green; do experiments on `k0-boot` branch.
6. Order of first 10 tasks: (1) branch + dirs, (2) `hello.s0` fixture,
   (3) S0 form spec (1 page), (4-6) BASIC reader/gen/XEX writer,
   (7) BASIC hello probe, (8) K0 `read.s0`, (9) K0 `gen.s0`,
   (10) K0 self-host script. Stop after each and show evidence
   (command output / dump / hash).

## Status on k0-boot (evidence)

- Stage 0: `selfhost/stage0/S0BAS.LST`, 224 symbols, 8/8 S0 cases
  (`python3 selfhost/tests/run-s0-tests.py`).  DOS 2.5 boot with a tiny
  input is verified.  Stage 0 is deliberately minimal: it builds the
  base Stage 1 K0, which then builds the loader/overlay K0.  Stage 0 is
  not required to build the overlay image or Tetris.
- Base K0: `selfhost/stage1/compiler.s0`, 224 symbols, built by Stage 0 to an
  18,044-byte K0SELF (sha256 `d89720a5...`); 34/34 tests; stack-staged
  call arguments; 1 KB code buffer; tables at `$A000-$B3FF`, tokens
  `$7000-$75FF`, code buffer `$7600-$79FF`.
- Loader K0: 18,640 bytes, built by the base K0SELF.  At startup it
  loads `D1:LAYER1.BIN` into `$8000` and calls it before each form via
  the `$B500` trampoline and the `$B401` token-count interface.  It
  self-hosts byte-identically (sha256 `beb735ad...`, `cmp` IDENTICAL)
  and passes 34/34.
- Layer 1+2 overlay: `selfhost/stage2/expander.scm`, host-compiled at origin
  `$8000`, 8,023 bytes.  Expands `when`/`unless`/`cond`/`case` into
  `if`/`begin`/`and`/`or`/`=`; lowers `let*`/`letrec`/named `let` and
  internal `define` to `set!`/`while`; scratch tokens at `$B600-$B8FF`.
  `run-stage2b-layer1-overlay.py`: probe 504 bytes, `$0900 = 42`;
  `run-stage2b-layer2-overlay.py`: probe 223 bytes, `$0900..$0903 =
  [5,5,10,7]`.
- Tetris: 229 forms, 222 symbols, max 242 tokens; `TETRIS.XEX` 23,993
  bytes, segment `$2000-$7DAC`, sha256 `e7f0c933...`; 27/27 non-music
  game probes pass.  `build-tetris.sh` reproduces it.
- DOS 2.5: the full lowered Tetris source compiles under DOS 2.5 with
  the loader K0 and `LAYER1.BIN` to a byte-identical `D1:OUT.XEX`
  (`e7f0c933...`); `run-dos25-tetris.sh` reproduces it.
- Host Stage 2 path is green again: `make test` 52/52,
  `make test-emulator` game 30/30 and hardware 28/28.  Macro bodies are
  preserved from target lowering, and local `set-word!` bindings are no
  longer inferred as globals.  Host TETRIS builds to 20,129 bytes with
  73/75 zero-page bytes used.
- Layer 3a/b/c: `funcall` on named procedures, a named-lambda slice,
  and argument-carrying dynamic dispatch are lowered by the overlay.
  `run-stage3-funcall-overlay.py` checks `$0900..$0901 = [7,9]`;
  `run-stage3b-lambda-overlay.py` checks `$0900 = 7`;
  `run-stage3c-funcall-args-overlay.py` checks dynamic
  `(funcall f 5)` -> `$0900 = 7`.
- Layer 3d: the `$0B00` closure ABI runtime is validated by a
  hand-written entry/dispatcher probe (`run-stage3d-closure-abi.py`).
- Layer 3g: the overlay now emits closure entries itself.
  `(closure id proc arity capture...)` writes code/PB/arity/capture
  metadata, and a one-argument/one-capture dispatcher copies/writes
  back the capture (`run-stage3g-closure-generated.py`: entry
  `[3,32,0,1,1,7]`, `$0900..$0902 = [8,9,7]`).  Nested closures with
  explicit ids work (`run-stage3h-nested-closure.py`: outer entry
  `[3,32,0,1,0]`, inner `[37,32,1,1,1,5]`, `$0900=8`).
- Layer 3i: `lift-closures.py` lifts anonymous lambdas to hidden
  defuns and explicit closure entries.  `run-stage3i-lambda-syntax.py`
  runs a nested make-adder with real lambda syntax (`$0900=8`).
- Layer 3j: the dispatcher loops over arity/capture count and
  `call1..call4` evaluate arguments once.  `run-stage3j-multi-closure.py`
  runs `((make-adder2 5 10) 1 2)` -> 18 with two captures.
  Lambda lifting still lives in the mechanical Python lifter.
- Layer 4a: explicit 16-bit word arithmetic/compare works in
  K0-compiled S0 (`run-stage4-word.py`: 0x1234 + 0x0BCD = 0x1E01,
  `$0900..$0902 = [1,30,1]`).
- Layer 4b: `define-word`/`w+`/`return-word` lower through
  `lower-words.py` (`run-stage4b-word-define.py`:
  `$0900..$0901 = [1,30]`).
- Layer 4c: `let-word` and word-typed locals lower to fresh low/high
  pairs (`run-stage4c-word-local.py`: `$0900..$0901 = [2,30]`).
- Layer 4d: word calls, `w-`, `w<`, `w>`, and `w=` lower through the
  mechanical word lowerer (`run-stage4d-word-calls.py`:
  `$0900..$0903 = [0,30,1,30]`).
- Layer 4e: `w*`, `wshl`, and `wshr` lower using add/subtract loops
  (`run-stage4e-word-mul.py`: 0x1234*2 -> 0x2468, `[104,36]`).
- Layer 4f: `w/` and `wmod` lower through repeated subtraction
  (`run-stage4f-word-div.py`: 0x1234/0x0100 = 18 rem 52,
  `[18,0,52,0]`).
- Layer 5a: a length-prefixed string/vector data runtime works through
  K0 (`run-stage5-data.py`: `$0900..$0903 = [6,3,3,20]`).
- Layer 5b: strings, vectors, quoted lists, and quoted symbols lower
  to data ids/blobs through `lower-data.py`
  (`run-stage5b-data-literals.py`: `$0900..$0907 =
  [3,66,3,30,3,7,3,102]`).
- Layer 6a: quasiquote with runtime unquote lowers to a data vector
  (`run-stage6-quasiquote.py`: `$0900..$0903 = [3,1,3,30]`).
- Layer 6b: constant `,@(list ...)` splicing flattens into the data
  vector (`run-stage6b-quasiquote-splice.py`: `[4,1,4,5,30]`).
- Layer 6c: `define-macro` quasiquote expansion and `map` over a data
  vector lower through `lower-map.py`
  (`run-stage6c-map-macro.py`: `[3,2,3,4]`).
- Layer 6d: `for-each` lowers through the same data loop
  (`run-stage6d-for-each.py`: sum of `#(1 2 3)` = 6).  Runtime-length
  splicing, K0-native lifting, and later layers remain.
- Final-stage showcase: `run-showcase-screen.py` builds
  `selfhost/tests/showcase/screen.s0` with K0SELF + `$8000` overlay and
  verifies a border plus `SCHEME` on screen.  It exposed and fixed the
  multi-token `when`/`unless` condition bug.
- K0 defun layout is fixed: a `define` before later `defun`s no longer
  lets control fall through procedure code.  Each post-body defun gets
  a jump over its code, and `cll+cp` records the real entry; regression
  `m4-defskip.s0` passes (34/34 K0 tests).  Tetris is 23,993 bytes,
  `$2000-$7DAC`, with 27/27 probes and a byte-identical DOS build.
- Real 130XE hardware boot/photo remains unverified (no physical
  machine); deferred by user decision — emulator validation accepted
  for now.
- Next: full closure layer: anonymous lambda lifting, captures,
  argument-carrying dynamic `funcall`, and the `$0B00` closure
  table/runtime; then layers 4-8.


- Layer 3 capacity: trimming superseded layer-3a/3b/proc branches drops
  the overlay from 8,023 to 6,219 bytes (1,973 free), still short of a
  full in-overlay lambda lifter.  A second banked overlay is required
  to move lifting into the compiler.

- Layer 3 banked trampoline: a separate K0 image switches PORTB to
  bank 2, calls `$4000`, and restores bank 0
  (`run-bank-overlay.py`: K0 marker 42, overlay marker 42, target 7).
  The bank-2 module is emulator-preloaded; the DOS loader and actual
  lambda-lifting module remain.

- Layer 3 bank-2 CIO loader: a separate K0 image loads
  `D1:LAYER2.BIN` through IOCB2 into bank 2, restores bank 0, and calls
  the module (`run-bank-loader.py`: marker 42, target 7).  The same
  image boots under DOS 2.5 with `LAYER1.BIN`/`LAYER2.BIN` and produces
  a 66-byte `OUT.XEX` whose target sets `$0900=7`.  The loaded module
  is still a proof marker; the lambda lifter remains.

- Layer 3 bank-0 token service: `run-bank-token.py` mirrors the current
  form tokens to `$B600/$B700/$B800`, calls the bank-2 module, and copies
  them back.  The original `$BA00` crash was an emulator-unsupported
  `CPX absolute`; `TXA; CMP absolute` fixes it.  Probe: K0 marker 42,
  nt=5, token0=1, target 7.

- Layer 3 pending-form queue: `run-bank-queue.py` extends the bridge with
  `bank-queue.s`/`bank-queue.bin` (bank-2 module at `$4000`) and the
  `$BB00` prep/`$BB80` finish services in `bank-drain-prep.*` and
  `bank-drain-finish.*` (since removed; superseded by
  `bank-lift-prep.bin`/`bank-lift-finish.bin`).  The bank-2 module relocates the drain service,
  arms `$B406` when it sees the probe form, and the inline `runpass`
  drain compiles the queued tokens through the overlay + `compf` before
  the current form.  Probe: input `(poke 2305 7)`, queued
  `(poke 2304 9)` -> `$0900=9`, `$0901=7`, drained=1.  The actual
  lambda lifter (free-variable analysis, generated definitions, new
  token ids) remains.

- Build defaults: `build-tetris.sh` and `run-dos25-tetris.sh` now prefer
  the verified 18,640-byte loader K0 over the 18,044-byte bootstrap
  K0SELF.  The default Tetris build now
  reproduces `TETRIS.XEX` 23,993 bytes / sha256 `e7f0c933...`
  byte-identically; the bootstrap compiler produces 23,683 bytes.

- Layer 3 bank-2 lambda lifter: `lifter.scm` (compiled at `$4000`,
  3,804 bytes) scans the mirrored form right-to-left, collects lambda
  and enclosing-defun parameters, computes captures, queues hidden
  defuns through the pending-form queue, and rewrites lambdas to
  `(closure id proc arity captures...)`.  `bank-lift-prep.s`/
  `bank-lift-finish.s` at bank-2 `$7F00/$7F90` are relocated to
  `$BB00/$BF00`; the prep copies each bank-2 queue entry to
  `$BC00/$BD00/$BE00` for K0.  Probe `run-bank-lift.py`: nested
  `(defun make (n) (begin (lambda (m) (lambda (x) (+ (+ n m) x)))))`
  returns 12 through two captured closures (973-byte target).  The
  save area is now `$0C00-$0EFF`; `$5A00-$5CFF` overlapped K0 code.
  Limits: fixed slots 206..217 reduce the usable program symbol range;
  plain `let` is not expanded by the overlay, named-let closures remain
  unverified, and let initializer scoping is approximated.  K0 also
  requires closures as body statements (an inline `begin` is not a valid
  call argument) and two-argument `+`.  Runtime injection and `let*`
  analysis are described below; the dispatcher bytes live in
  `closure_runtime.py` and are embedded in `bank-lifter.bin`.

- Layer 3 bank-2 lifter runtime injection: fixed slots 206..209
  (`call1..call4`), 211..215 (call params), 217 (`closure`), 218+
  (hidden defuns).  Source callN tokens are rewritten to the fixed
  slots; the first lifted lambda in each pass queues callN defs, the
  `$0AD0` trampoline, and all 141 `$1B40` dispatcher forms.  The queue
  is a packed 2048-token stream at `$6000/$6800/$7000` with cursors at
  `$B430-$B433` and dispatcher bytes at `$7E00`.  `run-bank-lift.py`:
  NESTED 12, LETSTAR 22.  `let*` bindings and enclosing named-let loop
  names are included in capture analysis.  Plain `let` is not expanded
  by the overlay; named let with an inner closure returned 0; let
  initializer scoping is approximated.

- Layer 6e runtime-length quasiquote splicing: `lower-quasi.py` copies
  a non-constant `,@expr` at runtime with `dlen`/`dref`/`dset`, sets the
  result length to the final cursor, and adds a `dset` helper.
  `run-stage6e-runtime-splice.py`: `q = (1 ,@xs ,@(list 7 8) 9)`
  gives length 7 and `[1,4,5,6,7,8,9]` (754-byte target).  Capacity is
  the existing 32-byte blob; dynamic allocation remains.

- Layer 2 plain let + named-let fallback: the `$8000` overlay now
  dispatches binding-list `let` to `expand-letstar i 0`, and retries an
  unsupported named let as a plain let when the loop name is unused.
  Named `let` accepts a `begin`-wrapped then branch, a base-less
  `when` or inverted `unless` body, an inverted `if` (base first), a
  `cond` body (first clause loops/`else` base, exit clause(s) first
  with `else` or tested loop clause, via a cond-to-if transform), and
  a body
  (the body-`begin` prelude shape was traded away for transform space).
  The eleven exact symbol matchers were compacted into one
  `sym-match` helper.  `expander.bin` 7,798 bytes (394 free);
  layer-2 probe `[5,5,10,7]`; begin-branch `[10]`, `when` `[10]`,
  `unless` `[10]`, inverted-if `[10,110]`,
  cond `[10,110]`, cond exit-first `[10,100]`, cond tested-loop
  `[10,100]`, cond multi-exit `[103,10]`, accumulator `[5,57]` probes.
  `run-bank-lift.py` LET 15, NAMED 14.  Plain let uses sequential
  set! semantics, so dependent initializers behave like let*.

- Layer 8 `do`: `lower-map.py` lowers `do` to K0
  define/set!/while/if with a unique done flag and a termination result.
  `run-stage8-do.py`: body sum 0+1+2+3 plus result +100 -> 106.
  Layer 7 host-expanded macros are covered by layer 6c; self-hosted
  macro expansion remains open.

- Layer 7 self-hosted templates: `lifter.scm` consumes raw
  `define-macro` forms and stores up to eight macros in bank-0
  `$0F00-$12FF` (256 template tokens).  At store time it skips the
  leading backtick and rewrites unquoted parameter references to
  internal markers: type 6 substitutes an argument token range, type 7
  splices it (stripping the outer parentheses of a list-shaped
  argument).  Spaced `, x`/`,@ x` and glued `,x`/`,@x` are both
  supported; glued names are matched with the `$7800` symbol-column
  table.  `run-selfmacro.py`: `inc`/`dbl` -> 42.  `run-selfmacro-unspaced.py`:
  glued `,f`, glued `,@xs`, unspaced `,a`, spaced `, f`, spaced
  `,@ xs` -> `[42,42,42]` (168-byte target).  Limits: 8 macros/256
  tokens, unquote only a parameter symbol, no plain substitution
  without `,`, textual splicing; `let`/`let*`/`lambda` bound template
  names are renamed at store time (`run-selfmacro-hygiene.py` ->
  `[42,64]`, `run-selfmacro-lambda.py` -> `[42]`) and free template
  identifiers are aliased to fresh symbols copying the original
  table entries (`run-selfmacro-freeid.py` -> `[41,99]`; define the
  referenced global/procedure before the macro).
  Lifter: 8,155 bytes (`$4000-$5FDA`), 37 bytes below the 8 KB limit.

- Layer 8 character literals: `lower-map.py`/`lower-quasi.py`/
  `lower-data.py` translate `#\A`, `#\Space`, `#\Newline`, `#\Tab`,
  `#\Return`, `#\Backspace`, `#\Escape`, `#\Delete` to byte integers.
  `run-stage8-chars.py`: `[65,1,32]` (306-byte target).  K0 expression
  `if` still returns the condition operand, so statement `if` is used.

- Layer 8 exact-arity `case-lambda`: `lower-map.py` splits clauses into
  `<name>0`, `<name>1`, ... defuns and rewrites direct calls by argument
  count.  `run-stage8-case-lambda.py`: `(f 41)` and `(f 20 22)` both
  return 42 (325-byte target).  Limits: direct literal calls only,
  generated names <= 8 chars.

- Layer 8 varargs: `lower-map.py` lowers dotted formals to fixed K0
  procedures with a data-id rest parameter.  Each direct call site gets
  a helper that packs extra arguments into a static data blob; body
  uses of `length`/`list-ref`/`vector-length`/`vector-ref`/`null?`/
  `pair?`/`car` on rest lower to `dlen`/`dref`.  `case-lambda` rest
  clauses dispatch through the same path.  `run-stage8-varargs.py`:
  `[42,7,5]` (658-byte target); `run-stage8-case-varargs.py`:
  `[42,42,42]` (441-byte target).  Limits: static per-call-site blob
  (no re-entrant use of one call site), rest is not a first-class list,
  no `apply`/`cdr`, and `lower-to-s0.py` does not yet lower dotted
  formals.

- Layer 8 software binary floats: `lower-floats.py` implements a
  self-contained two-byte float format (8-bit mantissa, sign + 7-bit
  biased exponent) in 21 S0 helper defuns, with `f+ f- f* f/ fneg`,
  `f= f< f> f<= f>= f<>`, `int->f`, `f->int`, `define-float` variables
  and functions, `set-float!`, `let-float`, and `return-float`.
  `run-stage8-floats.py`: 6,364-byte target, 23 result bytes covering
  add/sub/mul/div, comparisons, conversion, functions, `let-float`,
  negatives, zero.  Limits: 8-bit mantissa, no NaN/inf/subnormals,
  exponent 1..127, overflow untrapped, division by zero returns zero;
  standalone (Tetris pipeline unchanged).  K0's 255-token form limit
  forced `fadd`/`fmul`/`fdiv`/`flt` to be split.

- Layer 7 host macro hygiene: `lower-map.py` renames template-bound
  `let`/`let*`/`lambda` names to fresh per-expansion symbols before
  substitution; caller arguments are untouched.
  `run-stage7-macro-hygiene.py`: `[42,64]` (307-byte target; naive
  would capture and give 20).  Self-hosted bank-2 macros remain
  unhygienic (needs fresh-symbol allocation for K0's tables and lifter
  code space).  Free template identifiers and named-let loop names are
  not renamed.
