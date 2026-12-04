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
CODE_END_LIMIT = 0xB7A7  # compiler globals start here
STAGE1_SHA1 = "0808a32e12a4b6266eb93b63d94b633c4233e560"
STAGE2_SHA1 = "94d03ab312aaac9587c1be881352506ca9e1aa85"


def code_end(path):
    raw = open(path, "rb").read()
    i = 0
    end = 0
    while i + 1 < len(raw):
        if raw[i:i + 2] == b"\xe0\x02":
            break
        if raw[i:i + 2] != b"\xff\xff":
            raise SystemExit("bad XEX segment marker")
        start = raw[i + 2] | (raw[i + 3] << 8)
        last = raw[i + 4] | (raw[i + 5] << 8)
        i += 6 + last - start + 1
        end = max(end, last + 1)
    return end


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
    end2 = code_end(STAGE2)
    sha1_1 = sha1(STAGE1)
    sha1_2 = sha1(STAGE2)
    print("stage1: %d bytes (budget %d), sha1 %s"
          % (size1, STAGE1_BUDGET, sha1_1))
    print("stage2: %d bytes (budget %d), code end $%04X (limit $%04X), sha1 %s"
          % (size2, STAGE2_BUDGET, end2, CODE_END_LIMIT, sha1_2))
    failed = False
    if size1 > STAGE1_BUDGET:
        print("stage1 is over budget")
        failed = True
    if size2 > STAGE2_BUDGET:
        print("stage2 is over budget")
        failed = True
    if end2 >= CODE_END_LIMIT:
        print("stage2 code overlaps compiler globals at $%04X" % CODE_END_LIMIT)
        failed = True
    if sha1_1 != STAGE1_SHA1:
        print("stage1 hash changed; update the baseline deliberately")
        failed = True
    if sha1_2 != STAGE2_SHA1:
        print("stage2 hash changed; update the baseline deliberately")
        failed = True
    if failed:
        return 1
    print("compact-budget: stage1 %d/%d, stage2 %d/%d, code end $%04X, self-host stable"
          % (size1, STAGE1_BUDGET, size2, STAGE2_BUDGET, end2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
