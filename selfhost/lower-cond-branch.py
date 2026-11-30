#!/usr/bin/env python3
"""Lower conditional-branch? from atari/compiler.scm.

The quoted opcode list becomes a runtime list of stable symbol ids; `memv`
compares the ids.  Usage: lower-cond-branch.py OUTPUT.scm MAP.txt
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


def list_expr(ids):
    out = '0'
    for ident in reversed(ids):
        out = f'(cons {ident} {out})'
    return out


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    outpath, mappath = sys.argv[1:]
    text = li.extract(open(SOURCE).read(), 'conditional-branch?')
    form = li.parse(text)[0]
    assert form[0] == 'define'
    body = form[2]
    assert body[0] == 'memv'
    quoted = body[2]
    assert quoted[0] == 'quote' and isinstance(quoted[1], list)
    names = quoted[1]
    ids = {name: i + 1 for i, name in enumerate(names)}
    lines = [
        '(define-abs-word cb-hit 0)',
        '(define-abs-word cb-list 0)',
        '(define-abs (conditional-branch? op)',
        '  (set-word! cb-hit (call-word memv (wbytes op 0) cb-list))',
        '  (if (or (neq? (wlow cb-hit) 0) (neq? (whigh cb-hit) 0))',
        '      (return 1)',
        '      (return 0)))',
        f'(set-word! cb-list {list_expr([ids[n] for n in names])})',
    ]
    for op in range(0, len(names) + 2):
        lines.append(f'(poke {1536 + op} (call conditional-branch? {op}))')
    lines.append('(label DONE) (goto DONE)')
    open(outpath, 'w').write('\n'.join(lines) + '\n')
    with open(mappath, 'w') as f:
        for name in names:
            f.write(f'{name} {ids[name]}\n')
    print('lowered conditional-branch?:', ', '.join(f'{n}={ids[n]}' for n in names))
    return 0


if __name__ == '__main__':
    sys.exit(main())
