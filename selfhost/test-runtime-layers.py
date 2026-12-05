#!/usr/bin/env python3
"""Compile quote/list and make-vector layers with the compact compiler."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BUILD_GAME = os.path.join(ROOT, "atari", "build-game")
STAGE0 = os.path.join(SELF, ".layers-stage0.xex")


def build_stage0():
    subprocess.run(
        [BUILD_GAME, "-l", "45056", "tests/empty.scm",
         os.path.join(SELF, "bcomp-overlay2.scm"), STAGE0],
        cwd=os.path.join(ROOT, "atari"), check=True,
        env=dict(os.environ, KLUKJI_ABS_BASE="43008"),
        stdout=subprocess.DEVNULL)


def run_case(name, sources, want):
    desugared = os.path.join(SELF, ".layers-" + name + ".scm")
    full = os.path.join(SELF, ".layers-" + name + "-full.scm")
    out = os.path.join(SELF, ".layers-" + name + ".xex")
    subprocess.run(
        ["csi", "-s", os.path.join(SELF, "desugar-named-let.scm"),
         os.path.join(SELF, name + ".scm"), desugared, "40960"],
        check=True, stdout=subprocess.DEVNULL)
    with open(full, "w") as dst:
        for src in sources:
            with open(os.path.join(SELF, src)) as inp:
                dst.write(inp.read())
        with open(desugared) as inp:
            dst.write(inp.read())
    subprocess.run(
        [PY, os.path.join(SELF, "emu-bcomp.py"), STAGE0, full, out],
        check=True, stdout=subprocess.DEVNULL)
    mem, segs, run, raw = load_xex(out)
    base = 40960
    blob_path = desugared + ".const"
    if os.path.exists(blob_path):
        for i, b in enumerate(open(blob_path).read().split()):
            mem[base + i] = int(b)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(2000000)
    got = list(cpu.mem[0x600:0x600 + len(want)])
    if got != want:
        raise SystemExit("%s output %s, want %s" % (name, got, want))
    print("runtime-layer %s -> %s" % (name, want))


def main():
    build_stage0()
    run_case("quote-list-test", ["native-runtime.scm", "make-vector-runtime.scm"], [2, 0])
    run_case("make-vector-test",
             ["native-runtime.scm", "make-vector-runtime.scm"], [9, 0])
    run_case("symbol-quote-test2",
             ["native-runtime.scm", "symbol-runtime.scm"], [1, 1, 1])
    run_case("string-vector-quote-test",
             ["native-runtime.scm", "symbol-runtime.scm"], [98, 9, 104])
    run_case("symbol-runtime-test",
             ["native-runtime.scm", "symbol-runtime.scm"],
             [97, 98, 1, 1, 1, 1])
    run_case("host-ho-test",
             ["native-runtime.scm", "symbol-runtime.scm",
              "make-vector-runtime.scm"],
             [7, 0, 6, 0])
    run_case("scoped-atari-test",
             ["native-runtime.scm", "symbol-runtime.scm",
              "make-vector-runtime.scm"],
             [63, 0, 222, 0, 3, 0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
