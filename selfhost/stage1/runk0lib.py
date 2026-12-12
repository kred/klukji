#!/usr/bin/env python3
"""Shared IOCB emulation for the K0 harnesses."""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
sys.path.insert(0, os.path.join(ATARI, "tests"))
OVERLAY = os.path.join(ROOT, "selfhost", "stage2", "expander.bin")


class CioFiles:
    def __init__(self, input_path, workdir):
        self.input_path = input_path
        self.workdir = workdir
        self.files = {}
        self.named = {}
        self.overlay = open(OVERLAY, "rb").read() if os.path.exists(OVERLAY) else None
        self.total_read = 0

    def _name(self, cpu, addr):
        out = bytearray()
        while True:
            b = cpu.mem[addr]
            if b in (0, 0x9B):
                break
            out.append(b)
            addr += 1
        return out.decode("latin-1").upper()

    def progress(self):
        best = 0
        for kind, f, *rest in self.files.values():
            if kind == "in" and hasattr(f, "tell"):
                try:
                    best = max(best, f.tell())
                except Exception:
                    pass
        return best

    def handle(self, cpu):
        x = cpu.x
        base = 0x0340 + x
        cmd = cpu.mem[base + 2]
        buf = cpu.mem[base + 4] | (cpu.mem[base + 5] << 8)
        length = cpu.mem[base + 8] | (cpu.mem[base + 9] << 8)
        status = 1
        if cmd == 3:  # OPEN
            name = self._name(cpu, buf)
            mode = cpu.mem[base + 10]
            if mode == 4:
                if name.endswith("IN.S0"):
                    self.files[x] = ("in", open(self.input_path, "rb"))
                elif name.endswith("LAYER1.BIN") and self.overlay is not None:
                    self.files[x] = ("in", io.BytesIO(self.overlay))
                elif name in self.named:
                    self.files[x] = ("in", io.BytesIO(self.named[name]))
                else:
                    status = 170
            else:
                self.files[x] = ("out", bytearray(), name)
        elif cmd == 7:  # GET bytes
            kind, f = self.files[x][0], self.files[x][1]
            data = f.read(length)
            self.total_read += len(data)
            for i, b in enumerate(data):
                cpu.mem[buf + i] = b
            cpu.mem[base + 8] = len(data) & 0xFF
            cpu.mem[base + 9] = len(data) >> 8
            status = 1 if data else 136
        elif cmd == 5:  # GET record, stopping at ATASCII EOL
            kind, f = self.files[x][0], self.files[x][1]
            data = bytearray()
            while len(data) < length:
                b = f.read(1)
                if not b:
                    break
                data.extend(b)
                if b == b"\x9b":
                    break
            self.total_read += len(data)
            for i, b in enumerate(data):
                cpu.mem[buf + i] = b
            cpu.mem[base + 8] = len(data) & 0xFF
            cpu.mem[base + 9] = len(data) >> 8
            status = 1 if data else 136
        elif cmd == 11:  # PUT
            kind, f = self.files[x][0], self.files[x][1]
            f.extend(cpu.mem[buf:buf + length])
            cpu.mem[base + 8] = length & 0xFF
            cpu.mem[base + 9] = length >> 8
        elif cmd == 12:  # CLOSE
            item = self.files.pop(x, None)
            if item is None:
                status = 1
            elif item[0] == "out":
                data = bytes(item[1])
                name = item[2]
                self.named[name] = data
                if name.endswith("OUT.COM"):
                    open(os.path.join(self.workdir, "OUT.COM"), "wb").write(data)
            else:
                item[1].close()
        else:
            status = 1
        cpu.mem[base + 3] = status
        cpu.y = status


def atari_eol(path, text):
    with open(path, "wb") as f:
        for line in text.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")
