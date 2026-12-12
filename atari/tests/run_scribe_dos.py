#!/usr/bin/env python3
"""Run Scribe's load+save path under a real DOS 2.5 ATR.

This is the slow, end-to-end companion to run_scribe_tests.py.  It builds a
probe from the real scribe.scm, boots it as AUTORUN.SYS, loads NOTES.TXT
through CIO, saves it again, and then compares the file fetched from the ATR.
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.dirname(ROOT)
REPO = os.path.dirname(ATARI)
BUILD = os.path.join(ATARI, "build-game")
HW = os.path.join(ATARI, "hw-lib.scm")
TEXT = os.path.join(ATARI, "text-lib.scm")
SRC = os.path.join(ATARI, "scribe.scm")
DOS = os.path.join(REPO, "selfhost", "dos25.atr")
ATR = os.environ.get("ATR", os.path.join(REPO, ".opencode", "tmp", "atari-tools", "atr"))
WORK = os.path.join(ROOT, "tmp", "scribe-dos")
WANT = b"HI!\x9bTHERE\x9b"


def find_tools():
    if not os.path.exists(ATR) or not shutil.which("atari800"):
        return False
    if not os.path.exists(DOS):
        return False
    return True


def build_probe():
    os.makedirs(WORK, exist_ok=True)
    source = open(SRC).read()
    if "(call main-loop)" not in source:
        raise SystemExit("scribe.scm: main-loop call not found")
    source = source.replace(
        "(call main-loop)",
        "(call load-file)\n (call save-file)\n (poke 53760 42)\n"
        " (label DONE) (goto DONE)")
    probe_scm = os.path.join(WORK, "SCRIBE-PROBE.S0")
    probe_xex = os.path.join(WORK, "SCRIBE-PROBE.COM")
    open(probe_scm, "w").write(source)
    r = subprocess.run(
        [BUILD, "-l", "23936", HW, TEXT, probe_scm, probe_xex],
        cwd=ATARI, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("build failed:\n" + r.stdout + r.stderr)
    return probe_xex


def main():
    if not find_tools():
        print("SKIP: atari800, atr, or selfhost/dos25.atr not available")
        return 0
    probe = build_probe()
    disk = os.path.join(WORK, "dos.atr")
    shutil.copy(DOS, disk)
    for name in ("setup.com", "diskfix.com", "copy32.com", "ramdisk.com"):
        subprocess.run([ATR, disk, "rm", name],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    notes = os.path.join(WORK, "NOTES.TXT")
    open(notes, "wb").write(WANT)
    for src, dst in ((probe, "AUTORUN.SYS"), (notes, "NOTES.TXT")):
        subprocess.run([ATR, disk, "put", src, dst], check=True,
                       stdout=subprocess.DEVNULL)
    pokey = os.path.join(WORK, "pokey.dat")
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    try:
        subprocess.run(
            ["atari800", "-xl", "-nobasic", "-windowed",
             "-nosound", "-turbo", disk,
             "-pokeyrec", "-pokeyrec-interval", "20", "-pokeyrec-file", pokey],
            cwd=ATARI, env=env, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=70, check=False)
    except subprocess.TimeoutExpired:
        pass
    if not os.path.exists(pokey):
        raise SystemExit("FAIL: no POKEY trace")
    data = open(pokey, "rb").read()
    n = (len(data) // 9) * 9
    frame = list(data[n - 9:n]) if n else []
    if not frame or frame[0] != 42:
        raise SystemExit(f"FAIL: Scribe did not finish (last frame {frame})")
    out = os.path.join(WORK, "OUT.TXT")
    subprocess.run([ATR, disk, "get", "notes.txt", out], check=True,
                   stdout=subprocess.DEVNULL)
    got = open(out, "rb").read()
    if got != WANT:
        raise SystemExit(f"FAIL: DOS round-trip {got!r} != {WANT!r}")
    print(f"PASS: Scribe loaded and saved {len(got)} bytes under DOS 2.5")
    return 0


if __name__ == "__main__":
    sys.exit(main())
