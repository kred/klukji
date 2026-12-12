#!/bin/sh
# Compile the full lowered TETRIS source under DOS 2.5 on an ATR.
#
# Usage: run-dos25.sh [compiler.xex] [source.s0] [overlay.bin]
# Compile an S0 source under DOS 2.5 and read OUT.COM back.
# Defaults: the verified loader K0, the lowered Tetris, and expander.bin.
# Requires the DOS-disk tool 'atr' (ATR=... to override).
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
ATR=${ATR:-"$ROOT/.opencode/tmp/atari-tools/atr"}
if [ $# -ge 1 ]; then
    K0SELF=$1
elif [ -f "$ROOT/atari/tests/tmp/k0loader/K0M4_LOADER.XEX" ]; then
    K0SELF="$ROOT/atari/tests/tmp/k0loader/K0M4_LOADER.XEX"
else
    K0SELF="$ROOT/selfhost/stage1/K0SELF.XEX"
fi
DEFAULT_SRC="$ROOT/atari/tests/tmp/tetris/build/tetris.s0"
SRC=${2:-"$DEFAULT_SRC"}
OVERLAY=${3:-"$ROOT/selfhost/stage2/expander.bin"}
WORK="$ROOT/atari/tests/tmp/dos25tetris"
DOS="$ROOT/selfhost/dos25.atr"

if [ ! -x "$ATR" ]; then
    echo "missing atr tool: $ATR (set ATR=...)" >&2
    exit 1
fi
if [ ! -f "$K0SELF" ] || [ ! -f "$SRC" ]; then
    echo "missing compiler or source: $K0SELF / $SRC" >&2
    exit 1
fi
if [ ! -f "$DOS" ]; then
    echo "missing DOS 2.5 image: $DOS" >&2
    exit 1
fi
mkdir -p "$WORK"
cp "$DOS" "$WORK/dos.atr"
for f in setup.com diskfix.com copy32.com ramdisk.com; do
    "$ATR" "$WORK/dos.atr" rm "$f" >/dev/null 2>&1 || true
done
"$ATR" "$WORK/dos.atr" put "$K0SELF" AUTORUN.SYS
"$ATR" "$WORK/dos.atr" put -l "$SRC" IN.S0
if [ -f "$OVERLAY" ]; then
    "$ATR" "$WORK/dos.atr" put "$OVERLAY" LAYER1.BIN
fi
rm -f "$WORK/pokey.dat" "$WORK/OUT.COM"

cd "$ROOT/atari"
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
    timeout 240 atari800 -xl -nobasic -windowed -nosound -turbo \
    -d1 "$WORK/dos.atr" \
    -pokeyrec -pokeyrec-interval 20 -pokeyrec-file "$WORK/pokey.dat" \
    >/dev/null 2>&1 || true
cd "$ROOT"

if [ ! -f "$WORK/pokey.dat" ]; then
    echo "FAIL: no POKEY trace" >&2
    exit 1
fi
python3 - "$WORK/pokey.dat" <<'PY'
import sys
d = open(sys.argv[1], "rb").read()
n = (len(d) // 9) * 9
frame = list(d[n - 9:n]) if n else []
print("DOS 2.5 final POKEY frame", frame)
if not frame or frame[0] != 42:
    raise SystemExit("FAIL: K0 did not finish (marker 42)")
PY

"$ATR" "$WORK/dos.atr" ls -l | sed -n '1,12p'
"$ATR" "$WORK/dos.atr" get out.com "$WORK/OUT.COM"
if [ "$SRC" = "$DEFAULT_SRC" ] && [ -f "$ROOT/atari/tests/tmp/tetris/TETRIS.XEX" ]; then
    shasum -a 256 "$WORK/OUT.COM" "$ROOT/atari/tests/tmp/tetris/TETRIS.XEX"
    cmp "$WORK/OUT.COM" "$ROOT/atari/tests/tmp/tetris/TETRIS.XEX" &&
        echo "PASS: DOS-built OUT.COM is byte-identical to the PC-side TETRIS.XEX build"
else
    shasum -a 256 "$WORK/OUT.COM"
    echo "DOS-built OUT.COM: $WORK/OUT.COM"
fi
