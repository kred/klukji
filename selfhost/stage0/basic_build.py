#!/usr/bin/env python3
"""Run the Atari BASIC Stage-0 compiler on one S0 source file.

The listing and source are copied into a host-device directory, the BASIC
program is started with atari800, and the harness waits for the POKE 53760
status byte. D1: names become H1: so DOS file I/O is served by the host
directory instead of a disk image.
"""
import os
import shutil
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
LISTING = os.path.join(ROOT, "selfhost", "stage0", "S0BAS.LST")


def atari_eol(path, text):
    with open(path, "wb") as f:
        for line in text.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")


def compile_with_basic(source, workdir, listing=LISTING, timeout=1800):
    """Compile source with S0BAS.LST. Return (status, out_path)."""
    os.makedirs(workdir, exist_ok=True)
    listing_copy = os.path.join(workdir, "S0BAS.LST")
    with open(listing_copy, "w") as f:
        f.write(open(listing).read().replace("D1:", "H1:"))
    atari_eol(os.path.join(workdir, "STAGE0.S0"), open(source).read())
    for name in ("TMP.S0", "OUT.XEX", "pokey.dat"):
        try:
            os.remove(os.path.join(workdir, name))
        except FileNotFoundError:
            pass
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen(
        ["atari800", "-xl", "-basic", "-nosound", "-turbo", "-windowed",
         "-H1", workdir, "-hreadwrite",
         "-pokeyrec", "-pokeyrec-interval", "20",
         "-pokeyrec-file", os.path.join(workdir, "pokey.dat"),
         "-run", listing_copy],
        cwd=ATARI, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pokey = os.path.join(workdir, "pokey.dat")
    status = None
    deadline = time.time() + timeout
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
    out = os.path.join(workdir, "OUT.XEX")
    return status, out if os.path.exists(out) else None


if __name__ == "__main__":
    import sys
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, "selfhost", "stage0", "hello.s0")
    work = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        ATARI, "tests", "tmp", "basic-build")
    status, out = compile_with_basic(src, work)
    print(f"status {status} out {out}")
    sys.exit(0 if status == 42 and out else 1)
