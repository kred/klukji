#!/usr/bin/env python3
"""Read a source stream larger than the old 255-byte buffer."""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
INPUT = os.path.join(SELF, ".reader-stream.in")
BUILD = os.path.join(SELF, ".reader-stream-build.scm")
RESIDENT = os.path.join(SELF, ".reader-stream.xex")
PARTITIONED = os.path.join(SELF, ".reader-stream-part.xex")
OUTPUT = os.path.join(SELF, ".reader-stream.out")
NUMBERS = list(range(1, 101))


def run(xex):
    spec = importlib.util.spec_from_file_location(
        "emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = mod.Cio(INPUT, OUTPUT)
    cpu.cio_hook = cio.handle
    cpu.run(50000000)
    return (cpu.mem[0x620] | (cpu.mem[0x621] << 8),
            cpu.mem[0x622] | (cpu.mem[0x623] << 8))


def main():
    text = " ".join(str(n) for n in NUMBERS) + "\n"
    if len(text) <= 255:
        raise SystemExit("stream probe is not larger than the old buffer")
    with open(INPUT, "w") as f:
        f.write(text)
    parts = []
    for name in ("native-runtime.scm", "symbol-runtime.scm", "ast-runtime.scm",
                 "reader-runtime.scm", "dos-input.scm",
                 "reader-stream-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD,
                    RESIDENT], check=True, stdout=subprocess.DEVNULL)
    expected = (len(NUMBERS), sum(NUMBERS))
    if run(RESIDENT) != expected:
        raise SystemExit("resident stream reader differs")
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "rd-datum,rd-list,rd-atom", PARTITIONED],
                   check=True, stdout=subprocess.DEVNULL)
    if run(PARTITIONED) != expected:
        raise SystemExit("bank-2 stream reader differs")
    print("reader-stream: %d bytes, %d numbers, resident and bank 2"
          % (len(text), len(NUMBERS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
