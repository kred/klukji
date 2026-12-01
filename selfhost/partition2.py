#!/usr/bin/env python3
"""Partition procedures into 130XE bank 1 and bank 2 with relocation.

Usage: partition2.py COMPILER.xex SOURCE.scm BANK2_NAMES BANK1_NAMES OUT.xex

Both overlays are loaded from files at runtime.  Cross-bank calls are rejected;
each overlay calls resident code through a bank-specific restoring trampoline.
"""
import os
import sys

SELF = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SELF)
import partition as P  # noqa: E402


def select(procs, names):
    by_name = {name: (body, length) for name, body, length in procs}
    out = []
    for name in names:
        key = name[:8]
        if key not in by_name:
            raise SystemExit("procedure not found: " + name)
        body, length = by_name[key]
        if length == 0:
            raise SystemExit("missing length for " + name)
        out.append((key, body, body + length, length))
    return out


def bank_switch(bank_code):
    return (b"\xad\x01\xd3\x29\xc3"
            + (b"\x09" + bytes([bank_code]))
            + b"\x8d\x01\xd3")


def main():
    if len(sys.argv) != 6:
        print(__doc__)
        return 1
    compiler, source, names2_arg, names1_arg, outpath = sys.argv[1:]
    names2 = [n for n in names2_arg.split(",") if n]
    names1 = [n for n in names1_arg.split(",") if n]
    raw, procs, relocs = P.compile_with_map(compiler, source)
    segs, run = P.parse_xex(raw)
    code_start, code_data = segs[0]
    sel2 = select(procs, names2)
    sel1 = select(procs, names1)
    allsel = sel2 + sel1
    if len(allsel) > 8:
        raise SystemExit("at most eight overlay procedures")

    overlays = {1: bytearray(), 2: bytearray()}
    placement = {}
    for bank, sel in ((2, sel2), (1, sel1)):
        for key, body, end, length in sel:
            placement[key] = (bank, 0x4000 + len(overlays[bank]),
                              len(overlays[bank]), body, end)
            overlays[bank] += code_data[body - code_start:body - code_start + length]

    def owner(addr):
        for key, body, end, length in allsel:
            if body <= addr < end:
                return key
        return None

    hidden = []
    for pos, target in relocs:
        key = owner(pos)
        if key is None:
            continue
        bank = placement[key][0]
        moved = owner(target)
        at = placement[key][2] + (pos - placement[key][3])
        if moved:
            if placement[moved][0] != bank:
                raise SystemExit("cross-bank call %s -> %s" % (key, moved))
            new_target = placement[moved][1] + (target - placement[moved][3])
            overlays[bank][at] = new_target & 0xFF
            overlays[bank][at + 1] = new_target >> 8
        else:
            hidden.append((key, pos, target, bank))

    # Overlay -> resident thunks, one per (bank, target).
    thunks = {}
    thunk_sites = []
    for key, pos, target, bank in hidden:
        tkey = (bank, target)
        if tkey not in thunks:
            thunks[tkey] = 0x4000 + len(overlays[bank])
            overlays[bank] += bytes([0xA9, target & 0xFF, 0x85, 0x06,
                                     0xA9, target >> 8, 0x85, 0x07,
                                     0x20, 0, 0, 0x60])
            thunk_sites.append((bank, thunks[tkey], target))
        at = placement[key][2] + (pos - placement[key][3])
        overlays[bank][at] = thunks[tkey] & 0xFF
        overlays[bank][at + 1] = thunks[tkey] >> 8

    old_end = code_start + len(code_data)
    code_data, holes = P.compact_code(code_start, code_data, allsel, relocs)
    code_end = code_start + len(code_data)
    runtime_base = max(code_end, 0x8000)
    stub_area = 16 * len(allsel)
    generic1 = runtime_base + stub_area
    generic2 = generic1 + 64
    rc1 = generic2 + 64
    rc2 = rc1 + 32
    runtime_size = stub_area + 224
    runtime = bytearray(runtime_size)
    stub_base = runtime_base

    # Resident -> overlay stubs, with one generic dispatcher per bank.
    for i, (key, body, end, length) in enumerate(allsel):
        bank = placement[key][0]
        target = placement[key][1]
        gen = generic1 if bank == 1 else generic2
        code = bytes([0xA9, target & 0xFF, 0x85, 0x04,
                      0xA9, target >> 8, 0x85, 0x05,
                      0x4C, gen & 0xFF, gen >> 8])
        runtime[16 * i:16 * i + len(code)] = code

    for bank, base in ((1, generic1), (2, generic2)):
        gen = bytearray(b"\xad\x01\xd3\x29\xc3\x09" + bytes([4 if bank == 1 else 8]))
        gen += b"\x8d\x01\xd3"
        after = base + len(gen) + 6
        gen += bytes([0xA9, after >> 8, 0x48, 0xA9, (after - 1) & 0xFF, 0x48])
        gen += b"\x6c\x04\x00"
        gen += b"\x48"
        gen += b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3"
        gen += b"\x68\x60"
        runtime[base - runtime_base:base - runtime_base + len(gen)] = gen

    # Per-bank overlay -> resident trampolines.
    for bank, base in ((1, rc1), (2, rc2)):
        rc = bytearray(b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3")
        after = base + len(rc) + 6
        rc += bytes([0xa9, after >> 8, 0x48, 0xa9, (after - 1) & 0xFF, 0x48])
        rc += b"\x6c\x06\x00"
        rc += b"\x48"
        rc += b"\xad\x01\xd3\x29\xc3\x09" + bytes([4 if bank == 1 else 8])
        rc += b"\x8d\x01\xd3\x68\x60"
        runtime[base - runtime_base:base - runtime_base + len(rc)] = rc

    for bank, taddr, target in thunk_sites:
        ntarget = P.shifted(target, holes)
        if ntarget is None:
            raise SystemExit("resident target disappeared")
        rc = rc1 if bank == 1 else rc2
        ov = overlays[bank]
        off = taddr - 0x4000
        ov[off + 1] = ntarget & 0xFF
        ov[off + 5] = ntarget >> 8
        ov[off + 9] = rc & 0xFF
        ov[off + 10] = rc >> 8

    # Resident call sites become bank-aware stubs.
    for i, (key, body, end, length) in enumerate(allsel):
        stub = stub_base + 16 * i
        for pos, target in relocs:
            if target != body:
                continue
            if any(b <= pos < e for _, b, e, _ in allsel):
                continue
            npos = P.shifted(pos, holes)
            if npos is None:
                continue
            code_data[npos - code_start] = stub & 0xFF
            code_data[npos - code_start + 1] = stub >> 8

    open(outpath + ".ovl2", "wb").write(bytes(overlays[2]) + b"\x00")
    open(outpath + ".ovl1", "wb").write(bytes(overlays[1]) + b"\x00")
    P.write_xex([(code_start, code_data), (runtime_base, runtime)],
                0x2000, outpath)
    print("partitioned bank2[%s] bank1[%s] (%d/%d bytes)"
          % (", ".join(k for k, *_ in sel2), ", ".join(k for k, *_ in sel1),
             len(overlays[2]), len(overlays[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
