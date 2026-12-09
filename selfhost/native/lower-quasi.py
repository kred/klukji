#!/usr/bin/env python3
"""Lower quasiquoted lists to K0 data vectors.

Constant elements are emitted as static bytes.  A non-constant
unquote-splicing expression is copied at runtime with dlen/dref/dset,
so the spliced vector's length need not be known by the lowerer.
"""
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


def main():
    forms = parse(open(sys.argv[1]).read())
    body = []
    blobs = []  # (data, fills, runtime actions or None)
    for f in forms:
        if head(f) == 'define' and len(f) == 3 and head(f[2]) == 'quasiquote':
            elems = f[2][1]
            if not isinstance(elems, list):
                raise SystemExit('quasi: datum must be a list')
            data = []
            fills = []
            acts = []
            runtime = False
            for e in elems:
                if head(e) == 'unquote':
                    data.append(0)
                    fills.append((len(data) - 1, e[1]))
                    acts.append(('expr', e[1]))
                elif head(e) == 'unquote-splicing':
                    sp = e[1]
                    if head(sp) == 'list' and all(isinstance(v, int) for v in sp[1:]):
                        vals = [v & 255 for v in sp[1:]]
                        data.extend(vals)
                        acts.append(('const', vals))
                    else:
                        runtime = True
                        data.append(0)
                        acts.append(('splice', sp))
                elif isinstance(e, int):
                    data.append(e & 255)
                    acts.append(('const', [e & 255]))
                elif isinstance(e, tuple) and e[0] == 'string':
                    data.append(len(e[1]))
                    acts.append(('const', [len(e[1])]))
                else:
                    data.append(0)
                    acts.append(('const', [0]))
            ident = len(blobs)
            blobs.append((data, fills, acts if runtime else None))
            body.append(['define-qq', f[1], ident])
            continue
        body.append(f)

    # Runtime length/ref/set.
    for i, b in enumerate([160, 0, 177, 128, 96]):
        emit(['aset!', 7168, i, b])
    for i, b in enumerate([164, 130, 200, 177, 128, 96]):
        emit(['aset!', 7184, i, b])
    for i, b in enumerate([164, 130, 200, 165, 131, 145, 128, 96]):
        emit(['aset!', 7232, i, b])
    for ident, (data, fills, acts) in enumerate(blobs):
        base = 7680 + ident * 32
        if acts is None:
            emit(['aset!', base, 0, len(data)])
            for i, v in enumerate(data):
                emit(['aset!', base, i + 1, v])
        else:
            emit(['aset!', base, 0, 0])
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
    emit(['defun', 'dset', ['id', 'ix', 'v'], ['begin',
          ['aset!', 128, 0, ['abyte', 7424, 'id']],
          ['aset!', 129, 0, ['abyte', 7552, 'id']],
          ['aset!', 130, 0, 'ix'],
          ['aset!', 131, 0, 'v'],
          ['jsr', 7232]]])

    for f in body:
        if isinstance(f, list) and head(f) == 'define-qq':
            _, name, ident = f
            emit(['define', name, ident])
            data, fills, acts = blobs[ident]
            base = 7680 + ident * 32
            if acts is None:
                for i, expr in fills:
                    emit(['aset!', base, i + 1, expr])
            else:
                qp = 'qqp%d' % ident
                emit(['define', qp, 0])
                ai = 0
                for kind, val in acts:
                    if kind == 'const':
                        for v in val:
                            emit(['dset', name, qp, v])
                            emit(['set!', qp, ['1+', qp]])
                    elif kind == 'expr':
                        emit(['dset', name, qp, val])
                        emit(['set!', qp, ['1+', qp]])
                    else:
                        qi = 'qqi%d_%d' % (ident, ai)
                        emit(['define', qi, 0])
                        emit(['while', ['<', qi, ['dlen', val]],
                              ['begin',
                               ['dset', name, ['+', qp, qi], ['dref', val, qi]],
                               ['set!', qi, ['1+', qi]]]])
                        emit(['set!', qp, ['+', qp, ['dlen', val]]])
                    ai += 1
                emit(['aset!', base, 0, qp])
        else:
            emit(f)


if __name__ == '__main__':
    main()
