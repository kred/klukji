#!/usr/bin/env python3
"""Lower define-word / let-word / return-word into K0 S0.

Word values are explicit low/high byte pairs.  Word functions take two
byte arguments per word and return low in A, high in global `wrh`.
Word locals are fresh global low/high pairs.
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
        self.tmp = 0
        self.local = 0

    def word_expr(self, x, env):
        if isinstance(x, int):
            lo, hi = split_const(x)
            return lo, hi, []
        if isinstance(x, str):
            if x in env:
                return env[x][0], env[x][1], []
            return x + '-l', x + '-h', []
        if head(x) == 'w+':
            al, ah, sa = self.word_expr(x[1], env)
            bl, bh, sb = self.word_expr(x[2], env)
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

    def lower_body(self, forms, env):
        st = []
        for form in forms:
            if head(form) == 'let-word':
                bindings = form[1]
                env2 = dict(env)
                for b in bindings:
                    lo, hi, s = self.word_expr(b[1], env2)
                    n = self.local
                    self.local += 1
                    nl, nh = f'v{n}-l', f'v{n}-h'
                    st += s
                    st.append(['set!', nl, lo])
                    st.append(['set!', nh, hi])
                    env2[b[0]] = (nl, nh)
                st += self.lower_body(form[2:], env2)
            elif head(form) == 'return-word':
                lo, hi, s = self.word_expr(form[1], env)
                st += s
                st.append(['set!', 'wrh', hi])
                st.append(lo)
                return st
            else:
                lo, hi, s = self.word_expr(form, env)
                st += s
                st.append(['set!', 'wrh', hi])
                st.append(lo)
                return st
        return st


def render(x):
    if isinstance(x, list):
        return '(' + ' '.join(render(y) for y in x) + ')'
    return str(x)


def print_form(x):
    line = render(x)
    if len(line) <= 200:
        print(line)
        return
    if not isinstance(x, list) or not x:
        print(line)
        return
    print('(' + render(x[0]))
    for y in x[1:]:
        print_form(y)
    print(')')


def main():
    forms = parse(open(sys.argv[1]).read())
    wl = WordLower()
    for f in forms:
        if head(f) == 'define-word':
            sig = f[1]
            name = sig[0]
            params = sig[1:]
            env = {}
            byte_params = []
            for p in params:
                env[p] = (p + '-l', p + '-h')
                byte_params += [p + '-l', p + '-h']
            st = wl.lower_body(f[2:], env)
            print_form(['defun', name, byte_params, ['begin'] + st])
        else:
            print_form(f)


if __name__ == '__main__':
    main()
