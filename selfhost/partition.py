#!/usr/bin/env python3
"""Partition bcomp procedures into 130XE bank 2 with relocation.

Usage: partition.py COMPILER.xex SOURCE.scm NAME[,NAME...] OUT.xex

The compiler is run under the Python 6502 harness to obtain its procedure
lengths and relocation records.  Selected procedure bodies are copied into a
contiguous overlay at $4000, recorded JSR/JMP operands are relocated,
resident call sites are patched to descriptor stubs, and a loader copies the
overlay image from $AE00 into bank 2 before entry.  Relative branches inside a procedure remain
valid.  Overlay calls into the banked resident window go through a resident
$0700 trampoline and per-target overlay thunks.

"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import CPU, load_xex  # noqa: E402

IMPLIED = {0x00, 0x08, 0x0A, 0x18, 0x28, 0x2A, 0x38, 0x40, 0x48, 0x4A,
           0x58, 0x60, 0x68, 0x6A, 0x78, 0x88, 0x8A, 0x98, 0x9A, 0xA8,
           0xAA, 0xB8, 0xBA, 0xC8, 0xCA, 0xD8, 0xE8, 0xEA, 0xF8}
IMMEDIATE = {0x09, 0x29, 0x49, 0x69, 0xA0, 0xA2, 0xA9, 0xC0, 0xC9,
             0xE0, 0xE9}
ZP = {0x05, 0x06, 0x24, 0x25, 0x26, 0x45, 0x46, 0x65, 0x66, 0x84,
      0x85, 0x86, 0xA4, 0xA5, 0xA6, 0xC4, 0xC5, 0xC6, 0xE4, 0xE5, 0xE6}
ZPX = {0x15, 0x16, 0x34, 0x35, 0x36, 0x55, 0x56, 0x74, 0x75, 0x76,
       0x94, 0x95, 0xB4, 0xB5, 0xB6, 0xD5, 0xD6, 0xF5, 0xF6}
ZPY = {0x96, 0xB6, 0x97, 0xB7}
ABS = {0x0D, 0x0E, 0x20, 0x2C, 0x2D, 0x2E, 0x4C, 0x4D, 0x4E, 0x6C,
       0x6D, 0x6E, 0x8C, 0x8D, 0x8E, 0xAC, 0xAD, 0xAE, 0xCC, 0xCD,
       0xCE, 0xEC, 0xED, 0xEE}
ABX = {0x1D, 0x1E, 0x3D, 0x3E, 0x5D, 0x5E, 0x7D, 0x7E, 0x9D, 0xBC,
       0xBD, 0xBE, 0xDD, 0xDE, 0xFD, 0xFE}
ABY = {0x19, 0x39, 0x59, 0x79, 0x99, 0xB9, 0xD9, 0xF9}
INDX = {0x01, 0x21, 0x41, 0x61, 0x81, 0xA1, 0xC1, 0xE1}
INDY = {0x11, 0x31, 0x51, 0x71, 0x91, 0xB1, 0xD1, 0xF1}
REL = {0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0}


def insn_len(op):
    if op in IMPLIED or op in REL:
        return 1 if op in IMPLIED else 2
    if op in IMMEDIATE or op in ZP or op in ZPX or op in ZPY or op in INDX or op in INDY:
        return 2
    if op in ABS or op in ABX or op in ABY:
        return 3
    raise SystemExit(f"unknown opcode ${op:02X} in overlay range")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def compile_with_map(compiler, source):
    mod = load_module("emu_bcomp", os.path.join(os.path.dirname(__file__), "emu-bcomp.py"))
    mem, segs, run, raw = load_xex(compiler)
    cpu = CPU(mem)
    cpu.pc = run
    tmp = os.path.join(os.path.dirname(__file__), ".partition.out.xex")
    cio = mod.Cio(source, tmp)
    cpu.cio_hook = cio.handle
    cpu.run(200000000)
    if os.path.exists(tmp):
        os.unlink(tmp)
    if not cio.output:
        raise SystemExit("compiler produced no output")
    out = bytearray(cio.output)
    tables = cpu.banks[1]
    mapbank = cpu.banks[2]
    procs = []
    for i in range(256):
        base = 0x4000 + i * 16
        name = bytes(tables[base - 0x4000:base - 0x4000 + 8]).split(b"\0")[0]
        if not name:
            break
        body = tables[base - 0x4000 + 13] | (tables[base - 0x4000 + 14] << 8)
        loff = i * 2
        length = mapbank[loff] | (mapbank[loff + 1] << 8)
        procs.append((name.decode("latin-1"), body, length))
    count = mapbank[0x200] | (mapbank[0x201] << 8)
    relocs = []
    for i in range(count):
        off = 0x202 + i * 4
        pos = mapbank[off] | (mapbank[off + 1] << 8)
        target = mapbank[off + 2] | (mapbank[off + 3] << 8)
        relocs.append((pos, target))
    return bytes(out), procs, relocs


def parse_xex(raw):
    i = 0
    segs = []
    run = None
    while i < len(raw):
        if raw[i:i + 2] == b"\xe0\x02":
            run = raw[i + 4] | (raw[i + 5] << 8)
            break
        if raw[i:i + 2] != b"\xff\xff":
            raise SystemExit("bad XEX segment marker")
        start = raw[i + 2] | (raw[i + 3] << 8)
        end = raw[i + 4] | (raw[i + 5] << 8)
        data = raw[i + 6:i + 6 + end - start + 1]
        i += 6 + end - start + 1
        segs.append((start, bytearray(data)))
    return segs, run


def write_xex(segs, run, path):
    out = bytearray()
    for start, data in segs:
        end = start + len(data) - 1
        out += b"\xff\xff" + bytes([start & 0xFF, start >> 8,
                                    end & 0xFF, end >> 8]) + data
    out += bytes([0xE0, 0x02, 0xE1, 0x02, run & 0xFF, run >> 8])
    open(path, "wb").write(out)


def disasm(code, start, end):
    """Yield (address, opcode, operand-or-None, length)."""
    a = start
    while a < end:
        op = code[a - start]
        ln = insn_len(op)
        operand = None
        if ln == 2:
            operand = code[a - start + 1]
        elif ln == 3:
            operand = code[a - start + 1] | (code[a - start + 2] << 8)
        yield a, op, operand, ln
        a += ln


def assemble_loader(length, base=0x0580):
    code = bytearray()
    code += b"\xad\x01\xd3\x29\xcf\x09\x08\x8d\x01\xd3"
    code += b"\xa2\x00"
    loop = len(code)
    code += b"\xbd\x00\xae"
    code += b"\x9d\x00\x40"
    code += b"\xe8"
    code += b"\xe0" + bytes([length])
    off = loop - (len(code) + 2)
    code += b"\xd0" + bytes([off & 0xFF])
    code += b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3"
    code += b"\x4c\x00\x20"
    return bytes(code)


def main():
    if len(sys.argv) != 5:
        print(__doc__)
        return 1
    compiler, source, names_arg, outpath = sys.argv[1:]
    names = [n for n in names_arg.split(",") if n]
    raw, procs, relocs = compile_with_map(compiler, source)
    segs, run = parse_xex(raw)
    code_start, code_data = segs[0]
    code_end = code_start + len(code_data)
    by_name = {name: (body, length) for name, body, length in procs}
    selected = []
    for name in names:
        key = name[:8]
        if key not in by_name:
            raise SystemExit("procedure not found: " + name)
        body, length = by_name[key]
        if length == 0:
            raise SystemExit("missing length for " + name)
        selected.append((key, body, body + length, length))
    if len(selected) > 4:
        raise SystemExit("at most four overlay procedures fit the stub area")
    # Assign contiguous overlay addresses.
    overlay = bytearray()
    placement = {}
    for key, body, end, length in selected:
        placement[key] = (body, end, 0x4000 + len(overlay), len(overlay))
        overlay += code_data[body - code_start:body - code_start + length]
    # Relocate recorded JSR/JMP operands inside moved procedures.
    def owner(addr):
        for key, body, end, length in selected:
            if body <= addr < end:
                return key
        return None
    hidden = []
    for pos, target in relocs:
        key = owner(pos)
        if key is None:
            continue
        body = [b for k, b, e, l in selected if k == key][0]
        moved = owner(target)
        at = placement[key][3] + (pos - body)
        if moved:
            ob = [b for k, b, e, l in selected if k == moved][0]
            new_target = placement[moved][2] + (target - ob)
            overlay[at] = new_target & 0xFF
            overlay[at + 1] = new_target >> 8
        elif 0x4000 <= target < 0x8000:
            hidden.append((key, pos, target))
    # Append overlay thunks for resident targets hidden by bank 2.
    thunk = {}
    for _, _, target in hidden:
        if target in thunk:
            continue
        thunk[target] = 0x4000 + len(overlay)
        overlay += bytes([0xA9, target & 0xFF, 0x85, 0x06,
                          0xA9, target >> 8, 0x85, 0x07,
                          0x20, 0x00, 0x07, 0x60])
    for key, pos, target in hidden:
        body = [b for k, b, e, l in selected if k == key][0]
        at = placement[key][3] + (pos - body)
        overlay[at] = thunk[target] & 0xFF
        overlay[at + 1] = thunk[target] >> 8
    # Resident call sites -> per-procedure descriptor stubs at $0500+16*i.
    stub_base = 0x0500
    generic = 0x0540
    loader = 0x0580
    for i, (key, body, end, length) in enumerate(selected):
        stub = stub_base + 16 * i
        for pos, target in relocs:
            if target != body:
                continue
            if any(b <= pos < e for _, b, e, _ in selected):
                continue
            code_data[pos - code_start] = stub & 0xFF
            code_data[pos - code_start + 1] = stub >> 8
    # Low-memory stubs, generic trampoline, resident-call trampoline, loader.
    low = bytearray(0x0800 - 0x0500)
    for i, name in enumerate(names):
        key = name[:8]
        target = placement[key][2]
        stub = bytes([0xA9, target & 0xFF, 0x85, 0x04,
                      0xA9, target >> 8, 0x85, 0x05,
                      0x4C, generic & 0xFF, generic >> 8])
        low[16 * i:16 * i + len(stub)] = stub
    gen = bytearray()
    gen += b"\xad\x01\xd3\x29\xcf\x09\x08\x8d\x01\xd3"
    ret = generic + 19
    gen += bytes([0xA9, ret >> 8, 0x48, 0xA9, (ret - 1) & 0xFF, 0x48])
    gen += b"\x6c\x04\x00"
    gen += b"\x48"
    gen += b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3"
    gen += b"\x68\x60"
    low[generic - 0x0500:generic - 0x0500 + len(gen)] = gen
    # Overlay -> resident trampoline at $0700.  Entered with bank 2 selected
    # and the target in $06/$07.  It switches to bank 0, jumps indirect with
    # an RTS-order return stub, then restores bank 2 and A.
    rc = 0x0700
    rcb = bytearray(b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3")
    after = rc + 19
    rcb += bytes([0xa9, after >> 8, 0x48, 0xa9, (after - 1) & 0xFF, 0x48])
    rcb += b"\x6c\x06\x00"
    rcb += b"\x48"
    rcb += b"\xad\x01\xd3\x29\xcf\x09\x08\x8d\x01\xd3"
    rcb += b"\x68\x60"
    low[rc - 0x0500:rc - 0x0500 + len(rcb)] = rcb
    ldr = assemble_loader(len(overlay), loader)
    low[loader - 0x0500:loader - 0x0500 + len(ldr)] = ldr
    out_segs = [(0x0500, low), (code_start, code_data), (0xAE00, overlay)]
    write_xex(out_segs, loader, outpath)
    print("partitioned " + ", ".join(k for k, *_ in selected) +
          f" ({len(overlay)} overlay bytes at $4000)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
