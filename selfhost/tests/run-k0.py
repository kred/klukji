#!/usr/bin/env python3
"""Run the Stage-0-built K0 compiler and check its output binary load file.

K0BASIC.XEX is expected at atari/tests/tmp/k0/K0BASIC.XEX (or a K0 image
passed as argv[1]). The harness implements real Atari IOCB semantics and maps
D1:IN.S0, D1:TMP.S0, D1:OUT.COM to the work directory.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "k0")
TESTS = os.path.join(ROOT, "selfhost", "tests", "s0-tests")
sys.path.insert(0, os.path.join(ATARI, "tests"))
OVERLAY = os.path.join(ROOT, "selfhost", "stage2", "expander.bin")
from emu6502 import CPU, load_xex  # noqa: E402


class CioFiles:
    def __init__(self, input_path, workdir):
        self.input_path = input_path
        self.workdir = workdir
        self.files = {}
        self.named = {}
        self.overlay = open(OVERLAY, "rb").read() if os.path.exists(OVERLAY) else None

    def _name(self, cpu, addr):
        out = bytearray()
        while True:
            b = cpu.mem[addr]
            if b in (0, 0x9B):
                break
            out.append(b)
            addr += 1
        return out.decode("latin-1").upper()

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
        elif cmd == 7:  # GET
            kind, f = self.files[x][0], self.files[x][1]
            data = f.read(length)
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


def atari_eol(path, text):
    with open(path, "wb") as f:
        for line in text.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")


def main():
    k0 = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        WORK, "K0BASIC.XEX")
    if not os.path.exists(k0):
        print(f"missing K0 image {k0}")
        return 1
    test_src = sys.argv[2] if len(sys.argv) > 2 else os.path.join(TESTS, "hello.s0")
    atari_eol(os.path.join(WORK, "IN.S0"), open(test_src).read())
    for f in ("OUT.COM", "K0OUT.COM"):
        try:
            os.remove(os.path.join(WORK, f))
        except FileNotFoundError:
            pass
    mem, segs, run, raw = load_xex(k0)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioFiles(os.path.join(WORK, "IN.S0"), WORK)
    cpu.cio_hook = cio.handle
    cpu.run(10_000_000)
    if cpu.mem[53760] != 42:
        print(f"K0 did not finish: marker {cpu.mem[53760]}, pc ${cpu.pc:04X}")
        return 1
    out = os.path.join(WORK, "OUT.COM")
    if not os.path.exists(out):
        print("K0 finished but wrote no OUT.COM")
        return 1
    if os.path.getsize(out) < 8:
        print(f"K0 OUT.COM is too small: {os.path.getsize(out)}")
        return 1
    omem, oseg, orun, oraw = load_xex(out)
    ocpu = CPU(omem)
    ocpu.pc = orun
    ocpu.sp = 0xFD
    ocpu.run(10000)
    addr = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x0600
    want = int(sys.argv[4], 0) if len(sys.argv) > 4 else 7
    got = ocpu.mem[addr]
    print(f"k0: output sets ${addr:04X} = {got} (expect {want})")
    return 0 if got == want else 1


if __name__ == "__main__":
    sys.exit(main())
