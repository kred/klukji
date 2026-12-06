#!/usr/bin/env python3
"""Lower a small define-word/return-word surface into K0 S0.

Word values are explicit low/high byte pairs.  Word functions take two
byte arguments per word and return the low byte in A with the high byte
in global `wrh`.
"""
import re
import sys

TOKEN = re.compile(r"\(|\)|[^\s()]+")


def parse(text):
    stack = [[]]
    for t in TOKEN.findall(text):
        if t == '(':
            stack.append([])
        elif t == ')':
            x = stack.pop()
            stack[-1].append(x)
        else:
            stack[-1].append(int(t) if re.fullmatch(r"-?\d+", t) else t)
    return stack[0]


def head(x):
    return x[0] if isinstance(x, list) and x else None


def split_const(n):
    return n & 0xFF, (n >> 8) & 0xFF


class WordLower:
    def __init__(self):
        self.sigs = {}
        self.tmp = 0

    def word_expr(self, x):
        """Return (lo-expr, hi-expr, statements) for a word expression."""
        if isinstance(x, int):
            lo, hi = split_const(x)
            return lo, hi, []
        if isinstance(x, str):
            return x + '-l', x + '-h', []
        if head(x) == 'w+':
            al, ah, sa = self.word_expr(x[1])
            bl, bh, sb = self.word_expr(x[2])
            t = self.tmp
            self.tmp += 1
            lo = f't{t}-l'
            hi = f't{t}-h'
            st = sa + sb + [
                ['set!', lo, ['+', al, bl]],
                ['set!', hi, ['+', ah, bh]],
                ['if', ['<', lo, al], ['set!', hi, ['1+', hi]]],
            ]
            return lo, hi, st
        raise SystemExit(f"word-lower: unsupported word expression {x}")

    def word_call(self, x):
        name = x[0]
        sig = self.sigs.get(name)
        if not sig:
            raise SystemExit(f"word-lower: unknown word procedure {name}")
        st = []
        for arg, wname in zip(x[1:], sig):
            lo, hi, s = self.word_expr(arg)
            st += s
            st.append(['set!', wname + '-l', lo])
            st.append(['set!', wname + '-h', hi])
        return ['call-word', name] + [wname + '-l' for wname in sig] + \
               [wname + '-h' for wname in sig], st


def main():
    forms = parse(open(sys.argv[1]).read())
    wl = WordLower()
    out = []
    for f in forms:
        if head(f) == 'define-word':
            sig = f[1]
            name = sig[0]
            params = sig[1:]
            wl.sigs[name] = params
            out.append(['define-word-pending', f])
        else:
            out.append(f)

    def render(x):
        if isinstance(x, list):
            return '(' + ' '.join(render(y) for y in x) + ')'
        return str(x)

    for f in out:
        if head(f) == 'define-word-pending':
            sig = f[1][1]
            name = sig[0]
            params = sig[1:]
            body = f[1][2]
            st = []
            if head(body) == 'return-word':
                lo, hi, s = wl.word_expr(body[1])
                st = s + [['set!', 'wrh', hi], lo]
            else:
                lo, hi, s = wl.word_expr(body)
                st = s + [['set!', 'wrh', hi], lo]
            byte_params = []
            for p in params:
                byte_params += [p + '-l', p + '-h']
            print(render(['defun', name, byte_params, ['begin'] + st]))
        else:
            print(render(f))


if __name__ == '__main__':
    main()
