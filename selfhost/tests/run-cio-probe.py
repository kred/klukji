#!/usr/bin/env python3
"""Compile and run selfhost/tests/cio-probe.s0 with real Atari IOCB semantics.

The probe opens D1:IN.S0 through IOCB #1, reads one byte, and stores it at
$0A00. This checks the K0 file-I/O layer before the parser exists.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ATARI = os.path.join(ROOT, "atari")
WORK = os.path.join(ATARI, "tests", "tmp", "k0")
LISTING = os.path.join(ROOT, "selfhost", "stage0", "S0BAS.LST")
PROBE = os.path.join(ROOT, "selfhost", "tests", "cio-probe.s0")
sys.path.insert(0, os.path.join(ATARI, "tests"))
from emu6502 import CPU, load_xex  # noqa: E402


class CioReal:
    """Atari CIO IOCB layout: base=$0340+16*x, ICCOM at +2."""

    def __init__(self, input_path, output_path):
        self.input_path = input_path
        self.output_path = output_path
        self.files = {}
        self.output = bytearray()

    def _name(self, cpu, addr):
        out = bytearray()
        while True:
            b = cpu.mem[addr]
            if b in (0, 0x9B):
                break
            out.append(b)
            addr += 1
        return out.decode("latin-1")

    def handle(self, cpu):
        x = cpu.x
        base = 0x0340 + 16 * x
        cmd = cpu.mem[base + 2]
        buf = cpu.mem[base + 4] | (cpu.mem[base + 5] << 8)
        length = cpu.mem[base + 8] | (cpu.mem[base + 9] << 8)
        status = 1
        if cmd == 3:  # OPEN
            name = self._name(cpu, buf)
            mode = cpu.mem[base + 10]
            if mode == 4:
                self.files[x] = ("in", open(self.input_path, "rb"))
            else:
                self.files[x] = ("out", bytearray())
        elif cmd == 7:  # GET
            kind, f = self.files[x]
            data = f.read(length)
            for i, b in enumerate(data):
                cpu.mem[buf + i] = b
            cpu.mem[base + 8] = len(data) & 0xFF
            cpu.mem[base + 9] = len(data) >> 8
            status = 1 if data else 136
        elif cmd == 11:  # PUT
            kind, f = self.files[x]
            f.extend(cpu.mem[buf:buf + length])
            cpu.mem[base + 8] = length & 0xFF
            cpu.mem[base + 9] = length >> 8
        elif cmd == 12:  # CLOSE
            kind, f = self.files.pop(x)
            if kind == "out":
                self.output.extend(f)
            else:
                f.close()
        else:
            status = 1
        cpu.mem[base + 3] = status


def atari_eol(path, text):
    with open(path, "wb") as f:
        for line in text.splitlines():
            f.write(line.encode("latin-1") + b"\x9b")


def compile_probe(listing):
    os.makedirs(WORK, exist_ok=True)
    atari_eol(os.path.join(WORK, "STAGE0.S0"), open(PROBE).read())
    atari_eol(os.path.join(WORK, "IN.S0"), open(PROBE).read())
    for f in ("TMP.S0", "OUT.XEX", "pokey.dat"):
        try:
            os.remove(os.path.join(WORK, f))
        except FileNotFoundError:
            pass
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen(
        ["atari800", "-xl", "-basic", "-nosound", "-turbo", "-windowed",
         "-H1", WORK, "-hreadwrite", "-pokeyrec", "-pokeyrec-interval", "20",
         "-pokeyrec-file", os.path.join(WORK, "pokey.dat"),
         "-run", listing],
        cwd=ATARI, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pokey = os.path.join(WORK, "pokey.dat")
    status = None
    deadline = time.time() + 90
    try:
        while time.time() < deadline:
            time.sleep(0.4)
            if os.path.exists(pokey):
                data = open(pokey, "rb").read()
                n = (len(data) // 9) * 9
                if n:
                    status = data[n - 9]
                    if status in (42,) or status >= 128:
                        break
            if proc.poll() is not None:
                break
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    return status


def main():
    os.makedirs(WORK, exist_ok=True)
    listing = os.path.join(WORK, "S0BAS.LST")
    open(listing, "w").write(open(LISTING).read().replace("D1:", "H1:"))
    status = compile_probe(listing)
    if status != 42:
        print(f"compile failed: pokey {status}")
        return 1
    out = os.path.join(WORK, "OUT.XEX")
    mem, segs, run, raw = load_xex(out)
    cpu = CPU(mem)
    cpu.pc = run
    cpu.sp = 0xFD
    cio = CioReal(os.path.join(WORK, "IN.S0"), os.path.join(WORK, "OUT.BIN"))
    cpu.cio_hook = cio.handle
    cpu.run(2_000_000)
    got = cpu.mem[0x0A00]
    print(f"cio-probe: first source byte = ${got:02X} (expect $3B)")
    return 0 if got == 0x3B else 1


if __name__ == "__main__":
    sys.exit(main())
