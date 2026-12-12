#!/usr/bin/env python3
"""Run the K0 M3b procedure/control-flow fixtures against a K0 image.

Usage: run-m4-tests.py [K0.xex]

Each fixture compiles a small source and checks a byte in the generated XEX
when it runs.  The default compiler image is the loader built by
selfhost/stage1/build-k0-loader.py; pass a different image as argv[1].
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
K0DIR = os.path.join(ROOT, "selfhost", "stage2")
WORK = os.path.join(ATARI, "tests", "tmp", "m4")
sys.path.insert(0, os.path.join(ATARI, "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "stage1"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles, atari_eol  # noqa: E402

# fixture, expected address, expected value
TESTS = [
    ("m4-test.s0", 2304, 7),
    ("m4-nested.s0", 2304, 10),
    ("m4-forward.s0", 2304, 6),
    ("m4-add.s0", 2304, 7),
    ("m4-ret.s0", 2304, 5),
    ("m4-set.s0", 2304, 7),
    ("m4-if.s0", 2304, 7),
    ("m4-while.s0", 2304, 10),
    ("m4-cf.s0", 2304, 10),
    ("m4-multiline.s0", 2304, 7),
    ("m4-three.s0", 2304, 6),
    ("m4-jsr.s0", 2304, 1),
    ("m4-ldxonly.s0", 2304, 1),
    ("m4-jsronly.s0", 2304, 1),
    ("m4-abval.s0", 2304, 10),
    ("m4-wand.s0", 2304, 3),
    ("m4-wnest.s0", 2304, 4),
    ("m4-wi.s0", 2304, 4),
    ("m4-ifelse1.s0", 2304, 7),
    ("m4-ifelse2.s0", 2304, 9),
    ("m4-ifelse3.s0", 2304, 9),
    ("m4-aset.s0", 2305, 42),
    ("m4-beginf.s0", 2304, 0),
    ("m4-memwrite.s0", 2305, 42),
    ("m4-memwrite2.s0", 2304, 7),
    ("m4-return.s0", 2304, 7),
    ("m4-tailcall.s0", 2304, 6),
    ("m4-rt2.s0", 2304, 5),
    ("m4-rtn.s0", 2304, 13),
    ("m4-retargs.s0", 2304, 15),
    ("m4-elsebegin.s0", 2304, 9),
    ("m4-begincalls.s0", 2304, 9),
    ("m4-thenbegin.s0", 2304, 9),
    ("m4-defskip.s0", 2304, 11),
]


def run_one(k0, src, work, addr, want):
    os.makedirs(work, exist_ok=True)
    inp = os.path.join(work, "IN.S0")
    atari_eol(inp, open(os.path.join(ROOT, "selfhost", "tests", src)).read())
    out = os.path.join(work, "OUT.COM")
    try:
        os.remove(out)
    except FileNotFoundError:
        pass
    mem, segs, run, raw = load_xex(k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(inp, work)
    cpu.cio_hook = cio.handle
    cpu.run(10_000_000)
    if cpu.mem[53760] != 42:
        return False, f"compiler marker {cpu.mem[53760]} code {cpu.mem[53761]}"
    if not os.path.exists(out):
        return False, "no OUT.COM"
    omem, oseg, orun, oraw = load_xex(out)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(10000)
    got = ocpu.mem[addr]
    return got == want, f"${addr:04X}={got} want {want}"


def main():
    k0 = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ATARI, "tests", "tmp", "k0loader", "K0M4_LOADER.XEX")
    if not os.path.exists(k0):
        print(f"missing K0 image {k0}; run build-k0-loader.py")
        return 1
    passed = 0
    for src, addr, want in TESTS:
        ok, msg = run_one(k0, src, WORK, addr, want)
        print(("ok   " if ok else "FAIL ") + src + " :: " + msg)
        passed += ok
    print(f"m4-tests: {passed}/{len(TESTS)} passed")
    return 0 if passed == len(TESTS) else 1


if __name__ == "__main__":
    sys.exit(main())
