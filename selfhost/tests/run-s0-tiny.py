#!/usr/bin/env python3
"""Run the first Stage-0 rung: S0TINY.LST compiles hello.s0.

The check is intentionally narrow: one (poke addr value) form in, the exact
34-byte hello XEX out. This is the rung that proves the BASIC file path and
the XEX writer before symbols, expressions, or procedures exist.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "s0tiny")
LISTING = os.path.join(ROOT, "selfhost", "stage0", "S0TINY.LST")
SOURCE = os.path.join(ROOT, "selfhost", "stage0", "hello.s0")

EXPECTED = bytes.fromhex(
    "ffff 0020 1520 "
    "4c0320 a900 a200 9d0004 9d0005 e8 d0f7 a907 8d0006 60 "
    "e002 e102 0020"
)


def atari_eol(path, text):
    with open(path, "wb") as f:
        for line in text.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")


def main():
    os.makedirs(WORK, exist_ok=True)
    listing = os.path.join(WORK, "S0TINY.LST")
    open(listing, "w").write(open(LISTING).read().replace("D1:", "H1:"))
    atari_eol(os.path.join(WORK, "STAGE0.S0"), open(SOURCE).read())
    for f in ("OUT.XEX", "pokey.dat"):
        try:
            os.remove(os.path.join(WORK, f))
        except FileNotFoundError:
            pass
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen(
        ["atari800", "-xl", "-basic", "-nosound", "-turbo", "-windowed",
         "-H1", WORK, "-hreadwrite", "-pokeyrec", "-pokeyrec-interval", "20",
         "-pokeyrec-file", os.path.join(WORK, "pokey.dat"),
         "-run", listing],
        cwd=ATARI, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pokey = os.path.join(WORK, "pokey.dat")
    status = None
    deadline = time.time() + 60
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
    if status != 42:
        print(f"FAIL: BASIC status {status}")
        return 1
    out = os.path.join(WORK, "OUT.XEX")
    got = open(out, "rb").read()
    if got != EXPECTED:
        print(f"FAIL: OUT.XEX {len(got)} bytes, expected {len(EXPECTED)}")
        print(got.hex(" "))
        return 1
    print(f"ok: tiny Stage 0 -> {len(got)}-byte hello XEX")
    return 0


if __name__ == "__main__":
    sys.exit(main())
