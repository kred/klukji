#!/usr/bin/env python3
"""Self-host bcomp-tramp with stmt-cond in a fixed $4000 overlay.

The resident compiler keeps a $B770 bank-restoring trampoline.  A small
linker copies the real stmt-cond body to $4000, routes its resident calls
through $B770, and adds the same trampoline segment to stage2 and stage3.
"""
import importlib.util
import os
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
STAGE0 = os.path.join(SELF, ".cond-overlay-stage0.xex")
DUMMY = os.path.join(SELF, ".cond-overlay-dummy.ovl")
SELF_SRC = os.path.join(SELF, ".cond-overlay-self.scm")
SELF_MIN = os.path.join(SELF, ".cond-overlay-self.min.scm")
EXT_SRC = os.path.join(SELF, ".cond-overlay-ext.scm")
EXT_MIN = os.path.join(SELF, ".cond-overlay-ext.min.scm")
STAGE2_RAW = os.path.join(SELF, ".cond-overlay-stage2-raw.xex")
STAGE2 = os.path.join(SELF, ".cond-overlay-stage2.xex")
STAGE3_RAW = os.path.join(SELF, ".cond-overlay-stage3-raw.xex")
STAGE3 = os.path.join(SELF, ".cond-overlay-stage3.xex")
EXT_RAW = os.path.join(SELF, ".cond-overlay-ext-raw.xex")
RC = 0xB770


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def extract_form(source, name):
    start = source.index("(define-abs (" + name + ")")
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "(":
            depth += 1
        elif source[i] == ")":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise SystemExit("unterminated " + name)


def compile_map(emu, compiler, source, out, need_map):
    mem, segs, run_addr, raw = load_xex(compiler)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = emu.Cio(source, out, DUMMY)
    cpu.cio_hook = cio.handle
    cpu.run(250000000)
    if not cio.output:
        raise SystemExit("compiler produced no output for " + source)
    with open(out, "wb") as f:
        f.write(bytes(cio.output))
    if not need_map:
        return
    tables = cpu.banks[1]
    mapbank = cpu.banks[3]
    procs = []
    for i in range(256):
        base = 0x4000 + i * 16
        name = bytes(tables[base - 0x4000:base - 0x4000 + 8]).split(b"\0")[0]
        if not name:
            break
        body = tables[base - 0x4000 + 13] | (tables[base - 0x4000 + 14] << 8)
        length = mapbank[i * 2] | (mapbank[i * 2 + 1] << 8)
        procs.append((name.decode("latin-1"), body, length))
    count = mapbank[0x200] | (mapbank[0x201] << 8)
    relocs = []
    for i in range(count):
        off = 0x202 + i * 4
        pos = mapbank[off] | (mapbank[off + 1] << 8)
        target = mapbank[off + 2] | (mapbank[off + 3] << 8)
        relocs.append((pos, target))
    return procs, relocs


def rc_bytes():
    rc = bytearray(b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3")
    after = RC + 19
    rc += bytes([0xA9, after >> 8, 0x48, 0xA9, (after - 1) & 0xFF, 0x48])
    rc += b"\x6c\x06\x00\x48"
    rc += b"\xad\x01\xd3\x29\xc3\x09\x08\x8d\x01\xd3\x68\x60"
    return bytes(rc)


def main():
    part = module("partition", os.path.join(SELF, "partition.py"))
    emu = module("emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))

    env = dict(os.environ, KLUKJI_ABS_BASE="40960")
    subprocess.run([BUILD_GAME, "-l", "40960", "tests/empty.scm", FULL,
                    STAGE0], cwd=os.path.join(ROOT, "atari"), env=env,
                   check=True, stdout=subprocess.DEVNULL)
    open(DUMMY, "wb").write(b"\x00")

    for src, dst, mini in ((TRAMP, SELF_SRC, SELF_MIN),):
        subprocess.run([PY, os.path.join(SELF, "rename_long.py"), src, dst],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run([PY, os.path.join(SELF, "minify.py"), dst, mini],
                       check=True, stdout=subprocess.DEVNULL)

    compile_map(emu, STAGE0, SELF_MIN, STAGE2_RAW, False)

    tramp = open(TRAMP).read()
    body = extract_form(open(FULL).read(), "stmt-cond")
    body = body.replace("(define-abs (stmt-cond)",
                        "(define-abs (cond-ext)", 1)
    ext = tramp.replace(" (label START)", body + "\n (label START)", 1)
    open(EXT_SRC, "w").write(ext)
    subprocess.run([PY, os.path.join(SELF, "rename_long.py"), EXT_SRC, EXT_SRC],
                   check=True, stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "minify.py"), EXT_SRC, EXT_MIN],
                   check=True, stdout=subprocess.DEVNULL)

    procs, relocs = compile_map(emu, STAGE0, EXT_MIN, EXT_RAW, True)
    d = {n: (b, l) for n, b, l in procs}
    if "cond-ext" not in d:
        raise SystemExit("cond-ext missing from the ext map")
    body_addr, body_len = d["cond-ext"]
    raw = open(EXT_RAW, "rb").read()
    segs, run_addr = part.parse_xex(raw)
    mem = bytearray(0x10000)
    for a, data in segs:
        mem[a:a + len(data)] = data
    overlay = bytearray(mem[body_addr:body_addr + body_len])
    thunks = {}
    thunk_bytes = bytearray()
    for pos, target in relocs:
        if not (body_addr <= pos < body_addr + body_len - 1):
            continue
        at = pos - body_addr
        if body_addr <= target < body_addr + body_len:
            new = 0x4000 + (target - body_addr)
        else:
            if target not in thunks:
                new = 0x4000 + len(overlay) + len(thunk_bytes)
                thunks[target] = new
                thunk_bytes += bytes([0xA9, target & 0xFF, 0x85, 0x06,
                                      0xA9, target >> 8, 0x85, 0x07,
                                      0x20, RC & 0xFF, RC >> 8, 0x60])
            new = thunks[target]
        overlay[at] = new & 0xFF
        overlay[at + 1] = new >> 8
    overlay += thunk_bytes
    open(STAGE2 + ".ovl", "wb").write(bytes(overlay) + b"\x00")

    rc = rc_bytes()
    segs, run_addr = part.parse_xex(open(STAGE2_RAW, "rb").read())
    if segs[0][0] + len(segs[0][1]) >= RC:
        raise SystemExit("stage2 code overlaps the rc trampoline")
    seg2 = list(segs)
    seg2.append((RC, bytearray(rc)))
    part.write_xex(seg2, run_addr, STAGE2)

    mem, segs, run_addr, raw = load_xex(STAGE2)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = emu.Cio(SELF_MIN, STAGE3_RAW, STAGE2 + ".ovl")
    cpu.cio_hook = cio.handle
    cpu.run(250000000)
    if not cio.output:
        raise SystemExit("stage2 produced no output")
    with open(STAGE3_RAW, "wb") as f:
        f.write(bytes(cio.output))

    segs, run_addr = part.parse_xex(open(STAGE3_RAW, "rb").read())
    seg3 = list(segs)
    seg3.append((RC, bytearray(rc)))
    part.write_xex(seg3, run_addr, STAGE3)

    a = open(STAGE2, "rb").read()
    b = open(STAGE3, "rb").read()
    if a != b:
        raise SystemExit("stage2 and stage3 differ")
    print("cond-overlay: stage2 == stage3, %d bytes, overlay %d bytes"
          % (len(a), len(overlay)))
    print("cond-overlay: sha1 " + __import__("hashlib").sha1(a).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main())
