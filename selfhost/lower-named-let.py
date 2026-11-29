#!/usr/bin/env python3
"""Lower the compiler's named-let helper fixup-position-map.

The local recursive `let loop` becomes a native loop with word globals.  This
is closure elimination for the named-let form used throughout
atari/compiler.scm.  Usage: lower-named-let.py OUTPUT.scm
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "atari", "compiler.scm")
spec = importlib.util.spec_from_file_location(
    "lower_invert", os.path.join(os.path.dirname(__file__), "lower-invert.py"))
li = importlib.util.module_from_spec(spec)
spec.loader.exec_module(li)


def word_nonzero(x):
    return f'(or (neq? (wlow {x}) 0) (neq? (whigh {x}) 0))'


def emit(form, env):
    if isinstance(form, int):
        return str(form)
    if isinstance(form, str):
        return env.get(form, form)
    if not form:
        return '0'
    op = form[0]
    if op == 'quote':
        return str(form[1]) if isinstance(form[1], int) else '0'
    if op in ('car', 'cdr', 'cons', 'w+', 'w-', 'wbytes'):
        return '(' + op + ' ' + ' '.join(emit(x, env) for x in form[1:]) + ')'
    if op == 'null?':
        x = emit(form[1], env)
        return f'(and (zero? (wlow {x})) (zero? (whigh {x})))'
    return '(' + op + ' ' + ' '.join(emit(x, env) for x in form[1:]) + ')'


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    outpath = sys.argv[1]
    text = li.extract(open(SOURCE).read(), 'fixup-position-map')
    text = text.replace("'()", '0')
    form = li.parse(text)[0]
    assert form[0] == 'define'
    name, param = form[1][0], form[1][1]
    let = form[2]
    assert let[0] == 'let'
    loop = let[1]
    bindings = let[2]
    body = let[3]
    assert body[0] == 'if'
    cond = body[1]
    assert cond == ['null?', bindings[0][0]]
    base = body[2]
    recur = body[3]
    assert recur[0] == loop
    env = {var: 'nl-' + var for var, _ in bindings}
    init_env = {param: param}
    args = recur[1:]

    lines = ['(define-abs-word nl-result 0)', '(define-abs-word nl-fixups 0)']
    for var, _ in bindings:
        lines.append(f'(define-abs-word nl-{var} 0)')
    for i in range(len(bindings)):
        lines.append(f'(define-abs-word nl-t{i} 0)')
    lines.append(f'(define-abs-word ({name} {param})')
    for var, init in bindings:
        lines.append(f'  (set-word! nl-{var} {emit(init, init_env)})')
    lines.append('  (label NL)')
    first = 'nl-' + bindings[0][0]
    lines.append('  (if ' + word_nonzero(first))
    lines.append('      (begin')
    for i, arg in enumerate(args):
        lines.append(f'        (set-word! nl-t{i} {emit(arg, env)})')
    for i, (var, _) in enumerate(bindings):
        lines.append(f'        (set-word! nl-{var} nl-t{i})')
    lines.append('        (goto NL))')
    lines.append(f'      (return-word {emit(base, env)})))')

    lines.append('(set-word! nl-fixups (cons (cons (wbytes 1 0) (wbytes 0 0)) '
                 '(cons (cons (wbytes 2 0) (wbytes 5 0)) 0)))')
    lines.append('(set-word! nl-result (call-word fixup-position-map nl-fixups))')
    lines.append('(poke 1536 (wlow (car (car nl-result))))')
    lines.append('(poke 1537 (wlow (cdr (car nl-result))))')
    lines.append('(poke 1538 (wlow (car (car (cdr nl-result)))))')
    lines.append('(poke 1539 (wlow (cdr (car (cdr nl-result)))))')
    lines.append('(label DONE) (goto DONE)')
    open(outpath, 'w').write('\n'.join(lines) + '\n')
    print('lowered fixup-position-map named let')
    return 0


if __name__ == '__main__':
    sys.exit(main())
