#!/usr/bin/env python3
"""Run the Atari bootstrap compiler under the 6502 emulator with DOS CIO.

This is a development harness: it feeds D:INPUT.SCM and captures D2:OUTPUT.XEX
without booting Atari DOS. Usage:

    python3 selfhost/emu-bcomp.py COMPILER.xex INPUT.scm OUTPUT.xex
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402


class Cio:
    def __init__(self, input_path, output_path, overlay_path=None, overlay1_path=None):
        self.input_path = input_path
        self.output_path = output_path
        self.overlay_path = overlay_path
        self.overlay1_path = overlay1_path
        self.files = {}
        self.output = bytearray()
        self.trace = []

    def handle(self, cpu):
        x = cpu.x
        base = 0x0342 + x
        cmd = cpu.mem[base]
        buf = cpu.mem[base + 2] | (cpu.mem[base + 3] << 8)
        length = cpu.mem[base + 6] | (cpu.mem[base + 7] << 8)
        aux1 = cpu.mem[base + 8]
        self.trace.append((cpu.steps, x, cmd, buf, length, aux1))
        cpu.y = 1
        if cmd == 3:  # OPEN
            name = bytearray()
            i = buf
            while i < 0x10000:
                b = cpu.mem[i]
                if b in (0, 0x9B):
                    break
                name.append(b)
                i += 1
            fname = name.decode("latin-1")
            key = x
            if ("OVERLAY1" in fname.upper() or "OVL1" in fname.upper()) and self.overlay1_path:
                self.files[key] = ("in", open(self.overlay1_path, "rb"))
            elif "OVERLAY" in fname.upper() and self.overlay_path:
                self.files[key] = ("in", open(self.overlay_path, "rb"))
            elif fname.upper().startswith("D:") or "INPUT" in fname.upper():
                self.files[key] = ("in", open(self.input_path, "rb"))
            else:
                self.files[key] = ("out", bytearray())
            self.trace[-1] = self.trace[-1] + (fname,)
        elif cmd == 7:  # GETCHR
            kind, f = self.files[x]
            b = f.read(1)
            if not b:
                cpu.y = 0
                cpu.mem[base + 1] = 136
            else:
                cpu.mem[buf] = b[0]
                cpu.mem[base + 1] = 1
        elif cmd == 11:  # PUTCHR
            kind, f = self.files[x]
            f.extend(cpu.mem[buf:buf + length])
            cpu.mem[base + 1] = 1
        elif cmd == 12:  # CLOSE
            kind, f = self.files.pop(x)
            if kind == "out":
                self.output.extend(f)
            else:
                f.close()
        else:
            cpu.y = 1
            cpu.mem[base + 1] = 1


def main():
    if len(sys.argv) not in (4, 5):
        print(__doc__)
        return 1
    compiler, source, outpath = sys.argv[1:4]
    overlay = sys.argv[4] if len(sys.argv) == 5 else None
    mem, segs, run, raw = load_xex(compiler)
    cpu = CPU(mem)
    cpu.pc = run
    cio = Cio(source, outpath, overlay)
    cpu.cio_hook = cio.handle
    cpu.run(400000000)
    if cio.output:
        open(outpath, "wb").write(cio.output)
    print(f"pc=${cpu.pc:04X} steps={cpu.steps} halt={cpu.reason}")
    if cio.output:
        print(f"wrote {len(cio.output)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
