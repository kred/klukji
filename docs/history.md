# Project History

This is a concise record of the project's milestones and the design decisions
that shaped the current implementation. It is not a git log; the repository is
kept as a source snapshot.

## 1. Compiler and hardware library

The project began as a small Scheme-to-6502 compiler with a hardware library
for ANTIC mode 4. The first game was a playable Tetris with a 10×20 board,
seven pieces, a 7-bag, a HUD, and POKEY sound.

Early constraints that still hold:

- 8-bit unsigned values and modulo-256 arithmetic (explicit 16-bit words were
  added later);
- code linked at `$2000`, below the `$8000` screen;
- zero page as a finite language resource;
- a harness that runs generated 6502 in atari800 and reads POKEY registers.

## 2. Review-driven compiler fixes

A four-part review (compiler, hardware library, game, tests) found correctness
and safety issues. The fixes included:

- removing an unsafe raw-byte peephole optimizer;
- private, graph-colored parameter slots;
- argument staging and forward calls;
- an explicit recursion analysis, later extended to preserve re-entrant frames;
- zero-page allocation with diagnostics;
- corrected bank switching for 130XE/RAMBO/Compy;
- screen pointer preservation and clipping;
- an entry trampoline and guarded XEX writer;
- deterministic division by zero;
- duplicate label/procedure/parameter diagnostics.

The test suite grew alongside the fixes: byte-level tests, executable
semantics, emulator probes, and mutation testing.

## 3. Music, title, and game feel

The game gained:

- a quiet POKEY music loop (later replaced by a longer classical score);
- rotation/drop/line-clear effects on separate voices;
- a colorful title screen with a brick wordmark and tetromino lineup;
- an 8-frame lock window and 4-frame DAS;
- hard-drop cleanup (erase old screen cells before teleporting);
- a ghost landing indicator, hold, next preview, score/lines/level/high score.

## 4. Memory-conservative code generation

The compiler added safe structured reductions:

- literal `aset!`/`abyte`/`screen!` addressing;
- immediate operands for constants;
- shifts/masks for power-of-two multiply/divide/modulo;
- screen-pointer stores with clipping.

The game shrank substantially while gaining features. At this optimizer
milestone the build was 14,217 bytes, down from 19,503 before the second pass.

## 5. First-class functions, closures, and tail calls

The compiler added:

- `lambda` lifting and lexical capture analysis;
- 8-bit closure IDs and a 256-entry table at `$0B00-$1AFF`;
- `funcall` through a shared argument block;
- mutable per-closure captures written back on return;
- direct tail calls via `JMP`, including mutual tail recursion;
- `mem-read`/`mem-write` for computed page/offset addresses.

Only procedures actually used as values receive static closure entries. At
that milestone the game used a closure for its per-frame audio hook and
tail-called state loops; the current game uses a timer interrupt and no
closures.

## 6. Speed and level curve

The original gravity started at 10 frames per cell, much faster than classic
Tetris. A later 48-frame level-0 value made the opening feel sluggish, so the
current game uses a faster NES-inspired curve:

```text
30, 28, 26, 24, 22, 20, 18, 16, 14, 12, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1 frames/cell
```

Level rises every 10 lines. Held soft drop moves immediately, then one row
every other frame. A blocked soft drop waits for the lock window instead of
locking directly.

## 7. Visual polish

The playfield glyphs became beveled tiles: a 3×6 body, a cyan top cap, and a
background-colored right/bottom shadow. A 2×2 O now reads as four tiles instead
of two bars. Landed cells use a cap only when the cell above is empty; covered
cells use a flat bevel. Previews use the flat bevel.

The title wordmark was rebuilt as a 5×7 brick logo. The original R was drawn as
a P-shaped block, which made the title read “Tetpis”; the current R has a real
diagonal leg. Four 2×2 sparkles frame the wordmark.

## 8. Solid navy background and black well

The first background was a sparse dot lattice. It was replaced with a solid
navy `COLBK=$84`, then with a black playfield well while keeping the frame/HUD
navy.

Mode 4 has one background color, so the black well uses the four PMG players as
a mask behind the playfield:

- P0/P1/P2: 8 px at x60/68/76;
- P3: 16 px at x84;
- `COLPM0-3=0`, `PRIOR=4`, `GRACTL=2`;
- `DMACTL`/`SDMCTL=$3A` for single-line player DMA;
- visible player data starts at byte 32; the well fills screen scanlines
  16-175 (raw data 48-207).

The first PMG attempt enabled missile DMA (not player DMA) and did not update
the SDMCTL shadow, so the VBI reset DMACTL and the well showed flickering
missile garbage. It also used the wrong vertical offset. The current library
fixes all three and owns the PMG implementation; the game only calls
`init-pm`, `player-x!/size!/color!`, `player-fill!`, and `pm-priority!`.

PF2 was corrected from `$5C` (which renders as lavender/pink) to `$BC`
(green), matching the documented falling-piece role.

## 9. NEXT preview bug

The seven-bag originally shuffled only when the *next* piece was spawned. After
dealing the seventh piece, `bagidx` became 7; `next-type` returned the current
bag's first piece (already used), while the next spawn shuffled a new bag. The
NEXT preview was wrong once per bag.

The fix is to shuffle the next bag immediately after dealing the seventh piece
and reset `bagidx` to 0:

```scheme
(set! pt (abyte 2256 bagidx))
(set! bagidx (1+ bagidx))
(when (>= bagidx 7)
  (call init-bag)
  (set! bagidx 0))
```

`next-preview` forces the boundary and checks `[0,6,1]`.

## 10. Current state

```text
compiler-tests.scm:        140 passed, 0 failed
run_semantic_tests.py:      50 passed, 0 failed
game probes:                30 passed, 0 failed
hardware probes:            28 passed, 0 failed
mutation suite:             9/10 killed (90%)

code:                       $2000-$6E74, 20,085 bytes
zero page:                  73 / 75 bytes
```

The language expansion added explicit 16-bit words and word procedures,
characters, user macros, lists/strings/vectors, Atari OS decimal floats,
non-tail recursion, and re-entrant procedure frames.

A rendering fix followed: hard drop now erases the piece at the old **screen**
state (`opt/opx/...`), not at the logical position after a same-frame move or
rotation. The old code could leave stale falling-piece cells in the playfield
when hard drop followed a move. The `hard-drop-after-move` game probe covers
this case.

Known limits:

- byte and word representations are explicit; no numeric tower;
- collections use a 4 KB heap with no garbage collector;
- strings are immutable; no `string-append`/`string-set!`;
- floats require the Atari OS FP ROM and are decimal;
- word procedures are not first-class;
- macros are unhygienic and top-level only;
- 12 args/captures per closure, 256 closure IDs;
- the 6502 stack is 256 bytes, so deep non-tail recursion can overflow;
- fixed zero-page, `$7000` heap, and `$8000` code budgets;
- high score is session-only (no persistence).

## Design decisions worth keeping

1. **Mode 4 with one character per cell** keeps the 10×20 board near its true
   aspect and gives four colors without a bitmap mode.
2. **PMG behind the playfield** is more precise than a DLI for a black well;
   it does not steal a playfield color or change the HUD background.
3. **The library owns hardware protocols.** The game should call
   `init-pm`/`player-*`/`pm-priority!`, not write GTIA registers.
4. **Optimize instruction records, not raw bytes.** The first byte-level
   optimizer was removed after it deleted immediate operands. The current late
   pass decodes complete instructions, carries labels and fixups symbolically,
   and treats inline data as opaque.
5. **Every hardware claim gets a probe.** The monitor, POKEY recording, and
   collision registers are the authority.

## 11. Second-pass optimizer and whole-program DCE

A later review asked whether a real second pass could replace the removed
raw-byte optimizer. The answer was yes, provided the pass works on decoded
instruction records with symbolic labels and explicit inline-data ranges.

The compiler gained two late passes:

- **dead procedure elimination** after validation, with shared-global
  dependencies and DLI handlers as roots;
- **an instruction-record second pass** that relaxes long branches, threads
  jumps, removes dead tails, converts tail calls, and applies safe local
  peepholes.

The Tetris image went from 19,503 to 14,217 bytes with no source changes:
41 unused procedure definitions removed, 508 branches relaxed, 29
jump-to-return rewrites, 22 tail calls, 231 peepholes, and 21 dead
instructions. The new code ends at `$5788`, leaving about 10 KB below the
`$8000` screen instead of about 5 KB.

## 12. Universal display lists and the POKEY sequencer

The hardware library originally hard-coded one mode-4 display list and a
per-frame tone table. A later pass made both layers general:

- `display-list` is a compile-time form over the `dl-*` builder. It supports
  every ANTIC text and map mode, mixed regions, LMS placement, DLI bits, and
  single-LMS double-buffer patching. A line that would cross a 4K boundary is
  rejected rather than silently wrapped.
- The sound layer grew a four-track sequencer with a readable `song` notation,
  note/instrument/volume/decay events, looping, effects, and 16-bit paired
  bass. It runs from POKEY timer 2 at 122.65 Hz, not from the game loop.
- The compiler gained `(vector! address handler)` and absolute
  `lda`/`sta`/`ldx`/`ldy`/`stx`/`sty` forms so an interrupt handler can save
  and restore compiler temporaries. Macro expansion was also made syntax-aware:
  parameter lists and `let` binding names are no longer mistaken for zero-argument
  macro calls.

Tetris now loads a packed three-voice score and starts the timer once. The
music continues through title, play, pause, and game-over screens, and a DLI
can run at the same time. A later sound pass replaced the short noise-backed
loop with a 16-bar "Ode to Joy" arrangement (about 31 seconds per loop), added
an `M` music toggle, and removed the percussion. The opening gravity also moved
from 48 to 30 frames per cell. The build is 20,085 bytes with 73 of 75
zero-page bytes used; the extra size buys the generic display builder, the
sequencer, and the longer score.
The emulator suite grew display-list byte checks, 4K/overflow guard probes, a
pitch/transpose probe, an interrupt-during-spin test, a DLI+music coexistence
test, and a 16-bit bass test. A later review pass fixed capture write-back
through tail calls, funcall slot/frame analysis, semitone transpose, the 15 kHz
note table, scroll-shadow placement, and several validator bounds.

## 13. Native self-hosting

The compiler bootstraps on the target machine, but the first bootstrap was a
Tetris-shaped subset compiler.  The current bootstrap is a general compiler
core: it handles top-level definitions, byte and word procedures,
`let`/`let-word`, `if`/`cond`/`when`/`unless`/`while`, global initializer
expressions, labels, memory primitives, and byte/word arithmetic.  The host
compiler remains the full compiler with the optimizer, macros, closures,
strings, lists, vectors, floats, banks, and interrupts.

The native core uses the 130XE extended bank at `$4000-$7FFF` for procedure,
global, local, label, and source-label tables.  Table helpers stay below
`$4000`, select bank 1 through `PORTB`, access the table, and return to base
memory.  Compiler code runs at `$2000-$B3D5`; compiler globals live below
`$B800`, procedure frames start at `$B800`, scratch stacks sit at
`$BE00-$BEFF`, and DOS names/buffers/token data at `$BF20-$BF8F`.  Bank 1
holds symbol/label tables, bank 2 holds executable overlays, and bank 3 holds
procedure lengths and relocation records.  Target frame addresses are emitted into the output XEX
but are never written into live compiler memory, so the compiler and target
can share the same frame window.

Stage 1 is built by the host compiler.  Stage 1 builds stage 2 on an Atari
130XE under DOS 2.5, stage 2 builds stage 3, and stages 2 and 3 are
byte-identical (`6ab84529e80b763f323c343e86e961d95e7fac35`).  The same stage 2
builds the native Tetris source to a 24,580-byte XEX whose code segment ends
at `$7FF7`, below the mode-4 screen.  The Atari-built XEX matches the
Python-harness build byte for byte.

The compiler source itself is now R7RS plus a `platform-*` boundary.  The host
implementation lives in `atari/platform.scm`; the CHICKEN-only imports are
gone from `compiler.scm`.  Bank-2 overlay demos (`overlay-demo.scm` and
`overlay-trampoline.scm`) prove resident-to-overlay and overlay-to-resident
calls on a 130XE, including the bank-switching return-stub ABI.  A first
procedure partitioner (`partition.py`) reads bcomp's explicit
procedure-length and relocation tables from bank 3, moves multiple procedures
to a contiguous bank-2 overlay, relocates internal JSR/JMP targets, **removes
the moved bodies and compacts the resident image**, patches resident call
sites, installs descriptor and return stubs, and loads the overlay before the
program entry.  Overlay calls to any resident address use a
high-memory bank-switch trampoline and per-target thunks, because resident
table helpers may leave bank 1 or 3 selected.  The `cond` code generator
(`s-cond`) now runs from a 590-byte bank-2 overlay; the partitioned compiler
rebuilds itself and Tetris byte-identically, and it also ran under DOS 2.5 on
Atari800. (These legacy files were later removed from the tree when the K0
native compiler superseded this generation; they remain in git history.)
A native runtime (`native-runtime.scm`) allocates list, string, and
vector objects from an `$AD00` bump heap and passes its probe on Atari800.
The bootstrap now clears `named?` after entering a direct form, so nested
explicit calls work; it accepts byte `let*` and `case`; and `wlow`/`whigh`
produce word values in word context.  Native lowerings of the main
compiler's relative, absolute, and low/high-byte fixup passes run both resident
and from bank-2 overlays, resolving sample addresses and displacements.
Symbol-id lowerings of the optimizer's branch-inversion and
conditional-branch helpers also run resident and from bank 2; the latter builds
its opcode-id list through runtime symbol interning.  A reusable
symbol table interns equal strings into byte ids and maps them back through
`symbol->string`.  The simplified source-value layer tags pairs, strings,
vectors, numbers, and symbols so the native front end can type-check forms
without a full R7RS object runtime.  A native reader parses lists, numbers, symbols,
quotes, strings, vectors, characters, and hexadecimal literals into those
tagged values from an in-memory buffer or `D:INPUT.SCM`, and a tagged
branch-inversion pass consumes the result.  Nested lists use an explicit reader
stack, and `lower-expand-cond.py` extracts the compiler's real `expand-cond`
pass, lowers its quasiquotes, and runs it over the `alist-set!` and `compile-value` cond forms read
from DOS with output identical to the host compiler.  The reader also has a
streaming DOS mode with one-byte lookahead and reuses its atom buffer, so source
size is no longer capped at 255 bytes.  `lower-expand-quote.py`
does the same for `expand-quote`, including recursive list mapping; the native
DOS layer now writes bytes to `D2:OUTPUT.XEX` as well as reading
`D:INPUT.SCM`.  The native code emitter (`emit!`, `emit2!`, `here`) and a
platform bitwise/shift subset now run resident and from bank 2.  `map` and
`for-each` lambdas are lifted to native helpers with their read-only captures
passed as explicit arguments; the real `emit-save-frame!` function and a
capturing map lambda run resident and from bank 2.  Native closure values,
mutable capture boxes, and a generated dynamic `funcall1` now run the real
`filter-list` pass with two runtime-selected predicates.  A multi-pass image
containing `expand-cond`, `filter-list`, and `emit!` runs resident and from
bank 2.  The larger reader/DOS front end now uses a file-backed bank-2 overlay
loaded from `D:OVERLAY.BIN`; its cond path boots under DOS 2.5 and matches the
host result.  The recursive diagnostic serializer was replaced by an iterative structural
digest; the quote digest now matches the host on hardware.  A two-bank overlay
linker and loader were added; the emulator test passes, while the bank-1
hardware path still fails before output.  A fixed-size 8 KB bank-2 page loader
now avoids the DOS EOF one-byte bug in the emulator; its hardware readback is
still zero.  Word
equality now emits absolute comparisons and preserves its labels, so pointer
equality works for the native runtime.  The compiler's `fixup-position-map` named let is
lowered to a native loop and runs resident and from bank 2.  The full compiler
also preserves the current frame around non-tail `funcall` and fixes word
parameter spacing, so recursive word procedures with static and captured
predicate closures such as `all?`/`any?` work.  It is the first real `atari/compiler.scm` algorithm to execute in the
native toolchain; general closure/`let*`/`case` lowering is still missing.

The remaining gap is the full main compiler.  Its 5,409-line source uses
strings, lists, vectors, closures, floats, banks, and host-side macro
evaluation.  Those features do not fit in the resident code window with the
core; the next step is a segmented executable with cold feature code in
banked overlays and fixed trampolines.  The bootstrap memory map, build
commands, and verified hashes are in
[Build K0](selfhost/build.md); K0 later closed this gap and is described at
[Self-Hosting (K0)](selfhost/README.md).

## 14. Native applications

The toolchain moved beyond the game with three text/bitmap applications:

- **Scribe**, a 40-column screen editor with a 128-line line-pointer document,
  a filename prompt, and DOS 2.5 text save/load;
- **Abacus**, a 6×18 spreadsheet with labels, signed 16-bit values, cached
  recursive evaluation, cycle detection, and whole-range `SUM`/`AVG`/`MIN`/
  `MAX` functions;
- **Easel**, a 160×160 four-colour mode-E paint program with line, box, circle,
  bucket, PMG cursor, and MicroPainter `.MIC` save/load.

The applications exposed and fixed toolchain gaps: multiple library sources
in `build-game`, shared text/CIO helpers, a filename prompt that edits the CIO
name buffer in place, binary block CIO, inverse digits for menu bars, and a
mixed mode-E/mode-2 display list that handles the 4K bitmap boundary. Scribe
v2, the 64-column mode-15 editor, follows in section 15.

## 15. Scribe v2 and mode 15

Scribe v2 replaced the 40-column text screen with a 320×192 mode-15 bitmap
and a 5×8 cell:

- a 64×24 character grid, 192 lines of 64 columns, and a 21-row window;
- a row-major 4×6 public-domain font, pre-shifted pattern tables, and masks
  for the eight possible cell bit offsets;
- a 202-byte fixed display list with LMS reloads at `$A000` and `$B000`;
- dark/light themes by swapping COLPF1 and COLBK;
- 65-byte CIO records and the scratch move from `$1D80` to `$1DC0`.

The app exposed two toolchain gaps. `build-game` gained `-a` to set the static
arena limit, and the build now reports static arena usage, so a program can
reserve the space between its tables and its bitmap. The CIO record buffer was
enlarged to 65 bytes and the shared scratch moved out of its way.

## 16. K0 app compatibility

The on-target compiler and the example apps were brought together. K0 gained
the primitives the apps had been using only through the host compiler:

- `mread`, a dynamic memory read implemented by patching an absolute load;
- `bitop`, selecting AND/ORA/EOR with an operation byte;
- `sty` and `ldxa`, for the DOS CIO status path and absolute X loads;
- a procedure-address carry fix, so a body that starts on a page boundary
  gets the correct 16-bit address.

The compiler still self-compiles byte-identically. The loader stayed 20,478
bytes but its hash changed to
`9e812e56f6e747ad6413d3132f2ea325c7b5ab49d206befa9295c67b8d44ea5e`.
Procedure parameters moved from `$B300` to `$9C00` so Scribe v2's bitmap at
`$A000-$BE0F` no longer overlaps them. The K0 Tetris build changed to
`188bebd62f731807a6a19759ffd0a7e4020c4036e7eb1d72aca45465639e0a07`;
its boot still stops at `$041D`, a pre-existing failure.

On the app side, `lower-app.py` lowers the host compiler's expanded forms to
K0. It keeps locals and temporaries in a static arena at `$9900-$9DFF`, emits
strings and vectors as separate data segments, and splits large procedures.
Splitting now covers large `if` branches, `while` bodies, and conditions,
using result-flag slots to keep early `return`s correct. Helpers receive only
the parameters they use, which keeps the 256-byte parameter area from
overflowing on Easel. Every emitted form is held to 240 tokens.

`selfhost/stage2/build-app.sh` runs the whole pipeline. All four apps build
and pass their headless K0 tests:

| App | Code ends | Limit |
| --- | --- | --- |
| Scribe | `$5292` | `$6000` |
| Scribe v2 | `$6562` | `$6600` |
| Easel | `$7AA1` | `$8000` |
| Abacus | `$9821` | `$9900` |

Scribe v2 moved its document to `$6600` and its shifted-high table to
`$9F00` to make room for the larger K0 code. Easel moved its flood-fill stack
to `$8500`. Abacus moved its screen to `$9E00`, its display list to `$A200`,
and its cell storage to `$A300-$ABFF`. Its recursive evaluator required one
extra change: the current parser cell is kept in `pcell` and saved around
nested evaluation, because K0's parameter slots are static and a recursive
call reuses them.

Tetris remains the only K0 build that does not boot. The build is still a
useful size and self-hosting check.

## 17. Real-hardware app fixes

Running the apps with real keyboard playback on an XL/XE exposed several
memory and input bugs that the headless interpreter could not see:

- **Keyboard input.** The OS keyboard IRQ writes only the raw key code to `CH`
  (`$02FC`); `ATACHR` (`$02FB`) is filled by the OS `K:` handler. `read-ch` now
  polls `CH` and issues CIO GETCH on an IOCB #6 `K:` channel only when a key
  is pending, so Shift, Ctrl, arrows, Caps Lock, and repeat translation work
  on a real machine. The headless CIO harness now installs the XL/XE KEYDEF
  tables and translates raw keys the same way.
- **DOS memory.** Host-compiler word/string scratch, closure call state, and
  the `funcall` argument block moved out of DOS 2.5 resident memory
  (`$0700-$1CFB`) into page 6: `$0600-$0617`, `$0618-$061A`, and
  `$0620-$062B`. The closure table stays at `$0B00-$1AFF`.
- **Scribe v2 below OS ROM.** The document was reduced from 192 to 168 lines
  to free RAM below `$C000-$CFFF`; it occupies `$6600-$8FFF`, with the font
  relocated to `$9000-$92FF` and line tables to `$9300-$95FF`. Scribe v2 also
  redraws incrementally now: sparse line cells, cached status fields, a
  modified-marker-only title update, and a cached help bar keep typing
  responsive at 10–12-frame human key spacing.
- **Easel error flag.** `save-err` is a real `define-abs` variable instead of a
  hard-coded `$7E00` alias that collided with `cur-x`.
- **K0 apps on XL/XE.** `lower-app.py` had placed dynamic `screen!` row-offset
  tables at `$C500/$C520` (OS ROM, so writes vanished and reads returned ROM
  bytes); they now live at `$0680/$06A0` in page 6, matching the Tetris K0
  pipeline. Easel's linked data moved from `$C000` to `$7B00-$7D63`, Scribe
  v2's K0 font data uses `$9000-$92FF`, and `build-app.sh` now rejects code
  over the app limit, segments in OS ROM or DOS memory, and overlapping
  segments.

`make test-real-apps` boots the host apps as `AUTORUN.SYS` under DOS 2.5 in
atari800 with real keyboard event playback and verifies saved files and clean
disks; `make test-real-k0-apps` runs the same scenarios for the K0 builds.
Scribe v2 code is now `$2000-$587A` (14,459 bytes) on the host and
`$2000-$6556` (17,751 bytes) through K0; Easel data is at `$7B00-$7D63` in the
K0 build.

## 18. Publication

The project is published as **Klukji** at
<https://github.com/kred/klukji>. The name combines *kluk*, the cluck of a hen
in several European languages, with *ji* (鸡), Mandarin for “chicken.” The K
also matches the author's initial.
