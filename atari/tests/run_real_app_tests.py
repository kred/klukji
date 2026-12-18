#!/usr/bin/env python3
"""Drive the four apps with real Atari keyboard playback under DOS 2.5.

Unlike the headless tests, this runs the actual application binaries under
atari800 and the real OS/DOS keyboard handler. Raw Atari key codes are fed
through an Atari800 event-playback file (one video frame per 8-line record:
key triple, two joystick lines, four trigger lines, screen checksum), so the
OS keyboard IRQ, K: translation, Caps Lock/Shift/Ctrl handling, and arrow
keys all run exactly as they do for a human at the machine.

By default each app boots from selfhost/dos25.atr as AUTORUN.SYS, executes a
short realistic scenario (edit with cursor movement, tabulate, or paint),
saves its document, and the test checks both the saved bytes and a clean DOS
filesystem (`atr check`). With --k0 the K0-compiled binaries are tested
instead, using pacing suited to their slower generated code.

Requires atari800, the atr tool, and selfhost/dos25.atr; otherwise it exits
SKIP.
"""
import argparse
import gzip
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.dirname(ROOT)
REPO = os.path.dirname(ATARI)
BUILD = os.path.join(ATARI, "build-game")
DOS = os.path.join(REPO, "selfhost", "dos25.atr")
ATR = os.environ.get("ATR", os.path.join(REPO, ".opencode", "tmp", "atari-tools", "atr"))
WORK = os.path.join(ROOT, "tmp", "real-apps")
K0 = False

sys.path.insert(0, ROOT)
from app_keys import raw_key  # noqa: E402

KEYS = {
    "A": 65, "B": 66, "C": 67, "D": 68, "X": 88, "Y": 89,
    "0": 48, "1": 49, "2": 50, "3": 51, "7": 55, "8": 56,
    "=": 61, "+": 43, "L": 76, "R": 82, "SPACE": 32,
    "RET": 155, "UP": 28, "DOWN": 29, "LEFT": 30, "RIGHT": 31,
    "BS": 126, "SAVE": 19,
}


def build_apps():
    if K0:
        loader = os.path.join(ATARI, "tests", "tmp", "k0loader", "K0M4_LOADER.COM")
        if not os.path.exists(loader):
            raise SystemExit("K0 loader missing; build it with: make k0")
        script = os.path.join(REPO, "selfhost", "stage2", "build-app.sh")
        for app in ("scribe", "scribe2", "abacus", "easel"):
            r = subprocess.run([script, app], cwd=REPO,
                               capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f"K0 build failed for {app}:\n"
                                 + r.stdout + r.stderr)
        return
    libs = ["hw-lib.scm", "text-lib.scm"]
    builds = [
        (["-l", "23936", *libs, "scribe.scm", "scribe.com"], {}),
        (["-l", "23936", "-a", "40448", *libs, "font5x8.scm",
          "scribe2.scm", "scribe2.com"], {"KLUKJI_ABS_BASE": "39168"}),
        (["-l", "28928", *libs, "abacus.scm", "abacus.com"], {}),
        (["-l", "28672", *libs, "easel.scm", "easel.com"],
         {"KLUKJI_ABS_BASE": "32256"}),
    ]
    for args, extra_env in builds:
        env = dict(os.environ, **extra_env)
        r = subprocess.run([BUILD, *args], cwd=ATARI, env=env,
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + r.stdout + r.stderr)


def write_playback(path, sequence, start, gap, extra, hold=4):
    events = []
    t = start
    for item in sequence:
        code = KEYS[item] if isinstance(item, str) else item
        events.append((t, code))
        t += gap
    frames = t + extra
    keys = {}
    for start_frame, code in events:
        raw = raw_key(code)
        for f in range(start_frame, min(frames, start_frame + hold)):
            keys[f] = raw
    with gzip.open(path, "wt") as f:
        f.write("Atari800 event recording, version: 1\n")
        f.write("-1\n")
        for n in range(frames):
            f.write(f"{keys.get(n, -1)} 0 7\n")
            for value in (15, 15, 1, 1, 1, 1):
                f.write(f"{value}\n")
            f.write("00000000 \n")


def make_disk(app):
    work = os.path.join(WORK, app)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    disk = os.path.join(work, "dos.atr")
    shutil.copy(DOS, disk)
    for name in ("setup.com", "diskfix.com", "copy32.com", "ramdisk.com"):
        subprocess.run([ATR, disk, "rm", name],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if K0:
        binary = os.path.join(ROOT, "tmp", "k0app", app, app + ".com")
    else:
        binary = os.path.join(ATARI, app + ".com")
    subprocess.run([ATR, disk, "put", binary, "AUTORUN.SYS"],
                   check=True, stdout=subprocess.DEVNULL)
    return work, disk


def run_scenario(app, sequence, start, gap, extra, saved_name, out_name):
    work, disk = make_disk(app)
    play = os.path.join(work, "play.gz")
    write_playback(play, sequence, start, gap, extra)
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    try:
        subprocess.run(
            ["atari800", "-xl", "-nobasic", "-nosound", "-windowed", "-turbo",
             "-playback", play, disk],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=60)
    except subprocess.TimeoutExpired:
        pass
    check = subprocess.run([ATR, disk, "check"], capture_output=True, text=True)
    if check.returncode:
        raise SystemExit(f"{app}: DOS filesystem check failed:\n{check.stdout}")
    out = os.path.join(work, out_name)
    r = subprocess.run([ATR, disk, "get", saved_name, out],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"{app}: saved file {saved_name} missing: {r.stdout}{r.stderr}")
    return open(out, "rb").read()


def test_scribe():
    editor = ["A", "B", "RET", "C", "D", "UP", "LEFT", "X", "Y", "BS",
              "DOWN", "SAVE", "RET"]
    start, gap, extra = (1000, 12, 200) if K0 else (350, 12, 100)
    data = run_scenario("scribe", editor, start, gap, extra, "notes.txt", "OUT.TXT")
    assert data == b"AXB\x9bCD\x9b", data


def test_scribe2():
    editor = ["A", "B", "RET", "C", "D", "UP", "LEFT", "X", "Y", "BS",
              "DOWN", "SAVE", "RET"]
    start, gap, extra = (2000, 25, 400) if K0 else (350, 12, 200)
    data = run_scenario("scribe2", editor, start, gap, extra, "notes.txt", "OUT.TXT")
    assert data == b"AXB\x9bCD\x9b", data


def test_abacus():
    sheet = ["1", "0", "RET", "RIGHT", "2", "0", "RET", "RIGHT",
             "=", "A", "1", "+", "B", "1", "RET", "DOWN", "7", "RET",
             "LEFT", "8", "RET", "SAVE", "RET"]
    start, gap, extra = (2000, 40, 600) if K0 else (350, 10, 120)
    data = run_scenario("abacus", sheet, start, gap, extra, "sheet.sht", "OUT.SHT")
    want = b"A1,10\x9bB1,20\x9bC1,=A1+B1\x9bB2,8\x9bC2,7\x9b"
    assert data == want, data


def test_easel():
    paint = ["3", "L", *(("RIGHT",) * 5), *(("DOWN",) * 3), "SPACE",
             *(("RIGHT",) * 10), *(("DOWN",) * 5), "SPACE",
             "1", "R", "SPACE", *(("LEFT",) * 10), *(("UP",) * 5),
             "SPACE", "SAVE", "RET"]
    start, gap, extra = (2000, 20, 800) if K0 else (350, 12, 500)
    data = run_scenario("easel", paint, start, gap, extra, "easel.mic", "OUT.MIC")
    assert len(data) == 7684, len(data)
    assert list(data[-4:]) == [0, 44, 14, 156], list(data[-4:])

    def pixel(x, y):
        b = data[y * 40 + x // 4]
        return (b >> (2 * (3 - (x % 4)))) & 3

    assert all(pixel(x, 83) == 1 for x in range(85, 96))
    assert all(pixel(x, 88) == 1 for x in range(85, 96))
    assert all(pixel(85, y) == 1 for y in range(83, 89))
    assert all(pixel(95, y) == 1 for y in range(83, 89))
    assert pixel(90, 85) == 3  # diagonal line from the moved pencil point
    assert pixel(84, 83) == 0 and pixel(96, 88) == 0
    assert all(b == 0 for b in data[6400:7680])


def main():
    global K0
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--k0", action="store_true",
                    help="test the K0-compiled apps instead of the host builds")
    args = ap.parse_args()
    K0 = args.k0
    if not (os.path.exists(ATR) and shutil.which("atari800") and os.path.exists(DOS)):
        print("SKIP: atari800, atr, or selfhost/dos25.atr not available")
        return 0
    build_apps()
    label = "K0 " if K0 else ""
    test_scribe()
    print(f"PASS: real keyboard/DOS {label}Scribe edit, cursor, backspace, save")
    test_scribe2()
    print(f"PASS: real keyboard/DOS {label}Scribe v2 edit, cursor, save")
    test_abacus()
    print(f"PASS: real keyboard/DOS {label}Abacus cells, formulas, arrows, save")
    test_easel()
    print(f"PASS: real keyboard/DOS {label}Easel cursor, line, rect, save")
    print(f"PASS: all real-world {label}app scenarios")
    return 0


if __name__ == "__main__":
    sys.exit(main())
