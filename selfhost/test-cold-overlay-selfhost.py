#!/usr/bin/env python3
"""Self-host with stmt-cas/stmt-let in a fixed bank-2 overlay."""
import hashlib
import importlib.util
import re
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BUILD_GAME = os.path.join(ROOT, "atari", "build-game")
OVERLAY_SRC = os.path.join(SELF, "bcomp-overlay2.scm")
STAGE0 = os.path.join(SELF, ".cold2-stage0.xex")
TRAMP_SRC = os.path.join(SELF, ".cold2-tramp.scm")
TRAMP_MIN = os.path.join(SELF, ".cold2-tramp.min.scm")
EXT_SRC = os.path.join(SELF, ".cold2-ext.scm")
EXT_MIN = os.path.join(SELF, ".cold2-ext.min.scm")
EXT_RAW = os.path.join(SELF, ".cold2-ext-raw.xex")
STAGE2_RAW = os.path.join(SELF, ".cold2-stage2-raw.xex")
STAGE2 = os.path.join(SELF, ".cold2-stage2.xex")
STAGE3_RAW = os.path.join(SELF, ".cold2-stage3-raw.xex")
STAGE3 = os.path.join(SELF, ".cold2-stage3.xex")
WORDLET = os.path.join(SELF, ".cold2-wordlet.xex")
RC = 0xB770
TRAMP = 0xC000
SELECTED = [
    ("stmt-case", "cas-ext", 16384, ""),
    ("stmt-let", "let-ext", 17060, ""),
    ("stmt-lw", "lw-ext", 18000, ""),
    ("stmt-if", "if-ext", 20000, ""),
    ("stmt-while", "wh-ext", 21000, ""),
    ("stmt-begin", "bg-ext", 22000, ""),
    ("stmt-when", "wn-ext", 23000, ""),
    ("stmt-unless", "un-ext", 24000, ""),
    ("stmt-cond", "cond-ext", 0, ""),
    ("compile-word-var", "cvar-ext", 0, ""),
    ("word-lt", "wlt-ext", 0, ""),
    ("word-gt", "wgt-ext", 0, ""),
    ("word-add", "wadd-ext", 0, ""),
    ("word-sub", "wsub-ext", 0, ""),
    ("word-shl", "wshl-ext", 0, ""),
    ("word-shr", "wshr-ext", 0, ""),
    ("expr-if", "eif-ext", 0, ""),
    ("stmt-poke", "spok-ext", 0, ""),
    ("stmt-aset", "sase-ext", 0, ""),
    ("stmt-memwrite", "smem-ext", 0, ""),
    ("stmt-label", "slab-ext", 0, ""),
    ("stmt-goto", "sgto-ext", 0, ""),
    ("stmt-returnw", "srtw-ext", 0, ""),
    ("stmt-return-t", "srtt-ext", 0, ""),
    ("stmt-ldx", "sldx-ext", 0, ""),
    ("stmt-sty", "ssty-ext", 0, ""),
    ("stmt-jsr", "sjsr-ext", 0, ""),
    ("stmt-set", "sset-ext", 0, ""),
    ("stmt-setw", "ssw-ext", 0, ""),
    ("expr-abyte", "xab-ext", 0, ""),
    ("expr-memread", "xmr-ext", 0, ""),
    ("word-bytes", "wbyt-ext", 0, ""),
    ("word-low", "wlow-ext", 0, ""),
    ("word-high", "whi-ext", 0, ""),
    ("expr-not", "enot-ext", 0, ""),
]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def extract_form(source, name):
    match = re.search(r"\(define-abs \(" + re.escape(name) + r"(?=[\s)])",
                      source)
    if not match:
        raise SystemExit("definition not found: " + name)
    start = match.start()
    depth = 0
    comment = False
    string = False
    escape = False
    for i in range(start, len(source)):
        c = source[i]
        if comment:
            if c == "\n":
                comment = False
            continue
        if string:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                string = False
            continue
        if c == ";":
            comment = True
        elif c == '"':
            string = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise SystemExit("unterminated " + name)


def stub(name, entry, params=""):
    sig = name + ((" " + params) if params else "")
    return ("(define-abs (%s)\n"
            "  (poke 4 %d)\n"
            "  (poke 5 %d)\n"
            "  (jsr %d)\n"
            "  (return 0))" %
            (sig, entry & 0xFF, entry >> 8, TRAMP))


def tramp_bytes():
    code = bytearray([0x48])
    code += bytes([0xAD, 0x01, 0xD3, 0x29, 0xC3, 0x09, 0x08, 0x8D, 0x01, 0xD3])
    ret = TRAMP + len(code) + 9
    code += bytes([0xA9, ret >> 8, 0x48, 0xA9, (ret - 1) & 0xFF, 0x48])
    code += bytes([0x6C, 0x04, 0x00])
    code += bytes([0xAD, 0x01, 0xD3, 0x29, 0xC3, 0x09, 0x30, 0x8D, 0x01, 0xD3])
    code += bytes([0x68, 0x60])
    return bytes(code)


def replace_form(source, name, replacement):
    body = extract_form(source, name)
    return source.replace(body, replacement, 1)


def rc_bytes():
    rc = bytearray(b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3")
    after = RC + 19
    rc += bytes([0xA9, after >> 8, 0x48, 0xA9, (after - 1) & 0xFF, 0x48])
    rc += b"\x6c\x06\x00\x48"
    rc += b"\xad\x01\xd3\x29\xc3\x09\x08\x8d\x01\xd3\x68\x60"
    return bytes(rc)


def compile_map(emu, compiler, source, out, need_map):
    mem, segs, run_addr, raw = load_xex(compiler)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = emu.Cio(source, out)
    cpu.cio_hook = cio.handle
    cpu.run(600000000)
    if not cio.output:
        raise SystemExit("compiler produced no output for " + source)
    with open(out, "wb") as f:
        f.write(bytes(cio.output))
    if not need_map:
        return None, None
    tables = cpu.banks[1]
    mapbank = cpu.banks[3]
    procs = []
    for i in range(256):
        base = 0x4000 + i * 16
        name = bytes(tables[base - 0x4000:base - 0x4000 + 8]).split(b"\0")[0]
        if not name:
            break
        body = tables[base - 0x4000 + 13] | (tables[base - 0x4000 + 14] << 8)
        length = mapbank[0x3000 + i * 2] | (mapbank[0x3000 + i * 2 + 1] << 8)
        procs.append((name.decode("latin-1"), body, length))
    count = mapbank[0x0000] | (mapbank[0x0001] << 8)
    relocs = []
    for i in range(count):
        off = 0x0002 + i * 4
        pos = mapbank[off] | (mapbank[off + 1] << 8)
        target = mapbank[off + 2] | (mapbank[off + 3] << 8)
        relocs.append((pos, target))
    return procs, relocs


def append_rc(part, raw_path, out_path):
    segs, run_addr = part.parse_xex(open(raw_path, "rb").read())
    if max(a + len(d) for a, d in segs) >= RC:
        raise SystemExit("code overlaps the rc trampoline")
    segs = list(segs)
    segs.append((TRAMP, bytearray(tramp_bytes())))
    segs.append((RC, bytearray(rc_bytes())))
    part.write_xex(segs, run_addr, out_path)


def main():
    part = module("partition", os.path.join(SELF, "partition.py"))
    emu = module("emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))

    subprocess.run(
        [BUILD_GAME, "-l", "45056", "tests/empty.scm", OVERLAY_SRC, STAGE0],
        cwd=os.path.join(ROOT, "atari"), check=True,
        env=dict(os.environ, KLUKJI_ABS_BASE="43008"),
        stdout=subprocess.DEVNULL)

    source = open(OVERLAY_SRC).read()
    tramp = source
    for name, ext, placeholder, params in SELECTED:
        tramp = replace_form(tramp, name, stub(name, placeholder, params))
    open(TRAMP_SRC, "w").write(tramp)

    ext_bodies = []
    for name, ext, _, _ in SELECTED:
        body = extract_form(source, name).replace(
            "(define-abs (" + name, "(define-abs (" + ext, 1)
        ext_bodies.append(body)
    ext = tramp.replace(" (label START)",
                        "\n".join(ext_bodies) + "\n (label START)", 1)
    open(EXT_SRC, "w").write(ext)

    for src, mini in ((TRAMP_SRC, TRAMP_MIN), (EXT_SRC, EXT_MIN)):
        subprocess.run([PY, os.path.join(SELF, "rename_long.py"), src, src],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run([PY, os.path.join(SELF, "minify.py"), src, mini],
                       check=True, stdout=subprocess.DEVNULL)

    procs, relocs = compile_map(emu, STAGE0, EXT_MIN, EXT_RAW, True)
    d = {n: (b, l) for n, b, l in procs}
    placement = {}
    entry = 0x4000
    for name, ext, _, _ in SELECTED:
        if ext not in d:
            raise SystemExit("extended procedure missing from map: " + ext)
        body, length = d[ext]
        placement[ext] = (body, length, entry)
        entry += length

    raw = open(EXT_RAW, "rb").read()
    segs, run_addr = part.parse_xex(raw)
    mem = bytearray(0x10000)
    for a, data in segs:
        mem[a:a + len(data)] = data
    overlay = bytearray()
    for name, ext, _, _ in SELECTED:
        body, length, _ = placement[ext]
        overlay += mem[body:body + length]

    def owner(addr):
        for name, ext, _, _ in SELECTED:
            body, length, base = placement[ext]
            if body <= addr < body + length:
                return (ext, body, base)
        return None

    thunks = {}
    thunk_bytes = bytearray()
    for pos, target in relocs:
        own = owner(pos)
        if own is None:
            continue
        at = own[2] - 0x4000 + (pos - own[1])
        moved = owner(target)
        if moved:
            new = moved[2] + (target - moved[1])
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
    ovl_path = STAGE2 + ".ovl"
    open(ovl_path, "wb").write(bytes(overlay) + b"\x00")

    final = tramp
    for name, ext, _, params in SELECTED:
        final = replace_form(final, name, stub(name, placement[ext][2], params))
    open(TRAMP_SRC, "w").write(final)
    subprocess.run([PY, os.path.join(SELF, "rename_long.py"),
                    TRAMP_SRC, TRAMP_SRC], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run([PY, os.path.join(SELF, "minify.py"),
                    TRAMP_SRC, TRAMP_MIN], check=True,
                   stdout=subprocess.DEVNULL)

    compile_map(emu, STAGE0, TRAMP_MIN, STAGE2_RAW, False)
    append_rc(part, STAGE2_RAW, STAGE2)

    mem, segs, run_addr, raw = load_xex(STAGE2)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cio = emu.Cio(TRAMP_MIN, STAGE3_RAW, ovl_path)
    cpu.cio_hook = cio.handle
    cpu.run(600000000)
    if not cio.output:
        raise SystemExit("stage2 produced no output")
    with open(STAGE3_RAW, "wb") as f:
        f.write(bytes(cio.output))
    append_rc(part, STAGE3_RAW, STAGE3)

    a = open(STAGE2, "rb").read()
    b = open(STAGE3, "rb").read()
    if a != b:
        raise SystemExit("stage2 and stage3 differ")
    print("cold-overlay-selfhost: stage2 == stage3, %d bytes, overlay %d bytes"
          % (len(a), len(overlay)))
    print("cold-overlay-selfhost: sha1 " + hashlib.sha1(a).hexdigest())

    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), STAGE2,
                    os.path.join(SELF, "word-let-test.scm"), WORDLET, ovl_path],
                   check=True, stdout=subprocess.DEVNULL)
    mem, segs, run_addr, raw = load_xex(WORDLET)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(1000000)
    got = cpu.mem[0x600] | (cpu.mem[0x601] << 8)
    if got != 7:
        raise SystemExit("stage2 word-let output %d, want 7" % got)
    print("cold-overlay-selfhost: stage2 compiled word-let -> 7")

    lt_out = os.path.join(SELF, ".cold2-wordlt.xex")
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), STAGE2,
                    os.path.join(SELF, "word-compare-test.scm"), lt_out, ovl_path],
                   check=True, stdout=subprocess.DEVNULL)
    mem, segs, run_addr, raw = load_xex(lt_out)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(1000000)
    want = [1, 0, 1, 0]
    got = list(cpu.mem[0x600:0x604])
    if got != want:
        raise SystemExit("stage2 word-compare output %s, want %s"
                         % (got, want))
    print("cold-overlay-selfhost: stage2 compiled w</w> -> 1/0/1/0")

    return 0


if __name__ == "__main__":
    sys.exit(main())
