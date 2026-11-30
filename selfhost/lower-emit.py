#!/usr/bin/env python3
"""Lower emit!, emit2!, and here from atari/compiler.scm.

The byte buffer and the platform bitwise/sign-extraction operations become
native words.  The extracted bodies keep the compiler's cons-update and
high/low-byte decomposition.

Usage: lower-emit.py OUTPUT.scm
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
    emit = lec.parse(lec.li.extract(text, 'emit!'))[0]
    emit2 = lec.parse(lec.li.extract(text, 'emit2!'))[0]
    start = text.index('(define (here)')
    depth = 0
    for i in range(start, len(text)):
        if text[i] == '(':
            depth += 1
        elif text[i] == ')':
            depth -= 1
            if depth == 0:
                here_text = text[start:i + 1]
                break
    here = lec.parse(here_text)[0]
    assert emit[0] == 'define' and emit2[0] == 'define' and here[0] == 'define'
    # emit!: check-byte! is dropped because the native parameter is a byte.
    assert emit[2][0] == 'check-byte!'
    set_code = emit[3]
    set_len = emit[4]
    assert set_code[0] == 'set!' and set_code[1] == 'code'
    assert set_len[0] == 'set!' and set_len[1] == 'code-len'
    # emit2!: check-word! is dropped; the two emit calls split value.
    assert emit2[2][0] == 'check-word!'
    low = emit2[3]
    high = emit2[4]
    assert low[0] == 'emit!' and high[0] == 'emit!'
    # here returns code-len.
    assert here[1][0] == 'here' and here[2] == 'code-len'
    lines = [
        '(define-abs-word ce-code 0)',
        '(define-abs-word ce-len 0)',
        '(define-abs (ce-emit byte)',
        '  (set-word! ce-code (cons (wbytes byte 0) ce-code))',
        '  (set-word! ce-len (w+ ce-len 1))',
        '  (return 0))',
        '(define-word (ce-emit2 value)',
        '  (call ce-emit (wlow (call-word pf-and value (wbytes 255 0))))',
        '  (call ce-emit (wlow (call-word pf-shift value (wbytes 248 0))))',
        '  (return-word 0))',
        '(define-word (ce-here)',
        '  (return-word ce-len))',
    ]
    open(outpath, 'w').write('\n'.join(lines) + '\n')
    print('lowered emit!, emit2!, and here from atari/compiler.scm')
    return 0


if __name__ == '__main__':
    sys.exit(main())
