#!/usr/bin/env python3
"""Minimal 6502 interpreter for the opcode subset emitted by compiler.scm.

Used only to execute compiler output in reviews/tests. No external deps.
"""
import struct, sys

class CPU:
    def __init__(self, mem=None):
        self.mem = bytearray(65536) if mem is None else mem
        self.a = 0
        self.x = 0
        self.y = 0
        self.sp = 0xFD
        self.pc = 0
        self.c = 0
        self.z = 0
        self.n = 0
        self.steps = 0
        self.halted = False
        self.reason = ""
        self.cio_hook = None
        self.pc_hook = None
        self.wr_hook = None
        # 130XE extended RAM: four 16K banks at $4000-$7FFF.
        self.banks = [bytearray(0x4000) for _ in range(4)]
        self.bank = 0

    def rd(self, a):
        a &= 0xFFFF
        if 0x4000 <= a < 0x8000 and self.bank:
            return self.banks[self.bank][a - 0x4000]
        return self.mem[a]
    def wr(self, a, v):
        a &= 0xFFFF
        if self.wr_hook is not None:
            self.wr_hook(self, a, v)
        if a == 0xD301:
            self.mem[a] = v & 0xFF
            self.bank = 0 if (v & 0x10) else ((v >> 2) & 0x03)
            return
        if 0x4000 <= a < 0x8000 and self.bank:
            self.banks[self.bank][a - 0x4000] = v & 0xFF
            return
        self.mem[a] = v & 0xFF
    def push(self, v): self.wr(0x100 + self.sp, v); self.sp = (self.sp - 1) & 0xFF
    def pull(self): self.sp = (self.sp + 1) & 0xFF; return self.rd(0x100 + self.sp)
    def nz(self, v):
        v &= 0xFF; self.z = 1 if v == 0 else 0; self.n = 1 if v & 0x80 else 0; return v

    def adc(self, m):
        t = self.a + m + self.c
        self.c = 1 if t > 0xFF else 0
        self.a = self.nz(t)

    def sbc(self, m):
        t = self.a - m - (1 - self.c)
        self.c = 1 if t >= 0 else 0
        self.a = self.nz(t)

    def cmp(self, m):
        t = self.a - m
        self.c = 1 if t >= 0 else 0
        self.nz(t)

    def cpx(self, m):
        t = self.x - m
        self.c = 1 if t >= 0 else 0
        self.nz(t)

    def cpy(self, m):
        t = self.y - m
        self.c = 1 if t >= 0 else 0
        self.nz(t)

    def branch(self, cond, off):
        if cond:
            # signed 8-bit displacement relative to next instruction
            self.pc = (self.pc + (off - 256 if off & 0x80 else off)) & 0xFFFF

    def run(self, max_steps=300000):
        while not self.halted and self.steps < max_steps:
            self.steps += 1
            if self.pc_hook is not None:
                self.pc_hook(self)
            if self.cio_hook is not None and self.pc == 0xE456:
                self.cio_hook(self)
                lo = self.pull(); hi = self.pull()
                self.pc = ((hi << 8) | lo) + 1
                continue
            pc0 = self.pc
            op = self.rd(self.pc); self.pc = (self.pc + 1) & 0xFFFF
            if op == 0x00:
                self.halted = True; self.reason = "BRK"; break
            elif op == 0xEA:
                pass
            elif op == 0xA9:
                self.a = self.nz(self.rd(self.pc)); self.pc += 1
            elif op == 0xA5:
                self.a = self.nz(self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0xAD:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.a = self.nz(self.rd(a))
            elif op == 0x6D:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.adc(self.rd(a))
            elif op == 0xED:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.sbc(self.rd(a))
            elif op == 0xCD:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.cmp(self.rd(a))
            elif op == 0x2D:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.a = self.nz(self.a & self.rd(a))
            elif op == 0x0D:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.a = self.nz(self.a | self.rd(a))
            elif op == 0x4D:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.a = self.nz(self.a ^ self.rd(a))
            elif op == 0x49:
                self.a = self.nz(self.a ^ self.rd(self.pc)); self.pc += 1
            elif op == 0x0E:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                v = self.rd(a)
                self.c = 1 if v & 0x80 else 0
                self.wr(a, self.nz(v << 1))
            elif op == 0x4E:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                v = self.rd(a)
                self.c = v & 1
                self.wr(a, self.nz(v >> 1))
            elif op == 0x2E:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                v = self.rd(a)
                nv = ((v << 1) & 0xFF) | self.c
                self.c = 1 if v & 0x80 else 0
                self.wr(a, self.nz(nv))
            elif op == 0x6E:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                v = self.rd(a)
                nv = (v >> 1) | (self.c << 7)
                self.c = v & 1
                self.wr(a, self.nz(nv))
            elif op == 0xEE:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.wr(a, self.nz(self.rd(a) + 1))
            elif op == 0xCE:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.wr(a, self.nz(self.rd(a) - 1))
            elif op == 0xBD:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.a = self.nz(self.rd(a + self.x))
            elif op == 0xB9:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.a = self.nz(self.rd(a + self.y))
            elif op == 0xB1:
                zp = self.rd(self.pc); self.pc += 1
                a = (self.rd(zp) | (self.rd((zp+1) & 0xFF) << 8)) + self.y
                self.a = self.nz(self.rd(a))
            elif op == 0xD1:
                zp = self.rd(self.pc); self.pc += 1
                a = (self.rd(zp) | (self.rd((zp+1) & 0xFF) << 8)) + self.y
                self.cmp(self.rd(a))
            elif op == 0x85:
                self.wr(self.rd(self.pc), self.a); self.pc += 1
            elif op == 0x8D:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.wr(a, self.a)
            elif op == 0x9D:
                a = (self.rd(self.pc) | (self.rd(self.pc+1) << 8)) + self.x; self.pc = (self.pc + 2) & 0xFFFF
                self.wr(a, self.a)
            elif op == 0x99:
                a = (self.rd(self.pc) | (self.rd(self.pc+1) << 8)) + self.y; self.pc = (self.pc + 2) & 0xFFFF
                self.wr(a, self.a)
            elif op == 0x91:
                zp = self.rd(self.pc); self.pc += 1
                a = (self.rd(zp) | (self.rd((zp+1) & 0xFF) << 8)) + self.y
                self.wr(a, self.a)
            elif op == 0x48:
                self.push(self.a)
            elif op == 0x68:
                self.a = self.nz(self.pull())
            elif op == 0xAA:
                self.x = self.nz(self.a)
            elif op == 0xA8:
                self.y = self.nz(self.a)
            elif op == 0x8A:
                self.a = self.nz(self.x)
            elif op == 0x98:
                self.a = self.nz(self.y)
            elif op == 0x60:
                lo = self.pull(); hi = self.pull()
                self.pc = ((hi << 8) | lo) + 1
            elif op == 0x18:
                self.c = 0
            elif op == 0x38:
                self.c = 1
            elif op == 0x65:
                self.adc(self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0xE5:
                self.sbc(self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0xC5:
                self.cmp(self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0xC9:
                self.cmp(self.rd(self.pc)); self.pc += 1
            elif op == 0x69:
                self.adc(self.rd(self.pc)); self.pc += 1
            elif op == 0xE9:
                self.sbc(self.rd(self.pc)); self.pc += 1
            elif op == 0x25:
                self.a = self.nz(self.a & self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0x29:
                self.a = self.nz(self.a & self.rd(self.pc)); self.pc += 1
            elif op == 0x05:
                self.a = self.nz(self.a | self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0x09:
                self.a = self.nz(self.a | self.rd(self.pc)); self.pc += 1
            elif op == 0x06:
                a = self.rd(self.pc); v = self.rd(a)
                self.c = 1 if v & 0x80 else 0
                self.wr(a, self.nz(v << 1)); self.pc += 1
            elif op == 0x26:
                a = self.rd(self.pc); v = self.rd(a)
                nv = ((v << 1) & 0xFF) | self.c
                self.c = 1 if v & 0x80 else 0
                self.wr(a, self.nz(nv)); self.pc += 1
            elif op == 0x0A:
                self.c = 1 if self.a & 0x80 else 0
                self.a = self.nz(self.a << 1)
            elif op == 0x2A:
                v = self.a
                nv = ((v << 1) & 0xFF) | self.c
                self.c = 1 if v & 0x80 else 0
                self.a = self.nz(nv)
            elif op == 0x6A:
                v = self.a
                nv = (v >> 1) | (self.c << 7)
                self.c = v & 1
                self.a = self.nz(nv)
            elif op == 0x46:
                a = self.rd(self.pc); v = self.rd(a)
                self.c = v & 1
                self.wr(a, self.nz(v >> 1)); self.pc += 1
            elif op == 0x4A:
                self.c = self.a & 1
                self.a = self.nz(self.a >> 1)
            elif op == 0xE6:
                a = self.rd(self.pc); self.wr(a, self.nz(self.rd(a) + 1)); self.pc += 1
            elif op == 0xC6:
                a = self.rd(self.pc); self.wr(a, self.nz(self.rd(a) - 1)); self.pc += 1
            elif op == 0xA0:
                self.y = self.nz(self.rd(self.pc)); self.pc += 1
            elif op == 0xAE:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.x = self.nz(self.rd(a))
            elif op == 0xAC:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.y = self.nz(self.rd(a))
            elif op == 0x8E:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.wr(a, self.x)
            elif op == 0x8C:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.wr(a, self.y)
            elif op == 0xA6:
                self.x = self.nz(self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0xA4:
                self.y = self.nz(self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0x86:
                self.wr(self.rd(self.pc), self.x); self.pc += 1
            elif op == 0x84:
                self.wr(self.rd(self.pc), self.y); self.pc += 1
            elif op == 0xA2:
                self.x = self.nz(self.rd(self.pc)); self.pc += 1
            elif op == 0xE8:
                self.x = self.nz(self.x + 1)
            elif op == 0xCA:
                self.x = self.nz(self.x - 1)
            elif op == 0xC8:
                self.y = self.nz(self.y + 1)
            elif op == 0x88:
                self.y = self.nz(self.y - 1)
            elif op == 0xC4:
                self.cpy(self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0xC0:
                self.cpy(self.rd(self.pc)); self.pc += 1
            elif op == 0xCC:
                a = self.rd(self.pc) | (self.rd(self.pc+1) << 8); self.pc = (self.pc + 2) & 0xFFFF
                self.cpy(self.rd(a))
            elif op == 0xE4:
                self.cpx(self.rd(self.rd(self.pc))); self.pc += 1
            elif op == 0xE0:
                self.cpx(self.rd(self.pc)); self.pc += 1
            elif op == 0x4C:
                self.pc = self.rd(self.pc) | (self.rd(self.pc+1) << 8)
                if self.pc == pc0:
                    self.halted = True; self.reason = "JMP self-loop"; break
            elif op == 0x6C:
                zp = self.rd(self.pc) | (self.rd(self.pc+1) << 8)
                self.pc = self.rd(zp) | (self.rd((zp+1) & 0xFFFF) << 8)
                if self.pc == pc0:
                    self.halted = True; self.reason = "JMP self-loop"; break
            elif op == 0x20:
                target = self.rd(self.pc) | (self.rd(self.pc+1) << 8)
                ret = (self.pc + 1) & 0xFFFF
                self.push(ret >> 8); self.push(ret & 0xFF)
                self.pc = target
            elif op == 0xF0:
                off = self.rd(self.pc); self.pc += 1; self.branch(self.z, off)
            elif op == 0xD0:
                off = self.rd(self.pc); self.pc += 1; self.branch(not self.z, off)
            elif op == 0xB0:
                off = self.rd(self.pc); self.pc += 1; self.branch(self.c, off)
            elif op == 0x90:
                off = self.rd(self.pc); self.pc += 1; self.branch(not self.c, off)
            else:
                self.halted = True; self.reason = f"unknown opcode ${op:02X} at ${pc0:04X}"
                break
        if not self.halted:
            self.reason = f"step limit ({max_steps})"
        return self


def load_xex(path):
    data = open(path, "rb").read()
    i = 0
    segs = []
    run = None
    mem = bytearray(65536)
    while i + 2 <= len(data):
        if data[i:i + 2] == b"\xff\xff":
            i += 2
            continue
        if data[i:i + 2] == b"\xe0\x02":
            if i + 6 > len(data):
                raise ValueError("truncated RUNAD")
            run = data[i + 4] | (data[i + 5] << 8)
            mem[0x02E0] = data[i + 4]
            mem[0x02E1] = data[i + 5]
            break
        if i + 4 > len(data):
            raise ValueError("truncated XEX segment header")
        start = data[i] | (data[i + 1] << 8)
        end = data[i + 2] | (data[i + 3] << 8)
        i += 4
        n = end - start + 1
        if n < 0 or i + n > len(data):
            raise ValueError(f"truncated segment {start:04X}-{end:04X}")
        payload = data[i:i + n]
        i += n
        segs.append((start, end, bytes(payload)))
        mem[start:start + n] = payload
    if run is None:
        run = mem[0x02E0] | (mem[0x02E1] << 8)
    return mem, segs, run, data


def run_file(path, max_steps=300000, preload=None):
    mem, segs, run, raw = load_xex(path)
    if preload:
        for a, v in preload.items():
            mem[a] = v
    cpu = CPU(mem)
    cpu.pc = run
    cpu.run(max_steps)
    return cpu, segs, run, raw


if __name__ == "__main__":
    for path in sys.argv[1:]:
        cpu, segs, run, raw = run_file(path)
        print(f"{path}: run=${run:04X} steps={cpu.steps} halt={cpu.reason}")
        print("  segments:", [(f"${a:04X}", f"${b:04X}", len(p)) for a, b, p in segs])
        print("  bytes:", raw.hex())
