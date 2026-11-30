#!/usr/bin/env python3
"""Lift map/for-each lambdas into native helper procedures.

The source forms come from atari/compiler.scm or a small test file.  Each
lambda becomes a helper with its captured variables as extra word parameters;
the list operation becomes another helper that calls it.  This gives the
native core higher-order list coverage without a runtime closure object.

Usage: lower-higher-order.py INPUT.scm OUTPUT.scm
"""
import importlib.util
import os
import sys

SITE = 0

SELF = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "lower_expand_cond", os.path.join(SELF, "lower-expand-cond.py"))
lec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lec)


def identifiers(form, out):
    if isinstance(form, str):
        out.add(form)
    elif isinstance(form, list):
        for x in form:
            identifiers(x, out)


class HigherOrder(lec.Lowerer):
    def __init__(self, scope):
        super().__init__()
        self.scope = set(scope)
        self.helpers = []
        self.site = 0
        self.fn_prefix = 'hf'

    def captures(self, param, body):
        names = set()
        identifiers(body, names)
        names.discard(param)
        return [n for n in sorted(names) if n in self.scope]

    def lambda_helper(self, lam, want_value, tag):
        assert isinstance(lam, list) and lam[0] == 'lambda'
        params = lam[1]
        assert len(params) == 1
        param = params[0]
        body = lam[2]
        caps = self.captures(param, body)
        global SITE
        SITE += 1
        n = SITE
        self.last_site = n
        fn = '%s%d' % (self.fn_prefix, n)
        cap_params = ['c%d' % i for i in range(len(caps))]
        lines = ['(define-word (%s %s%s)' %
                 (fn, param, ''.join(' ' + c for c in cap_params))]
        if want_value:
            lines.append('  (return-word %s))' % self.expr(body, self.capture_env(param, caps)))
        else:
            lines.append('  %s' % self.call_stmt(body, self.capture_env(param, caps)))
            lines.append('  (return-word 0))')
        self.helpers.append('\n'.join(lines))
        return fn, caps

    def capture_env(self, param, caps):
        env = {param: param}
        for i, c in enumerate(caps):
            env[c] = 'c%d' % i
        return env

    def call_stmt(self, form, env):
        # A one-form lambda body used by for-each is a call/statement.
        if isinstance(form, list) and form and form[0] == 'call-word':
            return '(%s %s)' % (form[0], ' '.join(self.expr(x, env) for x in form[1:]))
        return '(call-word %s %s)' % (form[0], ' '.join(self.expr(x, env) for x in form[1:]))

    def expr(self, form, env=None):
        if isinstance(form, list) and form and form[0] == 'map':
            lam, lst = form[1], form[2]
            fn, caps = self.lambda_helper(lam, True, 'map')
            n = self.last_site
            out = 'hm%dout' % n
            tail = 'hm%dtail' % n
            val = 'hm%dval' % n
            cell = 'hm%dcell' % n
            self.helpers.append(
                '(define-abs-word %s 0)\n(define-abs-word %s 0)\n'
                '(define-abs-word %s 0)\n(define-abs-word %s 0)' %
                (out, tail, val, cell))
            self.helpers.append(
                '(define-word (hm%d lst%s)\n'
                '  (set-word! %s 0)\n'
                '  (set-word! %s 0)\n'
                '  (label HM%d)\n'
                '  (if (neq? (wlow (call-word ast-null? lst)) 0)\n'
                '      (return-word %s))\n'
                '  (set-word! %s (call-word %s (car lst)%s))\n'
                '  (set-word! %s (cons %s 0))\n'
                '  (if (or (neq? (wlow %s) 0) (neq? (whigh %s) 0))\n'
                '      (begin (mem-write (whigh (w+ %s 3)) (wlow (w+ %s 3)) (wlow %s))\n'
                '             (mem-write (whigh (w+ %s 4)) (wlow (w+ %s 4)) (whigh %s)))\n'
                '      (set-word! %s %s))\n'
                '  (set-word! %s %s)\n'
                '  (set-word! lst (cdr lst))\n'
                '  (goto HM%d))' %
                (n, ''.join(' ' + ('c%d' % i) for i in range(len(caps))),
                 out, tail, n, out, val, fn, ''.join(' ' + ('c%d' % i) for i in range(len(caps))),
                 cell, val, tail, tail, tail, tail, cell, tail, tail, cell,
                 out, cell, tail, cell, n))
            return '(call-word hm%d %s%s)' % (
                n, self.expr(lst, env), ''.join(' ' + self.expr(c, env or {}) for c in caps))
        try:
            return super().expr(form, env)
        except SystemExit:
            if isinstance(form, list) and isinstance(form[0], str):
                return '(call-word %s %s)' % (
                    form[0], ' '.join(self.expr(x, env) for x in form[1:]))
            raise

    def stmt(self, form, env):
        if isinstance(form, list) and form and form[0] == 'for-each':
            lam, lst = form[1], form[2]
            fn, caps = self.lambda_helper(lam, False, 'each')
            n = self.last_site
            self.helpers.append(
                '(define-word (he%d lst%s)\n'
                '  (label HE%d)\n'
                '  (if (neq? (wlow (call-word ast-null? lst)) 0)\n'
                '      (return-word 0))\n'
                '  (call-word %s (car lst)%s)\n'
                '  (set-word! lst (cdr lst))\n'
                '  (goto HE%d))' %
                (n, ''.join(' ' + ('c%d' % i) for i in range(len(caps))),
                 n, fn, ''.join(' ' + ('c%d' % i) for i in range(len(caps))), n))
            return '(call-word he%d %s%s)' % (
                n, self.expr(lst, env), ''.join(' ' + self.expr(c, env) for c in caps))
        return super().stmt(form, env)


def lower_function(form):
    assert form[0] == 'define'
    sig = form[1]
    name, params = sig[0], sig[1:]
    body = form[2]
    lo = HigherOrder(params)
    if isinstance(body, list) and body and body[0] == 'for-each':
        text = lo.stmt(body, {})
        text = '(begin %s (return-word 0))' % text
    elif isinstance(body, list) and body and body[0] == 'map':
        text = '(return-word %s)' % lo.expr(body, {})
    else:
        raise SystemExit('unsupported higher-order function body: %r' % (body,))
    lines = ['(define-word (%s %s)' % (name, ' '.join(params)), '  ' + text + ')']
    return '\n'.join(lo.helpers + lines) + '\n'


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    infile, outfile = sys.argv[1:]
    forms = lec.parse(open(infile).read())
    out = []
    for form in forms:
        out.append(lower_function(form))
    open(outfile, 'w').write('\n'.join(out))
    print('lowered %d higher-order function(s)' % len(forms))
    return 0


if __name__ == '__main__':
    sys.exit(main())
