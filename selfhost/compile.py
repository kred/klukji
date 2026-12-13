#!/usr/bin/env python3
"""Compile an S0 program with the on-target K0 compiler.

Usage:
    python3 selfhost/compile.py SOURCE.s0 [-o SOURCE.com] [--run]

K0 itself runs on an Atari.  This script runs the same compiler image in a
small Python 6502 emulator with DOS file calls, so you do not need an
emulator window, DOS, or CHICKEN Scheme to compile a program.

The first run builds the loader compiler image if it is missing.  The
overlay and the seed compiler are checked in.
"""
import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex  # noqa: E402

LOADER = os.path.join(ROOT, "atari", "tests", "tmp", "k0loader",
                      "K0M4_LOADER.COM")
BUILD = os.path.join(ROOT, "selfhost", "stage1", "build-k0-loader.py")
SELFCOMPILE = os.path.join(ROOT, "selfhost", "stage1", "self-compile.py")
EXPANDER = os.path.join(ROOT, "selfhost", "stage2", "expander.bin")


def build_compiler():
    if not os.path.exists(EXPANDER):
        sys.exit(f"missing {EXPANDER}; it is checked in, so restore it first")
    print("building the on-target compiler (first run)...", flush=True)
    rc = subprocess.call([sys.executable, BUILD])
    if rc != 0:
        sys.exit("could not build the on-target compiler")


def compile_source(source, compiler):
    work = os.path.join(ROOT, "atari", "tests", "tmp", "k0-compile",
                        os.path.splitext(os.path.basename(source))[0])
    os.makedirs(work, exist_ok=True)
    out = os.path.join(work, "OUT.COM")
    try:
        os.remove(out)
    except FileNotFoundError:
        pass
    proc = subprocess.run(
        [sys.executable, SELFCOMPILE, compiler, source, work],
        text=True, capture_output=True)
    if proc.returncode != 0 or not os.path.exists(out):
        tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-4:])
        sys.exit("K0 did not produce OUT.COM:\n" + tail +
                 "\nSee docs/reference/k0.md#errors-and-diagnostics "
                 "for the error codes.")
    return out


def main():
    ap = argparse.ArgumentParser(
        description="Compile an S0 program with the on-target K0 compiler.")
    ap.add_argument("source", help="S0 source file")
    ap.add_argument("-o", "--output", help="output binary load file (default: SOURCE.com)")
    ap.add_argument("--compiler", help="use a specific K0 image")
    ap.add_argument("--limit", type=lambda x: int(x, 0), default=0x8000,
                    help="maximum code end address (default $8000)")
    ap.add_argument("--run", action="store_true",
                    help="start atari800 on the compiled program")
    args = ap.parse_args()

    source = os.path.abspath(args.source)
    if not os.path.exists(source):
        sys.exit(f"missing source: {args.source}")
    compiler = args.compiler or LOADER
    if not os.path.exists(compiler):
        if args.compiler:
            sys.exit(f"missing compiler image: {args.compiler}")
        build_compiler()
    out = args.output or os.path.splitext(source)[0] + ".com"
    out = os.path.abspath(out)

    built = compile_source(source, compiler)
    _, segments, _, _ = load_xex(built)
    end = max(addr + len(data) for addr, _, data in segments)
    if end > args.limit:
        sys.exit(f"compiled code reaches ${end - 1:04X}, above the "
                 f"${args.limit:04X} code limit; split the program")
    shutil.copyfile(built, out)
    size = os.path.getsize(out)
    print(f"{os.path.basename(out)}: {size} bytes "
          f"($2000-${end - 1:04X})")
    print("OK: compiled with K0 (success marker 42)")

    if args.run:
        if not shutil.which("atari800"):
            sys.exit("compiled OK, but atari800 is not on PATH")
        print(f"running {out} ...")
        subprocess.call(["atari800", "-xl", "-nobasic", "-run", out])


if __name__ == "__main__":
    main()
