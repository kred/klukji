#!/usr/bin/env python3
"""Self-host with stmt-cas/stmt-let in a fixed bank-2 overlay."""
import hashlib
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
CAS_PLACEHOLDER = 16384
LET_PLACEHOLDER = 17060


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def extract_form(source, name):
    start = source.index("(define-abs (" + name + ")")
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


def stub(name, entry):
    return ("(define-abs (%s)\n"
            "  (poke 54017 (bor (band (peek 54017) 207) 8))\n"
            "  (jsr %d)\n"
            "  (poke 54017 (bor (band (peek 54017) 195) 48))\n"
            "  (return 0))" % (name, entry))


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


def append_rc(part, raw_path, out_path):
    segs, run_addr = part.parse_xex(open(raw_path, "rb").read())
    if max(a + len(d) for a, d in segs) >= RC:
        raise SystemExit("code overlaps the rc trampoline")
    segs = list(segs)
    segs.append((RC, bytearray(rc_bytes())))
    part.write_xex(segs, run_addr, out_path)


def main():
    part = module("partition", os.path.join(SELF, "partition.py"))
    emu = module("emu_bcomp", os.path.join(SELF, "emu-bcomp.py"))

    subprocess.run(
        [BUILD_GAME, "-l", "40960", "tests/empty.scm", OVERLAY_SRC, STAGE0],
        cwd=os.path.join(ROOT, "atari"), check=True,
        stdout=subprocess.DEVNULL)

    source = open(OVERLAY_SRC).read()
    tramp = replace_form(source, "stmt-case", stub("stmt-case", CAS_PLACEHOLDER))
    tramp = replace_form(tramp, "stmt-let", stub("stmt-let", LET_PLACEHOLDER))
    open(TRAMP_SRC, "w").write(tramp)

    cas_ext = extract_form(source, "stmt-case").replace(
        "(define-abs (stmt-case)", "(define-abs (cas-ext)", 1)
    let_ext = extract_form(source, "stmt-let").replace(
        "(define-abs (stmt-let)", "(define-abs (let-ext)", 1)
    ext = tramp.replace(" (label START)",
                        cas_ext + "\n" + let_ext + "\n (label START)", 1)
    open(EXT_SRC, "w").write(ext)

    for src, mini in ((TRAMP_SRC, TRAMP_MIN), (EXT_SRC, EXT_MIN)):
        subprocess.run([PY, os.path.join(SELF, "rename_long.py"), src, src],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run([PY, os.path.join(SELF, "minify.py"), src, mini],
                       check=True, stdout=subprocess.DEVNULL)

    procs, relocs = compile_map(emu, STAGE0, EXT_MIN, EXT_RAW, True)
    d = {n: (b, l) for n, b, l in procs}
    if "cas-ext" not in d or "let-ext" not in d:
        raise SystemExit("extended procedures missing from map")
    cas_addr, cas_len = d["cas-ext"]
    let_addr, let_len = d["let-ext"]
    cas_entry = 0x4000
    let_entry = cas_entry + cas_len

    raw = open(EXT_RAW, "rb").read()
    segs, run_addr = part.parse_xex(raw)
    mem = bytearray(0x10000)
    for a, data in segs:
        mem[a:a + len(data)] = data
    overlay = bytearray(mem[cas_addr:cas_addr + cas_len])
    let_off = len(overlay)
    overlay += mem[let_addr:let_addr + let_len]

    def owner(addr):
        if cas_addr <= addr < cas_addr + cas_len:
            return ("cas", cas_addr, cas_entry)
        if let_addr <= addr < let_addr + let_len:
            return ("let", let_addr, let_entry)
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

    final = replace_form(tramp, "stmt-case", stub("stmt-case", cas_entry))
    final = replace_form(final, "stmt-let", stub("stmt-let", let_entry))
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
                    os.path.join(SELF, "word-lt-test.scm"), lt_out, ovl_path],
                   check=True, stdout=subprocess.DEVNULL)
    mem, segs, run_addr, raw = load_xex(lt_out)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(1000000)
    if cpu.mem[0x600] != 1 or cpu.mem[0x601] != 0:
        raise SystemExit("stage2 word-lt output %d/%d, want 1/0"
                         % (cpu.mem[0x600], cpu.mem[0x601]))
    print("cold-overlay-selfhost: stage2 compiled w< -> 1/0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
