#!/bin/sh
# Build TETRIS.XEX through the self-hosted K0 compiler.
#
# Usage: build-tetris.sh [K0SELF.xex] [OUT.xex] [WORKDIR]
# Defaults: the verified loader K0, then
#           atari/tests/tmp/tetris/TETRIS.XEX, work in .../build.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
# The verified TETRIS.XEX is built by the loader K0.  Fall back to the
# bootstrap base K0SELF only when the loader image has not been built yet.
if [ $# -ge 1 ]; then
    K0SELF=$1
elif [ -f "$ROOT/atari/tests/tmp/k0loader/K0M4_LOADER.XEX" ]; then
    K0SELF="$ROOT/atari/tests/tmp/k0loader/K0M4_LOADER.XEX"
else
    K0SELF="$ROOT/atari/tests/tmp/selfstage1/OUT.XEX"
fi
OUT=${2:-"$ROOT/atari/tests/tmp/tetris/TETRIS.XEX"}
WORK=${3:-"$ROOT/atari/tests/tmp/tetris/build"}

if [ ! -f "$K0SELF" ]; then
    echo "missing K0SELF image: $K0SELF" >&2
    exit 1
fi
mkdir -p "$WORK"

python3 "$ROOT/selfhost/stage2/lowerers/lower-to-s0.py" \
    "$ROOT/selfhost/tetris-native.scm" "$WORK/tetris.s0"
rm -f "$WORK/OUT.XEX"
python3 "$ROOT/selfhost/stage1/self-compile.py" \
    "$K0SELF" "$WORK/tetris.s0" "$WORK" 1200000000
cp "$WORK/OUT.XEX" "$OUT"

python3 - "$OUT" <<'PY'
import sys
sys.path.insert(0, "atari/tests")
from emu6502 import load_xex

path = sys.argv[1]
mem, segs, run, raw = load_xex(path)
end = max(a + len(d) for a, b, d in segs)
print(f"TETRIS.XEX {len(raw)} bytes, segment ${run:04X}-${end - 1:04X}")
if end > 0x8000:
    raise SystemExit(f"FAIL: code overlaps screen memory at $8000 (end ${end - 1:04X})")
print("PASS: code fits below $8000")
PY
