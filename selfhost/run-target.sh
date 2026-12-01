#!/bin/zsh
# Boot a target XEX with DOS 2.5, feed D:INPUT.SCM, extract D2:OUTPUT.XEX.
#
#   ATR=/path/to/atr DOS25=/path/to/dos25.atr \
#     ./run-target.sh TARGET.xex INPUT.scm OUTDIR [SECONDS]
set -eu
ROOT=${0:A:h:h}
abspath() { case "$1" in /*) print -r -- "$1";; *) print -r -- "$PWD/$1";; esac }
TARGET=$(abspath "${1:?target xex}")
INPUT=$(abspath "${2:?input source}")
OUTDIR=$(abspath "${3:?output directory}")
WAIT=${4:-300}
ATR=${ATR:-atr}
[[ "$ATR" == */* ]] && ATR=$(abspath "$ATR")
ATARI800=${ATARI800:-atari800}
[[ "$ATARI800" == */* ]] && ATARI800=$(abspath "$ATARI800")
DOS25=$(abspath "${DOS25:-$ROOT/selfhost/dos25.atr}")

if [[ ! -f "$DOS25" ]]; then
  print -u2 "missing DOS 2.5 image: $DOS25"
  exit 2
fi

WORK=$ROOT/selfhost/.work-target
rm -rf "$WORK"
mkdir -p "$WORK" "$OUTDIR"
cd "$WORK"
"$ATR" "$DOS25" get dos.sys >/dev/null 2>&1 || {
  print -u2 "could not extract dos.sys from DOS25 image"
  exit 2
}

python3 - "$DOS25" "$WORK/disk1.atr" "$WORK/disk2.atr" <<'PY'
import sys
from pathlib import Path
src = Path(sys.argv[1]).read_bytes()
hdr = bytearray(16)
hdr[:8] = src[:8]
for path in sys.argv[2:]:
    Path(path).write_bytes(hdr + bytearray(92160))
PY

"$ATR" disk1.atr mkfs dos2.5 >/dev/null
"$ATR" disk1.atr put dos.sys DOS.SYS >/dev/null
"$ATR" disk1.atr put "$TARGET" AUTORUN.SYS >/dev/null
"$ATR" disk1.atr put "$INPUT" INPUT.SCM >/dev/null
if [[ -f "$TARGET.ovl2" ]]; then
  "$ATR" disk1.atr put "$TARGET.ovl2" OVERLAY.BIN >/dev/null
elif [[ -f "$TARGET.ovl" ]]; then
  "$ATR" disk1.atr put "$TARGET.ovl" OVERLAY.BIN >/dev/null
fi
if [[ -f "$TARGET.ovl1" ]]; then
  "$ATR" disk1.atr put "$TARGET.ovl1" OVL1.BIN >/dev/null
fi
if [[ -f "$TARGET.p0" ]]; then
  "$ATR" disk1.atr put "$TARGET.p0" P0.BIN >/dev/null
fi
python3 - "$DOS25" "$WORK/disk1.atr" <<'PY'
import sys
from pathlib import Path
src = Path(sys.argv[1]).read_bytes()
p = Path(sys.argv[2])
b = bytearray(p.read_bytes())
b[16:16+384] = src[16:16+384]
p.write_bytes(b)
PY

"$ATR" disk2.atr mkfs dos2.5 >/dev/null

set +e
env SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
  "$ATARI800" disk1.atr disk2.atr -xe -nosound -windowed -turbo >/dev/null 2>&1 &
EMU=$!
STATUS=124
END=$((SECONDS + WAIT))
while kill -0 "$EMU" 2>/dev/null && (( SECONDS < END )); do
  if "$ATR" "$WORK/disk2.atr" ls 2>/dev/null | grep -qi 'output\.xex'; then
    sleep 1
    kill -TERM "$EMU" 2>/dev/null
    STATUS=0
    break
  fi
  sleep 2
done
wait "$EMU" 2>/dev/null
if (( STATUS != 0 )); then
  kill -TERM "$EMU" 2>/dev/null
  wait "$EMU" 2>/dev/null
fi
set -e
print "emulator status: $STATUS"

cd "$OUTDIR"
rm -f output.xex
"$ATR" "$WORK/disk2.atr" get output.xex
ls -l output.xex
