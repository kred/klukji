#!/usr/bin/env python3
"""Lower expand-quote from atari/compiler.scm to the bootstrap dialect.

This is a second user of the pass-lowering engine.  In addition to tagged
pairs, numbers, and symbols it maps the compiler's platform predicates and
turns `(map expand-quote datum)` into the native q-map helper.

Usage: lower-expand-quote.py OUTPUT.scm
"""
import importlib.util
import os
import sys

SELF = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "lower_expand_cond", os.path.join(SELF, "lower-expand-cond.py"))
lec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lec)


class QuoteLowerer(lec.Lowerer):
    def intern(self, name):
        if name not in self.symname:
            self.symname[name] = 'xqs%d' % len(self.symbols)
            self.symbols.append(name)
        return self.symname[name]

    def expr(self, form, env=None):
        if isinstance(form, list) and form:
            op = form[0]
            if op == 'expand-quote':
                return '(call-word xq-quote %s)' % self.expr(form[1], env)
            if op == 'platform-exact-int?':
                return '(neq? (wlow (call-word num? %s)) 0)' % self.expr(form[1], env)
            if op == 'platform-flonum?':
                return '0'
            if op == 'char?':
                return '(neq? (wlow (call-word char? %s)) 0)' % self.expr(form[1], env)
            if op == 'string?':
                return '(neq? (wlow (call-word ast-string? %s)) 0)' % self.expr(form[1], env)
            if op == 'vector?':
                return '(neq? (wlow (call-word ast-vector? %s)) 0)' % self.expr(form[1], env)
            if op == 'list?':
                return '(neq? (wlow (call-word ast-list? %s)) 0)' % self.expr(form[1], env)
            if op == 'map':
                if len(form) != 3 or form[1] != 'expand-quote':
                    raise SystemExit('unsupported map in expand-quote')
                return '(call-word q-map %s)' % self.expr(form[2], env)
            if op == 'fail':
                return '(call-word xq-fail)'
        return super().expr(form, env)

    def cond_stmt(self, clauses, env):
        out = '0'
        for clause in reversed(clauses):
            if not isinstance(clause, list) or not clause:
                raise SystemExit('malformed cond clause')
            if clause[0] == 'else':
                out = '(begin %s)' % ' '.join(
                    self.stmt(x, env) for x in clause[1:])
            else:
                cond = self.expr(clause[0], env)
                body = '(begin %s)' % ' '.join(
                    self.stmt(x, env) for x in clause[1:])
                out = '(if %s %s (begin %s))' % (cond, body, out)
        return out

    def stmt(self, form, env):
        if isinstance(form, list) and form and form[0] == 'cond':
            return self.cond_stmt(form[1:], env)
        return super().stmt(form, env)

    def lower(self, form):
        assert form[0] == 'define'
        name, param = form[1][0], form[1][1]
        assert name == 'expand-quote'
        self.collect(form[2])
        body = self.stmt(form[2], {})
        lines = []
        for sym in self.symbols:
            lines.append('(define-abs-word %s 0)' % self.symname[sym])
        lines.append('(define-abs-word xq-tmp 0)')
        lines.append('(define-abs (xq-init)')
        for sym in self.symbols:
            ident = self.symname[sym]
            lines.append('  (set-word! xq-tmp (call-word salloc %d))' % len(sym))
            for i, ch in enumerate(sym):
                lines.append('  (call-word sset xq-tmp %d %d)' % (i, ord(ch)))
            lines.append('  (set-word! %s (call-word mk-sym '
                         '(call-word string->symbol xq-tmp)))' % ident)
        lines.append('  (return 0))')
        lines.append('(define-word (xq-quote %s)' % param)
        lines.append('  ' + body + ')')
        return '\n'.join(lines) + '\n'


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    outpath = sys.argv[1]
    text = lec.li.extract(open(lec.SOURCE).read(), 'expand-quote')
    form = lec.parse(text)[0]
    open(outpath, 'w').write(QuoteLowerer().lower(form))
    print('lowered expand-quote from atari/compiler.scm')
    return 0


if __name__ == '__main__':
    sys.exit(main())
