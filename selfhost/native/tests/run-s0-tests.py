#!/usr/bin/env python3
"""Run the S0 regression suite through Atari BASIC + the 6502 emulator.

For each selfhost/native/tests/s0-tests/NAME.s0:
  1. boot atari800 with BASIC and ENTER selfhost/stage0/S0BAS.LST (D1: paths
     rewritten to H1: for the host-device test rig),
  2. compile NAME.s0 to OUT.XEX,
  3. load OUT.XEX in the Python 6502 emulator and compare NAME.expect.

Every case must print "ok" and the script must exit 0.
"""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "k0")
LISTING = os.path.join(ATARI, "basic", "S0BAS.LST")
TESTS = os.path.join(ROOT, "selfhost", "native", "tests", "s0-tests")
sys.path.insert(0, os.path.join(ATARI, "tests"))
from emu6502 import CPU, load_xex  # noqa: E402


def atari_eol(path, text):
    with open(path, "wb") as f:
        for line in text.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")


def expect_map(path):
    out = []
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        a, v = line.split()
        out.append((int(a, 16), int(v, 16)))
    return out


def run_case(name, listing):
    src = os.path.join(TESTS, name + ".s0")
    exp = os.path.join(TESTS, name + ".expect")
    if not os.path.exists(src):
        return f"missing {src}"
    if not os.path.exists(exp):
        return f"missing {exp}"
    atari_eol(os.path.join(WORK, "IN.S0"), open(src).read())
    for f in ("TMP.S0", "OUT.XEX", "pokey.dat"):
        try:
            os.remove(os.path.join(WORK, f))
        except FileNotFoundError:
            pass
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen(
        [
            "atari800", "-xl", "-basic", "-nosound", "-turbo", "-windowed",
            "-H1", WORK, "-hreadwrite",
            "-pokeyrec", "-pokeyrec-interval", "20",
            "-pokeyrec-file", os.path.join(WORK, "pokey.dat"),
            "-run", listing,
        ],
        cwd=ATARI, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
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
    if status != 42:
        data = open(pokey, "rb").read() if os.path.exists(pokey) else b""
        n = (len(data) // 9) * 9
        frame = list(data[n - 9:n]) if n else []
        return f"compile failed (pokey {frame[:4]})"
    out = os.path.join(WORK, "OUT.XEX")
    if not os.path.exists(out):
        return "compiler reported success but wrote no OUT.XEX"
    mem, segs, run, raw = load_xex(out)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cpu.run(2_000_000)
    errors = []
    for addr, want in expect_map(exp):
        got = cpu.mem[addr]
        if got != want:
            errors.append(f"${addr:04X}: got ${got:02X}, want ${want:02X}")
    if errors:
        return "; ".join(errors)
    return None


def main():
    os.makedirs(WORK, exist_ok=True)
    listing = os.path.join(WORK, "S0BAS.LST")
    open(listing, "w").write(open(LISTING).read().replace("D1:", "H1:"))
    names = sorted(
        f[:-3] for f in os.listdir(TESTS)
        if f.endswith(".s0") and not f.startswith(".")
    )
    failed = 0
    for name in names:
        err = run_case(name, listing)
        if err:
            failed += 1
            print(f"FAIL {name}: {err}")
        else:
            print(f"ok   {name}")
    print(f"s0-tests: {len(names) - failed}/{len(names)} passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
