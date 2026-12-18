#!/bin/sh
# Build one example app with the on-target K0 compiler.
#
# Usage: build-app.sh APP [WORKDIR]
#
# APP is scribe, scribe2, abacus, or easel.  The script runs the host
# compiler's front end, lowers the resulting native forms to S0, compiles
# them with the loader K0, and links the app's read-only data segments.
#
# This is the app-side counterpart of build-tetris.sh.  It uses the same
# loader image, the same K0 source subset, and the same binary load file
# format as the self-hosted Tetris build.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
APP=${1:?usage: build-app.sh APP [WORKDIR]}
WORK=${2:-"$ROOT/atari/tests/tmp/k0app/$APP"}
K0=${K0:-"$ROOT/atari/tests/tmp/k0loader/K0M4_LOADER.COM"}

case "$APP" in
    scribe)
        LIBS="$ROOT/atari/hw-lib.scm $ROOT/atari/text-lib.scm"
        SRC="$ROOT/atari/scribe.scm"
        LIMIT=0x6000
        ;;
    scribe2)
        LIBS="$ROOT/atari/hw-lib.scm $ROOT/atari/text-lib.scm $ROOT/atari/font5x8.scm"
        SRC="$ROOT/atari/scribe2.scm"
        LIMIT=0x6600
        ;;
    abacus)
        LIBS="$ROOT/atari/hw-lib.scm $ROOT/atari/text-lib.scm"
        SRC="$ROOT/atari/abacus.scm"
        LIMIT=0x9900
        SCREEN=0x9E00
        ;;
    easel)
        LIBS="$ROOT/atari/hw-lib.scm $ROOT/atari/text-lib.scm"
        SRC="$ROOT/atari/easel.scm"
        LIMIT=0x8000
        ;;
    *)
        echo "unknown app: $APP" >&2
        exit 2
        ;;
esac

SCREEN=${SCREEN:-0x8000}

if [ ! -f "$K0" ]; then
    echo "missing K0 loader: $K0" >&2
    echo "build it with: python3 selfhost/stage1/build-k0-loader.py" >&2
    exit 1
fi
mkdir -p "$WORK"

echo "== native expansion =="
(cd "$ROOT/atari" && csi -s tools/dump-native.scm "$WORK/native.scm" $LIBS $SRC)

echo "== K0 lowering =="
python3 "$ROOT/selfhost/stage2/lowerers/lower-app.py" \
    "$WORK/native.scm" "$WORK/app.s0" "$WORK/app.data.json" --app "$APP" \
    --screen-base "$SCREEN"

echo "== K0 compile =="
python3 "$ROOT/selfhost/compile.py" \
    "$WORK/app.s0" -o "$WORK/app.com" --compiler "$K0" --limit "$LIMIT"

echo "== link data =="
python3 "$ROOT/selfhost/stage2/link-data.py" \
    "$WORK/app.com" "$WORK/app.data.json" "$WORK/$APP.com"

python3 - "$WORK/$APP.com" "$LIMIT" <<'PY'
import sys
sys.path.insert(0, "atari/tests")
from emu6502 import load_xex
path, limit = sys.argv[1], int(sys.argv[2], 0)
mem, segs, run, raw = load_xex(path)
code = [(a, a + len(d)) for a, b, d in segs if a == 0x2000]
if len(code) != 1:
    raise SystemExit(f"FAIL: expected one $2000 code segment in {path}")
code_start, code_end = code[0]
data = sorted((a, a + len(d)) for a, b, d in segs if a != 0x2000)
data_desc = ", ".join(f"${a:04X}-${e - 1:04X} ({e - a} B)"
                      for a, e in data) or "none"
print(f"{path}: {len(raw)} bytes, code ${code_start:04X}-"
      f"${code_end - 1:04X} ({code_end - code_start} B), data {data_desc}")
if code_end > limit:
    raise SystemExit(f"FAIL: code overlaps app memory at ${limit:04X}")
ranges = sorted([(code_start, code_end, "code")] +
                [(a, e, "data") for a, e in data])
for a, e, kind in ranges:
    if a < 0x1CFC:
        raise SystemExit(f"FAIL: {kind} segment ${a:04X}-${e - 1:04X} "
                         "enters DOS 2.5 memory below $1CFC")
    if a < 0xD000 and e > 0xC000:
        raise SystemExit(f"FAIL: {kind} segment ${a:04X}-${e - 1:04X} "
                         "overlaps XL/XE OS ROM at $C000-$CFFF")
for (a1, e1, k1), (a2, e2, k2) in zip(ranges, ranges[1:]):
    if a2 < e1:
        raise SystemExit(f"FAIL: {k1} segment ${a1:04X}-${e1 - 1:04X} "
                         f"overlaps {k2} segment ${a2:04X}-${e2 - 1:04X}")
print("PASS: code fits below the app's memory limit and segments are safe")
PY
