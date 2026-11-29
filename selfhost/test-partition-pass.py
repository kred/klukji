#!/usr/bin/env python3
"""Partition one real compiler pass and verify byte-identical self-hosting.

The stage-1 compiler builds stage 2.  Stage 2 builds the stage-3 reference.
The partitioner moves the `s-cond` statement pass into bank 2, and the
resulting compiler builds stage 4 from the same source.  Stage 4 must equal
stage 3 byte for byte.
"""
import hashlib
import os
import subprocess
import sys

SELF = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def run(args):
    subprocess.run([PY] + args, cwd=SELF, check=True)


def build(compiler, source, output):
    run([os.path.join(SELF, "emu-bcomp.py"), compiler, source, output])


def main():
    stage1 = os.path.join(SELF, "bcomp-stage1.xex")
    source = os.path.join(SELF, "bcomp-self.min.scm")
    stage2 = os.path.join(SELF, ".partition-stage2.xex")
    stage3 = os.path.join(SELF, ".partition-stage3.xex")
    partitioned = os.path.join(SELF, ".partition-pass.xex")
    stage4 = os.path.join(SELF, ".partition-stage4.xex")

    newest = max(os.path.getmtime(stage1), os.path.getmtime(source))
    if not os.path.exists(stage2) or os.path.getmtime(stage2) < newest:
        print("partition-pass: building stage 2")
        build(stage1, source, stage2)
    print("partition-pass: building stage-3 reference")
    build(stage2, source, stage3)
    print("partition-pass: moving s-cond into bank 2")
    run([os.path.join(SELF, "partition.py"), stage2, source, "s-cond",
         partitioned])
    print("partition-pass: building stage 4 with the partitioned compiler")
    build(partitioned, source, stage4)

    a = open(stage3, "rb").read()
    b = open(stage4, "rb").read()
    if a != b:
        raise SystemExit("stage3 and stage4 differ")
    digest = hashlib.sha1(a).hexdigest()
    print(f"partition-pass: s-cond ran from bank 2; stage3 == stage4 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
