#!/bin/sh
# Build TETRIS.XEX through the self-hosted K0 compiler.
#
# Usage: build-tetris.sh [K0SELF.xex] [OUT.xex] [WORKDIR]
# Defaults: the current verified K0SELF image, then
#           atari/tests/tmp/tetris/TETRIS.XEX, work in .../build.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
K0SELF=${1:-"$ROOT/atari/tests/tmp/selfstage1/OUT.XEX"}
OUT=${2:-"$ROOT/atari/tests/tmp/tetris/TETRIS.XEX"}
WORK=${3:-"$ROOT/atari/tests/tmp/tetris/build"}

if [ ! -f "$K0SELF" ]; then
    echo "missing K0SELF image: $K0SELF" >&2
    exit 1
fi
mkdir -p "$WORK"

python3 "$ROOT/selfhost/k0/lower-to-s0.py" \
    "$ROOT/selfhost/tetris-native.scm" "$WORK/tetris.s0"
rm -f "$WORK/OUT.XEX"
python3 "$ROOT/selfhost/k0/self-compile.py" \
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
