#!/usr/bin/env python3
"""Turn the host-expanded hw-lib + Tetris source into a bcomp-compatible file.

The Atari bootstrap compiler has an eight-character name table, no macro
expander, no strings, and no `screen!` special form.  This script performs the
source-level lowering that the host compiler normally does implicitly:

  * hoist procedure-local `define`s to static globals,
  * lower `screen!` / `screen-page!` / `even?` to ordinary forms,
  * replace `(return (call ...))` by `(return-t ...)` so game state loops
    compile to jumps instead of growing the 6502 stack,
  * drop unreachable procedures,
  * rename long or colliding identifiers to unique eight-character names,
  * emit a minified token stream.
"""
import re
import sys

BUILTINS = {
    'define', 'define-word', 'define-abs', 'define-abs-word', 'let', 'let-word',
    'if', 'cond', 'else', 'while', 'begin', 'when', 'unless', 'and', 'or',
    'return', 'return-word', 'return-t', 'set!', 'set-word!', 'poke', 'peek',
    'aset!', 'abyte', 'mem-read', 'mem-write', 'screen!', 'screen-page!',
    'call', 'call-word', 'jsr', 'ldx', 'ldy', 'stx', 'sty', 'label', 'goto',
    'lambda', 'funcall', 'quote', 'quasiquote', 'unquote', 'unquote-splicing',
    '+', '-', '*', '/', 'quotient', 'modulo', 'remainder', 'mod', 'band',
    'bor', 'bxor', '=', '<', '>', '<=', '>=', 'neq?', 'zero?', 'not', 'even?',
    'odd?', '1+', '1-', 'w+', 'w-', 'w*', 'w/', 'wmod', 'wband', 'wbor',
    'wxor', 'wshl', 'wshr', 'wbytes', 'wlow', 'whigh', 'w=', 'w<', 'w>',
    'w<=', 'w>=', 'w<>', 'bank!', 'screen-page!', '#t', '#f',
}


class Str(str):
    pass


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
        if c == '"':
            j = i + 1
            out = []
            while j < n:
                if text[j] == '\\':
                    out.append(text[j + 1])
                    j += 2
                elif text[j] == '"':
                    break
                else:
                    out.append(text[j])
                    j += 1
            yield Str(''.join(out))
            i = j + 1
            continue
        if c == '|':
            j = i + 1
            out = []
            while j < n and text[j] != '|':
                if text[j] == '\\':
                    out.append(text[j + 1])
                    j += 2
                else:
                    out.append(text[j])
                    j += 1
            yield ''.join(out)
            i = j + 1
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
        elif isinstance(tok, Str):
            stack[-1].append(tok)
        elif re.fullmatch(r'-?\d+', tok):
            stack[-1].append(int(tok))
        else:
            stack[-1].append(tok)
    if len(stack) != 1:
        raise SystemExit('parse error')
    return stack[0]


def is_sym(x):
    return isinstance(x, str) and not isinstance(x, Str)


def walk(form, fn):
    if isinstance(form, list):
        form = [walk(x, fn) for x in form]
    return fn(form)


def lower_screen(form):
    if not isinstance(form, list) or not form:
        return form
    if form[0] == 'screen!':
        _, row, col, value = form
        if isinstance(row, int) and isinstance(col, int):
            off = row * 40 + col
            if not (0 <= off < 960):
                return value
            page, low = divmod(off, 256)
            base = ['peek', 208]
            if page:
                base = ['+', base, page]
            return ['mem-write', base, low, value]
        return ['call', 'screen-at!', row, col, value]
    if form[0] == 'screen-page!':
        return ['begin', ['poke', 207, 0], ['poke', 208, form[1]]]
    if form[0] == 'even?':
        return ['=', ['band', form[1], 1], 0]
    if form[0] == 'odd?':
        return ['=', ['band', form[1], 1], 1]
    return [lower_screen(x) for x in form]


def collect_local_defines(form, out):
    if not isinstance(form, list) or not form:
        return
    if form[0] in ('define', 'define-word') and len(form) >= 3 and is_sym(form[1]):
        out.append((form[1], form[0] == 'define-word'))
    for x in form:
        collect_local_defines(x, out)


def replace_local_defines(form, top=False):
    if not isinstance(form, list) or not form:
        return form
    if not top and form[0] in ('define', 'define-word') and len(form) >= 3 and is_sym(form[1]):
        setter = 'set-word!' if form[0] == 'define-word' else 'set!'
        return [setter, form[1], replace_local_defines(form[2], True)]
    return [replace_local_defines(x, False) for x in form]


def calls_in(form, out):
    if isinstance(form, list) and form:
        if form[0] in ('call', 'call-word', 'return-t') and len(form) >= 2 and is_sym(form[1]):
            out.add(form[1])
        for x in form:
            calls_in(x, out)


def transform_returns(form):
    if not isinstance(form, list):
        return form
    if (len(form) >= 2 and form[0] == 'return'
            and isinstance(form[1], list) and form[1]
            and form[1][0] == 'call'):
        return ['return-t'] + [transform_returns(x) for x in form[1][1:]]
    return [transform_returns(x) for x in form]


def rename(forms):
    defined = set()
    for f in forms:
        if isinstance(f, list) and f and f[0] in ('define', 'define-word',
                                                  'define-abs', 'define-abs-word'):
            if isinstance(f[1], list) and f[1]:
                defined.add(f[1][0])
            elif is_sym(f[1]):
                defined.add(f[1])
    symbols = set()

    def collect(x):
        if isinstance(x, list):
            for y in x:
                collect(y)
        elif is_sym(x):
            symbols.add(x)

    collect(forms)
    user = {s for s in symbols if s not in BUILTINS and not s.startswith('#')}
    # Names that are already short and unique in their first eight characters
    # stay as they are; everything else gets a generated uNNNN name.
    groups = {}
    for s in user:
        groups.setdefault(s[:8], []).append(s)
    keep = set()
    for prefix, names in groups.items():
        if len(names) == 1 and len(names[0]) <= 8:
            keep.add(names[0])
    mapping = {}
    used = set(BUILTINS) | {s for s in symbols if len(s) <= 8}
    n = 0
    for s in sorted(user):
        if s in keep:
            continue
        while True:
            new = 'u%04d' % n
            n += 1
            if new not in used:
                used.add(new)
                break
        mapping[s] = new

    def apply(x):
        if isinstance(x, list):
            return [apply(y) for y in x]
        if is_sym(x) and x in mapping:
            return mapping[x]
        return x

    return [apply(f) for f in forms], mapping


def serialize(form):
    if isinstance(form, list):
        return '(' + ' '.join(serialize(x) for x in form) + ')'
    if isinstance(form, Str):
        raise SystemExit('string literal survived lowering: %r' % str(form))
    return str(form)


def main(src, dst):
    forms = parse(open(src).read())
    forms = [lower_screen(f) for f in forms]
    forms = [transform_returns(f) for f in forms]

    music_nops = {
        'init-music', 'music-play', 'music-stop', 'music-sfx!',
        'music-playing?', 'sfx-rotate', 'sfx-drop', 'sfx-clear',
    }
    for f in forms:
        if (isinstance(f, list) and len(f) >= 3 and f[0] == 'define'
                and isinstance(f[1], list) and f[1]
                and f[1][0] in music_nops):
            f[2:] = [['return', 0]]

    helper = ['define', ['screen-at!', 'row', 'col', 'code'],
              ['set-word!', 'wa',
               ['w+', ['w+', ['wshl', ['wbytes', 'row', 0], 5],
                       ['wshl', ['wbytes', 'row', 0], 3]],
                ['wbytes', 'col', 0]]],
              ['mem-write', ['+', ['peek', 208], ['whigh', 'wa']],
               ['wlow', 'wa'], 'code'],
              ['return', 0]]
    forms.append(helper)
    forms.append(['define-abs-word', 'wa', 0])

    # Reachability: keep all globals and executable top-level forms, and only
    # the procedures reachable from them.
    procs = {}
    globals_ = []
    roots = []
    for f in forms:
        if (isinstance(f, list) and f
                and f[0] in ('define', 'define-word', 'define-abs', 'define-abs-word')
                and len(f) >= 3 and isinstance(f[1], list)):
            procs[f[1][0]] = f
        elif (isinstance(f, list) and f
              and f[0] in ('define', 'define-word', 'define-abs', 'define-abs-word')):
            globals_.append(f)
        else:
            roots.append(f)
    reachable = set()
    todo = []
    for f in roots + globals_:
        seen = set()
        calls_in(f, seen)
        todo.extend(seen)
    while todo:
        name = todo.pop()
        if name in reachable or name not in procs:
            continue
        reachable.add(name)
        seen = set()
        calls_in(procs[name], seen)
        todo.extend(seen)

    # Hoist procedure-local defines, but only in procedures that survived
    # pruning.  Unique names avoid clashing with let bindings and parameters.
    hoisted = {}
    for name in sorted(reachable):
        f = procs[name]
        local = []
        for body_form in f[2:]:
            collect_local_defines(body_form, local)
        if not local:
            continue
        mapping = {}
        for lname, word in local:
            mapping[lname] = (lname, word)
            hoisted[lname] = hoisted.get(lname, False) or word
        def rename_local(form, top=False):
            if not isinstance(form, list) or not form:
                return form
            if (not top and form[0] in ('define', 'define-word')
                    and len(form) >= 3 and is_sym(form[1])
                    and form[1] in mapping):
                hname, word = mapping[form[1]]
                setter = 'set-word!' if word else 'set!'
                return [setter, hname, rename_local(form[2], True)]
            return [rename_local(x, False) for x in form]
        procs[name] = [f[0], f[1]] + [rename_local(x, True) for x in f[2:]]
    defined = set()
    for f in globals_:
        if len(f) >= 2 and is_sym(f[1]):
            defined.add(f[1])
    for lname in sorted(hoisted):
        if lname not in defined:
            globals_.append(['define-abs-word' if hoisted[lname] else 'define-abs',
                             lname, 0])

    # Convert top-level global definitions to static placements.  Procedure
    # definitions stay ordinary `define` forms.
    out = []
    for f in globals_:
        if (isinstance(f, list) and f and f[0] in ('define', 'define-word')
                and len(f) >= 2 and is_sym(f[1])):
            out.append(['define-abs-word' if f[0] == 'define-word' else 'define-abs']
                       + f[1:])
        else:
            out.append(f)
    globals_ = out
    roots = [['begin', ['poke', 207, 0], ['poke', 208, 128]]] + roots
    forms = globals_ + [procs[n] for n in procs if n in reachable] + roots

    forms, mapping = rename(forms)
    with open(dst + '.map', 'w') as f:
        for k, v in sorted(mapping.items()):
            f.write('%s %s\n' % (k, v))
    open(dst, 'w').write('\n'.join(serialize(f) for f in forms) + '\n')
    print('forms', len(forms), 'procs', len(procs), 'reachable', len(reachable),
          'renamed', len(mapping))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
