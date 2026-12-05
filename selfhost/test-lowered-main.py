#!/usr/bin/env python3
"""Verify the main compiler's typed/lowered source dump.

The host compiler infers word procedures and return conventions while
compiling.  `dump-lowered.scm` exposes those lowered forms so the compact
pipeline can consume `define-word`/`call-word`/`return-word` instead of
guessing byte/word types.
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def main():
    with tempfile.TemporaryDirectory() as tmp:
        xex = os.path.join(tmp, "self.xex")
        env = dict(os.environ,
                   KLUKJI_STATIC_ALL="1",
                   KLUKJI_INFER_WORDS="1")
        result = subprocess.run(
            ["csi", "-s", os.path.join(SELF, "dump-lowered.scm"),
             "tests/empty.scm", "compiler.scm", xex],
            cwd=os.path.join(ROOT, "atari"), env=env, check=True,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        low = b"LOWERED-BEGIN\n"
        live = b"LIVE-BEGIN\n"
        if low not in result.stdout or live not in result.stdout:
            raise SystemExit("lowered/live dump marker missing")
        full_text, live_text = result.stdout.split(low, 1)[1].split(live, 1)
        text = full_text.decode()
        defs = text.count("\n(define")
        words = text.count("define-word")
        calls = text.count("call-word")
        returns = text.count("return-word")
        if "(define-word (compile-stmt " not in text:
            raise SystemExit("compile-stmt was not lowered to define-word")
        if "(define-word (compile-expr " not in text:
            raise SystemExit("compile-expr was not lowered to define-word")
        if words < 500 or calls < 500 or returns < 500:
            raise SystemExit("typed lowering incomplete: %d/%d/%d" %
                             (words, calls, returns))
        if "KLUKJI_DUMP_LOWERED" in text:
            raise SystemExit("dump diagnostic leaked into the lowered source")
        full_path = os.path.join(tmp, "full.scm")
        with open(full_path, "wb") as out:
            out.write(full_text)
        reach = subprocess.run(
            ["csi", "-s", os.path.join(SELF, "reach-lowered.scm"), full_path],
            check=True, stdout=subprocess.PIPE).stdout.decode()
        reachable = int(reach.split("reachable ", 1)[1].split()[0])
        if reachable <= 256:
            raise SystemExit("expected the full compiler to exceed the "
                             "256-procedure table, got %d" % reachable)
        print("lowered-main: %d definitions, %d define-word, %d call-word, "
              "%d return-word, %d live, %d reachable" %
              (defs, words, calls, returns, live_text.count(b"\n(define"),
               reachable))
        print("lowered-main: compile-stmt/compile-expr are word procedures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
