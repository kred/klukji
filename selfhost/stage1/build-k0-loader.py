#!/usr/bin/env python3
"""Build K0 with the $8000 overlay loader, using a verified K0SELF image."""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "stage1"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles  # noqa: E402

K0SELF = os.path.join(ROOT, "atari", "tests", "tmp", "selfstage1", "OUT.XEX")
OUT = os.path.join(ROOT, "atari", "tests", "tmp", "k0loader", "K0M4_LOADER.XEX")
WORK = os.path.join(ROOT, "atari", "tests", "tmp", "k0loader")
SRC = os.path.join(ROOT, "selfhost", "stage1", "compiler.s0")


def main():
    k0self = sys.argv[1] if len(sys.argv) > 1 else K0SELF
    out = sys.argv[2] if len(sys.argv) > 2 else OUT
    if not os.path.exists(k0self):
        print(f"missing K0SELF: {k0self}")
        return 1
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, "IN.S0"), "wb") as f:
        for line in open(SRC).read().splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    try:
        os.remove(os.path.join(WORK, "OUT.XEX"))
    except FileNotFoundError:
        pass
    mem, segs, run, raw = load_xex(k0self)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "IN.S0"), WORK)
    cpu.cio_hook = cio.handle
    cpu.run(250_000_000)
    print(f"marker {cpu.mem[53760]} error {cpu.mem[53761]} pc ${cpu.pc:04X} "
          f"steps {cpu.steps} read {cio.total_read}")
    path = os.path.join(WORK, "OUT.XEX")
    if cpu.mem[53760] != 42 or not os.path.exists(path):
        print("FAIL: loader K0 did not build")
        return 1
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.copyfile(path, out)
    print(f"wrote {out} ({os.path.getsize(out)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
