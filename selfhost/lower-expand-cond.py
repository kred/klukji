#!/usr/bin/env python3
"""Lower expand-cond from atari/compiler.scm to the bootstrap dialect.

The pass body is extracted from the real compiler.  Quoted symbols become
runtime-interned tagged symbols, quasiquote becomes cons construction, and the
tagged predicates map to the native runtime.  Let-bound variables become
word globals because the bootstrap dialect has byte-oriented lets.

Usage: lower-expand-cond.py OUTPUT.scm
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


PREFIXES = {"'": 'quote', '`': 'quasiquote', ',': 'unquote',
            ',@': 'unquote-splicing'}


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
        if c == ',' and i + 1 < n and text[i + 1] == '@':
            yield ',@'
            i += 2
            continue
        if c in "'`,":
            yield c
            i += 1
            continue
        j = i
        while j < n and not text[j].isspace() and text[j] not in "()'`,":
            j += 1
        yield text[i:j]
        i = j


def parse(text):
    tokens = list(tokenize(text))

    def read(i):
        tok = tokens[i]
        if tok in PREFIXES:
            form, i = read(i + 1)
            return [PREFIXES[tok], form], i
        if tok == '(':
            out = []
            i += 1
            while tokens[i] != ')':
                form, i = read(i)
                out.append(form)
            return out, i + 1
        if tok == ')':
            raise SystemExit('unexpected )')
        if tok.lstrip('-').isdigit():
            return int(tok), i + 1
        return tok, i + 1

    forms = []
    i = 0
    while i < len(tokens):
        form, i = read(i)
        forms.append(form)
    return forms


class Lowerer:
    def __init__(self):
        self.symbols = []
        self.symname = {}
        self.lets = []

    def intern(self, name):
        if name not in self.symname:
            self.symname[name] = 'ecs%d' % len(self.symbols)
            self.symbols.append(name)
        return self.symname[name]

    def collect(self, form):
        if not isinstance(form, list):
            return
        if form and form[0] == 'quote' and len(form) == 2 and isinstance(form[1], str):
            self.intern(form[1])
            return
        if form and form[0] == 'quasiquote':
            self.collect_qq(form[1])
            return
        for x in form:
            self.collect(x)

    def collect_qq(self, form):
        if isinstance(form, str):
            self.intern(form)
            return
        if not isinstance(form, list):
            return
        if form and form[0] == 'unquote':
            self.collect(form[1])
            return
        if form and form[0] == 'unquote-splicing':
            self.collect(form[1])
            return
        for x in form:
            self.collect_qq(x)

    def expr(self, form, env=None):
        if env is None:
            env = {}
        if isinstance(form, int):
            return str(form)
        if isinstance(form, str):
            return env.get(form, form)
        if not form:
            return '0'
        op = form[0]
        if op == 'quote':
            value = form[1]
            if isinstance(value, str):
                return self.symname[value]
            if isinstance(value, int):
                return str(value)
            raise SystemExit('unsupported quoted value: %r' % (value,))
        if op == 'quasiquote':
            return self.qq(form[1], env)
        if op == 'null?':
            return '(neq? (wlow (call-word ast-null? %s)) 0)' % self.expr(form[1], env)
        if op == 'pair?':
            return '(neq? (wlow (call-word ast-pair? %s)) 0)' % self.expr(form[1], env)
        if op == 'eq?':
            return '(neq? (wlow (call-word ast-eq? %s %s)) 0)' % (
                self.expr(form[1], env), self.expr(form[2], env))
        if op in ('car', 'cdr', 'cons'):
            return '(%s %s)' % (op, ' '.join(self.expr(x, env) for x in form[1:]))
        if op == 'expand-cond':
            return '(call-word ec-pass %s)' % self.expr(form[1], env)
        if op == 'and':
            out = self.expr(form[-1], env)
            for x in reversed(form[1:-1]):
                out = '(if %s %s 0)' % (self.expr(x, env), out)
            return out
        if op == 'or':
            out = self.expr(form[-1], env)
            for x in reversed(form[1:-1]):
                out = '(if %s 1 %s)' % (self.expr(x, env), out)
            return out
        if op in ('w=', 'w+', 'w-', 'wshl', 'wshr', 'wbytes'):
            return '(%s %s)' % (op, ' '.join(self.expr(x, env) for x in form[1:]))
        raise SystemExit('unsupported pass expression: %r' % (form,))

    def qq(self, form, env):
        if isinstance(form, int):
            return str(form)
        if isinstance(form, str):
            return self.symname[form]
        if not isinstance(form, list) or not form:
            return '0'
        if form[0] == 'unquote':
            return self.expr(form[1], env)
        if form[0] == 'unquote-splicing':
            return self.expr(form[1], env)
        items = list(form)
        tail = '0'
        if items and isinstance(items[-1], list) and items[-1] and \
                items[-1][0] == 'unquote-splicing':
            tail = self.expr(items[-1][1], env)
            items = items[:-1]
        out = tail
        for item in reversed(items):
            out = '(cons %s %s)' % (self.qq(item, env), out)
        return out

    def stmt(self, form, env):
        if isinstance(form, list) and form:
            op = form[0]
            if op == 'if':
                cond = self.expr(form[1], env)
                then = self.stmt(form[2], env)
                other = self.stmt(form[3], env) if len(form) > 3 else '0'
                return '(if %s (begin %s) (begin %s))' % (cond, then, other)
            if op == 'begin':
                return '(begin %s)' % ' '.join(self.stmt(x, env) for x in form[1:])
            if op in ('let', 'let*'):
                inner = dict(env)
                parts = []
                for binding in form[1]:
                    name = 'ecl%d' % len(self.lets)
                    self.lets.append(name)
                    init = self.expr(binding[1], inner if op == 'let*' else env)
                    inner[binding[0]] = name
                    parts.append('(set-word! %s %s)' % (name, init))
                body = '(begin %s)' % ' '.join(
                    self.stmt(x, inner) for x in form[2:])
                return '(begin %s %s)' % (' '.join(parts), body)
            if op == 'return-word':
                return '(return-word %s)' % self.expr(form[1], env)
        return '(return-word %s)' % self.expr(form, env)

    def lower(self, form):
        assert form[0] == 'define'
        name, param = form[1][0], form[1][1]
        assert name == 'expand-cond'
        self.collect(form[2])
        body = self.stmt(form[2], {})
        lines = []
        for sym in self.symbols:
            lines.append('(define-abs-word %s 0)' % self.symname[sym])
        lines.append('(define-abs-word ec-tmp 0)')
        lines.append('(define-abs (ec-init)')
        for sym in self.symbols:
            ident = self.symname[sym]
            lines.append('  (set-word! ec-tmp (call-word salloc %d))' % len(sym))
            for i, ch in enumerate(sym):
                lines.append('  (call-word sset ec-tmp %d %d)' % (i, ord(ch)))
            lines.append('  (set-word! %s (call-word mk-sym '
                         '(call-word string->symbol ec-tmp)))' % ident)
        lines.append('  (return 0))')
        lines.append('(define-word (ec-pass %s)' % param)
        lines.append('  ' + body + ')')
        decls = ['(define-abs-word %s 0)' % name for name in self.lets]
        return '\n'.join(decls + lines) + '\n'


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    outpath = sys.argv[1]
    text = li.extract(open(SOURCE).read(), 'expand-cond')
    form = parse(text)[0]
    open(outpath, 'w').write(Lowerer().lower(form))
    print('lowered expand-cond from atari/compiler.scm')
    return 0


if __name__ == '__main__':
    sys.exit(main())
