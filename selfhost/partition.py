#!/usr/bin/env python3
"""Partition one straight-line bcomp procedure into 130XE bank 2.

Usage: partition.py COMPILER.xex SOURCE.scm PROCEDURE OUT.xex

The compiler is run once under the Python 6502 harness to obtain its
procedure map.  The selected procedure body is copied to $4000 in bank 2,
the original entry is replaced by a jump to a resident stub, and a loader
copies the overlay image from $B000 into bank 2 before the program starts.
Only leaf procedures with no branches or calls are accepted, so no
relocation is needed yet.
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import CPU, load_xex  # noqa: E402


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
    bank = cpu.banks[1]
    procs = []
    for i in range(256):
        base = 0x4000 + i * 16
        name = bytes(bank[base - 0x4000:base - 0x4000 + 8]).split(b"\0")[0]
        if not name:
            break
        body = bank[base - 0x4000 + 13] | (bank[base - 0x4000 + 14] << 8)
        procs.append((name.decode("latin-1"), body))
    return bytes(out), procs


def parse_xex(raw):
    """Return (segments, run_address), segments as (start, bytes)."""
    i = 0
    segs = []
    run = None
    while i < len(raw):
        if i + 2 <= len(raw) and raw[i:i + 2] == b"\xe0\x02":
            if i + 6 > len(raw):
                raise SystemExit("truncated RUNAD")
            run = raw[i + 4] | (raw[i + 5] << 8)
            break
        if i + 6 > len(raw):
            raise SystemExit("truncated XEX")
        if raw[i:i + 2] != b"\xff\xff":
            raise SystemExit("bad XEX segment marker")
        start = raw[i + 2] | (raw[i + 3] << 8)
        end = raw[i + 4] | (raw[i + 5] << 8)
        data = raw[i + 6:i + 6 + end - start + 1]
        i += 6 + end - start + 1
        segs.append((start, bytearray(data)))
        if start == 0x02E0 and end == 0x02E1 and len(data) == 2:
            run = data[0] | (data[1] << 8)
    return segs, run


def write_xex(segs, run, path):
    out = bytearray()
    for start, data in segs:
        end = start + len(data) - 1
        out += b"\xff\xff" + bytes([start & 0xFF, start >> 8,
                                    end & 0xFF, end >> 8]) + data
    out += bytes([0xE0, 0x02, 0xE1, 0x02, run & 0xFF, run >> 8])
    open(path, "wb").write(out)


def branch_or_call(code):
    branches = {0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0}
    return any(b in branches or b in (0x20, 0x4C, 0x6C)
               for b in code)


def assemble_loader(length):
    # Loader at $0540: bank 2, copy $B000.. to $4000.., bank 0, JMP $2000.
    code = bytearray()
    code += b"\xad\x01\xd3\x29\xcf\x09\x08\x8d\x01\xd3"  # bank 2
    code += b"\xa2\x00"                                   # LDX #0
    loop = len(code)
    code += b"\xbd\x00\xb0"                               # LDA $B000,X
    code += b"\x9d\x00\x40"                               # STA $4000,X
    code += b"\xe8"                                       # INX
    code += b"\xe0" + bytes([length])                     # CPX #length
    off = loop - (len(code) + 2)
    code += b"\xd0" + bytes([off & 0xFF])                 # BNE loop
    code += b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3"  # bank 0
    code += b"\x4c\x00\x20"                               # JMP $2000
    return bytes(code)


def main():
    if len(sys.argv) != 5:
        print(__doc__)
        return 1
    compiler, source, proc_name, outpath = sys.argv[1:]
    raw, procs = compile_with_map(compiler, source)
    segs, run = parse_xex(raw)
    code_start, code_data = segs[0]
    code_end = code_start + len(code_data)
    hits = [(name, body) for name, body in procs if name == proc_name[:8]]
    if len(hits) != 1:
        raise SystemExit("procedure not found or ambiguous: " + proc_name)
    body = hits[0][1]
    after = [b for _, b in procs if b > body]
    end = min(after) if after else code_end
    length = end - body
    if not (3 <= length <= 255):
        raise SystemExit(f"procedure length {length} not supported")
    code = bytes(code_data[body - code_start:body - code_start + length])
    if branch_or_call(code):
        raise SystemExit("procedure is not straight-line/leaf")
    if body < code_start or body + length > code_end:
        raise SystemExit("procedure is outside the code segment")

    # Resident descriptor stub at $0500 and generic bank trampoline at $0510.
    stub = bytearray(b"\xa9\x00\x85\x04\xa9\x40\x85\x05\x4c\x10\x05")
    generic = bytearray()
    generic += b"\xad\x01\xd3\x29\xcf\x09\x08\x8d\x01\xd3"  # bank 2
    ret = 0x0523
    generic += b"\xa9" + bytes([ret >> 8, 0x48,
                               0xa9, (ret - 1) & 0xFF, 0x48])
    generic += b"\x6c\x04\x00"                               # JMP ($04)
    assert len(generic) + 0x0510 == ret
    generic += b"\x48"                                       # PHA result
    generic += b"\xad\x01\xd3\x29\xc3\x09\x30\x8d\x01\xd3"  # bank 0
    generic += b"\x68\x60"                                   # PLA, RTS
    loader = assemble_loader(length)
    low = bytearray(0x0600 - 0x0500)
    low[:len(stub)] = stub
    low[0x10:0x10 + len(generic)] = generic
    low[0x40:0x40 + len(loader)] = loader

    # Replace the resident body with JMP $0500 and NOP padding.
    off = body - code_start
    code_data[off:off + 3] = b"\x4c\x00\x05"
    for i in range(off + 3, off + length):
        code_data[i] = 0xEA

    # Overlay image at $4000, parked at $B000 for the loader.
    overlay = bytes(code)
    out_segs = [
        (0x0500, low),
        (code_start, code_data),
        (0xB000, bytearray(overlay)),
    ]
    write_xex(out_segs, 0x0540, outpath)
    print(f"partitioned {proc_name}: {length} bytes at ${body:04X} -> $4000")
    return 0


if __name__ == "__main__":
    sys.exit(main())
