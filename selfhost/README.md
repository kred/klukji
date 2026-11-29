# Native self-hosting build

`bcomp.scm` is a small Scheme compiler that runs on an Atari 130XE under
DOS 2.5.  The same executable compiles itself and the native Tetris source
described below.  The bootstrap host compiler in `../atari/compiler.scm` is
used once to build stage 1; every later stage is built on the Atari.

## Memory map used by bcomp

| Range | Use |
| --- | --- |
| `$2000-$9FFF` | generated code and target static frames (frame base `$9A00`) |
| `$9800-$984F` | DOS file-name buffers and byte buffer |
| `$A000-$AEFF` | parser/procedure/global/local tables |
| `$AF00-$B7FF` | generated-label address table |
| `$B7A0-$B8FF` | per-procedure label-slice table |
| `$B900-$BBFF` | source label table |
| `$BC00-$BD7F` | label / word / let scratch stacks |
| `$BF00-$BF6F` | DOS names and token buffer |
| `$C000-$FFFF` | ROM/banked area, not used |

The stage-1 executable is built with `define-abs` variables and static
procedure frames in `$9500-$95xx`; stage 2 receives its own frames from the
compiler at `$9A00`.  DMA is disabled at startup so code may cross `$8000`
while the compiler runs.

## Host-side steps

Build stage 1 with the host compiler:

```sh
cd ../atari
./build-game tests/empty.scm ../selfhost/bcomp.scm ../selfhost/bcomp-stage1.xex
```

Create the minified source that the Atari compiler reads (its name table is
eight characters):

```sh
cd ../selfhost
python3 rename_long.py bcomp.scm bcomp-self.scm
python3 minify.py bcomp-self.scm bcomp-self.min.scm
```

For the native Tetris source, expand the host macros (`song`,
`display-list`) and lower the host-only forms:

```sh
cd ../atari
csi -s ../selfhost/expand-native.scm
cd ../selfhost
python3 make-native.py tetris-expanded.scm tetris-native.scm
```

`make-native.py` hoists local `define`s, removes the interrupt-driven music
(the bootstrap compiler has no `vector!`/IRQ support), lowers `screen!` to
`mem-write`, prunes unreachable procedures, renames long identifiers, and
turns `(return (call ...))` into explicit `(return-t ...)` tail calls.

For a quick check without DOS, `emu-bcomp.py COMPILER.xex INPUT.scm OUT.xex`
runs the compiler under the Python 6502 harness and supplies `D:INPUT.SCM` /
`D2:OUTPUT.XEX` through a small CIO shim.

## Atari steps

`run-atari.sh` builds two 130K DOS 2.5 disks, boots the compiler with
`AUTORUN.SYS`, and extracts `D2:OUTPUT.XEX`.  It needs the `atr` disk tool and
the GNU `timeout` command; the DOS 2.5 ATR is deliberately not checked in:

```sh
./run-atari.sh ../.build/bcomp-stage1.xex bcomp-self.min.scm ../.build/stage2
./run-atari.sh ../.build/stage2/output.xex bcomp-self.min.scm ../.build/stage3
./run-atari.sh ../.build/stage2/output.xex tetris-native.scm ../.build/tetris
```

The script expects `atr` and `atari800` on `PATH` (or set `ATR` and
`ATARI800`) and a DOS 2.5 ATR at `dos25.atr` (or set `DOS25`).  One working
image is the Holmes CD `Dos 2.5.atr`
(`http://ftp.pigwa.net/stuff/collections/holmes%20cd/Holmes%201/ATR%20Programs/Applications%20A-Z/Dos%202.5.atr`);
run `atr image.atr ls -la` to confirm that `dos.sys` is present.  The image is
not checked in.  The Atari
programs halt in a one-instruction self-loop, so the emulator timeout is
normal.  Extract the output and compare hashes; the self-hosted stage 3 must
be byte-identical to stage 2, and the Tetris XEX must match the host-emulator
build.

## Verified hashes

With the source in this tree:

| Build | SHA-1 |
| --- | --- |
| stage 2 / stage 3 | `9873ecf051304f9053d374fc25e83f5df29032a9` |
| native Tetris XEX | `134f4a2d5f95d121a1d1ff9bbc3bd480f3d492b7` |

The native Tetris build keeps the full game, graphics, input, scoring, and
gravity; only the POKEY IRQ music is omitted.  It fits at `$2000-$7FEB`, so it
does not overlap the mode-4 screen at `$8000`.
