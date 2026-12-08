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


HYG = {'n': 0, 'used': set()}


def fresh_name(name):
    while True:
        HYG['n'] += 1
        suffix = '$h' + str(HYG['n'])
        cand = name[:max(1, 8 - len(suffix))] + suffix
        if cand not in HYG['used']:
            HYG['used'].add(cand)
            return cand


def hygienize(x, env=None):
    """Rename template-bound let/let*/lambda names to fresh symbols."""
    if env is None:
        env = {}
    if isinstance(x, str):
        return env.get(x, x)
    if not isinstance(x, list) or not x:
        return x
    h = head(x)
    if h == 'quote':
        return x
    if h == 'let' and len(x) >= 3 and isinstance(x[1], list):
        renames = {}
        newbindings = []
        for b in x[1]:
            nb = fresh_name(b[0])
            renames[b[0]] = nb
            newbindings.append([nb] + [hygienize(y, env) for y in b[1:]])
        env2 = dict(env)
        env2.update(renames)
        return ['let', newbindings] + [hygienize(y, env2) for y in x[2:]]
    if h == 'let*' and len(x) >= 3 and isinstance(x[1], list):
        env2 = dict(env)
        newbindings = []
        for b in x[1]:
            nb = fresh_name(b[0])
            newbindings.append([nb] + [hygienize(y, env2) for y in b[1:]])
            env2[b[0]] = nb
        return ['let*', newbindings] + [hygienize(y, env2) for y in x[2:]]
    if h == 'lambda' and len(x) >= 3 and isinstance(x[1], list):
        renames = {}
        newparams = []
        for p0 in x[1]:
            np0 = fresh_name(p0)
            renames[p0] = np0
            newparams.append(np0)
        env2 = dict(env)
        env2.update(renames)
        return ['lambda', newparams] + [hygienize(y, env2) for y in x[2:]]
    return [hygienize(y, env) for y in x]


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
        return expand(subst(hygienize(body), env), macros)
    if head(x) == 'define-macro':
        return x
    return [expand(y, macros) for y in x]


def rewrite_case_calls(x, table):
    if not isinstance(x, list) or not x:
        return x
    if isinstance(x[0], str) and x[0] in table:
        n = len(x) - 1
        chosen = None
        for lo, hi, dname in table[x[0]]:
            if (hi is None and n >= lo) or (hi is not None and lo <= n <= hi):
                chosen = dname
                break
        if chosen is not None:
            return [chosen] + [rewrite_case_calls(y, table) for y in x[1:]]
    return [rewrite_case_calls(y, table) for y in x]


def lower_case_lambdas(forms):
    table = {}
    for f in forms:
        if head(f) == 'define' and len(f) == 3 and head(f[2]) == 'case-lambda':
            name = f[1]
            entries = []
            for i, cl in enumerate(f[2][1:]):
                formals = cl[0]
                if not isinstance(formals, list):
                    raise SystemExit('case-lambda: formal list expected')
                if '.' in formals:
                    dot = formals.index('.')
                    if (dot != len(formals) - 2
                            or not isinstance(formals[dot + 1], str)):
                        raise SystemExit('case-lambda: one rest formal expected')
                    required = formals[:dot]
                    if not all(isinstance(v, str) for v in required):
                        raise SystemExit('case-lambda: symbol formals expected')
                    arity = (len(required), None)
                else:
                    if not all(isinstance(v, str) for v in formals):
                        raise SystemExit('case-lambda: symbol formals expected')
                    arity = (len(formals), len(formals))
                dname = name + str(i)
                if len(dname) > 8:
                    raise SystemExit('case-lambda: generated name too long: ' + dname)
                entries.append((arity[0], arity[1], dname))
            table[name] = entries
    out = []
    for f in forms:
        if head(f) == 'define' and len(f) == 3 and head(f[2]) == 'case-lambda':
            name = f[1]
            for i, cl in enumerate(f[2][1:]):
                formals = cl[0]
                body = cl[1:]
                dname = table[name][i][2]
                out.append(['defun', dname, formals,
                            ['begin'] + [rewrite_case_calls(y, table) for y in body]])
        else:
            out.append(rewrite_case_calls(f, table))
    return out


def split_formals(formals):
    if not isinstance(formals, list):
        raise SystemExit('varargs: formal list expected')
    if '.' in formals:
        i = formals.index('.')
        if i != len(formals) - 2 or not isinstance(formals[i + 1], str):
            raise SystemExit('varargs: exactly one rest parameter expected')
        required = formals[:i]
        if not all(isinstance(v, str) for v in required):
            raise SystemExit('varargs: symbol formals expected')
        return required, formals[i + 1]
    if not all(isinstance(v, str) for v in formals):
        raise SystemExit('varargs: symbol formals expected')
    return list(formals), None


def lower_varargs(forms, data):
    """Lower dotted formals and direct calls to them.

    A varargs procedure takes its required parameters plus one data id.
    Each direct call site gets a hidden helper that copies the extra
    arguments into a static data blob and passes that blob's id.  Inside
    the body, (length rest), (list-ref rest i), (vector-length rest),
    (vector-ref rest i), (null? rest), and (car rest) are rewritten to
    the data runtime.
    """
    sigs = {}
    symbols = set()

    def collect(x):
        if isinstance(x, str):
            symbols.add(x)
        elif isinstance(x, list):
            for y in x:
                collect(y)

    for f in forms:
        collect(f)
    if '.' not in symbols:
        return forms

    def note(name, formals):
        required, rest = split_formals(formals)
        if rest is not None:
            sigs[name] = (required, rest)

    for f in forms:
        h = head(f)
        if h == 'defun' and len(f) >= 4:
            note(f[1], f[2])
        elif h == 'define' and len(f) >= 3 and isinstance(f[1], list):
            note(f[1][0], f[1][1:])
        elif (h == 'define' and len(f) == 3 and isinstance(f[1], str)
              and head(f[2]) == 'lambda' and len(f[2]) >= 3):
            note(f[1], f[2][1])
    if not sigs:
        return forms

    used = set(symbols)
    counter = [0]

    def fresh():
        while True:
            name = 'v%d' % counter[0]
            counter[0] += 1
            if name not in used:
                used.add(name)
                return name

    helpers = []

    def rewrite_rest(x, rest):
        if not isinstance(x, list) or not x:
            return x
        h = head(x)
        if h == 'quote':
            return x
        if h in ('length', 'vector-length') and len(x) == 2 and x[1] == rest:
            return ['dlen', rest]
        if h in ('list-ref', 'vector-ref') and len(x) == 3 and x[1] == rest:
            return ['dref', rest, rewrite_rest(x[2], rest)]
        if h == 'null?' and len(x) == 2 and x[1] == rest:
            return ['=', ['dlen', rest], 0]
        if h == 'pair?' and len(x) == 2 and x[1] == rest:
            return ['>', ['dlen', rest], 0]
        if h == 'car' and len(x) == 2 and x[1] == rest:
            return ['dref', rest, 0]
        return [rewrite_rest(y, rest) for y in x]

    def rewrite_calls(x):
        if not isinstance(x, list) or not x:
            return x
        h = x[0] if isinstance(x[0], str) else None
        if h in sigs:
            required, _rest = sigs[h]
            args = [rewrite_calls(y) for y in x[1:]]
            if len(args) < len(required):
                raise SystemExit('varargs: too few arguments to ' + h)
            ident = len(data)
            extra = args[len(required):]
            data.append([0] * len(extra))
            base = 7680 + ident * 32
            params = [fresh() for _ in args]
            setup = [['aset!', base, 0, len(extra)]]
            for j, v in enumerate(extra):
                setup.append(['aset!', base, j + 1, v])
            helper = fresh()
            helpers.append(['defun', helper, params,
                            ['begin'] + setup +
                            [[h] + params[:len(required)] + [ident]]])
            return [helper] + args
        return [rewrite_calls(y) for y in x]

    out = []
    for f in forms:
        h = head(f)
        name = None
        formals = None
        body = None
        if h == 'defun' and len(f) >= 4:
            name, formals, body = f[1], f[2], f[3:]
        elif h == 'define' and len(f) >= 3 and isinstance(f[1], list):
            name, formals, body = f[1][0], f[1][1:], f[2:]
        elif (h == 'define' and len(f) == 3 and isinstance(f[1], str)
              and head(f[2]) == 'lambda' and len(f[2]) >= 3):
            name, formals, body = f[1], f[2][1], f[2][2:]
        if name is not None:
            required, rest = split_formals(formals)
            if rest is not None:
                body = [rewrite_calls(rewrite_rest(y, rest)) for y in body]
                bodyexpr = body[0] if len(body) == 1 else ['begin'] + body
                out.append(['defun', name, required + [rest], bodyexpr])
            else:
                body = [rewrite_calls(y) for y in body]
                bodyexpr = body[0] if len(body) == 1 else ['begin'] + body
                out.append(['defun', name, required, bodyexpr])
            continue
        out.append(rewrite_calls(f))
    return helpers + out


def main():
    forms = parse(open(sys.argv[1]).read())
    macros = {}
    for f in forms:
        if head(f) == 'define-macro':
            sig = f[1]
            macros[sig[0]] = (sig[1:], f[2])
    def collect_used(x):
        if isinstance(x, str):
            HYG['used'].add(x)
        elif isinstance(x, list):
            for y in x:
                collect_used(y)

    for f in forms:
        collect_used(f)
    forms = [expand(f, macros) for f in forms if head(f) != 'define-macro']
    forms = lower_case_lambdas(forms)

    data = []       # list of byte lists
    forms = lower_varargs(forms, data)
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
