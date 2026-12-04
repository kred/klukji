#!/usr/bin/env python3
"""Build bcomp and enforce the compact bootstrap size budget."""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SELF = os.path.join(ROOT, "selfhost")
STAGE1 = os.path.join(SELF, "bcomp-stage1.xex")
STAGE2 = os.path.join(SELF, ".partition-stage2.xex")

STAGE1_BUDGET = 28672
STAGE2_BUDGET = 39936
STAGE1_SHA1 = "9f321f402717c32564cb25fdf97a8d7e2bb99c36"
STAGE2_SHA1 = "6ab84529e80b763f323c343e86e961d95e7fac35"


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    subprocess.run(["make", "-C", SELF, "stage2"], check=True,
                   stdout=subprocess.DEVNULL)
    size1 = os.path.getsize(STAGE1)
    size2 = os.path.getsize(STAGE2)
    sha1_1 = sha1(STAGE1)
    sha1_2 = sha1(STAGE2)
    print("stage1: %d bytes (budget %d), sha1 %s"
          % (size1, STAGE1_BUDGET, sha1_1))
    print("stage2: %d bytes (budget %d), sha1 %s"
          % (size2, STAGE2_BUDGET, sha1_2))
    failed = False
    if size1 > STAGE1_BUDGET:
        print("stage1 is over budget")
        failed = True
    if size2 > STAGE2_BUDGET:
        print("stage2 is over budget")
        failed = True
    if sha1_1 != STAGE1_SHA1:
        print("stage1 hash changed; update the baseline deliberately")
        failed = True
    if sha1_2 != STAGE2_SHA1:
        print("stage2 hash changed; update the baseline deliberately")
        failed = True
    if failed:
        return 1
    print("compact-budget: stage1 %d/%d, stage2 %d/%d, self-host stable"
          % (size1, STAGE1_BUDGET, size2, STAGE2_BUDGET))
    return 0


if __name__ == "__main__":
    sys.exit(main())
