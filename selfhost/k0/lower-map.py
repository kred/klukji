#!/usr/bin/env python3
"""Lower define-macro and map over data vectors to K0 S0."""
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


def subst(x, env):
    if isinstance(x, str):
        return env.get(x, x)
    if not isinstance(x, list) or not x:
        return x
    if head(x) == 'unquote':
        return subst(x[1], env)
    if head(x) == 'quasiquote':
        return subst(x[1], env)
    if head(x) == 'unquote-splicing':
        return subst(x[1], env)
    return [subst(y, env) for y in x]


def expand(x, macros):
    if not isinstance(x, list) or not x:
        return x
    if isinstance(x[0], str) and x[0] in macros:
        params, body = macros[x[0]]
        env = dict(zip(params, x[1:]))
        return expand(subst(body, env), macros)
    if head(x) == 'define-macro':
        return x
    return [expand(y, macros) for y in x]


def rewrite_case_calls(x, table):
    if not isinstance(x, list) or not x:
        return x
    if isinstance(x[0], str) and x[0] in table:
        for arity, dname in table[x[0]]:
            if arity == len(x) - 1:
                return [dname] + [rewrite_case_calls(y, table) for y in x[1:]]
    return [rewrite_case_calls(y, table) for y in x]


def lower_case_lambdas(forms):
    table = {}
    for f in forms:
        if head(f) == 'define' and len(f) == 3 and head(f[2]) == 'case-lambda':
            name = f[1]
            entries = []
            for i, cl in enumerate(f[2][1:]):
                formals = cl[0]
                body = cl[1:]
                if (not isinstance(formals, list)
                        or not all(isinstance(v, str) for v in formals)):
                    raise SystemExit('case-lambda: exact formal lists only')
                dname = name + str(i)
                if len(dname) > 8:
                    raise SystemExit('case-lambda: generated name too long: ' + dname)
                entries.append((len(formals), dname))
            table[name] = entries
    out = []
    for f in forms:
        if head(f) == 'define' and len(f) == 3 and head(f[2]) == 'case-lambda':
            name = f[1]
            for i, cl in enumerate(f[2][1:]):
                formals = cl[0]
                body = cl[1:]
                dname = table[name][i][1]
                out.append(['defun', dname, formals,
                            ['begin'] + [rewrite_case_calls(y, table) for y in body]])
        else:
            out.append(rewrite_case_calls(f, table))
    return out


def main():
    forms = parse(open(sys.argv[1]).read())
    macros = {}
    for f in forms:
        if head(f) == 'define-macro':
            sig = f[1]
            macros[sig[0]] = (sig[1:], f[2])
    forms = [expand(f, macros) for f in forms if head(f) != 'define-macro']
    forms = lower_case_lambdas(forms)

    data = []       # list of byte lists
    data_len = {}
    defines = []
    body = []
    do_n = 0
    for f in forms:
        if head(f) == 'define' and len(f) == 3:
            v = f[2]
            if isinstance(v, tuple) and v[0] == 'string':
                ident = len(data)
                data.append(list(v[1].encode('latin-1')))
                data_len[f[1]] = (ident, len(data[-1]))
                defines.append(['define', f[1], ident])
                continue
            if isinstance(v, list) and head(v) == 'vector':
                ident = len(data)
                data.append([x & 255 for x in v[1:]])
                data_len[f[1]] = (ident, len(data[-1]))
                defines.append(['define', f[1], ident])
                continue
            if isinstance(v, list) and head(v) == 'map':
                lam = v[1]
                src = v[2]
                if head(lam) != 'lambda' or len(lam[1]) != 1:
                    raise SystemExit('map: expected one-parameter lambda')
                param = lam[1][0]
                bodyx = lam[2]
                ident = len(data)
                n = data_len[src][1]
                data.append([0] * n)
                data_len[f[1]] = (ident, n)
                defines.append(['define', f[1], ident])
                defines.append(['define', 'mi', 0])
                defines.append(['define', 'mn', 0])
                defines.append(['define', param, 0])
                defines.append(['set!', 'mn', ['dlen', src]])
                body.append(['while', ['<', 'mi', 'mn'],
                             ['set!', param, ['dref', src, 'mi']],
                             ['dset', f[1], 'mi', bodyx],
                             ['set!', 'mi', ['1+', 'mi']]])
                continue
        if head(f) == 'do':
            bindings = f[1]
            testpart = f[2]
            bodyforms = f[3:]
            steps = []
            for b in bindings:
                var = b[0]
                init = b[1]
                body.append(['define', var, 0])
                body.append(['set!', var, init])
                if len(b) > 2:
                    steps.append(['set!', var, b[2]])
            dn = 'dn%d' % do_n
            do_n += 1
            body.append(['define', dn, 0])
            results = testpart[1:]
            done = ['set!', dn, 1]
            then = ['begin'] + results + [done] if results else done
            elseb = ['begin'] + list(bodyforms) + steps
            body.append(['while', ['=', dn, 0],
                         ['if', testpart[0], then, elseb]])
            continue
        if head(f) == 'for-each':
            lam = f[1]
            src = f[2]
            if head(lam) != 'lambda' or len(lam[1]) != 1:
                raise SystemExit('for-each: expected one-parameter lambda')
            if src not in data_len:
                raise SystemExit('for-each: source must be a data literal')
            param = lam[1][0]
            bodyx = lam[2]
            body.append(['define', 'fi', 0])
            body.append(['define', 'fn', 0])
            body.append(['define', param, 0])
            body.append(['set!', 'fn', ['dlen', src]])
            body.append(['while', ['<', 'fi', 'fn'],
                         ['set!', param, ['dref', src, 'fi']],
                         bodyx,
                         ['set!', 'fi', ['1+', 'fi']]])
            continue
        body.append(expand(f, macros))

    # Runtime length/ref/set.
    for i, b in enumerate([160, 0, 177, 128, 96]):
        print(('(aset! 7168 %d %d)' % (i, b)))
    for i, b in enumerate([164, 130, 200, 177, 128, 96]):
        print(('(aset! 7184 %d %d)' % (i, b)))
    for i, b in enumerate([164, 130, 200, 165, 131, 145, 128, 96]):
        print(('(aset! 7232 %d %d)' % (i, b)))
    for ident, d in enumerate(data):
        base = 7680 + ident * 32
        print('(aset! %d 0 %d)' % (base, len(d)))
        for i, v in enumerate(d):
            print('(aset! %d %d %d)' % (base, i + 1, v))
        print('(aset! 7424 %d %d)' % (ident, base & 255))
        print('(aset! 7552 %d %d)' % (ident, (base >> 8) & 255))
    print('(defun dlen (id) (begin (aset! 128 0 (abyte 7424 id)) (aset! 129 0 (abyte 7552 id)) (jsr 7168)))')
    print('(defun dref (id ix) (begin (aset! 128 0 (abyte 7424 id)) (aset! 129 0 (abyte 7552 id)) (aset! 130 0 ix) (jsr 7184)))')
    print('(defun dset (id ix v) (begin (aset! 128 0 (abyte 7424 id)) (aset! 129 0 (abyte 7552 id)) (aset! 130 0 ix) (aset! 131 0 v) (jsr 7232)))')

    def emit(x):
        if isinstance(x, tuple):
            print('"' + x[1] + '"')
            return
        if isinstance(x, list):
            line = '(' + ' '.join(render(y) for y in x) + ')'
            if len(line) <= 200:
                print(line)
                return
            print('(' + render(x[0]))
            for y in x[1:]:
                emit(y)
            print(')')
            return
        print(str(x))

    def render(x):
        if isinstance(x, tuple):
            return '"' + x[1] + '"'
        if isinstance(x, list):
            return '(' + ' '.join(render(y) for y in x) + ')'
        return str(x)

    for f in defines + body:
        emit(f)


if __name__ == '__main__':
    main()
