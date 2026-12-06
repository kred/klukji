#!/usr/bin/env python3
"""Lower host-expanded native Tetris to K0's S0 subset.

The input is ``selfhost/tetris-native.scm`` from the old pipeline.  This
pass is mechanical:

  define shorthand / call / when / unless / cond / let / let*
  zero? <= >= eq? / literal peek
  define-abs variables -> (abyte a 0) / (aset! a 0 v)
  mem-write/return/return-t -> K0's mw/ret/rt
  band/bor and * quotient modulo -> divu/modu/mulu helpers
  u0076 word-op cell writer -> row tables + byte math
  large no-return functions split into <=480-token helpers
  definitions emitted before executable main forms

Usage: lower-to-s0.py [INPUT] [OUTPUT]
"""
import os
import re
import sys

BUILTINS = set("""
define define-word define-abs define-abs-word let letrec let-word if cond case else while
begin when unless and or return return-word return-t set! set-word! poke peek
aset! abyte mem-read mem-write screen! screen-page! call call-word jsr ldx ldy
stx sty label goto lambda funcall quote quasiquote unquote unquote-splicing
+ - * / quotient modulo remainder mod band bor bxor = < > <= >= neq? zero? not
even? odd? 1+ 1- w+ w- w* w/ wmod wband wbor wxor wshl wshr wbytes wlow whigh
w= w< w> w<= w>= w<> bank! #t #f
""".split())
K0_KW = set('defun define set! if while begin poke aset! abyte peek jsr ldx '
            'mw ret rt + - 1+ 1- < > = and or not'.split())
HELPERS = set('divu modu mulu dq dm clay chigh'.split())


def tokenize(text):
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
            continue
        if c == ';':
            while i < n and text[i] != '\n':
                i += 1
            continue
        if c in '()':
            yield c
            i += 1
            continue
        j = i
        while j < n and not text[j].isspace() and text[j] not in '()':
            j += 1
        yield text[i:j]
        i = j


def parse(text):
    stack = [[]]
    for tok in tokenize(text):
        if tok == '(':
            stack.append([])
        elif tok == ')':
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(int(tok) if re.fullmatch(r'-?\d+', tok) else tok)
    if len(stack) != 1:
        raise SystemExit('parse error')
    return stack[0]


def head(x):
    return x[0] if isinstance(x, list) and x and isinstance(x[0], str) else None


def sym(x):
    return isinstance(x, str) and not x.isdigit()


U = {}
NAMED_LETS = []


def use(name):
    U[name] = True


def band_expr(x, mask):
    if mask == 255:
        return x
    bits = [1 << i for i in range(8) if mask & (1 << i)]
    if mask == (1 << len(bits)) - 1 and len(bits) and bits[0] == 1:
        # 2^n - 1
        use('modu')
        return ['modu', x, mask + 1]
    if len(bits) == 1:
        use('mulu')
        use('modu')
        use('divu')
        return ['mulu', mask, ['modu', ['divu', x, mask], 2]]
    out = None
    for b in bits:
        term = band_expr(x, b)
        out = term if out is None else ['+', out, term]
    return out


def lower_case(form, env):
    key = lower(form[1], env)

    def expand(clauses):
        if not clauses:
            return 0
        c = clauses[0]
        if not isinstance(c, list) or not c:
            return 0
        if c[0] == 'else':
            return ['begin'] + [lower(x, env) for x in c[1:]]
        datums = c[0] if isinstance(c[0], list) else [c[0]]
        tests = [['=', key, lower(d, env)] for d in datums]
        test = tests[0] if len(tests) == 1 else ['or'] + tests
        body = ['begin'] + [lower(x, env) for x in c[1:]]
        return ['if', test, body, expand(clauses[1:])]

    return expand(form[2:])


def lower(form, env):
    if isinstance(form, int):
        return form
    if isinstance(form, str):
        return form
    if not isinstance(form, list) or not form:
        return form
    h = head(form)
    if h == 'quote':
        return form
    if h == 'define-abs' or h == 'define-abs-word':
        raise SystemExit('define-abs should have been removed earlier')
    if h in ('define', 'defun'):
        raise SystemExit('nested define/defun')
    if h == 'call':
        return [lower(x, env) for x in form[1:]]
    if h == 'mem-write':
        use('mw')
        return ['mw'] + [lower(x, env) for x in form[1:]]
    if h == 'return':
        use('ret')
        return ['ret'] + [lower(x, env) for x in form[1:]]
    if h == 'return-t':
        use('rt')
        return ['rt'] + [lower(x, env) for x in form[1:]]
    if h == 'when':
        return ['if', lower(form[1], env),
                ['begin'] + [lower(x, env) for x in form[2:]]]
    if h == 'unless':
        return ['if', ['not', lower(form[1], env)],
                ['begin'] + [lower(x, env) for x in form[2:]]]
    if h == 'cond':
        return lower_cond(form[1:], env)
    if h == 'case':
        return lower_case(form, env)
    if h == 'letrec':
        return lower_letrec(form, env)
    if h == 'let' and len(form) > 1 and isinstance(form[1], str):
        return lower_named_let(form, env)
    if h in ('let', 'let*'):
        return lower_let(form, env)
    if h == 'zero?':
        return ['=', lower(form[1], env), 0]
    if h == '<=':
        return ['not', ['>', lower(form[1], env), lower(form[2], env)]]
    if h == '>=':
        return ['not', ['<', lower(form[1], env), lower(form[2], env)]]
    if h == 'eq?':
        return ['=', lower(form[1], env), lower(form[2], env)]
    if h == 'neq?':
        return ['not', ['=', lower(form[1], env), lower(form[2], env)]]
    if h == 'while':
        cond = lower(form[1], env)
        body = [lower(x, env) for x in form[2:]]
        b = body[0] if len(body) == 1 else ['begin'] + body
        return ['while', cond, b]
    if h == 'peek' and isinstance(form[1], int):
        return ['abyte', form[1], 0]
    if h == 'band' and isinstance(form[2], int):
        return band_expr(lower(form[1], env), form[2])
    if h == 'bor' and isinstance(form[2], int):
        m = form[2]
        while m & (m - 1):  # keep only simple single-bit masks
            break
        use('modu')
        return ['+', ['modu', lower(form[1], env), m], m]
    if h == '*':
        use('mulu')
        return ['mulu', lower(form[1], env), lower(form[2], env)]
    if h == 'quotient':
        use('divu')
        return ['divu', lower(form[1], env), lower(form[2], env)]
    if h in ('modulo', 'mod', 'remainder'):
        use('modu')
        return ['modu', lower(form[1], env), lower(form[2], env)]
    if h == 'label':
        return ['begin', 0]
    if h == 'set-word!':
        raise SystemExit('set-word! outside u0076')
    if h in ('w+', 'w-', 'w*', 'wshl', 'wbytes', 'wlow', 'whigh', 'wband',
             'wbor', 'wxor', 'wshr'):
        raise SystemExit('word op outside u0076: ' + h)
    return [lower(x, env) for x in form]


def lower_letrec(form, env):
    pairs = form[1]
    body = form[2:]
    pre = [['set!', name, 0] for name, _ in pairs]
    pre += [['set!', name, lower(val, env)] for name, val in pairs]
    return ['begin'] + pre + [lower(x, env) for x in body]


def lower_named_let(form, env):
    name = form[1]
    pairs = form[2]
    body = form[3:]
    params = [p[0] for p in pairs]
    inits = [lower(p[1], env) for p in pairs]
    loop_body = ['begin'] + [lower(x, env) for x in body]
    NAMED_LETS.append(['defun', name, params, loop_body])
    return [name] + inits


def lower_cond(clauses, env):
    if not clauses:
        return ['begin', 0]
    c = clauses[0]
    if c[0] == 'else':
        return ['begin'] + [lower(x, env) for x in c[1:]]
    body = ['begin'] + [lower(x, env) for x in c[1:]] if len(c) > 1 else 0
    return ['if', lower(c[0], env), body, lower_cond(clauses[1:], env)]


def lower_let(form, env):
    pairs = form[1]
    body = form[2:]
    if form[0] == 'let*':
        pre = []
        for name, val in pairs:
            pre.append(['set!', name, lower(val, env)])
        return ['begin'] + pre + [lower(x, env) for x in body]
    # simultaneous: evaluate to temps if a RHS references another binding
    names = {n for n, _ in pairs}
    needs_temps = any(sym_ref(v, names) for _, v in pairs)
    if not needs_temps:
        pre = [['set!', n, lower(v, env)] for n, v in pairs]
        return ['begin'] + pre + [lower(x, env) for x in body]
    pre = []
    tmps = []
    for n, v in pairs:
        t = 'lt' + str(len(tmps)) if False else n + 't'
        tmps.append((n, t))
        pre.append(['set!', t, lower(v, env)])
    post = [['set!', n, t] for n, t in tmps]
    return ['begin'] + pre + post + [lower(x, env) for x in body]


def sym_ref(x, names):
    if isinstance(x, str):
        return x in names
    if isinstance(x, list):
        return any(sym_ref(y, names) for y in x)
    return False


def subst_abs(form, a):
    if isinstance(form, str):
        if form in a:
            return ['abyte', a[form], 0]
        return form
    if not isinstance(form, list) or not form:
        return form
    h = head(form)
    if h == 'set!' and isinstance(form[1], str) and form[1] in a:
        return ['aset!', a[form[1]], 0, subst_abs(form[2], a)]
    return [subst_abs(x, a) for x in form]


def toks(form):
    return len(re.findall(r'\(|\)|[^\s()]+', sexp(form)))


def sexp(x):
    if isinstance(x, list):
        return '(' + ' '.join(sexp(y) for y in x) + ')'
    return str(x)


def est_code(x):
    if isinstance(x, int):
        return 2
    if isinstance(x, str):
        return 3
    if not isinstance(x, list) or not x:
        return 2
    h = head(x)
    if h == 'defun':
        return est_code(x[3]) + 1
    if h == 'begin':
        return sum(est_code(y) for y in x[1:])
    if h == 'set!':
        return est_code(x[2]) + 3
    if h == 'define':
        return (est_code(x[2]) if len(x) > 2 else 0) + 5
    if h == 'poke':
        return est_code(x[2]) + 3
    if h == 'aset!':
        return est_code(x[2]) + est_code(x[3]) + 10
    if h == 'abyte':
        return (2 if isinstance(x[2], int) else est_code(x[2])) + 4
    if h == 'mw':
        return sum(est_code(y) for y in x[1:]) + 24
    if h == 'ret':
        return est_code(x[1]) + 1
    if h == 'rt':
        return sum(est_code(y) for y in x[2:]) + 5 * (len(x) - 2) + 3
    if h == 'if':
        c = est_code(x[1])
        a = est_code(x[2]) if len(x) > 2 else 0
        b = est_code(x[3]) if len(x) > 3 else 0
        return c + 2 + a + (3 if len(x) > 3 else 5) + b
    if h == 'while':
        return (est_code(x[1]) + 2 + 3 +
                (est_code(x[2]) if len(x) > 2 else 0) + 3 + 2)
    if h in ('+', '-', '<', '>', '='):
        return est_code(x[1]) + 1 + est_code(x[2]) + {
            '+': 8, '-': 8, '<': 12, '>': 18, '=': 16}[h]
    if h in ('and', 'or'):
        return est_code(x[1]) + 2 + est_code(x[2]) + 2 + 6
    if h == 'not':
        return est_code(x[1]) + 8
    if h in ('1+', '1-'):
        return est_code(x[1]) + 3
    n = len(x) - 1
    return sum(est_code(y) for y in x[1:]) + 5 * n + 3


def split_def(form, limit=480):
    if head(form) != 'defun' or toks(form) <= limit:
        return [form]
    name, params, body = form[1], form[2], form[3]
    stmts = body[1:] if head(body) == 'begin' else [body]
    if contains(stmts, {'ret', 'rt'}):
        return [form]
    parts = []
    cur = []
    for s in stmts:
        if cur and toks(['defun', name + 'p%d' % (len(parts) + 1), params,
                         ['begin'] + cur + [s]]) > limit:
            parts.append(cur)
            cur = [s]
        else:
            cur.append(s)
    if cur:
        parts.append(cur)
    if len(parts) <= 1:
        return [form]
    defs = []
    calls = []
    for i, part in enumerate(parts, 1):
        pname = '%sp%d' % (name, i)
        defs.append(['defun', pname, params, ['begin'] + part])
        calls.append([pname] + params)
    return [['defun', name, params, ['begin'] + calls]] + defs


def contains(form, names):
    if isinstance(form, list):
        if form and isinstance(form[0], str) and form[0] in names:
            return True
        return any(contains(x, names) for x in form)
    return False


def row_tables():
    forms = []
    for r in range(25):
        v = r * 40
        forms.append(['aset!', 1664, r, v & 255])
        forms.append(['aset!', 1696, r, v >> 8])
    return forms


U0076 = ['defun', 'u0076', ['row', 'col', 'code'],
         ['begin',
          ['set!', 'clay', ['+', ['abyte', 1664, 'row'], 'col']],
          ['set!', 'chigh', ['abyte', 1696, 'row']],
          ['if', ['<', 'clay', 'col'], ['set!', 'chigh', ['1+', 'chigh']]],
          ['mw', ['+', ['abyte', 208, 0], 'chigh'], 'clay', 'code'],
          ['ret', 0]]]


_local_n = 0


def hoist_locals(forms):
    """Turn procedure-local (define x init) into alpha-renamed set! forms."""
    global _local_n
    mapping = {}

    def collect(x):
        global _local_n
        if isinstance(x, list) and x:
            if head(x) == 'define' and len(x) >= 3 and isinstance(x[1], str):
                _local_n += 1
                mapping.setdefault(x[1], []).append('l%d' % _local_n)
                collect(x[2])
                return
            for y in x:
                collect(y)

    for f in forms:
        collect(f)

    seen = {}

    def walk(x):
        if isinstance(x, str):
            if x in mapping:
                n = seen.get(x, 0)
                seen[x] = n + 1
                return mapping[x][min(n, len(mapping[x]) - 1)]
            return x
        if not isinstance(x, list) or not x:
            return x
        if head(x) == 'define' and len(x) >= 3 and isinstance(x[1], str):
            n = seen.get(x[1], 0)
            seen[x[1]] = n + 1
            name = mapping[x[1]][min(n, len(mapping[x[1]]) - 1)]
            return ['set!', name, walk(x[2])]
        if head(x) == 'quote':
            return x
        return [walk(y) for y in x]

    return [walk(f) for f in forms]

def lower_toplevel(form, absmap):
    h = head(form)
    if h == 'define' and len(form) >= 3 and isinstance(form[1], list):
        sig = form[1]
        name = sig[0]
        params = sig[1:]
        body0 = hoist_locals(form[2:])
        if name == 'u0076' or (
                len(params) == 3
                and contains(body0, {'set-word!', 'w+', 'wshl', 'wbytes'})):
            use('mw')
            use('ret')
            # The rewritten body uses row/col/code; keep the caller's
            # parameter spelling if a host rename changed it.
            body = U0076[3]
            if params != ['row', 'col', 'code']:
                sub = dict(zip(['row', 'col', 'code'], params))
                def rename(x):
                    if isinstance(x, str):
                        return sub.get(x, x)
                    if isinstance(x, list):
                        return [rename(y) for y in x]
                    return x
                body = rename(body)
            return ['defun', name, params, body]
        body = [lower(x, {}) for x in body0]
        b = body[0] if len(body) == 1 else ['begin'] + body
        if name == 'u0013':
            b = special_u0013(b)
        return ['defun', name, params, b]
    if h == 'define-abs' and len(form) == 3:
        return ['define', form[1], form[2]]
    if h == 'define-abs-word' and len(form) == 3:
        return ['define', form[1], form[2]]
    if h == 'define' and len(form) == 3:
        return ['define', form[1], lower(form[2], {})]
    return lower(form, {})


def helper_defs():
    d = []
    if U.get('divu'):
        d.append(['defun', 'divu', ['a', 'b'],
                  ['begin', ['set!', 'dq', 0],
                   ['while', ['not', ['<', 'a', 'b']],
                    ['set!', 'a', ['-', 'a', 'b']],
                    ['set!', 'dq', ['1+', 'dq']]], 'dq']])
    if U.get('modu'):
        d.append(['defun', 'modu', ['a', 'b'],
                  ['begin', ['while', ['not', ['<', 'a', 'b']],
                             ['set!', 'a', ['-', 'a', 'b']]], 'a']])
    if U.get('mulu'):
        d.append(['defun', 'mulu', ['a', 'b'],
                  ['begin', ['set!', 'dm', 0],
                   ['while', ['>', 'b', 0],
                    ['set!', 'dm', ['+', 'dm', 'a']],
                    ['set!', 'b', ['-', 'b', 1]]], 'dm']])
    if U.get('eif'):
        d.append(['defun', 'eif', ['si', 'sj', 'by'], ['if', 'si', 'sj', 'by']])
    return d


def wrap_lines(text, width=200):
    out = []
    for line in text.splitlines():
        if len(line) <= width:
            out.append(line)
            continue
        cur = ''
        for w in line.split(' '):
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= width:
                cur += ' ' + w
            else:
                out.append(cur)
                cur = w
        if cur:
            out.append(cur)
    return out


_h = 0


def hname(tag):
    global _h
    _h += 1
    return 'h%d' % _h


def special_u0013(body):
    if head(body) != 'begin':
        body = ['begin', body]
    stmts = body[1:]

    def repl(x):
        if not isinstance(x, list) or not x:
            return x
        if head(x) == 'ret':
            return ['set!', 'u13stop', 1]
        return [repl(y) for y in x]

    stmts = [repl(x) for x in stmts]

    def guard_while(x):
        if not isinstance(x, list) or not x:
            return x
        h = head(x)
        if h == 'while':
            cond = guard_while(x[1])
            b = x[2] if len(x) > 2 else 0
            if head(b) == 'begin':
                gs = [['if', ['=', 'u13stop', 0], guard_while(y)] for y in b[1:]]
                b = ['begin'] + gs
            else:
                b = ['if', ['=', 'u13stop', 0], guard_while(b)]
            return ['while', ['and', cond, ['=', 'u13stop', 0]], b]
        return [guard_while(y) for y in x]

    stmts = [guard_while(x) for x in stmts]
    return ['begin', ['set!', 'u13stop', 0]] + stmts


def deep_split_def(form, limit=240, code_limit=800):
    if head(form) != 'defun':
        return [form]
    name, params, body = form[1], form[2], form[3]

    def split_expr(x, tag):
        if toks(x) <= limit and est_code(x) <= code_limit:
            return x, []
        if not isinstance(x, list) or not x:
            return x, []
        h = head(x)
        if h == 'begin':
            # split large statements first
            stmts = []
            helpers = []
            for st in x[1:]:
                nx, hh = split_expr(st, tag)
                stmts.append(nx)
                helpers.extend(hh)
            # partition into helper-call chunks if still too big
            if toks(['begin'] + stmts) > limit or est_code(['begin'] + stmts) > code_limit:
                chunks = []
                cur = []
                for st in stmts:
                    cand = ['defun', tag, params, ['begin'] + cur + [st]]
                    if cur and (toks(cand) > limit or est_code(cand) > code_limit):
                        chunks.append(cur)
                        cur = [st]
                    else:
                        cur.append(st)
                if cur:
                    chunks.append(cur)
                stmts = chunks[0] if chunks else []
                for ch in chunks[1:]:
                    if len(ch) == 1 and toks(ch[0]) <= limit and est_code(ch[0]) <= code_limit:
                        stmts.append(ch[0])
                        continue
                    hn = hname(tag)
                    hb, hh = split_expr(['begin'] + ch, hn)
                    helpers.append(['defun', hn, params, hb])
                    helpers.extend(hh)
                    stmts.append([hn] + params)
            return ['begin'] + stmts, helpers
        if h == 'if':
            cond, h1 = split_expr(x[1], tag)
            then, h2 = split_expr(x[2] if len(x) > 2 else 0, tag)
            els = x[3] if len(x) > 3 else None
            h3 = []
            if els is not None:
                els, h3 = split_expr(els, tag)
            out = ['if', cond, then] + ([els] if els is not None else [])
            helpers = h1 + h2 + h3
            if toks(out) > limit or est_code(out) > code_limit:
                # wrap the biggest branch in a helper call
                if els is not None and toks(els) > 10:
                    hn = hname(tag)
                    hb, hh = split_expr(els, hn)
                    helpers.append(['defun', hn, params, hb])
                    helpers.extend(hh)
                    out = ['if', cond, then, [hn] + params]
                elif toks(then) > 10:
                    hn = hname(tag)
                    hb, hh = split_expr(then, hn)
                    helpers.append(['defun', hn, params, hb])
                    helpers.extend(hh)
                    out = ['if', cond, [hn] + params] + ([els] if els is not None else [])
                elif toks(cond) > 10:
                    hn = hname(tag)
                    hb, hh = split_expr(cond, hn)
                    helpers.append(['defun', hn, params, hb])
                    helpers.extend(hh)
                    out = ['if', [hn] + params, then] + ([els] if els is not None else [])
            return out, helpers
        if h == 'while':
            cond, h1 = split_expr(x[1], tag)
            body = x[2:]
            if len(body) > 1:
                b = ['begin'] + body
            else:
                b = body[0] if body else 0
            nb, h2 = split_expr(b, tag)
            return ['while', cond, nb], h1 + h2
        # generic
        out = []
        helpers = []
        for y in x:
            ny, hh = split_expr(y, tag)
            out.append(ny)
            helpers.extend(hh)
        return out, helpers

    # first: statement split of a begin body
    nbody, helpers = split_expr(body, name)
    defs = [['defun', name, params, nbody]] + helpers
    # recursively enforce the limit on helpers
    out = []
    for d in defs:
        if d[1] == name or (toks(d) <= limit and est_code(d) <= code_limit):
            out.append(d)
        else:
            out.extend(deep_split_def(d, limit))
    return out

_expr_if_left = []


def fix_expr_ifs(form):
    def stmt(x):
        if not isinstance(x, list) or not x:
            return x
        h = head(x)
        if h == 'begin':
            return ['begin'] + [stmt(y) for y in x[1:]]
        if h == 'if':
            return ['if', expr(x[1]), stmt(x[2] if len(x) > 2 else 0)] + (
                [stmt(x[3])] if len(x) > 3 else [])
        if h == 'while':
            body = x[2:]
            nb = stmt(body[0]) if len(body) == 1 else ['begin'] + [stmt(y) for y in body]
            return ['while', expr(x[1]), nb]
        if h == 'set!':
            return ['set!', x[1], expr(x[2])]
        if h in ('mw', 'ret'):
            return [h] + [expr(y) for y in x[1:]]
        if h == 'rt':
            return ['rt', x[1]] + [expr(y) for y in x[2:]]
        if h == 'define':
            return ['define', x[1]] + ([expr(x[2])] if len(x) > 2 else [])
        if h == 'defun':
            return ['defun', x[1], x[2], stmt(x[3])]
        return expr(x)

    def expr(x):
        if not isinstance(x, list) or not x:
            return x
        h = head(x)
        if h == 'if':
            c = expr(x[1]); a = expr(x[2] if len(x) > 2 else 0)
            b = expr(x[3]) if len(x) > 3 else None
            if a == 1 and b == 0:
                return c
            if a == 0 and b == 1:
                return ['not', c]
            if b == 0 and isinstance(a, int) and a > 1:
                use('mulu')
                return ['mulu', a, c]
            if (isinstance(c, list) and head(c) == '>' and isinstance(c[2], int)
                    and a == c[2] and b == c[1]):
                use('mulu')
                return ['-', c[1], ['mulu', ['-', c[1], c[2]], c]]
            use('eif')
            return ['eif', c, a, b]
        return [expr(y) for y in x]

    return stmt(form)

def main():
    inp = sys.argv[1] if len(sys.argv) > 1 else 'selfhost/tetris-native.scm'
    out = sys.argv[2] if len(sys.argv) > 2 else 'atari/tests/tmp/tetris/IN.S0'
    raw = parse(open(inp).read())
    absmap = {}
    lowered = [lower_toplevel(f, absmap) for f in raw]
    lowered = [fix_expr_ifs(f) for f in lowered if f is not None]

    defs = []
    main_forms = []
    for f in lowered:
        (defs if head(f) == 'defun' else main_forms).append(f)
    defs.extend(helper_defs())
    defs.extend(NAMED_LETS)
    # row tables must initialize before u0076 runs
    main_forms[0:0] = row_tables()
    final = []
    for f in defs:
        final.extend(deep_split_def(f))
    final.extend(main_forms)
    text = '\n'.join(sexp(f) for f in final)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w').write('\n'.join(wrap_lines(text)) + '\n')

    syms = set()
    big = []
    for f in final:
        for x in re.findall(r'[^\s()]+', sexp(f)):
            if not re.fullmatch(r'-?\d+', x) and x not in K0_KW:
                syms.add(x)
        if toks(f) > 480:
            big.append((toks(f), head(f), f[1] if len(f) > 1 else ''))
    print(f'lower-to-s0: {len(final)} forms, {len(syms)} symbols, '
          f'{len(big)} forms >480 tokens')
    for t, h, n in sorted(big, reverse=True)[:10]:
        print(f'  big: {t} tokens {h} {n}')
    print('helpers used:', sorted(U))


if __name__ == '__main__':
    main()
