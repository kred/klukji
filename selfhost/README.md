# Native self-hosting compiler core

`bcomp.scm` is the portable, self-hosting core of the Klukji compiler.  It is a
general compiler for the core Klukji language, not a Tetris-specific code
generator: it handles top-level definitions, byte and word procedures,
`let`/`let-word`, `if`/`cond`/`when`/`unless`/`while`, global initializer
expressions, labels, memory primitives, and the byte/word arithmetic forms.
The host compiler in `../atari/compiler.scm` remains the full compiler with
the optimizer, macros, closures, strings, lists, vectors, floats, banks, and
interrupt support.

The core is compiled once by the host compiler (stage 1).  Stage 1 compiles
itself on a 130XE under DOS 2.5 (stage 2), and stage 2 compiles itself again
(stage 3).  Stages 2 and 3 are byte-identical.  The same stage-2 executable
also builds the native Tetris source.

## Memory map

The compiler uses the 130XE's extended 16K bank at `$4000-$7FFF` for its
tables.  Table helpers are deliberately placed below `$4000`; they select
bank 1, access the table, and return to base memory.  `D4` must be zero while
bank 1 is selected, so the helpers write `PORTB` carefully rather than only
changing the bank bits.

| Range | Use |
| --- | --- |
| `$2000-$AF75` | compiler code (stage 2; grows upward) |
| `$AFFF-$AFxx` | compiler globals (downward from `$B000`) |
| `$B000-$B9FF` | procedure frames (upward from `$B000`) |
| `$B500-$B6FF` | label/word/let scratch stacks |
| `$B700-$B77F` | DOS names, byte buffer, and token buffer |
| `$4000-$7FFF` bank 1 | procedure/global/local tables, labels, slices, source labels |
| `$4000-$7FFF` bank 2 | procedure code lengths and relocation records |

The target program's frames are allocated at the same `$B000` base.  That is
safe because frame addresses are only emitted into the output XEX; the
compiler never writes target frames into live memory.  The Tetris XEX keeps
its code below the screen at `$8000` (last byte `$7FF7`).

## Host-side build

```sh
cd ../atari
./build-game tests/empty.scm ../selfhost/bcomp.scm ../selfhost/bcomp-stage1.xex

cd ../selfhost
python3 rename_long.py bcomp.scm bcomp-self.scm
python3 minify.py bcomp-self.scm bcomp-self.min.scm
```

The native Tetris source is still produced by host macro expansion and
lowering; see `expand-native.scm` and `make-native.py`:

```sh
cd ../atari
csi -s ../selfhost/expand-native.scm
cd ../selfhost
python3 make-native.py tetris-expanded.scm tetris-native.scm
```

## Atari build

`run-atari.sh` builds two 130K DOS 2.5 disks, boots the compiler with
`AUTORUN.SYS`, and extracts `D2:OUTPUT.XEX`:

```sh
./run-atari.sh ../.build/bcomp-stage1.xex bcomp-self.min.scm ../.build/stage2
./run-atari.sh ../.build/stage2/output.xex bcomp-self.min.scm ../.build/stage3
./run-atari.sh ../.build/stage2/output.xex tetris-native.scm ../.build/tetris
```

The script needs `atr` and `atari800` on `PATH` (or set `ATR` and
`ATARI800`) plus a DOS 2.5 ATR containing `dos.sys` (set `DOS25`).  One
working image is the Holmes CD `Dos 2.5.atr`
(`http://ftp.pigwa.net/stuff/collections/holmes%20cd/Holmes%201/ATR%20Programs/Applications%20A-Z/Dos%202.5.atr`).
The image is not checked in.  The emulator timeout is normal: the compiler
finishes by entering a one-instruction self-loop.

For a quick check without DOS, `emu-bcomp.py COMPILER.xex INPUT.scm OUT.xex`
runs the compiler under the Python 6502 harness with a CIO shim.  The harness
models the 130XE bank at `$4000-$7FFF`.

## Verified on Atari800 (130XE, DOS 2.5)

| Build | SHA-1 |
| --- | --- |
| stage 1 (host-built) | `d02a76343dc46c47ed1fbf7ad109938e4f58fa67` |
| stage 2 / stage 3 | `3a862fcf0f39c53345df49dfff8b08639d0eeff1` |
| native Tetris XEX | `54c7825789229930c01694ebae3a0d774a2cc1b3` |

Stage 2 is 36,738 bytes of code plus the RUNAD segment.  The native Tetris
XEX is 24,580 bytes and its code segment ends at `$7FF7`, below the mode-4
screen.  The Atari-built XEX matches the Python-harness build byte for byte.

## Native runtime

`native-runtime.scm` provides the first heap objects: list cells, strings, and
vectors, with a bump arena at `$AD00`.  The compiler maps direct `cons`,
`car`, `cdr`, `string-*`, and `vector-*` forms to these runtime procedures.
The probe is compiled by stage 1 and run on the Atari:

```sh
make -C selfhost test-runtime
# runtime: list/string/vector heap objects OK
```

Expected probe bytes at `$0600`:

```text
11 22 05 45 02 34 12 78 56
```

## Banked overlay call path

`overlay-demo.scm` copies a nine-byte routine into 130XE bank 2 at `$4000`,
selects bank 2, calls it, and returns to base memory.  It verifies the call
path a segmented compiler will use:

```sh
make -C selfhost test-overlay
# overlay: resident call into bank 2 returned 5
# overlay: bank 2 called back into resident code; result 11
```

`overlay-trampoline.scm` exercises both directions: resident code switches to
bank 2 and calls an overlay, and the overlay calls a resident routine through
the `$0540` trampoline before returning to base memory.  Both demos were also
run through Atari800 under DOS 2.5.

## First procedure partitioner

`partition.py` reads bcomp's procedure map, moves one or more procedures into
a contiguous bank-2 overlay, relocates internal JSR/JMP targets, installs
resident descriptor/trampoline/return stubs, and adds a loader that copies
the overlay image from `$AE00` to `$4000`:

```sh
make -C selfhost test-partition
# partitioned inc, twice-in (43 overlay bytes at $4000)
# partition: inc/twice-inc ran from bank 2 and returned 42
```

```sh
make -C selfhost test-partition-cross
# partition-cross: overlay called hidden resident code and returned 42
```

It supports relative branches, internal JSR/JMP relocation, and overlay calls
into hidden resident code through the `$0700` cross-bank trampoline and
per-target overlay thunks.  The next linker step is partitioning compiler
passes and adding the remaining language features.

## Remaining gap to the full main compiler

The full `../atari/compiler.scm` is 5,404 lines and depends on CHICKEN for
file I/O, macro evaluation, and the optimizing back end.  It also uses
strings, lists, vectors, closures, floats, bank switching, and IRQ handlers.
Those features do not fit in the roughly 32 KB resident code window together
with the compiler core.  The next architectural step is a segmented
executable: keep parsing/validation/tables resident and place cold feature
code (macro expansion, strings/lists/vectors, closures, floats) in banked
overlays with fixed trampolines.  Until that linker/overlay layer exists,
`bcomp.scm` is the self-hosted core, and the full compiler remains the host
tool.
