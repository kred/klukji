#!/usr/bin/env python3
"""Build and run the host game probes through the K0 pipeline.

For each probe case in atari/tests/run_game_tests.py:

  host-expanded game defs + probe main
    -> make-native.py (screen lowering, pruning, 8-char renaming)
    -> lower-to-s0.py
    -> K0SELF -> XEX
    -> atari800 POKEY recording -> compare expected bytes

Usage: run-k0-game-probes.py [NAME ...]
       (no names = all cases except the music-only probes)
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
K0 = os.path.join(ROOT, "selfhost", "stage2")
_LOADER = os.path.join(ATARI, "tests", "tmp", "k0loader", "K0M4_LOADER.XEX")
_BASE = os.path.join(ATARI, "tests", "tmp", "selfstage1", "OUT.XEX")
K0SELF = os.environ.get("K0SELF", _LOADER if os.path.exists(_LOADER) else _BASE)
EXPANDED = os.path.join(ROOT, "selfhost", "tetris-expanded.scm")
WORK = os.path.join(ATARI, "tests", "tmp", "k0probes")

# make-native.py deliberately nops the music engine to fit the native
# image, so probes that assert music state are not applicable here.
# title-prompts also asserts the title layout/font, which title-layout and
# hud-labels cover independently.
SKIP = {"music-state", "tone-sfx", "title-prompts"}


def load_cases():
    path = os.path.join(ATARI, "tests", "run_game_tests.py")
    spec = importlib.util.spec_from_file_location("game_tests", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.CASES


def run(cmd, cwd=None, timeout=1200, capture=True):
    return subprocess.run(cmd, cwd=cwd, timeout=timeout,
                          capture_output=capture, text=True)


def build(name, source):
    work = os.path.join(WORK, name)
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work)
    expanded = open(EXPANDED).read()
    marker = "(label START)"
    head = expanded[:expanded.index(marker)]
    probe = source.replace("(goto DONE)", "(while (= 1 1) 0)")
    # The host snippets close the host file's outer (begin ...); the
    # expanded source has no wrapper, so drop that one final paren.
    if probe.count("(") - probe.count(")") == -1:
        i = probe.rfind(")")
        probe = probe[:i] + probe[i + 1:]
    exp = os.path.join(work, "probe-expanded.scm")
    open(exp, "w").write(head + probe)
    native = os.path.join(work, "probe-native.scm")
    r = run([sys.executable, os.path.join(ROOT, "selfhost", "make-native.py"),
             exp, native], cwd=os.path.join(ROOT, "selfhost"))
    if r.returncode:
        return None, "make-native: " + (r.stdout + r.stderr).strip()
    s0 = os.path.join(work, "probe.s0")
    r = run([sys.executable, os.path.join(ROOT, "selfhost", "stage2", "lowerers", "lower-to-s0.py"), native, s0])
    if r.returncode:
        return None, "lower: " + (r.stdout + r.stderr).strip()
    m = re.search(r"(\d+) symbols", r.stdout or "")
    if m and int(m.group(1)) > 224:
        return None, f"{m.group(1)} symbols (>224)"
    r = run([sys.executable, os.path.join(ROOT, "selfhost", "stage1", "self-compile.py"),
             K0SELF, s0, work, "1200000000"])
    if r.returncode:
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        return None, "k0: " + " | ".join(tail)
    xex = os.path.join(work, "OUT.XEX")
    return xex, None


def run_probe(xex, expected, work):
    rec = os.path.join(work, "pokey.dat")
    for f in (rec,):
        try:
            os.remove(f)
        except FileNotFoundError:
            pass
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen(
        ["atari800", "-xl", "-nobasic", "-windowed", "-nosound", "-turbo",
         "-pokeyrec", "-pokeyrec-interval", "20", "-pokeyrec-file", rec,
         "-run", xex],
        cwd=ATARI, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    if not os.path.exists(rec):
        return None
    data = open(rec, "rb").read()
    n = (len(data) // 9) * 9
    if not n:
        return None
    frame = list(data[n - 9:n])
    got = frame[:len(expected)]
    return got


def ensure_expanded():
    if os.path.exists(EXPANDED):
        return
    r = run(["csi", "-s", "../selfhost/expand-native.scm"], cwd=ATARI)
    if r.returncode or not os.path.exists(EXPANDED):
        raise SystemExit(
            "missing selfhost/tetris-expanded.scm; run "
            "`cd atari && csi -s ../selfhost/expand-native.scm`")


def main():
    ensure_expanded()
    cases = load_cases()
    names = sys.argv[1:] or [n for n in cases if n not in SKIP]
    os.makedirs(WORK, exist_ok=True)
    failed = 0
    for name in names:
        source, expected = cases[name]
        xex, err = build(name, source)
        if err:
            print(f"FAIL {name}: {err}")
            failed += 1
            continue
        got = run_probe(xex, expected, os.path.dirname(xex))
        if got == expected:
            print(f"ok   {name}: {got}")
        else:
            print(f"FAIL {name}: got {got} want {expected}")
            failed += 1
    print(f"k0-game-probes: {len(names) - failed}/{len(names)} passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
