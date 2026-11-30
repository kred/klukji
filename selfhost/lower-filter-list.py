#!/usr/bin/env python3
"""Lower filter-list from atari/compiler.scm with a closure predicate.

`(pred x)` becomes `(funcall1 pred x)`; the recursive call becomes fl-pass.
The predicate is a native closure value, not a lifted helper.

Usage: lower-filter-list.py OUTPUT.scm
"""
import importlib.util
import os
import sys

SELF = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "lower_expand_cond", os.path.join(SELF, "lower-expand-cond.py"))
lec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lec)


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    outpath = sys.argv[1]
    text = open(lec.SOURCE).read()
    form = lec.parse(lec.li.extract(text, 'filter-list'))[0]
    assert form[0] == 'define'
    assert form[1] == ['filter-list', 'pred', 'lst']
    body = form[2]
    assert body[0] == 'cond' and len(body) == 4
    # The source shape is checked so a compiler.scm edit cannot silently
    # change the meaning of the native copy.
    assert body[1][0] == ['null?', 'lst']
    assert body[2][0] == ['pred', ['car', 'lst']]
    assert body[2][1][0] == 'cons'
    assert body[3][0] == 'else'
    lines = [
        '(define-word (fl-pass pred lst)',
        '  (if (neq? (wlow (call-word ast-null? lst)) 0) (return-word 0))',
        '  (if (neq? (wlow (call-word funcall1 pred (car lst))) 0)',
        '      (return-word (cons (car lst) (call-word fl-pass pred (cdr lst))))',
        '      (return-word (call-word fl-pass pred (cdr lst)))))',
    ]
    open(outpath, 'w').write('\n'.join(lines) + '\n')
    print('lowered filter-list from atari/compiler.scm')
    return 0


if __name__ == '__main__':
    sys.exit(main())
