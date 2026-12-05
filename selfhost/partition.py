#!/usr/bin/env python3
"""Partition bcomp procedures into 130XE bank 2 with relocation.

Usage: partition.py COMPILER.xex SOURCE.scm NAME[,NAME...] OUT.xex [FILE]

With FILE, the overlay is written to OUT.xex.ovl and the target is expected to
load D:OVERLAY.BIN into bank 2 at startup.  Otherwise the boot loader stages
the overlay from base memory.

The compiler is run under the Python 6502 harness to obtain its procedure
lengths and relocation records.  Selected procedure bodies are copied into a
contiguous overlay at $4000, recorded JSR/JMP operands are relocated, the
resident bodies are removed and the remaining code compacted, resident call
sites are patched to descriptor stubs, and a loader copies the staged overlay
into bank 2 before entry.  Relative branches inside a
procedure remain valid.  Every overlay call to resident code goes through a
high-memory trampoline and a per-target overlay thunk, because a resident
helper may leave bank 1 or 3 selected.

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
    mapbank = cpu.banks[3]
    procs = []
    for i in range(256):
        base = 0x4000 + i * 16
        name = bytes(tables[base - 0x4000:base - 0x4000 + 8]).split(b"\0")[0]
        if not name:
            break
        body = tables[base - 0x4000 + 13] | (tables[base - 0x4000 + 14] << 8)
        loff = 0x2000 + i * 2
        length = mapbank[loff] | (mapbank[loff + 1] << 8)
        procs.append((name.decode("latin-1"), body, length))
    count = mapbank[0x3000] | (mapbank[0x3001] << 8)
    relocs = []
    for i in range(count):
        off = 0x3002 + i * 4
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


def assemble_loader(length, stage, base=0x0580):
    """Copy `length` bytes from `stage` to $4000 in bank 2, then enter $2000."""
    pages, rem = divmod(length, 256)
    code = bytearray()
    code += b"\xad\x01\xd3\x29\xc3\x09\x08\x8d\x01\xd3"  # bank 2
    code += b"\xa9" + bytes([stage & 0xFF]) + b"\x85\x08\xa9" + bytes([stage >> 8]) + b"\x85\x09"  # src
    code += b"\xa9\x00\x85\x0a\xa9\x40\x85\x0b"          # dst = $4000
    code += bytes([0xa2, pages & 0xFF])
    code += bytes([0xf0, 0x10])                                  # no full page
    loop = len(code)
    code += b"\xa0\x00"
    page = len(code)
    code += b"\xb1\x08\x91\x0a\xc8"
    code += bytes([0xd0, (page - (len(code) + 2)) & 0xFF])
    code += b"\xe6\x09\xe6\x0b\xca"
    code += bytes([0xd0, (loop - (len(code) + 2)) & 0xFF])
    partial = len(code)
    code += bytes([0xa0, rem & 0xFF])
    code += b"\xf0\x09"
    part = len(code)
    code += b"\xb1\x08\x91\x0a\xc8"
    code += bytes([0xc0, rem & 0xFF])
    code += bytes([0xd0, (part - (len(code) + 2)) & 0xFF])
    # Patch the no-full-page branch, now that `partial` is known.
    code[29] = (partial - 30) & 0xFF
    code += b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3"  # base bank
    code += b"\x4c\x00\x20"
    return bytes(code)


def shifted(addr, holes):
    """Map an old code address after removing the selected procedure bodies."""
    removed = 0
    for body, end in holes:
        if addr < body:
            return addr - removed
        if addr < end:
            return None
        removed += end - body
    return addr - removed


def compact_code(code_start, code_data, selected, relocs):
    """Remove selected bodies and adjust resident relocations and entry JMP."""
    holes = sorted((body, end) for _, body, end, _ in selected)
    out = bytearray()
    cursor = code_start
    for body, end in holes:
        out += code_data[cursor - code_start:body - code_start]
        cursor = end
    out += code_data[cursor - code_start:]
    for pos, target in relocs:
        npos = shifted(pos, holes)
        if npos is None:
            continue
        ntarget = shifted(target, holes)
        if ntarget is None:
            # Resident call into a moved procedure: patched to a stub below.
            continue
        at = npos - code_start
        out[at] = ntarget & 0xFF
        out[at + 1] = ntarget >> 8
    if out[0] == 0x4C:
        target = out[1] | (out[2] << 8)
        ntarget = shifted(target, holes)
        if ntarget is not None:
            out[1] = ntarget & 0xFF
            out[2] = ntarget >> 8
    return out, holes


def main():
    if len(sys.argv) not in (5, 6):
        print(__doc__)
        return 1
    compiler, source, names_arg, outpath = sys.argv[1:5]
    file_overlay = len(sys.argv) == 6 and sys.argv[5] == "FILE"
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
    if len(selected) > 24:
        raise SystemExit("at most twenty-four overlay procedures fit the stub area")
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
        else:
            # Every resident call goes through the restoring trampoline.
            # A direct call may leave bank 1/3 selected and hide the overlay.
            hidden.append((key, pos, target))
    # Append overlay thunks for every resident target.
    thunk = {}
    thunk_sites = []
    thunk_targets = []
    for _, _, target in hidden:
        if target in thunk:
            continue
        thunk[target] = 0x4000 + len(overlay)
        thunk_sites.append(thunk[target])
        thunk_targets.append(target)
        overlay += bytes([0xA9, target & 0xFF, 0x85, 0x06,
                          0xA9, target >> 8, 0x85, 0x07,
                          0x20, 0x00, 0x07, 0x60])
    for key, pos, target in hidden:
        body = [b for k, b, e, l in selected if k == key][0]
        at = placement[key][3] + (pos - body)
        overlay[at] = thunk[target] & 0xFF
        overlay[at + 1] = thunk[target] >> 8
    # Remove moved bodies from the resident image and shift all following
    # code.  Relocations and the entry JMP are rewritten to the new layout.
    old_end = code_end
    code_data, holes = compact_code(code_start, code_data, selected, relocs)
    code_end = code_start + len(code_data)
    # Resident call sites -> per-procedure descriptor stubs.
    # Keep the runtime above $8000: DOS owns low memory, and bank 2 hides
    # $4000-$7FFF while an overlay is executing.
    runtime_base = max(code_end, 0x8000)
    stub_area = 16 * max(4, len(selected))
    RUNTIME_SIZE = stub_area + 160
    stub_base = runtime_base
    generic = runtime_base + stub_area
    rc = generic + 32
    loader = rc + 32
    for i, (key, body, end, length) in enumerate(selected):
        stub = stub_base + 16 * i
        for pos, target in relocs:
            if target != body:
                continue
            if any(b <= pos < e for _, b, e, _ in selected):
                continue
            npos = shifted(pos, holes)
            if npos is None:
                continue
            code_data[npos - code_start] = stub & 0xFF
            code_data[npos - code_start + 1] = stub >> 8
    for site, target in zip(thunk_sites, thunk_targets):
        ntarget = shifted(target, holes)
        if ntarget is None:
            raise SystemExit("resident target disappeared during compaction")
        overlay[site - 0x4000 + 1] = ntarget & 0xFF
        overlay[site - 0x4000 + 5] = ntarget >> 8
    for site in thunk_sites:
        overlay[site - 0x4000 + 9] = rc & 0xFF
        overlay[site - 0x4000 + 10] = rc >> 8
    runtime = bytearray(RUNTIME_SIZE)
    for i, name in enumerate(names):
        key = name[:8]
        target = placement[key][2]
        stub = bytes([0xA9, target & 0xFF, 0x85, 0x04,
                      0xA9, target >> 8, 0x85, 0x05,
                      0x4C, generic & 0xFF, generic >> 8])
        runtime[16 * i:16 * i + len(stub)] = stub
    gen = bytearray()
    gen += b"\xad\x01\xd3\x29\xc3\x09\x08\x8d\x01\xd3"
    ret = generic + 19
    gen += bytes([0xA9, ret >> 8, 0x48, 0xA9, (ret - 1) & 0xFF, 0x48])
    gen += b"\x6c\x04\x00"
    gen += b"\x48"
    gen += b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3"
    gen += b"\x68\x60"
    runtime[generic - runtime_base:generic - runtime_base + len(gen)] = gen
    # Overlay -> resident trampoline.  Entered with bank 2 selected and the
    # target in $06/$07.  Switch to base memory, jump indirectly with an
    # RTS-order return stub, then restore bank 2 and A.
    rcb = bytearray(b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3")
    after = rc + 19
    rcb += bytes([0xa9, after >> 8, 0x48, 0xa9, (after - 1) & 0xFF, 0x48])
    rcb += b"\x6c\x06\x00"
    rcb += b"\x48"
    rcb += b"\xad\x01\xd3\x29\xc3\x09\x08\x8d\x01\xd3"
    rcb += b"\x68\x60"
    runtime[rc - runtime_base:rc - runtime_base + len(rcb)] = rcb
    if file_overlay:
        open(outpath + ".ovl", "wb").write(bytes(overlay) + b"\x00")
        out_segs = [(code_start, code_data), (runtime_base, runtime)]
        write_xex(out_segs, 0x2000, outpath)
        print("partitioned " + ", ".join(k for k, *_ in selected) +
              f" ({len(overlay)} file-backed bytes at $4000, "
              f"{old_end - code_end} resident bytes saved)")
        return 0
    # Stage below compiler state when possible.  Large cold overlays use the
    # free $C000-$CFFF base-RAM window; the loader still copies them to bank 2
    # before entry, so this staging area is dead once loading finishes.
    stage = runtime_base + RUNTIME_SIZE
    if stage + len(overlay) > 0xB800:
        stage = 0xC000
        if stage + len(overlay) > 0xD000:
            raise SystemExit(f"overlay needs {len(overlay)} bytes but only "
                             f"{0xD000 - stage} fit in the high staging window")
    ldr = assemble_loader(len(overlay), stage, loader)
    runtime[loader - runtime_base:loader - runtime_base + len(ldr)] = ldr
    out_segs = [(code_start, code_data), (runtime_base, runtime), (stage, overlay)]
    write_xex(out_segs, loader, outpath)
    print("partitioned " + ", ".join(k for k, *_ in selected) +
          f" ({len(overlay)} overlay bytes at $4000, "
          f"{old_end - code_end} resident bytes saved)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
