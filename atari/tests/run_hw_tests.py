#!/usr/bin/env python3
"""Hardware-register probes for hw-lib.scm. Requires atari800."""
import os, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.dirname(ROOT)
BUILD = os.path.join(ATARI, "build-game")
LIB = os.path.join(ATARI, "hw-lib.scm")
TMP = os.path.join(ROOT, "tmp", "hw")

CASES = {
 "pokey-tone": ('''
(
 (label START)
 (call sound-init)
 (call set-tone! 0 100 5)
 (call set-tone! 1 200 0)
 (call set-tone! 2 50 15)
 (call set-tone! 3 255 8)
 (label DONE) (goto DONE))
''', [100, 165, 200, 160, 50, 175, 255, 168]),
 "pokey-16bit": ('''
(
 (label START)
 (call sound-init)
 (call set-tone16! 0 52 18 7)
 (label DONE) (goto DONE))
''', [52, 167, 18, 0, 0, 0, 0, 0]),
 "video-registers": ('''
(
 (label START)
 (call init-video)
 (poke 53760 (peek 709))
 (poke 53761 (peek 710))
 (poke 53762 (peek 712))
 (poke 53763 (peek 756))
 (poke 53764 (peek 560))
 (poke 53765 (peek 561))
 (poke 53766 (peek 559))
 (poke 53767 (peek 34824))
 (label DONE) (goto DONE))
''', [156, 188, 132, 136, 0, 140, 34, 85]),
 "input-idle": ('''
(
 (label START)
 (poke 53760 (call read-joystick))
 (poke 53761 (call read-joystick2))
 (poke 53762 (call joystick-fire?))
 (poke 53763 (call joystick2-fire?))
 (poke 53764 (call any-key?))
 (poke 53765 (call read-skstat))
 (label DONE) (goto DONE))
''', [15, 240, 0, 0, 0, 255, 0, 0]),
 "buffer-api": ('''
(
 (label START)
 (call init-video)
 (call draw-buffer!)
 (screen! 0 0 77)
 (call show-buffer!)
 (poke 53760 (abyte 33792 0))
 (poke 53761 (abyte 32768 0))
 (call draw-screen!)
 (screen! 0 1 88)
 (poke 53762 (abyte 32768 1))
 (label DONE) (goto DONE))
''', [77, 0, 88, 0, 0, 0, 0, 0]),
 "pm-api": ('''
(
 (label START)
 (call init-pm)
 (call player-solid! 0)
 (poke 53760 (abyte 37888 32))
 (poke 53761 (abyte 37888 39))
 (call player-clear! 0)
 (poke 53762 (abyte 37888 32))
 (label DONE) (goto DONE))
''', [255, 255, 0, 0, 0, 0, 0, 0]),
 "bank-alloc": ('''
(
 (label START)
 (call bank-init)
 (poke 53760 (call bank-alloc 1))
 (poke 53761 (call bank-alloc 1))
 (call bank-free 1 0)
 (poke 53762 (call bank-alloc 1))
 (label DONE) (goto DONE))
''', [0, 1, 0, 0, 0, 0, 0, 0]),
 "scroll-api": ('''
(
 (label START)
 (call init-video)
 (call set-hscroll! 4)
 (call set-vscroll! 2)
 (call set-chactl! 0)
 (poke 53760 (peek 35872))
 (poke 53761 (peek 35873))
 (poke 53762 (peek 35874))
 (label DONE) (goto DONE))
''', [4, 2, 0, 0, 0, 0, 0, 0]),
 "font-pages": ('''
(
 (label START)
 (call fill-chars 255)
 (poke 53760 (abyte 34816 0))
 (poke 53761 (abyte 35072 0))
 (poke 53762 (abyte 35328 0))
 (poke 53763 (abyte 35584 0))
 (poke 53764 (abyte 35840 0))
 (label DONE) (goto DONE))
''', [255, 255, 255, 255, 0, 0, 0, 0]),
 "font-blocks": ('''
(
 (label START)
 (call init-font)
 (poke 53760 (abyte 34816 8))
 (poke 53761 (abyte 34816 24))
 (poke 53762 (abyte 34816 25))
 (poke 53763 (abyte 34816 32))
 (poke 53764 (abyte 34816 40))
 (poke 53765 (abyte 34816 41))
 (poke 53766 (abyte 34816 64))
 (poke 53767 (abyte 34816 76))
 (label DONE) (goto DONE))
''', [85, 170, 252, 170, 170, 84, 84, 0]),
 "font-logo": ('''
(
 (label START)
 (call init-font)
 (poke 53760 (abyte 34816 80))
 (poke 53761 (abyte 34816 83))
 (poke 53762 (abyte 34816 84))
 (poke 53763 (abyte 34816 87))
 (poke 53764 (abyte 34816 88))
 (poke 53765 (abyte 34816 94))
 (poke 53766 (abyte 34816 95))
 (poke 53767 (abyte 34816 91))
 (label DONE) (goto DONE))
''', [0, 40, 40, 0, 168, 168, 0, 168]),
 "floats": ('''
(
 (define-word f (f+ 1.5 2.25))
 (define-word g (f* 2.0 3.5))
 (label START)
 (poke 53760 (wlow (f->int f)))
 (poke 53761 (wlow (f->int g)))
 (poke 53762 (wlow (f->int (f/ 9.0 2.0))))
 (poke 53763 (wlow (f->int (f- 5.0 1.25))))
 (poke 53764 (f< 1.5 2.25))
 (poke 53765 (f= 1.5 1.5))
 (poke 53766 (float? f))
 (label DONE) (goto DONE))
''', [4, 7, 5, 4, 1, 1, 1, 0]),
 "float-compare": ('''
(
 (label START)
 (poke 53760 (f< -2.5 -1.5))
 (poke 53761 (f> -1.5 -2.5))
 (poke 53762 (f<= 1.0 1.0))
 (poke 53763 (f>= 1.0 2.0))
 (poke 53764 (f<> 1.0 2.0))
 (poke 53765 (f= 2.0 2.0))
 (poke 53766 (f< 2.0 2.0))
 (poke 53767 (float? "x"))
 (label DONE) (goto DONE))
''', [1, 1, 1, 0, 1, 1, 0, 0]),
 "float-int": ('''
(
 (label START)
 (poke 53760 (wlow (f->int (int->f 300))))
 (poke 53761 (whigh (f->int (int->f 300))))
 (poke 53762 (wlow (f->int (f+ (int->f 100) (int->f 23)))))
 (poke 53763 (wlow (f->int (f* (int->f 7) (int->f 6)))))
 (label DONE) (goto DONE))
''', [44, 1, 123, 42, 0, 0, 0, 0]),
}

def run_case(name):
    source, expected = CASES[name]
    scm = os.path.join(TMP, name + ".scm")
    xex = os.path.join(TMP, name + ".xex")
    rec = os.path.join(TMP, name + ".dat")
    open(scm, "w").write(source)
    r = subprocess.run([BUILD, LIB, scm, xex], cwd=ATARI,
                       capture_output=True, text=True)
    if r.returncode:
        return False, "build: " + r.stdout + r.stderr
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen([
        "atari800", "-xl", "-nobasic", "-nosound", "-windowed",
        "-pokeyrec", "-pokeyrec-interval", "20", "-pokeyrec-file", rec,
        "-run", xex], cwd=ATARI, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
    data = open(rec, "rb").read()
    got = list(data[-9:-1]) if len(data) >= 9 else []
    return got == expected, f"expected {expected}, got {got}"



def run_bank_case():
    """Call bank-read/write/fill from code above $4000 on a 130XE."""
    text = open(os.path.join(ATARI, "tetris-atari.scm")).read()
    mark = " ;; -------------------------------------------------------------------\n (label START)"
    head = text[:text.index(mark)]
    source = head + ''' ;; -------------------------------------------------------------------
 (label START)
 (call bank-write 1 0 5 42)
 (poke 53760 (call bank-read 1 0 5))
 (call bank-fill 1 1 0 4 7)
 (poke 53761 (call bank-read 1 1 3))
 (poke 53762 (call bank-read 1 1 4))
 (label DONE) (goto DONE))
'''
    scm = os.path.join(TMP, "bank-api.scm")
    xex = os.path.join(TMP, "bank-api.xex")
    rec = os.path.join(TMP, "bank-api.dat")
    open(scm, "w").write(source)
    r = subprocess.run([BUILD, "-m", "xe", LIB, scm, xex], cwd=ATARI,
                       capture_output=True, text=True)
    if r.returncode:
        return False, "build: " + r.stdout + r.stderr
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen([
        "atari800", "-xe", "-nobasic", "-nosound", "-windowed",
        "-pokeyrec", "-pokeyrec-interval", "20", "-pokeyrec-file", rec,
        "-run", xex], cwd=ATARI, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
    data = open(rec, "rb").read()
    got = list(data[-9:-6]) if len(data) >= 9 else []
    expected = [42, 7, 0]
    return got == expected, f"expected {expected}, got {got}"





def run_pm_collision_case():
    source = '''(
 (label START)
 (call init-video)
 (call init-pm)
 (call player-x! 0 100)
 (call player-x! 1 100)
 (call player-solid! 0)
 (call player-solid! 1)
 (call clear-collisions!)
 (call present!)
 (call present!)
 (call delay 2)
 (poke 53760 (call player-player-collision 0))
 (poke 53761 (call player-playfield-collision 0))
 (label DONE) (goto DONE))
'''
    scm = os.path.join(TMP, "pmcoll.scm")
    xex = os.path.join(TMP, "pmcoll.xex")
    rec = os.path.join(TMP, "pmcoll.dat")
    open(scm, "w").write(source)
    r = subprocess.run([BUILD, LIB, scm, xex], cwd=ATARI,
                       capture_output=True, text=True)
    if r.returncode:
        return False, "build: " + r.stdout + r.stderr
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen([
        "atari800", "-xl", "-nobasic", "-nosound", "-windowed",
        "-pokeyrec", "-pokeyrec-interval", "20", "-pokeyrec-file", rec,
        "-run", xex], cwd=ATARI, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
    data = open(rec, "rb").read()
    got = list(data[-9:-7]) if len(data) >= 9 else [0, 0]
    return got[0] > 0, f"P0PL={got[0]} P0PF={got[1]} (expected P0PL>0)"

def run_scroll_monitor_case():
    source = '''(
 (label START)
 (call init-video)
 (call set-hscroll! 7)
 (call set-vscroll! 3)
 (brk)
 (label DONE) (goto DONE))
'''
    scm = os.path.join(TMP, "scrollmon.scm")
    xex = os.path.join(TMP, "scrollmon.xex")
    open(scm, "w").write(source)
    r = subprocess.run([BUILD, LIB, scm, xex], cwd=ATARI,
                       capture_output=True, text=True)
    if r.returncode:
        return False, "build: " + r.stdout + r.stderr
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    cmd = ["script", "-q", "/dev/null", "sh", "-c",
           "atari800 -xl -nobasic -nosound -monitor -bbrk -run " + xex]
    out = subprocess.run(cmd, cwd=ATARI, env=env, input="CONT\nANTIC\nEXIT\n",
                         capture_output=True, text=True, timeout=15)
    text = out.stdout + out.stderr
    return ("HSCROL=07" in text and "VSCROL=03" in text),         "monitor ANTIC output did not show HSCROL=07 VSCROL=03"

def run_dli_case():
    source = '''(
 (define dlic 0)
 (define (dlih)
   (php) (pha)
   (set! dlic (+ dlic 1))
   (poke 53760 dlic)
   (pla) (plp) (rti))
 (label START)
 (call init-video)
 (dli! dlih)
 (aset! 35840 6 130)
 (call enable-dli!)
 (label LOOP) (goto LOOP))
'''
    scm = os.path.join(TMP, "dli.scm")
    xex = os.path.join(TMP, "dli.xex")
    rec = os.path.join(TMP, "dli.dat")
    open(scm, "w").write(source)
    r = subprocess.run([BUILD, LIB, scm, xex], cwd=ATARI,
                       capture_output=True, text=True)
    if r.returncode:
        return False, "build: " + r.stdout + r.stderr
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen([
        "atari800", "-xl", "-nobasic", "-nosound", "-windowed",
        "-pokeyrec", "-pokeyrec-interval", "20", "-pokeyrec-file", rec,
        "-run", xex], cwd=ATARI, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
    data = open(rec, "rb").read()
    vals = [data[i*9] for i in range(len(data)//9)]
    return (max(vals) if vals else 0) > 1, f"DLI counter values {vals[:8]}... max={max(vals) if vals else 0}"

def run_envelope_case():
    source = '''(
 (label START)
 (call sound-init)
 (call play-envelope 0 100 3)
 (label DONE) (goto DONE))
'''
    scm = os.path.join(TMP, "env.scm")
    xex = os.path.join(TMP, "env.xex")
    rec = os.path.join(TMP, "env.dat")
    open(scm, "w").write(source)
    r = subprocess.run([BUILD, LIB, scm, xex], cwd=ATARI,
                       capture_output=True, text=True)
    if r.returncode:
        return False, "build: " + r.stdout + r.stderr
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen([
        "atari800", "-xl", "-nobasic", "-nosound", "-windowed",
        "-pokeyrec", "-pokeyrec-interval", "5", "-pokeyrec-file", rec,
        "-run", xex], cwd=ATARI, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
    data = open(rec, "rb").read()
    audc = {data[i*9+1] for i in range(len(data)//9)}
    needed = {163, 162, 161, 0}
    return needed.issubset(audc), f"AUDC1 values {sorted(audc)}"

def main():
    if not shutil.which("atari800"):
        print("SKIP hardware tests: atari800 not found")
        return 0
    os.makedirs(TMP, exist_ok=True)
    failures = 0
    for name in CASES:
        ok, detail = run_case(name)
        print(("PASS " if ok else "FAIL ") + name + (": " + detail if not ok else ""))
        if not ok:
            failures += 1
    for name, fn in (("bank-api", run_bank_case),
                     ("dli", run_dli_case),
                     ("envelope", run_envelope_case),
                     ("pm-collision", run_pm_collision_case),
                     ("scroll-monitor", run_scroll_monitor_case)):
        ok, detail = fn()
        print(("PASS " if ok else "FAIL ") + name + (": " + detail if not ok else ""))
        if not ok:
            failures += 1
    for f in os.listdir(TMP):
        os.remove(os.path.join(TMP, f))
    print(f"---\\nhardware: {len(CASES)+5-failures} passed, {failures} failed")
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())
