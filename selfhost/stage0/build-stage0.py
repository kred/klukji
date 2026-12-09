#!/usr/bin/env python3
"""Build K0 with the BASIC Stage 0 compiler, then run K0 on hello.s0."""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "k0")
LISTING = os.path.join(ROOT, "selfhost", "stage0", "S0BAS.LST")
K0SRC = os.path.join(ROOT, "selfhost", "stage0", "stage0.s0")


def main():
    os.makedirs(WORK, exist_ok=True)
    listing = os.path.join(WORK, "S0BAS.LST")
    open(listing, "w").write(open(LISTING).read().replace("D1:", "H1:"))
    with open(os.path.join(WORK, "IN.S0"), "wb") as f:
        for line in open(K0SRC).read().splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
    for f in ("TMP.S0", "OUT.XEX", "pokey.dat"):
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
    deadline = time.time() + 120
    try:
        while time.time() < deadline:
            time.sleep(0.5)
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
        print(f"Stage 0 failed to build K0: pokey {status}")
        return 1
    k0 = os.path.join(WORK, "K0BASIC.XEX")
    shutil.copyfile(os.path.join(WORK, "OUT.XEX"), k0)
    print(f"K0BASIC.XEX: {os.path.getsize(k0)} bytes")
    return subprocess.call([sys.executable,
                            os.path.join(ROOT, "selfhost", "native", "tests", "run-k0.py"),
                            k0])


if __name__ == "__main__":
    sys.exit(main())
