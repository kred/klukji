#!/usr/bin/env python3
"""Lower string/vector/quoted data literals to K0 data ids and blobs."""
import re
import sys

TOK = re.compile(r'#\(|\(|\)|\'|"(?:[^"\\]|\\.)*"|[^\s()]+')


def parse(text):
    toks = TOK.findall(text)
    pos = 0

    def datum():
        nonlocal pos
        t = toks[pos]
        pos += 1
        if t == '(':
            xs = []
            while toks[pos] != ')':
                xs.append(datum())
            pos += 1
            return xs
        if t == '#(':
            xs = ['vector']
            while toks[pos] != ')':
                xs.append(datum())
            pos += 1
            return xs
        if t == "'":
            return ['quote', datum()]
        if t.startswith('"'):
            return ('string', t[1:-1])
        if t.startswith('#\\'):
            names = {'Space': 32, 'Newline': 10, 'Tab': 9, 'Return': 13,
                     'Backspace': 8, 'Escape': 27, 'Delete': 127}
            return ord(t[2:]) if len(t) == 3 else names.get(t[2:], 0)
        return int(t) if re.fullmatch(r'-?\d+', t) else t

    out = []
    while pos < len(toks):
        out.append(datum())
    return out


def head(x):
    return x[0] if isinstance(x, list) and x else None


def render(x):
    if isinstance(x, tuple):
        return '"' + x[1] + '"'
    if isinstance(x, list):
        return '(' + ' '.join(render(y) for y in x) + ')'
    return str(x)


def emit(x):
    line = render(x)
    if len(line) <= 200:
        print(line)
        return
    print('(' + render(x[0]))
    for y in x[1:]:
        emit(y)
    print(')')


class DataLower:
    def __init__(self):
        self.blobs = []

    def literal(self, x):
        if isinstance(x, tuple) and x[0] == 'string':
            return list(x[1].encode('latin-1'))
        if isinstance(x, list) and head(x) == 'vector':
            return x[1:]
        if isinstance(x, list) and head(x) == 'quote':
            d = x[1]
            if isinstance(d, tuple) and d[0] == 'string':
                return list(d[1].encode('latin-1'))
            if isinstance(d, list) and head(d) == 'vector':
                return d[1:]
            if isinstance(d, str):
                return list(d.encode('latin-1'))
            if isinstance(d, list):
                return [v for v in d if isinstance(v, int)]
        return None


def main():
    forms = parse(open(sys.argv[1]).read())
    dl = DataLower()
    body = []
    for f in forms:
        if head(f) == 'define' and len(f) == 3:
            data = dl.literal(f[2])
            if data is not None:
                ident = len(dl.blobs)
                dl.blobs.append(data)
                body.append(['define', f[1], ident])
                continue
        body.append(f)

    # Runtime: length/ref at $1C00/$1C10.
    for i, b in enumerate([160, 0, 177, 128, 96]):
        emit(['aset!', 7168, i, b])
    for i, b in enumerate([164, 130, 200, 177, 128, 96]):
        emit(['aset!', 7184, i, b])
    # Data blobs and pointer table.
    for ident, data in enumerate(dl.blobs):
        base = 7680 + ident * 32
        emit(['aset!', base, 0, len(data)])
        for i, v in enumerate(data):
            emit(['aset!', base, i + 1, v & 255])
        emit(['aset!', 7424, ident, base & 255])
        emit(['aset!', 7552, ident, (base >> 8) & 255])
    emit(['defun', 'dlen', ['id'], ['begin',
          ['aset!', 128, 0, ['abyte', 7424, 'id']],
          ['aset!', 129, 0, ['abyte', 7552, 'id']],
          ['jsr', 7168]]])
    emit(['defun', 'dref', ['id', 'ix'], ['begin',
          ['aset!', 128, 0, ['abyte', 7424, 'id']],
          ['aset!', 129, 0, ['abyte', 7552, 'id']],
          ['aset!', 130, 0, 'ix'],
          ['jsr', 7184]]])
    for f in body:
        emit(f)


if __name__ == '__main__':
    main()
