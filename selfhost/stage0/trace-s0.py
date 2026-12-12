#!/usr/bin/env python3
"""Compile a source with the Stage-0 BASIC compiler and dump the binary load bytes.

Usage: trace-s0.py [SOURCE.s0]

Requires atari800.  The default source is the one-line hello program.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "trace-s0")
LISTING = os.path.join(ROOT, "selfhost", "stage0", "S0BAS.LST")
DEFAULT_SRC = os.path.join(ROOT, "selfhost", "stage0", "hello.s0")

sys.path.insert(0, os.path.join(ATARI, "tests"))
from emu6502 import load_xex  # noqa: E402


def atari_eol(path, text):
    with open(path, "wb") as f:
        for line in text.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")


def compile_source(src):
    os.makedirs(WORK, exist_ok=True)
    listing = os.path.join(WORK, "S0BAS.LST")
    open(listing, "w").write(open(LISTING).read().replace("D1:", "H1:"))
    atari_eol(os.path.join(WORK, "STAGE0.S0"), open(src).read())
    for f in ("TMP.S0", "OUT.COM", "pokey.dat"):
        try:
            os.remove(os.path.join(WORK, f))
        except FileNotFoundError:
            pass
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen(
        ["atari800", "-xl", "-basic", "-nosound", "-turbo", "-windowed",
         "-H1", WORK, "-hreadwrite",
         "-pokeyrec", "-pokeyrec-interval", "20",
         "-pokeyrec-file", os.path.join(WORK, "pokey.dat"),
         "-run", listing],
        cwd=ATARI, env=env, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    pokey = os.path.join(WORK, "pokey.dat")
    status = None
    deadline = time.time() + 90
    try:
        while time.time() < deadline:
            time.sleep(0.4)
            if os.path.exists(pokey):
                data = open(pokey, "rb").read()
                n = (len(data) // 9) * 9
                if n:
                    status = data[n - 9]
                    if status == 42 or status >= 128:
                        break
            if proc.poll() is not None:
                break
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    return status


def main():
    src = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC)
    if not os.path.exists(src):
        sys.exit(f"missing source {src}")
    if not os.path.exists(os.path.join(ATARI, "tests", "emu6502.py")):
        sys.exit("run this from the repository")
    status = compile_source(src)
    if status != 42:
        sys.exit(f"Stage-0 compile failed: pokey {status}")
    out = os.path.join(WORK, "OUT.COM")
    mem, segs, run, raw = load_xex(out)
    print(f"OUT.COM: {len(raw)} bytes, run ${run:04X}")
    for addr, _, data in segs:
        print(f"  segment ${addr:04X}-${addr + len(data) - 1:04X} "
              f"({len(data)} bytes)")
    data = segs[0][2]
    for i in range(0, len(data), 8):
        chunk = data[i:i + 8]
        print(f"    ${0x2000 + i:04X}: " + " ".join(f"{b:02X}" for b in chunk))


if __name__ == "__main__":
    main()
