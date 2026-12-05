# Self-hosting plan, v2 (restart)

Goal: a small Scheme compiler that compiles `hw-lib` + `tetris-atari` on a
130XE with DOS 2.5, and also runs on a host under CHICKEN/R7RS. Not a shrunk
`atari/compiler.scm`.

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
  ~238 defines, no macros/closures/floats/optimizer. Build exactly that.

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

### Stage 1 — K0 compiler (`selfhost/k0/k0.s0`)

Minimal compiler written in the S0 subset itself, ≤ 1500 lines, ≤ 64 KB
source, CHICKEN-clean (R7RS base only, no `import` beyond
`(scheme base/read/file/write/process-context)` on host shim).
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

### Stage 2 — Tetris on hardware (`selfhost/k0/build-tetris.sh`)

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

## Execution rules (for the implementer)

1. One stage at a time; do not touch the next stage until acceptance passes.
2. Every change: `cd atari && make test`; game/hw change also
   `make test-emulator`. No new XEX expectation files.
3. Work under the tree (`atari/basic/`, `selfhost/k0/`); never `/tmp`;
   delete scratch files. Never `pkill atari800`; own PID/files only.
4. Budgets are hard: S0 listing < 8 KB, K0 source ≤ 64 KB, K0 binary
   ≤ 32 KB + 8 KB tables. If over, cut a form, never enlarge a table.
5. Keep `main` green; do experiments on `k0-boot` branch.
6. Order of first 10 tasks: (1) branch + dirs, (2) `hello.s0` fixture,
   (3) S0 form spec (1 page), (4-6) BASIC reader/gen/XEX writer,
   (7) BASIC hello probe, (8) K0 `read.s0`, (9) K0 `gen.s0`,
   (10) K0 self-host script. Stop after each and show evidence
   (command output / dump / hash).
