#!/usr/bin/env python3
"""Run K0 on its own source and report progress / the generated compiler.

Usage: self-compile.py [compiler.com] [source.s0] [workdir] [max_steps]
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
sys.path.insert(0, os.path.join(ATARI, "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "stage1"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles, atari_eol  # noqa: E402


def main():
    compiler = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ATARI, "tests", "tmp", "k0loader", "K0M4_LOADER.COM")
    source = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        ROOT, "selfhost", "stage1", "compiler.s0")
    workdir = sys.argv[3] if len(sys.argv) > 3 else os.path.join(
        ATARI, "tests", "tmp", "self")
    max_steps = int(sys.argv[4]) if len(sys.argv) > 4 else 400_000_000

    os.makedirs(workdir, exist_ok=True)
    inp = os.path.join(workdir, "IN.S0")
    atari_eol(inp, open(source).read())
    out = os.path.join(workdir, "OUT.COM")
    for f in (out,):
        try:
            os.remove(f)
        except FileNotFoundError:
            pass

    mem, segs, run, raw = load_xex(compiler)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(inp, workdir)
    cpu.cio_hook = cio.handle

    chunk = 2_000_000
    done = 0
    while done < max_steps and not cpu.halted and cpu.mem[53760] != 42:
        cpu.run(done + chunk)
        done = cpu.steps
        print(f"steps {done:>10}  pc ${cpu.pc:04X}  marker {cpu.mem[53760]:3d}  "
              f"code {cpu.mem[53761]:3d}  src {cio.progress()}", flush=True)
        if cpu.mem[53760] == 200:
            break

    if cpu.mem[53760] != 42:
        print(f"FAILED: marker {cpu.mem[53760]}, fail-code {cpu.mem[53761]}, "
              f"pc ${cpu.pc:04X}, steps {done}")
        return 1
    if not os.path.exists(out):
        print("FAILED: K0 finished but wrote no OUT.COM")
        return 1
    print(f"OK: {out} {os.path.getsize(out)} bytes, steps {done}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
