#!/usr/bin/env python3
"""Compile a source with K0 and print its token stream, symbols, and bytes.

Usage: trace-k0.py [SOURCE.s0] [K0.xex]

This is a teaching tool, not a test.  It runs the real loader compiler in the
Python 6502 emulator, then reads the compiler's token arrays and symbol table
after the last top-level form.  Build the loader first:

    python3 selfhost/stage1/build-k0-loader.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "trace-k0")
DEFAULT_K0 = os.path.join(ATARI, "tests", "tmp", "k0loader",
                          "K0M4_LOADER.XEX")
DEFAULT_SRC = os.path.join(ROOT, "selfhost", "tests", "trace-sample.s0")

sys.path.insert(0, os.path.join(ATARI, "tests"))
sys.path.insert(0, os.path.join(ROOT, "selfhost", "stage1"))
from emu6502 import CPU, load_xex  # noqa: E402
from runk0lib import CioFiles, atari_eol  # noqa: E402

TOKEN_TYPES = {1: "(", 2: ")", 3: "number", 4: "symbol", 5: "keyword"}
KEYWORDS = {
    1: "define", 2: "set!", 3: "poke", 4: "+", 5: "-", 6: "1+", 7: "1-",
    8: "<", 9: ">", 10: "=", 11: "and", 12: "or", 13: "not",
    15: "aset!", 16: "abyte", 20: "if", 21: "while", 22: "begin",
    23: "jsr", 24: "defun", 28: "mw", 29: "ret", 30: "ldx", 31: "rt",
}
KIND = {0: "global", 1: "defun", 2: "called"}
NAME_COLUMNS = [0xA000 + 224 * i for i in range(8)]
KIND_TABLE = 0xA700
ADDR_LO = 0xA7E0
ADDR_HI = 0xA8C0
ARITY = 0xA9A0
PARAM_LO = 0xAA80
PARAM_HI = 0xAB60


def symbol_name(mem, sid):
    out = bytearray()
    for base in NAME_COLUMNS:
        b = mem[base + sid]
        if b == 0:
            break
        out.append(b)
    return out.decode("latin-1") or "?"


def token_text(mem, i):
    t = mem[0x7000 + i]
    lo = mem[0x7200 + i]
    hi = mem[0x7400 + i]
    value = lo | (hi << 8)
    if t == 3:
        return f"{value}"
    if t == 4:
        return symbol_name(mem, value)
    if t == 5:
        return KEYWORDS.get(value, f"keyword#{value}")
    return TOKEN_TYPES.get(t, f"type#{t}")


def dump_tokens(mem, nt):
    print(f"\nTokens in the last top-level form ({nt} tokens):")
    for i in range(nt):
        print(f"  {i:3d}  {TOKEN_TYPES.get(mem[0x7000 + i], '?'):8s}  "
              f"{token_text(mem, i)}")


def source_params(text):
    """Return {param name: (defun name, index)} for the trace display."""
    out = {}
    for m in re.finditer(r"\(defun\s+(\S+)\s+\(([^)]*)\)", text, re.S):
        defun, names = m.group(1), m.group(2).split()
        for i, name in enumerate(names):
            out[name] = (defun, i)
    return out


def dump_symbols(mem, params):
    print("\nSymbol table:")
    print("  name       kind     address  arity  params")
    for sid in range(224):
        name = symbol_name(mem, sid)
        if name == "?":
            continue
        kind = mem[KIND_TABLE + sid]
        addr = mem[ADDR_LO + sid] | (mem[ADDR_HI + sid] << 8)
        arity = mem[ARITY + sid]
        param = mem[PARAM_LO + sid] | (mem[PARAM_HI + sid] << 8)
        label = KIND.get(kind, kind)
        if name in params:
            defun, index = params[name]
            # The parameter base belongs to the defun, not the parameter.
            for d in range(224):
                if symbol_name(mem, d) == defun:
                    base = mem[PARAM_LO + d] | (mem[PARAM_HI + d] << 8)
                    addr = base + index
                    label = "param"
                    arity = 0
                    break
        print(f"  {name:8s}  {label:7s}  "
              f"${addr:04X}   {arity:3d}    ${param:04X}")


def dump_xex(path):
    mem, segs, run, raw = load_xex(path)
    print(f"\nOUT.COM: {len(raw)} bytes, run ${run:04X}")
    for addr, _, data in segs:
        print(f"  segment ${addr:04X}-${addr + len(data) - 1:04X} "
              f"({len(data)} bytes)")
    data = segs[0][2]
    print("  bytes:")
    for i in range(0, min(len(data), 64), 8):
        chunk = data[i:i + 8]
        print(f"    ${0x2000 + i:04X}: " + " ".join(f"{b:02X}" for b in chunk))


def main():
    src = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC)
    k0 = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else DEFAULT_K0)
    if not os.path.exists(k0):
        sys.exit(f"missing K0 image {k0}; run build-k0-loader.py")
    if not os.path.exists(src):
        sys.exit(f"missing source {src}")
    os.makedirs(WORK, exist_ok=True)
    inp = os.path.join(WORK, "IN.S0")
    atari_eol(inp, open(src).read())
    out = os.path.join(WORK, "OUT.COM")
    try:
        os.remove(out)
    except FileNotFoundError:
        pass
    mem, _, run, _ = load_xex(k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(inp, WORK)
    cpu.cio_hook = cio.handle
    cpu.run(50_000_000)
    if cpu.mem[53760] != 42:
        sys.exit(f"compile failed: marker {cpu.mem[53760]} "
                 f"code {cpu.mem[53761]}")
    text = open(src).read()
    nt = cpu.mem[0xB401]
    dump_tokens(cpu.mem, nt)
    dump_symbols(cpu.mem, source_params(text))
    dump_xex(out)


if __name__ == "__main__":
    main()
