#!/usr/bin/env python3
"""Run the native emit!/emit2!/here lowering and compare with the host."""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "atari", "tests"))
from emu6502 import load_xex, CPU  # noqa: E402

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
COMPILER = os.path.join(SELF, "bcomp-stage1.xex")
NATIVE = os.path.join(SELF, ".emit-native.scm")
BUILD = os.path.join(SELF, ".emit-build.scm")
RESIDENT = os.path.join(SELF, ".emit.xex")
PARTITIONED = os.path.join(SELF, ".emit-part.xex")
EXPECTED = os.path.join(SELF, ".emit-expected.scm")


def load_lowerer():
    spec = importlib.util.spec_from_file_location(
        "lower_expand_cond", os.path.join(SELF, "lower-expand-cond.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(xex):
    mem, segs, run_addr, raw = load_xex(xex)
    cpu = CPU(mem)
    cpu.pc = run_addr
    cpu.run(20000000)
    n = cpu.mem[0x61E] | (cpu.mem[0x61F] << 8)
    return (n, bytes(cpu.mem[0x620:0x620 + n]),
            bytes(cpu.mem[0x642:0x644]))


def main():
    lowerer = load_lowerer()
    subprocess.run([sys.executable, os.path.join(SELF, "lower-emit.py"),
                    NATIVE], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["csi", "-s", os.path.join(SELF, "emit-ref.scm"),
                    EXPECTED], cwd=os.path.join(ROOT, "atari"), check=True)
    with open(EXPECTED) as f:
        expected = lowerer.parse(f.read())[0]
    want_len, want_code = expected[0], bytes(expected[1])
    parts = []
    for name in ("native-runtime.scm", "ast-runtime.scm",
                 "platform-native.scm", ".emit-native.scm", "emit-test.scm"):
        with open(os.path.join(SELF, name), "rb") as f:
            parts.append(f.read())
    with open(BUILD, "wb") as out:
        out.write(b"".join(parts))
    subprocess.run([PY, os.path.join(SELF, "emu-bcomp.py"), COMPILER, BUILD,
                    RESIDENT], check=True, stdout=subprocess.DEVNULL)
    want = (want_len, want_code, b"\xf0\x0f")
    if run(RESIDENT) != want:
        raise SystemExit("resident emit differs from host")
    subprocess.run([PY, os.path.join(SELF, "partition.py"), COMPILER, BUILD,
                    "ce-emit,ce-emit2", PARTITIONED],
                   check=True, stdout=subprocess.DEVNULL)
    if run(PARTITIONED) != want:
        raise SystemExit("bank-2 emit differs from host")
    print("emit: %d bytes %s, resident and bank 2"
          % (want_len, want_code.hex()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
