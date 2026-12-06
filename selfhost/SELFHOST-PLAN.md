# Self-hosting plan, v2 (restart)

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

### Stage 0 — BASIC bootstrap (`atari/basic/S0BAS.LST`)

A typed-in Atari BASIC program, < 8 KB listing, that reads S0 source from
`D1:*.S0` (DOS 2.5) and writes `D1:*.XEX` directly. Single-pass codegen only.
No macros, no optimizer, no inference. Fixed map: code `$2000-$5FFF`,
labels max 1024, procs max 256, vars = 1-byte globals + proc params.

Supports exactly (and nothing else):
`define`, `defun (name args)`, `if`, `while`, `begin`, `set!`,
`+ - 1+ 1- < > = and or not`, `peek poke aset! abyte screen!`.

Acceptance:
1. Listing loads from DOS 2.5 ATR under atari800, no extensions.
2. Compiles `selfhost/k0/hello.s0` (`poke 1536,7`) in < 2 min emulated;
   resulting XEX sets `0x600=7` (probe via `emu-bcomp.py`/Cio).
3. Source lives in repo, no `/tmp`, edited only under `atari/basic/`.

### Stage 1 — K0 core (`selfhost/k0/k0.s0`)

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
2. Self-host: `K0BASIC.XEX` compiles `k0.s0` → `K0SELF.XEX`;
   `K0SELF.XEX` recompiles `k0.s0` → byte-identical XEX
   (`sha1sum` equal, run in `selfhost/k0/check-self.sh`).
3. Resident size ≤ 32 KB code + ≤ 8 KB tables; no banks, no overlay.
4. `cd atari && make test` stays green on host.

### Stage 2a — Tetris on hardware (`selfhost/k0/build-tetris.sh`)

Use `K0SELF.XEX` on a 130XE (or atari800 with 128 KB + DOS 2.5 ATR) to
compile `atari/hw-lib.scm` + `atari/tetris-atari.scm` after a mechanical
lowering to S0 (host script `selfhost/k0/lower-to-s0.sh`, checked in;
no hand edits to game sources).

Acceptance:
1. `TETRIS.XEX` built on emulated 130XE boots to title, fire starts game
   (existing `make test-emulator` probes pass against it).
2. Host parity: `TETRIS.XEX` from K0 vs from `atari/compiler.scm` are
   semantically equal per game probes (exact bytes may differ, behavior
   must not).
3. Real-hardware note: boots on 130XE + DOS 2.5 (photo/monitor dump in PR).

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
3. Work under the tree (`atari/basic/`, `selfhost/k0/`); never `/tmp`;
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

- Stage 0: `atari/basic/S0BAS.LST`, 224 symbols, 8/8 S0 cases
  (`python3 selfhost/k0/run-s0-tests.py`). DOS 2.5 fit is not yet
  boot-tested.
- K0M4: `selfhost/k0/k0m4.s0`, 16,517 bytes, 222 symbols, built by
  Stage 0.  Supports procedures/two-pass, if/else, while/begin,
  multi-line forms, aset!/abyte/jsr/ldx.  26/26 tests
  (`python3 selfhost/k0/run-m4-tests.py`).
- Self-host: K0M4 compiles `k0m4.s0` to a 16,550-byte K0SELF; K0SELF
  passes the same 26/26 suite.  K0SELF recompiling `k0m4.s0` is
  byte-identical (`sha256 042d585f…`, `cmp` IDENTICAL).
- Tetris: the host-expanded `selfhost/tetris-native.scm` has 154
  top-level forms and 183 unique symbols, so K0's 224-symbol table is
  sufficient.  `selfhost/k0/lower-to-s0.py` now does define-shorthand /
  call / when / cond / let / comparison / literal-peek / label lowering
  and splits no-return functions.  First pass: 181 forms, 230 generated
  symbols, 9 forms still >150 tokens.
- Remaining Tetris blockers, measured: return-aware splitting for
  `u0073`/`u0013`, K0 primitives `define-abs` (51 uses), `mem-write`
  (44), `return` (72), `return-t` (12), `band` (25; masks are
  15/63/255 so modulo lowering works), and the single word-op function
  `u0076` (`set-word!`/`w+`/`wshl`/`wbytes`/`wlow`/`whigh`).
- Done: K0 primitives `mw/ret/rt`, 512-token arrays, and the full
  mechanical lowering (including `u0076`, expression `if`s, band/arith
  helpers).  Lowered Tetris is 225 forms/218 symbols/max 242 tokens;
  K0SELF compiles it to an 11,943-byte TETRIS.XEX.
- Done: K0 has a four-page 1 KB code buffer at `$7600-$79FF`, 16-bit
  code/fixup/label positions, 64-entry tables, long conditional
  branches plus short `brs` expression branches, and literal
  `aset!`/`abyte` absolute addressing.  `misw`'s hidden BRK and the
  lowerer's `while`-body truncation are fixed.  K0: 32/32 tests; Stage-0
  image 18,671 bytes; self-host fixpoint 18,016 bytes (sha256
  `d89720a5...`, `cmp` identical; 33/33 tests).
- Tetris is built end-to-end: 229 forms, 222 symbols, max 242 tokens;
  `TETRIS.XEX` 22,587 bytes, segment `$2000-$782E`, below the `$8000`
  screen.  `build-tetris.sh` reproduces it.
- K0-built native game probes pass: `bounds` POKEY
  `[0,1,0,1,1,0]`, `clear-two` `[30,2,0,0,0]`, and all 27 non-music
  probes; the title screen
  renders its block-code wordmark.  Real CIOV now uses the correct
  `X=IOCB byte offset` (16/32); K0SELF compiles under atari800's real OS
  via `H1:` and sets the target `$0900=7`.  Next: DOS 2.5 (K0's tables
  at `$0800-$1BE0` overwrite DOS; relocate them above `$2000`), then
  Stage 2b layers.
