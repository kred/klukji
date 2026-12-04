#!/usr/bin/env python3
"""Build the bank-2 cold-procedure prototype and compile a program."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BUILD_GAME = os.path.join(ROOT, "atari", "build-game")
OVERLAY_SRC = os.path.join(SELF, "bcomp-overlay2.scm")
STAGE0 = os.path.join(SELF, ".cold-stage0.xex")
SELF_SRC = os.path.join(SELF, ".cold-self.scm")
SELF_MIN = os.path.join(SELF, ".cold-self.min.scm")
STAGE1 = os.path.join(SELF, ".cold-stage1.xex")
STAGE1_OVL = STAGE1 + ".ovl"
WORDLET = os.path.join(SELF, ".cold-wordlet.xex")
STAGE2_RAW = os.path.join(SELF, ".cold-stage2-raw.xex")


def main():
    subprocess.run(
        [BUILD_GAME, "-l", "40960", "tests/empty.scm", OVERLAY_SRC, STAGE0],
        cwd=os.path.join(ROOT, "atari"), check=True,
        stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "rename_long.py"),
                    OVERLAY_SRC, SELF_SRC], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "minify.py"),
                    SELF_SRC, SELF_MIN], check=True,
                   stdout=subprocess.DEVNULL)

    part = subprocess.run(
        [PY, os.path.join(SELF, "partition.py"), STAGE0, SELF_MIN,
         "stmt-cas,stmt-let", STAGE1, "FILE"],
        check=True, capture_output=True, text=True)
    if "resident bytes saved" not in part.stdout:
        raise SystemExit(part.stdout + part.stderr)
    if not os.path.exists(STAGE1_OVL) or os.path.getsize(STAGE1_OVL) == 0:
        raise SystemExit("overlay file was not produced")

    subprocess.run(
        [PY, os.path.join(SELF, "emu-bcomp.py"), STAGE1,
         os.path.join(SELF, "word-let-test.scm"), WORDLET, STAGE1_OVL],
        check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(WORDLET)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(1000000)
    got = cpu.mem[0x600] | (cpu.mem[0x601] << 8)
    if got != 7:
        raise SystemExit("partitioned compiler output %d, want 7" % got)

    subprocess.run(
        [PY, os.path.join(SELF, "emu-bcomp.py"), STAGE1, SELF_MIN,
         STAGE2_RAW, STAGE1_OVL],
        check=True, stdout=subprocess.DEVNULL)
    raw2 = open(STAGE2_RAW, "rb").read()
    if len(raw2) == 0:
        raise SystemExit("partitioned stage1 produced no stage2")

    print("cold-overlay: %s" % part.stdout.strip())
    print("cold-overlay: partitioned stage1 compiled word-let -> 7")
    print("cold-overlay: overlay %d bytes, stage2 raw %d bytes (needs linkage)"
          % (os.path.getsize(STAGE1_OVL), len(raw2)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
