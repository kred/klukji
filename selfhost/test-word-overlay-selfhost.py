#!/usr/bin/env python3
"""Self-host with stmt-cond and the word-Scheme helpers in one overlay.

The resident compiler keeps fixed trampolines.  A small linker places the
byte cond compiler and the eight word-Scheme helpers at fixed $4000 entries,
routes resident calls through $B770, and verifies stage2 == stage3 plus a real
alist-set! compile from ../atari/compiler.scm.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BUILD_GAME = os.path.join(ROOT, "atari", "build-game")
TRAMP = os.path.join(SELF, "bcomp-tramp.scm")
FULL = os.path.join(SELF, "bcomp-overlay.scm")
STAGE0 = os.path.join(SELF, ".word-overlay-stage0.xex")
DUMMY = os.path.join(SELF, ".word-overlay-dummy.ovl")
EXT_SRC = os.path.join(SELF, ".word-overlay-ext.scm")
EXT_MIN = os.path.join(SELF, ".word-overlay-ext.min.scm")
EXT_RAW = os.path.join(SELF, ".word-overlay-ext-raw.xex")
TRAMP_SRC = os.path.join(SELF, ".word-overlay-tramp.scm")
SELF_MIN = os.path.join(SELF, ".word-overlay-self.min.scm")
S2_RAW = os.path.join(SELF, ".word-overlay-stage2-raw.xex")
S2 = os.path.join(SELF, ".word-overlay-stage2.xex")
S3_RAW = os.path.join(SELF, ".word-overlay-stage3-raw.xex")
S3 = os.path.join(SELF, ".word-overlay-stage3.xex")
PROGRAM = os.path.join(SELF, ".word-overlay-program.xex")
RESULT = os.path.join(SELF, ".word-overlay-result.out")
INPUT = os.path.join(SELF, ".word-overlay-input.scm")
RC = 0xB770


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def form(source, name):
    start = source.index(" (define-abs (" + name + ")")
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "(":
            depth += 1
        elif source[i] == ")":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise SystemExit("unterminated " + name)


def rename(text):
    pairs = [("compile-word-stmt", "c-wstmt-x"), ("word-list1", "w-lst1-x"),
             ("word-test", "w-test-x"), ("w-cond", "w-cond-x"),
             ("w-if", "w-if-x"), ("w-let", "w-let-x"),
             ("w-set", "w-set-x"), ("stmt-cond", "cond-x")]
    for old, new in pairs:
        text = re.sub(r"(?<![A-Za-z0-9!?*+/<>=_-])" + re.escape(old)
                      + r"(?![A-Za-z0-9!?*+/<>=_-])", new, text)
    return text


def child_compile(compiler, source, out, need_map, map_path, overlay):
    emu = module("emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    src = os.path.join(SELF, ".wo-input.scm")
    dummy = os.path.join(SELF, ".wo-dummy.ovl")
    shutil.copyfile(source, src)
    shutil.copyfile(DUMMY, dummy)
    mem, segs, run_addr, raw = load_xex(compiler)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = emu.Cio(src, out, overlay or dummy)
    cpu.cio_hook = cio.handle
    cpu.run(500000000)
    if not cio.output:
        raise SystemExit("child compile failed: pc=$%04X %s steps=%d err=%d"
                         % (cpu.pc, cpu.reason, cpu.steps, cpu.mem[0xd200]))
    with open(out, "wb") as f:
        f.write(bytes(cio.output))
    if need_map:
        tables, mapbank = cpu.banks[1], cpu.banks[3]
        procs = []
        for i in range(256):
            base = 0x4000 + i * 16
            name = bytes(tables[base - 0x4000:base - 0x4000 + 8]).split(b"\0")[0]
            if not name:
                break
            body = tables[base - 0x4000 + 13] | (tables[base - 0x4000 + 14] << 8)
            length = mapbank[i * 2] | (mapbank[i * 2 + 1] << 8)
            procs.append([name.decode("latin-1"), body, length])
        count = mapbank[0x200] | (mapbank[0x201] << 8)
        relocs = []
        for i in range(count):
            off = 0x202 + i * 4
            relocs.append([mapbank[off] | (mapbank[off + 1] << 8),
                           mapbank[off + 2] | (mapbank[off + 3] << 8)])
        with open(map_path, "w") as f:
            json.dump({"procs": procs, "relocs": relocs}, f)


def compile_map(emu, compiler, source, out, need_map, overlay=None):
    map_path = out + ".map.json"
    subprocess.run([PY, os.path.abspath(__file__), "--compile", compiler,
                    source, out, "1" if need_map else "0", map_path,
                    overlay or ""], check=True)
    if not need_map:
        return None
    with open(map_path) as f:
        data = json.load(f)
    return ([tuple(x) for x in data["procs"]],
            [tuple(x) for x in data["relocs"]])

def rc_bytes():
    rc = bytearray(b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3")
    after = RC + 19
    rc += bytes([0xA9, after >> 8, 0x48, 0xA9, (after - 1) & 0xFF, 0x48])
    rc += b"\x6c\x06\x00\x48"
    rc += b"\xad\x01\xd3\x29\xc3\x09\x08\x8d\x01\xd3\x68\x60"
    return bytes(rc)


def add_rc(part, raw_path, out_path):
    segs, run_addr = part.parse_xex(open(raw_path, "rb").read())
    if segs[0][0] + len(segs[0][1]) >= RC:
        raise SystemExit("resident code overlaps the rc trampoline")
    segs.append((RC, bytearray(rc_bytes())))
    part.write_xex(segs, run_addr, out_path)


def main():
    part = module("partition", os.path.join(SELF, "partition.py"))
    emu = module("emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))
    test = module("test_word_scheme",
                  os.path.join(SELF, "test-word-scheme.py"))
    env = dict(os.environ, KLUKJI_ABS_BASE="40960")
    subprocess.run([BUILD_GAME, "-l", "40960", "tests/empty.scm", FULL,
                    STAGE0], cwd=os.path.join(ROOT, "atari"), env=env,
                   check=True, stdout=subprocess.DEVNULL)
    open(DUMMY, "wb").write(b"\x00")

    tramp = open(TRAMP).read()
    full = open(FULL).read()
    cond = form(full, "stmt-cond")
    hs = full.index(" ;; ------------------------------------------------------------------\n"
                    " ;; Word-Scheme subset:")
    he = full.index(" (define-abs (compile-proc)")
    helpers = full[hs:he]
    ext = tramp.replace(" (label START)",
                        rename(cond + "\n" + helpers) + "\n (label START)", 1)
    open(EXT_SRC, "w").write(ext)
    subprocess.run([PY, os.path.join(SELF, "rename_long.py"), EXT_SRC,
                    EXT_SRC], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "minify.py"), EXT_SRC, EXT_MIN],
                   check=True, stdout=subprocess.DEVNULL)

    procs, relocs = compile_map(emu, STAGE0, EXT_MIN, EXT_RAW, True)
    d = {n: (b, l) for n, b, l in procs}
    order = ["cond-x", "c-wstmt-", "w-lst1-x", "w-cond-x", "w-if-x",
             "w-let-x", "w-set-x", "w-test-x"]
    for n in order:
        if n not in d:
            raise SystemExit("missing overlay procedure " + n)
    raw = open(EXT_RAW, "rb").read()
    segs, run_addr = part.parse_xex(raw)
    mem = bytearray(0x10000)
    for a, data in segs:
        mem[a:a + len(data)] = data
    overlay = bytearray()
    placement = {}
    for n in order:
        b, l = d[n]
        placement[n] = (0x4000 + len(overlay), b, l)
        overlay += mem[b:b + l]
    thunks = {}
    thunk_bytes = bytearray()
    for n in order:
        new, b, l = placement[n]
        for pos, target in relocs:
            if not (b <= pos < b + l - 1):
                continue
            off = (new - 0x4000) + (pos - b)
            moved = None
            for n2 in order:
                nb, b2, l2 = placement[n2]
                if b2 <= target < b2 + l2:
                    moved = nb + (target - b2)
                    break
            if moved is None:
                if target not in thunks:
                    newt = 0x4000 + len(overlay) + len(thunk_bytes)
                    thunks[target] = newt
                    thunk_bytes += bytes([0xA9, target & 0xFF, 0x85, 0x06,
                                          0xA9, target >> 8, 0x85, 0x07,
                                          0x20, RC & 0xFF, RC >> 8, 0x60])
                moved = thunks[target]
            overlay[off] = moved & 0xFF
            overlay[off + 1] = moved >> 8
    overlay += thunk_bytes
    open(S2 + ".ovl", "wb").write(bytes(overlay) + b"\x00")

    s = tramp
    for name, key in (("compile-word-stmt", "c-wstmt-"),
                      ("word-list1", "w-lst1-x"),
                      ("stmt-cond", "cond-x")):
        entry = placement[key][0]
        st = s.index(" (define-abs (" + name + ")")
        depth = 0
        for i in range(st, len(s)):
            if s[i] == "(":
                depth += 1
            elif s[i] == ")":
                depth -= 1
                if depth == 0:
                    en = i + 1
                    break
        s = s[:st] + re.sub(r"\(jsr \d+\)", "(jsr %d)" % entry,
                            s[st:en]) + s[en:]
    open(TRAMP_SRC, "w").write(s)
    subprocess.run([PY, os.path.join(SELF, "rename_long.py"), TRAMP_SRC,
                    TRAMP_SRC], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "minify.py"), TRAMP_SRC, SELF_MIN],
                   check=True, stdout=subprocess.DEVNULL)

    compile_map(emu, STAGE0, SELF_MIN, S2_RAW, False)
    add_rc(part, S2_RAW, S2)

    compile_map(emu, S2, SELF_MIN, S3_RAW, False, S2 + ".ovl")
    add_rc(part, S3_RAW, S3)
    if open(S2, "rb").read() != open(S3, "rb").read():
        raise SystemExit("stage2 and stage3 differ")

    compiler = open(os.path.join(ROOT, "atari", "compiler.scm")).read()
    fn = test.extract(compiler, "alist-set!")
    parts = []
    for name in ("native-runtime.scm", "dos-output.scm"):
        parts.append(open(os.path.join(SELF, name)).read())
    parts.append(test.PRELUDE)
    parts.append("(word-scheme alist-set!)\n" + fn + """
(define-abs-word ws-l 0)
(define-abs-word ws-r 0)
(define-abs-word ws-m 0)
(set-word! ws-l (cons (cons 1 10) (cons (cons 2 20) 0)))
(set-word! ws-r (call-word alist-set! 1 11 ws-l))
(set-word! ws-m (call-word alist-set! 3 30 ws-l))
(call make-out-name)
(call open-out)
(call out-byte (wlow (cdr (car ws-r))))
(call out-byte (wlow (cdr (car (cdr ws-r)))))
(call out-byte (wlow (cdr (car (cdr (cdr ws-m))))))
(call out-byte (wlow (car (car ws-r))))
(call close-out)
(label DONE) (goto DONE)
""")
    open(INPUT, "w").write("".join(parts))
    mem, segs, run_addr, raw = load_xex(S2)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = emu.Cio(INPUT, PROGRAM, S2 + ".ovl")
    cpu.cio_hook = cio.handle
    cpu.run(120000000)
    if not cio.output:
        raise SystemExit("overlay compiler produced no program")
    with open(PROGRAM, "wb") as f:
        f.write(bytes(cio.output))
    mem, segs, run_addr, raw = load_xex(PROGRAM)
    cpu = CPU(mem)
    cpu.pc = run_addr
    out = emu.Cio("/dev/null", RESULT)
    cpu.cio_hook = out.handle
    cpu.run(30000000)
    got = bytes(out.output)
    if got != bytes([11, 20, 30, 1]):
        raise SystemExit("alist result %s" % got.hex())

    import hashlib
    print("word-overlay: stage2 == stage3, sha1 %s"
          % hashlib.sha1(open(S2, "rb").read()).hexdigest())
    print("word-overlay: overlay %d bytes; cond $%04X, word-stmt $%04X, list $%04X"
          % (len(overlay), placement["cond-x"][0],
             placement["c-wstmt-"][0], placement["w-lst1-x"][0]))
    print("word-overlay: alist-set! 11/20/30/1")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--compile"]:
        child_compile(sys.argv[2], sys.argv[3], sys.argv[4],
                      sys.argv[5] == "1", sys.argv[6], sys.argv[7])
        sys.exit(0)
    sys.exit(main())
