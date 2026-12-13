#!/usr/bin/env python3
"""Append linked data segments to a K0 binary load file.

Usage:
    link-data.py IN.com DATA.json OUT.com

DATA.json is produced by lower-app.py and lists one or more raw data files
with their load addresses.  The result is a normal Atari binary load file:
the K0 code segment, the data segments, then the original RUNAD segment.
"""
import json
import sys


def parse_xex(data):
    segs = []
    runad = None
    i = 0
    if data[:2] != b'\xff\xff':
        raise SystemExit('not a binary load file: missing $FFFF header')
    i = 2
    while i + 2 <= len(data):
        if data[i:i + 2] == b'\xe0\x02':
            runad = data[i:i + 6]
            i += 6
            break
        if i + 4 > len(data):
            raise SystemExit('truncated segment header')
        start = data[i] | (data[i + 1] << 8)
        end = data[i + 2] | (data[i + 3] << 8)
        i += 4
        n = end - start + 1
        segs.append((start, data[i:i + n]))
        i += n
    if runad is None:
        raise SystemExit('missing RUNAD segment')
    return segs, runad


def main():
    inp, plan_path, out = sys.argv[1:4]
    data = open(inp, 'rb').read()
    segs, runad = parse_xex(data)
    plan = json.load(open(plan_path))
    linked = []
    for item in plan['segments']:
        payload = open(item['file'], 'rb').read()
        if len(payload) != item['size']:
            raise SystemExit('data size mismatch for ' + item['file'])
        linked.append((item['base'], payload))
    # Reject overlaps with code and with each other.
    ranges = [(a, a + len(p) - 1, 'code') for a, p in segs]
    ranges += [(a, a + len(p) - 1, 'data') for a, p in linked]
    ranges.sort()
    for (a1, b1, n1), (a2, b2, n2) in zip(ranges, ranges[1:]):
        if a2 <= b1:
            raise SystemExit(f'overlap: {n1} ${a1:04X}-${b1:04X} '
                             f'and {n2} ${a2:04X}-${b2:04X}')
    with open(out, 'wb') as f:
        f.write(b'\xff\xff')
        for start, payload in segs + linked:
            end = start + len(payload) - 1
            f.write(bytes([start & 0xFF, start >> 8,
                           end & 0xFF, end >> 8]))
            f.write(payload)
        f.write(runad)
    print(f'{out}: {len(segs)} code segment(s), {len(linked)} data segment(s)')


if __name__ == '__main__':
    main()
