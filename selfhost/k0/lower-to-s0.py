#!/usr/bin/env python3
"""Lower the host-expanded native Tetris source toward K0's S0 subset.

Input is the old pipeline's ``selfhost/tetris-native.scm`` (already
macro-expanded and typed).  This pass performs the mechanical source
rewrites that do not need new K0 primitives:

  * define shorthand + multi-form bodies -> defun + begin
  * call -> direct call
  * when/unless/cond -> if
  * let/let* -> alpha-renamed globals + set!
  * zero?/<=/>=/eq? -> existing comparisons
  * literal peek -> (abyte n 0)
  * label -> dropped
  * large definitions split into parameter-passing helper definitions

Forms that still need K0 support (define-abs, band, mem-write, return,
return-t, word ops, ...) are preserved and reported.

Usage: lower-to-s0.py [INPUT] [OUTPUT]
"""
import re
import sys

K0 = r"""
define define-abs define-abs-word defun call if while begin when unless cond
else let let* set! poke peek aset! abyte mem-write return return-t label
band bor bxor shl shr + - 1+ 1- * quotient modulo zero? <= >= eq? = < > and
or not
""".split()
K0 = set(K0)

BUILTINS = set("""
define define-word define-abs define-abs-word let let-word if cond else while
begin when unless and or return return-word return-t set! set-word! poke peek
aset! abyte mem-read mem-write screen! screen-page! call call-word jsr ldx ldy
stx sty label goto lambda funcall quote quasiquote unquote unquote-splicing
+ - * / quotient modulo remainder mod band bor bxor = < > <= >= neq? zero? not
even? odd? 1+ 1- w+ w- w* w/ wmod wband wbor wxor wshl wshr wbytes wlow whigh
w= w< w> w<= w>= w<> bank! #t #f
""".split())

fresh = 0


def newsym(prefix="v"):
    global fresh
    fresh += 1
    return "%s%d" % (prefix, fresh)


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
        raise SystemExit('parse error: unbalanced input')
    return stack[0]


def sym(x):
    return isinstance(x, str) and not x.isdigit()


def head(x):
    return x[0] if isinstance(x, list) and x and sym(x[0]) else None


def contains(form, names):
    if isinstance(form, list):
        if form and sym(form[0]) and form[0] in names:
            return True
        return any(contains(x, names) for x in form)
    return False


def lower(form, env):
    if not isinstance(form, list) or not form:
        return form
    h = head(form)
    if h == 'quote':
        return form
    if h == 'call':
        return [lower(x, env) for x in form[1:]]
    if h == 'when':
        return ['if', lower(form[1], env),
                ['begin'] + [lower(x, env) for x in form[2:]]]
    if h == 'unless':
        return ['if', ['not', lower(form[1], env)],
                ['begin'] + [lower(x, env) for x in form[2:]]]
    if h == 'cond':
        return lower_cond(form[1:], env)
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
    if h == 'peek' and isinstance(form[1], int):
        return ['abyte', form[1], 0]
    if h == 'label':
        return ['begin', 0]
    return [lower(x, env) for x in form]


def lower_cond(clauses, env):
    if not clauses:
        return ['begin', 0]
    c = clauses[0]
    if not isinstance(c, list) or not c:
        raise SystemExit('bad cond clause')
    if c[0] == 'else':
        return ['begin'] + [lower(x, env) for x in c[1:]]
    test = lower(c[0], env)
    body = ['begin'] + [lower(x, env) for x in c[1:]] if len(c) > 1 else 0
    return ['if', test, body, lower_cond(clauses[1:], env)]


def assign_pairs(pairs, body, env):
    # simultaneous bindings: evaluate all RHS before assigning the names
    tmps = []
    pre = []
    for name, val in pairs:
        t = newsym('lt')
        tmps.append((name, t))
        pre.append(['set!', t, lower(val, env)])
    post = [['set!', n, t] for n, t in tmps]
    body = [lower(x, dict(env, **{})) for x in body]
    return ['begin'] + pre + post + body


def lower_let(form, env):
    pairs = form[1]
    body = form[2:]
    if len(form) == 3 and isinstance(form[1], str) and not isinstance(pairs, list):
        raise SystemExit('named let not expected in native input')
    if form[0] == 'let*':
        pre = []
        cur = dict(env)
        for name, val in pairs:
            v = newsym('lv')
            cur[name] = v
            pre.append(['set!', v, lower(val, cur)])
        return ['begin'] + pre + [lower(x, cur) for x in body]
    # let: simultaneous
    tmps = []
    pre = []
    cur = dict(env)
    for name, val in pairs:
        t = newsym('lt')
        tmps.append((name, t))
        pre.append(['set!', t, lower(val, env)])
    post = []
    for name, t in tmps:
        v = newsym('lv')
        cur[name] = v
        post.append(['set!', v, t])
    return ['begin'] + pre + post + [lower(x, cur) for x in body]


def lower_toplevel(form):
    h = head(form)
    if h == 'define' and len(form) >= 3 and isinstance(form[1], list):
        sig = form[1]
        name = sig[0]
        params = sig[1:]
        body = [lower(x, {}) for x in form[2:]]
        if len(body) == 1:
            b = body[0]
        else:
            b = ['begin'] + body
        return ['defun', name, params, b]
    if h == 'define' and len(form) == 3:
        return ['define', form[1], lower(form[2], {})]
    if h == 'define-abs' and len(form) == 3:
        return form
    if h == 'define-abs-word':
        return form
    return lower(form, {})


def toks(form):
    return len(re.findall(r'\(|\)|[^\s()]+', sexp(form)))


def sexp(x):
    if isinstance(x, list):
        return '(' + ' '.join(sexp(y) for y in x) + ')'
    return str(x)


def split_def(form):
    """Split a no-return defun body into <=150-token helper defuns."""
    if head(form) != 'defun' or toks(form) <= 150:
        return [form]
    name, params, body = form[1], form[2], form[3]
    stmts = body[1:] if head(body) == 'begin' else [body]
    if contains(stmts, {'return', 'return-t'}):
        return [form]
    parts = []
    cur = []
    for s in stmts:
        trial = ['defun', name + 'p%d' % (len(parts) + 1), params,
                 ['begin'] + cur + [s]]
        if cur and toks(trial) > 150:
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
    main = ['defun', name, params, ['begin'] + calls]
    return [main] + defs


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


def main():
    inp = sys.argv[1] if len(sys.argv) > 1 else 'selfhost/tetris-native.scm'
    out = sys.argv[2] if len(sys.argv) > 2 else 'atari/tests/tmp/tetris/IN.S0'
    forms = [lower_toplevel(f) for f in parse(open(inp).read())]
    lowered = []
    for f in forms:
        lowered.extend(split_def(f))
    text = '\n'.join(sexp(f) for f in lowered)
    import os
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w').write('\n'.join(wrap_lines(text)) + '\n')

    # report
    from collections import Counter
    hc = Counter()
    for f in lowered:
        h = head(f)
        if h:
            hc[h] += 1
    syms = set()
    for f in lowered:
        for x in re.findall(r'[^\s()]+', sexp(f)):
            if not re.fullmatch(r'-?\d+', x) and x not in BUILTINS:
                syms.add(x)
    big = [(toks(f), head(f), f[1] if len(f) > 1 else '')
           for f in lowered if toks(f) > 150]
    print(f'lower-to-s0: {len(lowered)} forms, {len(syms)} symbols, '
          f'{sum(1 for f in lowered if toks(f) > 150)} forms >150 tokens')
    print('heads:', dict(hc))
    for t, h, n in sorted(big, reverse=True)[:10]:
        print(f'  big: {t} tokens {h} {n}')
    unsupported = Counter()
    for f in lowered:
        for x in re.findall(r'\(([^\s()]+)', sexp(f)):
            if x in ('define-abs', 'define-abs-word', 'band', 'bor', 'bxor',
                     'shl', 'shr', 'mem-write', 'return', 'return-t',
                     'w+', 'wshl', 'wbytes', 'wlow', 'whigh', 'set-word!'):
                unsupported[x] += 1
    print('needs K0 support:', dict(unsupported))


if __name__ == '__main__':
    main()
