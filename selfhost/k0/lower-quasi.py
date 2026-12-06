#!/usr/bin/env python3
"""Lower a simple quasiquoted list with runtime unquotes to a K0 data vector."""
import re
import sys

TOK = re.compile(r'#\(|\(|\)|`|,@|,|"(?:[^"\\]|\\.)*"|[^\s()]+')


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
        if t == '`':
            return ['quasiquote', datum()]
        if t == ',@':
            return ['unquote-splicing', datum()]
        if t == ',':
            return ['unquote', datum()]
        if t.startswith('"'):
            return ('string', t[1:-1])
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


def main():
    forms = parse(open(sys.argv[1]).read())
    body = []
    blobs = []  # (data bytes, unquote fills)
    for f in forms:
        if head(f) == 'define' and len(f) == 3 and head(f[2]) == 'quasiquote':
            elems = f[2][1]
            if not isinstance(elems, list):
                raise SystemExit('quasi: datum must be a list')
            data = []
            fills = []
            for i, e in enumerate(elems):
                if head(e) == 'unquote':
                    data.append(0)
                    fills.append((len(data) - 1, e[1]))
                elif head(e) == 'unquote-splicing':
                    sp = e[1]
                    if head(sp) == 'list' and all(isinstance(v, int) for v in sp[1:]):
                        data.extend(v & 255 for v in sp[1:])
                    else:
                        raise SystemExit('quasi: splicing requires a constant (list ...)')
                elif isinstance(e, int):
                    data.append(e & 255)
                elif isinstance(e, tuple) and e[0] == 'string':
                    data.append(len(e[1]))
                else:
                    data.append(0)
            ident = len(blobs)
            blobs.append((data, fills))
            body.append(['define-qq', f[1], ident])
            continue
        body.append(f)

    # Runtime length/ref.
    for i, b in enumerate([160, 0, 177, 128, 96]):
        emit(['aset!', 7168, i, b])
    for i, b in enumerate([164, 130, 200, 177, 128, 96]):
        emit(['aset!', 7184, i, b])
    for ident, (data, fills) in enumerate(blobs):
        base = 7680 + ident * 32
        emit(['aset!', base, 0, len(data)])
        for i, v in enumerate(data):
            emit(['aset!', base, i + 1, v])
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
        if isinstance(f, list) and head(f) == 'define-qq':
            _, name, ident = f
            emit(['define', name, ident])
            data, fills = blobs[ident]
            base = 7680 + ident * 32
            for i, expr in fills:
                emit(['aset!', base, i + 1, expr])
        else:
            emit(f)


if __name__ == '__main__':
    main()
