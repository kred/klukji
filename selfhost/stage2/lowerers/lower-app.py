#!/usr/bin/env python3
"""Lower host-expanded app forms to K0's S0 subset plus data segments.

The input is the output of ``atari/tools/dump-native.scm``: the host
compiler's reader, macro expansion, built-in expansion, lambda lifting, and
validation passes, with dead procedures removed.  This pass is the app-side
counterpart of ``lower-to-s0.py`` (which is Tetris-specific).  It handles the
forms the example apps use:

  define shorthand / call / when / cond / let / let* / letrec
  define-abs / define-abs-word / define-word
  word variables, let-word, return-word, word arithmetic and comparison
  string and vector literals -> linked data segments
  peek / screen! / screen-page! / mem-read / mem-write
  band / bor / bxor -> K0's (bitop op a b)
  * quotient modulo -> hmul/hdiv/hmod helpers

Procedure locals and expression temporaries live in a static byte arena and
are addressed with ``abyte``/``aset!``.  Only top-level variables, word
variables, and procedure names occupy K0 symbol-table slots.

Usage:
    lower-app.py INPUT.scm OUTPUT.s0 DATA.json [--app NAME]
"""
import argparse
import json
import os
import re
import sys

# ---------------------------------------------------------------------
# Reader
# ---------------------------------------------------------------------


class Str(str):
    """A string token; the value is the raw text between the quotes."""


TOKEN = re.compile(r'#\(|\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')


def tokenize(text):
    for m in TOKEN.finditer(text):
        t = m.group(0)
        if t.startswith('"'):
            yield Str(t[1:-1])
        else:
            yield t


def decode_string(raw):
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c != '\\':
            out.append(ord(c) & 0xFF)
            i += 1
            continue
        n = raw[i + 1]
        if n == 'x':
            j = i + 2
            digits = ''
            while j < len(raw) and raw[j] in '0123456789abcdefABCDEF':
                digits += raw[j]
                j += 1
            if j < len(raw) and raw[j] == ';':
                j += 1
            out.append(int(digits, 16) & 0xFF)
            i = j
        elif n == 'n':
            out.append(10)
            i += 2
        elif n == 'r':
            out.append(13)
            i += 2
        elif n == 't':
            out.append(9)
            i += 2
        elif n == 'b':
            out.append(8)
            i += 2
        elif n == 'f':
            out.append(12)
            i += 2
        elif n == 'v':
            out.append(11)
            i += 2
        elif n == 'a':
            out.append(7)
            i += 2
        elif n == '\\':
            out.append(92)
            i += 2
        elif n == '"':
            out.append(34)
            i += 2
        else:
            out.append(ord(n) & 0xFF)
            i += 2
    return bytes(out)


def parse(text):
    stack = [[]]
    for tok in tokenize(text):
        if tok == '#(':
            stack.append(['vector'])
        elif tok == '(':
            stack.append([])
        elif tok == ')':
            done = stack.pop()
            stack[-1].append(done)
        elif isinstance(tok, Str):
            stack[-1].append(('string', decode_string(str(tok))))
        elif re.fullmatch(r'-?\d+', tok):
            stack[-1].append(int(tok))
        else:
            stack[-1].append(tok)
    if len(stack) != 1:
        raise SystemExit('parse error: unbalanced parentheses')
    return stack[0]


def head(x):
    return x[0] if isinstance(x, list) and x and isinstance(x[0], str) else None


def sexp(x):
    if isinstance(x, tuple) and x[0] == 'string':
        return '"' + ''.join(chr(b) for b in x[1]) + '"'
    if isinstance(x, list):
        return '(' + ' '.join(sexp(y) for y in x) + ')'
    return str(x)


# ---------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------

KEYWORDS = set("""
define defun set! if while begin poke aset! abyte mw ret rt jsr ldx sty
+ - 1+ 1- < > = and or not bitop mread
""".split())

RESERVED = KEYWORDS | {
    'wrh', 'hmul', 'hdiv', 'hmod', 'zsl', 'zsh', 'zpg', 'k0scr', 'zi',
}


class Names:
    def __init__(self):
        self.map = {}
        self.used = set(RESERVED)
        self.counter = 0

    def fresh(self, prefix='u'):
        while True:
            self.counter += 1
            name = '%s%04d' % (prefix, self.counter)
            if len(name) > 8:
                name = name[-8:]
            if name not in self.used:
                self.used.add(name)
                return name

    def get(self, symbol):
        if symbol in self.map:
            return self.map[symbol]
        if len(symbol) <= 8 and symbol not in self.used:
            name = symbol
        else:
            name = self.fresh('u')
        self.map[symbol] = name
        self.used.add(name)
        return name

    def word_pair(self, symbol):
        base = self.get(symbol)
        lo = base + '-l'
        hi = base + '-h'
        if len(lo) > 8 or lo in self.used or hi in self.used:
            lo = self.fresh('w') + 'l'
            hi = self.fresh('w') + 'h'
        self.used.add(lo)
        self.used.add(hi)
        return lo, hi


# ---------------------------------------------------------------------
# Data segments
# ---------------------------------------------------------------------


class Data:
    def __init__(self, base=0x9E00, font_base=None):
        self.base = base
        self.font_base = font_base
        self.regions = {base: bytearray()}
        if font_base is not None:
            self.regions.setdefault(font_base, bytearray())
        self.cache = {}
        self.fonts = {}

    def _append(self, base, payload):
        region = self.regions.setdefault(base, bytearray())
        addr = base + len(region)
        region.extend(payload)
        return addr

    def _write_at(self, base, offset, payload):
        region = self.regions.setdefault(base, bytearray())
        if len(region) < offset + len(payload):
            region.extend(b'\0' * (offset + len(payload) - len(region)))
        region[offset:offset + len(payload)] = payload

    def raw(self, base, offset, payload):
        region = self.regions.setdefault(base, bytearray())
        if len(region) < offset + len(payload):
            region.extend(b'\0' * (offset + len(payload) - len(region)))
        region[offset:offset + len(payload)] = payload

    def string(self, raw, hint=None):
        payload = bytes([0, len(raw) & 0xFF, (len(raw) >> 8) & 0xFF]) + raw
        if hint and hint.startswith('font-chunk') and self.font_base is not None:
            if hint not in self.fonts:
                index = int(hint[len('font-chunk'):] or 0)
                offset = index * 192
                self._write_at(self.font_base, offset, payload)
                addr = self.font_base + offset
                self.fonts[hint] = (addr & 0xFF, (addr >> 8) & 0xFF)
            return self.fonts[hint]
        if payload in self.cache:
            return self.cache[payload]
        addr = self._append(self.base, payload)
        self.cache[payload] = (addr & 0xFF, (addr >> 8) & 0xFF)
        return self.cache[payload]

    def vector(self, values):
        payload = bytes([2, len(values) & 0xFF, (len(values) >> 8) & 0xFF])
        for v in values:
            payload += bytes([v & 0xFF, (v >> 8) & 0xFF])
        if payload in self.cache:
            return self.cache[payload]
        addr = self._append(self.base, payload)
        self.cache[payload] = (addr & 0xFF, (addr >> 8) & 0xFF)
        return self.cache[payload]

    def segments(self):
        return [{'base': base, 'bytes': bytes(region)}
                for base, region in sorted(self.regions.items()) if region]


# ---------------------------------------------------------------------
# Static byte arena for locals and expression temporaries
# ---------------------------------------------------------------------


class Arena:
    def __init__(self, base):
        self.base = base
        self.top = base
        self.peak = base

    def alloc(self):
        addr = self.top
        self.top += 1
        if self.top > self.peak:
            self.peak = self.top
        return addr

    def alloc_word(self):
        lo = self.alloc()
        hi = self.alloc()
        return lo, hi

    def mark(self):
        return self.top

    def release(self, mark):
        self.top = mark

    def used(self):
        return self.peak - self.base


# ---------------------------------------------------------------------
# Lowering
# ---------------------------------------------------------------------


class SplitCtx:
    def __init__(self, params, status, rf, rv):
        self.params = list(params)
        self.status = status
        self.rf = rf
        self.rv = rv


class Lower:
    GLOBAL_BASE = 0x9900
    LOCAL_BASE = 0x9A00
    ARENA_END = 0x9E00
    # Row offset tables for the dynamic screen! helper.  Page 6 is free for
    # user programs; $0600-$0601 hold K0 expression temporaries, so put the
    # low/high row tables at $0680/$06A0 as the Tetris K0 pipeline does.
    ROW_LO = 0x0680
    ROW_HI = 0x06A0

    def __init__(self, names, data, screen_base=0x8000):
        self.names = names
        self.data = data
        self.screen_base = screen_base
        self.globals = []          # helper K0 symbols
        self.defs = []
        self.main_forms = []       # lowered executable statements
        self.pending_main = []     # source forms for the main sequence
        self.sinks = []            # statement lists for the current body
        self.helpers = set()
        self.global_vars = {}      # top-level byte variable -> address
        self.word_vars = {}        # original -> ('abs', lo, hi) or ('sym', lo, hi)
        self.vector_base = {}      # vector variable -> literal data address
        self.word_procs = {}
        self.word_s0_names = set()
        self.proc_names = set()
        self.global_arena = Arena(self.GLOBAL_BASE)
        self.arena_next = self.LOCAL_BASE
        self.arena_used = 0
        self.cur = Arena(self.arena_next)

    # -- helpers -----------------------------------------------------
    def fresh_global(self, prefix='g'):
        name = self.names.fresh(prefix)
        self.globals.append(name)
        return name

    def fresh_local(self):
        return self.cur.alloc()

    def fresh_word_local(self):
        return self.cur.alloc_word()

    def emit(self, stmts):
        self.sinks[-1].extend(stmts)

    def need(self, helper):
        self.helpers.add(helper)

    def word_of(self, name):
        if name in self.word_vars:
            return self.word_vars[name]
        lo, hi = self.global_arena.alloc_word()
        pair = ('abs', lo, hi)
        self.word_vars[name] = pair
        return pair

    def is_word(self, name, env):
        return (name in env and env[name][0] in ('word', 'wordabs')) or name in self.word_vars

    def word_env(self, name, env):
        if name in env and env[name][0] == 'word':
            return ('sym', env[name][1], env[name][2])
        if name in env and env[name][0] == 'wordabs':
            return ('abs', env[name][1], env[name][2])
        if name in self.word_vars:
            return self.word_vars[name]
        return self.word_of(name)

    def local(self, addr):
        return ['abyte', addr, 0]

    def set_local(self, addr, value):
        return ['aset!', addr, 0, value]

    # -- top level ---------------------------------------------------
    def program(self, forms):
        for form in forms:
            if head(form) in ('define', 'define-abs', 'define-word',
                              'define-abs-word'):
                self.top_def(form)
            elif head(form) == 'label':
                continue
            else:
                self.pending_main.append(form)
        # Lower the main sequence after all procedures have their arena.
        self.cur = Arena(self.arena_next)
        self.sinks = [self.main_forms]
        # Row offset tables for the dynamic screen! helper at $0680/$06A0.
        for r in range(24):
            self.main_forms.append(['aset!', self.ROW_LO, r, (r * 40) & 0xFF])
            self.main_forms.append(['aset!', self.ROW_HI, r, (r * 40) >> 8])
        for form in self.pending_main:
            self.emit(self.stmt(form, {}))
        self.sinks = []
        self.arena_next += self.cur.used()
        clear_end = max(self.global_arena.top, self.arena_next)
        self.arena_used = clear_end - self.GLOBAL_BASE
        helpers = self.helper_defs()
        out = []
        for name in self.globals:
            out.append(['define', name, 0])
        out.append(['define', 'zpg', 128])
        if self.arena_used:
            out.append(['define', 'zi', 0])
            out.append(['set!', 'zi', 0])
            out.append(['while', ['<', 'zi', self.arena_used],
                        ['begin',
                         ['aset!', self.GLOBAL_BASE, 'zi', 0],
                         ['set!', 'zi', ['1+', 'zi']]]])
        out.extend(helpers)
        self.defs = [self.simplify_s0(f) for f in self.defs]
        self.main_forms = [self.simplify_s0(f) for f in self.main_forms]
        defs, main_forms = self.split_program()
        out.extend(self.prune_defs(defs, main_forms))
        out.extend(main_forms)
        return out

    def prune_defs(self, defs, roots):
        procs = {f[1]: f for f in defs
                 if isinstance(f, list) and f and f[0] == 'defun'}
        reachable = set()

        def calls(form, out):
            if isinstance(form, list) and form:
                h = form[0]
                if isinstance(h, str) and h in procs:
                    out.add(h)
                if h == 'rt' and len(form) > 1 and isinstance(form[1], str):
                    out.add(form[1])
                for x in form:
                    calls(x, out)
            return out

        todo = set()
        for r in roots:
            calls(r, todo)
        while todo:
            name = todo.pop()
            if name in reachable or name not in procs:
                continue
            reachable.add(name)
            calls(procs[name], todo)
        out = []
        for f in defs:
            if isinstance(f, list) and f and f[0] == 'defun':
                if f[1] in reachable:
                    out.append(f)
            else:
                out.append(f)
        return out

    # -- S0 simplification and splitting ----------------------------
    FORM_LIMIT = 240
    EXPR_LIMIT = 40

    def simplify_s0(self, form):
        if not isinstance(form, list) or not form:
            return form
        h = head(form)
        if h == 'begin':
            body = [self.simplify_s0(x) for x in form[1:]]
            body = [x for x in body if x != 0]
            if not body:
                return 0
            if len(body) == 1:
                return body[0]
            return ['begin'] + body
        if h in ('and', 'or'):
            args = [self.simplify_s0(x) for x in form[1:]]
            if h == 'and':
                args = [x for x in args if x != 1]
                if not args:
                    return 1
            else:
                args = [x for x in args if x != 0]
                if not args:
                    return 0
            if len(args) == 1:
                return args[0]
            return self.binary(h, args)
        if h == 'not':
            x = self.simplify_s0(form[1])
            if x == 0:
                return 1
            if x == 1:
                return 0
            return ['not', x]
        if h == 'if':
            test = self.simplify_s0(form[1])
            then = self.simplify_s0(form[2]) if len(form) > 2 else 0
            els = self.simplify_s0(form[3]) if len(form) > 3 else None
            if test == 0:
                return els if els is not None else 0
            if test == 1:
                return then
            return ['if', test, then] + ([els] if els is not None else [])
        return [h] + [self.simplify_s0(x) for x in form[1:]]

    def stmt_limit(self, params):
        return self.FORM_LIMIT - 9 - len(params)

    def split_program(self):
        self.split_queue = []
        self.helper_params = {}
        main = []
        mctx = SplitCtx([], False, None, None)
        for f in self.main_forms:
            self.shrink_stmt(f, main, mctx)
        defs = self.split_defs(self.defs)
        while self.split_queue:
            name, stmts, ctx, kind = self.split_queue.pop(0)
            body = self.optimize_body(stmts, ctx)
            if not body:
                body = [0]
            defs.append(['defun', name, ctx.params, ['begin'] + body])
        return defs, main

    def split_defs(self, defs):
        out = []
        for form in defs:
            if (head(form) != 'defun'
                    or self.tokens(form) <= self.FORM_LIMIT):
                out.append(form)
                continue
            out.extend(self.split_one_def(form))
        return out

    def split_one_def(self, form):
        params = form[2]
        body = form[3]
        stmts = body[1:] if head(body) == 'begin' else [body]
        if any(self.has_ret(s) for s in stmts):
            rf = self.global_arena.alloc()
            rv = self.global_arena.alloc()
            xst = [self.xform_ret(s, rf, rv) for s in stmts]
            used = self.used_params(xst, params)
            ctx = SplitCtx(used, True, rf, rv)
            root = self.names.fresh('h')
            root_body = self.optimize_body(xst, ctx)
            root_def = ['defun', root, used, ['begin'] + root_body]
            dispatch = ['defun', form[1], params,
                        ['begin',
                         ['aset!', rf, 0, 0], ['aset!', rv, 0, 0],
                         [root] + used,
                         ['if', ['=', ['abyte', rf, 0], 1],
                          ['begin', ['aset!', rf, 0, 0],
                           ['ret', ['abyte', rv, 0]]], 0],
                         ['ret', 0]]]
            return [root_def, dispatch]
        ctx = SplitCtx(params, False, None, None)
        body2 = self.optimize_body(stmts, ctx)
        return [['defun', form[1], params, ['begin'] + body2]]

    def optimize_body(self, stmts, ctx):
        flat = []
        for stmt in stmts:
            self.shrink_stmt(stmt, flat, ctx)
        if not flat:
            return [0]
        cand = ['defun', 'h', ctx.params, ['begin'] + flat]
        if self.tokens(cand) <= self.FORM_LIMIT:
            return flat
        groups = self.partition(flat, ctx)
        if len(groups) <= 1:
            raise SystemExit('cannot split a single S0 statement: '
                             + flat(stmts)[:80])
        out = []
        for group in groups:
            st = self.has_status_ret(group)
            name = self.make_helper(group, ctx, st)
            out.extend(self.checked_call(name, ctx, st))
        return out

    def partition(self, stmts, ctx):
        groups = []
        cur = []
        for stmt in stmts:
            cand = ['defun', 'h', ctx.params,
                    ['begin'] + cur + [stmt]]
            if cur and self.tokens(cand) > self.FORM_LIMIT:
                groups.append(cur)
                cur = [stmt]
            else:
                cur.append(stmt)
        if cur:
            groups.append(cur)
        return groups

    def used_params(self, form, params):
        found = set()

        def walk(x):
            if isinstance(x, list):
                for y in x:
                    walk(y)
            elif isinstance(x, str) and x in params:
                found.add(x)

        walk(form)
        return [p for p in params if p in found]

    def make_helper(self, stmts, ctx, status_ret):
        name = self.names.fresh('h')
        used = self.used_params(stmts, ctx.params)
        self.helper_params[name] = used
        self.split_queue.append(
            (name, list(stmts), SplitCtx(used, ctx.status, ctx.rf, ctx.rv),
             'body'))
        return name

    def checked_call(self, name, ctx, status_ret):
        call = [name] + self.helper_params.get(name, list(ctx.params))
        if ctx.status and status_ret:
            return [call, ['if', ['=', ['abyte', ctx.rf, 0], 1],
                           ['ret', 1], 0]]
        return [call]

    def checked_branch(self, name, ctx, status_ret):
        call = [name] + self.helper_params.get(name, list(ctx.params))
        if ctx.status and status_ret:
            return ['begin', call,
                    ['if', ['=', ['abyte', ctx.rf, 0], 1],
                     ['ret', 1], 0]]
        return call

    def has_status_ret(self, form):
        if isinstance(form, list):
            if head(form) == 'ret' and len(form) > 1 and form[1] == 1:
                return True
            return any(self.has_status_ret(x) for x in form)
        return False

    def xform_ret(self, form, rf, rv):
        if not isinstance(form, list) or not form:
            return form
        h = head(form)
        if h == 'ret':
            return ['begin',
                    ['aset!', rv, 0, self.xform_ret(form[1], rf, rv)],
                    ['aset!', rf, 0, 1],
                    ['ret', 1]]
        if h == 'rt':
            return form
        return [self.xform_ret(x, rf, rv) for x in form]

    def branch_stmts(self, branch):
        if branch == 0 or not isinstance(branch, list):
            return []
        if head(branch) == 'begin':
            return branch[1:]
        return [branch]

    def shrink_stmt(self, stmt, out, ctx):
        if not isinstance(stmt, list):
            out.append(stmt)
            return
        if self.tokens(stmt) <= self.stmt_limit(ctx.params):
            out.append(stmt)
            return
        h = head(stmt)
        if h == 'begin':
            for s in stmt[1:]:
                self.shrink_stmt(s, out, ctx)
            return
        if h == 'if':
            self.shrink_if(stmt, out, ctx)
            return
        if h == 'while':
            self.shrink_while(stmt, out, ctx)
            return
        if h == 'ret':
            expr = stmt[1] if len(stmt) > 1 else 0
            temp = self.fresh_local()
            self.shrink_stmt(['aset!', temp, 0, expr], out, ctx)
            out.append(['ret', self.local(temp)])
            return
        self.shrink_simple(stmt, out, ctx)

    def shrink_if(self, stmt, out, ctx):
        test = stmt[1]
        then = stmt[2] if len(stmt) > 2 else 0
        els = stmt[3] if len(stmt) > 3 else 0
        limit = self.stmt_limit(ctx.params)
        if self.tokens(test) > self.EXPR_LIMIT:
            test2, pre = self.split_expr(test, ctx, self.EXPR_LIMIT)
            for p in pre:
                self.shrink_stmt(p, out, ctx)
            if self.tokens(test2) > self.EXPR_LIMIT:
                temp = self.fresh_local()
                self.shrink_stmt(['aset!', temp, 0, test2], out, ctx)
                test2 = self.local(temp)
            test = test2
            stmt = ['if', test, then, els]
        while self.tokens(stmt) > limit:
            then_stmts = self.branch_stmts(then)
            els_stmts = self.branch_stmts(els)
            tt = self.tokens(then) if then_stmts else 0
            ee = self.tokens(els) if els_stmts else 0
            if tt >= ee and tt > 1:
                st = self.has_status_ret(then_stmts)
                name = self.make_helper(then_stmts, ctx, st)
                then = self.checked_branch(name, ctx, st)
            elif ee > 1:
                st = self.has_status_ret(els_stmts)
                name = self.make_helper(els_stmts, ctx, st)
                els = self.checked_branch(name, ctx, st)
            elif self.tokens(test) > 8:
                temp = self.fresh_local()
                self.shrink_stmt(['aset!', temp, 0, test], out, ctx)
                test = self.local(temp)
            else:
                break
            stmt = ['if', test, then, els]
        out.append(stmt)

    def shrink_while(self, stmt, out, ctx):
        test = stmt[1]
        body = stmt[2] if len(stmt) > 2 else 0
        limit = self.stmt_limit(ctx.params)
        if self.tokens(stmt) <= limit:
            out.append(stmt)
            return
        body_stmts = self.branch_stmts(body)
        if body_stmts and self.tokens(body) > 1:
            st = self.has_status_ret(body_stmts)
            name = self.make_helper(body_stmts, ctx, st)
            body = self.checked_branch(name, ctx, st)
            stmt = ['while', test, body]
        if self.tokens(stmt) <= limit:
            out.append(stmt)
            return
        test2, pre = self.split_expr(test, ctx, self.EXPR_LIMIT)
        temp = self.fresh_local()
        cont = self.fresh_local()
        out.append(['aset!', cont, 0, 1])
        loop = []
        for p in pre:
            self.shrink_stmt(p, loop, ctx)
        self.shrink_stmt(['aset!', temp, 0, test2], loop, ctx)
        loop.append(['if', self.local(temp), body,
                     ['aset!', cont, 0, 0]])
        out.append(['while', self.local(cont), ['begin'] + loop])

    def shrink_simple(self, stmt, out, ctx):
        limit = self.stmt_limit(ctx.params)
        args = []
        pre = []
        for a in stmt[1:]:
            a2, p = self.split_expr(a, ctx, self.EXPR_LIMIT)
            pre.extend(p)
            args.append(a2)
        for p in pre:
            self.shrink_stmt(p, out, ctx)
        stmt2 = [stmt[0]] + args
        if self.tokens(stmt2) <= limit:
            out.append(stmt2)
            return
        hoisted = []
        for a in args:
            if isinstance(a, list) and self.tokens(a) > 8:
                temp = self.fresh_local()
                self.shrink_stmt(['aset!', temp, 0, a], out, ctx)
                hoisted.append(self.local(temp))
            else:
                hoisted.append(a)
        stmt3 = [stmt[0]] + hoisted
        if self.tokens(stmt3) <= limit:
            out.append(stmt3)
            return
        self.hoist_operands(stmt3, out, ctx)

    def hoist_operands(self, stmt, out, ctx):
        limit = self.stmt_limit(ctx.params)
        parts = []
        for a in stmt[1:]:
            temp = self.fresh_local()
            self.shrink_stmt(['aset!', temp, 0, a], out, ctx)
            parts.append(self.local(temp))
        stmt2 = [stmt[0]] + parts
        if self.tokens(stmt2) > limit:
            raise SystemExit('cannot split S0 form: ' + flat(stmt)[:80])
        out.append(stmt2)

    def split_expr(self, expr, ctx, limit):
        if not isinstance(expr, list) or self.tokens(expr) <= limit:
            return expr, []
        h = head(expr)
        if h in ('if', 'begin', 'let', 'let*', 'letrec', 'while', 'ret'):
            return self.value_helper(expr, ctx)
        args = []
        pre = []
        for a in expr[1:]:
            a2, p = self.split_expr(a, ctx, limit)
            pre.extend(p)
            if self.tokens(a2) > limit:
                temp = self.fresh_local()
                pre.append(['aset!', temp, 0, a2])
                a2 = self.local(temp)
            args.append(a2)
        new = [h] + args
        if self.tokens(new) <= limit:
            return new, pre
        args2 = []
        for a in args:
            if self.tokens(a) > max(6, limit // 2):
                temp = self.fresh_local()
                pre.append(['aset!', temp, 0, a])
                args2.append(self.local(temp))
            else:
                args2.append(a)
        new = [h] + args2
        if self.tokens(new) <= limit:
            return new, pre
        return self.value_helper(new, ctx)[0], pre

    def value_helper(self, expr, ctx):
        name = self.names.fresh('h')
        used = self.used_params(expr, ctx.params)
        self.helper_params[name] = used
        vctx = SplitCtx(used, False, None, None)
        self.split_queue.append((name, [['ret', expr]], vctx, 'value'))
        return [name] + used, []

    @staticmethod
    def tokens(form):
        text = flat(form)
        return len(re.findall(r'\(|\)|[^\s()]+', text))

    def has_ret(self, form):
        if isinstance(form, list):
            if head(form) == 'ret':
                return True
            return any(self.has_ret(x) for x in form)
        return False

    def top_def(self, form):
        kind = form[0]
        target = form[1]
        if isinstance(target, list):
            name = target[0]
            params = target[1:]
            body = form[2:]
            if kind in ('define-word', 'define-abs-word'):
                self.word_def(name, params, body)
            else:
                self.byte_def(name, params, body)
            return
        name = target
        init = form[2] if len(form) > 2 else 0
        if kind in ('define-word', 'define-abs-word'):
            self.word_var(name, init)
            return
        if isinstance(init, tuple) and init[0] == 'string':
            raise SystemExit('string literal needs define-word: ' + name)
        if isinstance(init, list) and head(init) == 'vector':
            raise SystemExit('vector literal needs define-word: ' + name)
        addr = self.global_arena.alloc()
        self.global_vars[name] = addr
        if isinstance(init, int):
            if init:
                self.pending_main.append(['aset!', addr, 0, init & 0xFF])
        else:
            self.pending_main.append(['set!', name, init])

    def begin_proc(self):
        self.cur = Arena(self.arena_next)

    def end_proc(self):
        self.arena_next += self.cur.used()

    def byte_def(self, name, params, body):
        if name == 's2-init-font':
            pnames = [self.names.get(p) for p in params]
            mapped = self.names.get(name)
            self.proc_names.add(name)
            self.defs.append(['defun', mapped, pnames, ['begin', 0]])
            return
        self.begin_proc()
        pnames = [self.names.get('bp%d' % i) for i in range(len(params))]
        env = {p: ('byte', pn) for p, pn in zip(params, pnames)}
        stmts = []
        self.sinks.append(stmts)
        for f in body:
            stmts.extend(self.stmt(f, env))
        self.sinks.pop()
        if not stmts:
            stmts = [0]
        mapped = self.names.get(name)
        self.proc_names.add(name)
        self.defs.append(['defun', mapped, pnames, ['begin'] + stmts])
        self.end_proc()

    def word_var(self, name, init):
        pair = self.word_of(name)
        if isinstance(init, tuple) and init[0] == 'string':
            if name.startswith('font-chunk'):
                index = int(name[len('font-chunk'):] or 0)
                base = 0x9000 + index * 192
                self.data.raw(0x9000, index * 192, init[1])
                self.pending_main.append(['aset!', pair[1], 0, base & 0xFF])
                self.pending_main.append(['aset!', pair[2], 0, (base >> 8) & 0xFF])
            else:
                lo, hi = self.data.string(init[1], name)
                self.pending_main.append(['aset!', pair[1], 0, lo])
                self.pending_main.append(['aset!', pair[2], 0, hi])
        elif isinstance(init, list) and head(init) == 'vector':
            lo, hi = self.data.vector([int(v) for v in init[1:]])
            base = lo | (hi << 8)
            self.vector_base[name] = base
            self.pending_main.append(['aset!', pair[1], 0, lo])
            self.pending_main.append(['aset!', pair[2], 0, hi])
        elif isinstance(init, int):
            if init:
                self.pending_main.append(['set-word!', name, init])
        else:
            self.pending_main.append(['set-word!', name, init])

    def word_def(self, name, params, body):
        self.begin_proc()
        env = {}
        pnames = []
        for i, p in enumerate(params):
            lo, hi = self.names.word_pair('wp%d' % i)
            env[p] = ('word', lo, hi)
            pnames.extend([lo, hi])
        self.word_procs[name] = params
        self.proc_names.add(name)
        stmts = []
        self.sinks.append(stmts)
        last = None
        for f in body:
            if head(f) in ('return-word',):
                last = f
                break
            stmts.extend(self.stmt(f, env))
        if last is not None:
            lo, hi, extra = self.word_expr(last[1], env)
            stmts.extend(extra)
            stmts.append(['set!', 'wrh', hi])
            stmts.append(['ret', lo])
        elif body:
            lo, hi, extra = self.word_expr(body[-1], env)
            stmts.extend(extra)
            stmts.append(['set!', 'wrh', hi])
            stmts.append(['ret', lo])
        else:
            stmts.append(['set!', 'wrh', 0])
            stmts.append(['ret', 0])
        self.sinks.pop()
        mapped = self.names.get(name)
        self.word_s0_names.add(mapped)
        self.defs.append(['defun', mapped, pnames, ['begin'] + stmts])
        self.end_proc()

    # -- statements --------------------------------------------------
    def lower_block(self, forms, env):
        out = []
        self.sinks.append(out)
        for f in forms:
            out.extend(self.stmt(f, env))
        self.sinks.pop()
        return out

    def body(self, forms, env):
        if not forms:
            return ['begin', 0]
        if len(forms) == 1:
            return self.stmt_body(forms[0], env)
        return ['begin'] + self.lower_block(forms, env)

    def stmt_body(self, form, env):
        out = self.stmt(form, env)
        if len(out) == 1:
            return out[0]
        return ['begin'] + out

    def stmt(self, form, env):
        if isinstance(form, int):
            return [form]
        if isinstance(form, str):
            return [self.expr(form, env)]
        if not isinstance(form, list) or not form:
            return [0]
        h = head(form)
        if h == 'begin':
            return self.lower_block(form[1:], env)
        if h == 'if':
            test = self.test(form[1], env)
            then = self.body(form[2:3], env)
            els = self.body(form[3:4], env) if len(form) > 3 else 0
            return [['if', test, then, els]]
        if h == 'when':
            test = self.test(form[1], env)
            return [['if', test, self.body(form[2:], env), 0]]
        if h == 'unless':
            test = self.test(form[1], env)
            return [['if', ['not', test], self.body(form[2:], env), 0]]
        if h == 'cond':
            return self.stmt(self.lower_cond(form[1:]), env)
        if h == 'while':
            test_stmts = []
            self.sinks.append(test_stmts)
            test = self.test(form[1], env)
            self.sinks.pop()
            body = self.body(form[2:], env)
            if test_stmts:
                cont = self.fresh_local()
                return [
                    self.set_local(cont, 1),
                    ['while', self.local(cont),
                     ['begin'] + test_stmts +
                     [['if', test, body, self.set_local(cont, 0)]]]]
            return [['while', test, body]]
        if h == 'set!':
            return self.set_form(form[1], form[2], env)
        if h == 'set-word!':
            return self.word_set(form[1], form[2], env)
        if h in ('define', 'define-word'):
            name = form[1]
            if isinstance(name, list):
                raise SystemExit('internal procedure definition is not supported')
            if h == 'define-word':
                pair = self.fresh_word_local()
                env[name] = ('wordabs', pair[0], pair[1])
            else:
                addr = self.fresh_local()
                env[name] = ('abs', addr)
                if len(form) > 2:
                    return self.set_form(name, form[2], env)
            return []
        if h in ('let', 'let*', 'letrec'):
            return self.let_stmt(form, env)
        if h == 'let-word':
            return self.word_let_stmt(form, env)
        if h == 'return':
            if isinstance(form[1], list) and head(form[1]) == 'if':
                test = self.test(form[1][1], env)
                then = ['ret', self.expr(form[1][2], env)] if len(form[1]) > 2 else ['ret', 0]
                els = ['ret', self.expr(form[1][3], env)] if len(form[1]) > 3 else ['ret', 0]
                return [['if', test, then, els]]
            return [['ret', self.expr(form[1], env)]]
        if h == 'return-word':
            lo, hi, extra = self.word_expr(form[1], env)
            return extra + [['set!', 'wrh', hi], ['ret', lo]]
        if h == 'return-t':
            name = self.names.get(form[1])
            return [['rt', name] + [self.expr(a, env) for a in form[2:]]]
        if h == 'call':
            name = self.names.get(form[1])
            return [[name] + [self.expr(a, env) for a in form[2:]]]
        if h == 'call-word':
            name = self.names.get(form[1])
            args = []
            extra = []
            for a in form[2:]:
                lo, hi, st = self.word_expr(a, env)
                extra.extend(st)
                args.extend([lo, hi])
            return extra + [[name] + args]
        if h == 'mem-write':
            return [['mw', self.expr(form[1], env), self.expr(form[2], env),
                     self.expr(form[3], env)]]
        if h == 'screen!':
            return [self.screen(form[1], form[2], form[3], env)]
        if h == 'screen-page!':
            return [['set!', 'zpg', self.expr(form[1], env)]]
        if h == 'poke':
            return [['poke', form[1], self.expr(form[2], env)]]
        if h == 'aset!':
            idx_form = form[2]
            val_form = form[3]
            idx = self.expr(idx_form, env)
            if (not isinstance(idx_form, int)
                    and isinstance(val_form, list)
                    and head(val_form) == 'mem-read'):
                temp = self.fresh_local()
                return [self.set_local(temp, self.expr(val_form, env)),
                        ['aset!', form[1], idx, self.local(temp)]]
            return [['aset!', form[1], idx, self.expr(val_form, env)]]
        if h == 'mw':
            return [['mw', self.expr(form[1], env), self.expr(form[2], env),
                     self.expr(form[3], env)]]
        if h == 'jsr':
            return [['jsr', form[1]]]
        if h == 'ldx':
            if isinstance(form[1], int):
                return [['ldxa', form[1]]]
            return [['ldx', self.expr(form[1], env)]]
        if h == 'sty':
            return [['sty', form[1]]]
        if h in ('label', 'goto'):
            return []
        if h == 'vector-set!':
            raise SystemExit('vector-set! is not supported')
        return [self.expr(form, env)]

    def set_form(self, target, value, env):
        if isinstance(value, list) and head(value) == 'if':
            test = self.test(value[1], env)
            then = self.set_form(target, value[2], env) if len(value) > 2 else []
            els = self.set_form(target, value[3], env) if len(value) > 3 else []
            return [['if', test, ['begin'] + then, ['begin'] + els]]
        if isinstance(value, list) and head(value) == 'begin':
            out = []
            for f in value[1:-1]:
                out.extend(self.stmt(f, env))
            out.extend(self.set_form(target, value[-1], env))
            return out
        if isinstance(value, list) and head(value) in ('let', 'let*', 'letrec'):
            # Lower the let and assign its last body expression to target.
            body = value[2:]
            let_form = [value[0], value[1]] + body[:-1]
            out = self.let_stmt(let_form, env)
            out.extend(self.set_form(target, body[-1], env))
            return out
        if target in env and env[target][0] == 'byte':
            return [['set!', env[target][1], self.expr(value, env)]]
        if target in env and env[target][0] == 'abs':
            return [self.set_local(env[target][1], self.expr(value, env))]
        if self.is_word(target, env):
            return self.word_set(target, value, env)
        if target in self.global_vars:
            return [self.set_local(self.global_vars[target],
                                   self.expr(value, env))]
        mapped = self.names.get(target)
        return [['set!', mapped, self.expr(value, env)]]

    def word_set(self, target, value, env):
        kind, lo_name, hi_name = self.word_env(target, env)
        lo, hi, extra = self.word_expr(value, env)
        if kind == 'abs':
            return extra + [self.set_local(lo_name, lo),
                            self.set_local(hi_name, hi)]
        return extra + [['set!', lo_name, lo], ['set!', hi_name, hi]]

    def let_stmt(self, form, env):
        kind = form[0]
        bindings = form[1]
        body = form[2:]
        env2 = dict(env)
        mark = self.cur.mark()
        out = []
        if kind == 'letrec':
            for name, _ in bindings:
                env2[name] = ('abs', self.fresh_local())
            for name, value in bindings:
                out.extend(self.set_form(name, value, env2))
        elif kind == 'let*':
            for name, value in bindings:
                env2[name] = ('abs', self.fresh_local())
                out.extend(self.set_form(name, value, env2))
        else:
            names = {n for n, _ in bindings}
            needs_temps = any(self.refs(v, names) for _, v in bindings)
            if not needs_temps:
                for name, value in bindings:
                    addr = self.fresh_local()
                    env2[name] = ('abs', addr)
                    out.append(self.set_local(addr, self.expr(value, env)))
            else:
                temps = []
                for name, value in bindings:
                    temp = self.fresh_local()
                    temps.append((name, temp))
                    out.extend([self.set_local(temp, self.expr(value, env))])
                for name, temp in temps:
                    env2[name] = ('abs', self.fresh_local())
                    out.append(self.set_local(env2[name][1], self.local(temp)))
        self.sinks.append(out)
        for f in body:
            out.extend(self.stmt(f, env2))
        self.sinks.pop()
        self.cur.release(mark)
        return out

    def word_let_stmt(self, form, env):
        env2 = dict(env)
        mark = self.cur.mark()
        out = []
        for name, value in form[1]:
            lo, hi, extra = self.word_expr(value, env2)
            out.extend(extra)
            pair = self.fresh_word_local()
            env2[name] = ('wordabs', pair[0], pair[1])
            out.append(self.set_local(pair[0], lo))
            out.append(self.set_local(pair[1], hi))
        self.sinks.append(out)
        for f in form[2:]:
            out.extend(self.stmt(f, env2))
        self.sinks.pop()
        self.cur.release(mark)
        return out

    def refs(self, form, names):
        if isinstance(form, str):
            return form in names
        if isinstance(form, list):
            return any(self.refs(x, names) for x in form)
        return False

    def lower_cond(self, clauses):
        if not clauses:
            return 0
        c = clauses[0]
        if not isinstance(c, list) or not c:
            return 0
        if c[0] == 'else':
            return ['begin'] + [f for f in c[1:]]
        body = ['begin'] + c[1:] if len(c) > 1 else 0
        return ['if', c[0], body, self.lower_cond(clauses[1:])]

    # -- test expressions --------------------------------------------
    def test(self, form, env):
        if not isinstance(form, list) or not form:
            return self.expr(form, env)
        h = head(form)
        if h == 'if':
            cond = self.test(form[1], env)
            then = self.test(form[2], env) if len(form) > 2 else 1
            els = self.test(form[3], env) if len(form) > 3 else 0
            if then == 1 and els == 0:
                return cond
            if then == 0 and els == 1:
                return self.negate(cond)
            if then == els:
                return then
            return self.binary('or', [self.binary('and', [cond, then]),
                                      self.binary('and', [self.negate(cond), els])])
        if h in ('and', 'or'):
            args = [self.test(x, env) for x in form[1:]]
            if h == 'and':
                if any(a == 0 for a in args):
                    return 0
                args = [a for a in args if a != 1]
                if not args:
                    return 1
            else:
                if any(a == 1 for a in args):
                    return 1
                args = [a for a in args if a != 0]
                if not args:
                    return 0
            return self.binary(h, args)
        if h == 'not':
            return self.negate(self.test(form[1], env))
        return self.expr(form, env)

    @staticmethod
    def binary(op, args):
        if not args:
            return 0
        out = args[0]
        for a in args[1:]:
            out = [op, out, a]
        return out

    @staticmethod
    def negate(x):
        if x == 0:
            return 1
        if x == 1:
            return 0
        if isinstance(x, list) and head(x) == 'not':
            return x[1]
        return ['not', x]

    def bitop_expr(self, op, a, b, env):
        ae = self.expr(a, env)
        if isinstance(a, list) and head(a) in ('band', 'bor', 'bxor'):
            t = self.fresh_local()
            self.emit([self.set_local(t, ae)])
            ae = self.local(t)
        be = self.expr(b, env)
        if isinstance(b, list) and head(b) in ('band', 'bor', 'bxor'):
            t = self.fresh_local()
            self.emit([self.set_local(t, be)])
            be = self.local(t)
        return ['bitop', op, ae, be]

    def band_const(self, x, mask):
        if mask == 255:
            return x
        bits = [1 << i for i in range(8) if mask & (1 << i)]
        if mask and mask == (1 << len(bits)) - 1 and bits[0] == 1:
            self.need('mod')
            return ['hmod', x, mask + 1]
        if len(bits) == 1:
            self.need('mul')
            self.need('div')
            self.need('mod')
            return ['hmul', mask, ['hmod', ['hdiv', x, mask], 2]]
        out = None
        for b in bits:
            term = self.band_const(x, b)
            out = term if out is None else ['+', out, term]
        return out if out is not None else 0

    # -- expressions -------------------------------------------------
    def expr(self, form, env):
        if isinstance(form, int):
            return form & 0xFF
        if isinstance(form, tuple) and form[0] == 'string':
            lo, hi = self.data.string(form[1])
            return lo
        if isinstance(form, str):
            if form in env:
                kind = env[form]
                if kind[0] == 'abs':
                    return self.local(kind[1])
                if kind[0] == 'wordabs':
                    raise SystemExit('word used as a byte: ' + form)
                if kind[0] == 'word':
                    raise SystemExit('word used as a byte: ' + form)
                return kind[1]
            if form in self.word_vars:
                raise SystemExit('word used as a byte: ' + form)
            if form in self.global_vars:
                return self.local(self.global_vars[form])
            return self.names.get(form)
        if not isinstance(form, list) or not form:
            return 0
        h = head(form)
        if h == 'if':
            temp = self.fresh_local()
            test = self.expr(form[1], env)
            then = self.lower_branch(temp, form[2], env) if len(form) > 2 else []
            els = self.lower_branch(temp, form[3], env) if len(form) > 3 else []
            self.emit([['if', test, ['begin'] + then,
                                    ['begin'] + els]])
            return self.local(temp)
        if h == 'begin':
            temp = self.fresh_local()
            for f in form[1:-1]:
                self.emit(self.stmt(f, env))
            self.emit(self.set_form_local(temp, form[-1], env))
            return self.local(temp)
        if h in ('let', 'let*', 'letrec'):
            temp = self.fresh_local()
            self.emit(self.let_stmt(form, env))
            self.emit(self.set_form_local(temp, form[-1], env))
            return self.local(temp)
        if h == 'call':
            return [self.names.get(form[1])] + [self.expr(a, env) for a in form[2:]]
        if h in ('+', '-', '<', '>', '='):
            return [h] + [self.expr(a, env) for a in form[1:]]
        if h in ('and', 'or'):
            return self.binary(h, [self.test(a, env) for a in form[1:]])
        if h in ('1+', '1-', 'not'):
            return [h, self.expr(form[1], env)]
        if h == 'peek':
            if not isinstance(form[1], int):
                raise SystemExit('peek needs a literal address')
            return ['abyte', form[1], 0]
        if h == 'abyte':
            if not isinstance(form[1], int):
                raise SystemExit('abyte needs a literal base')
            return ['abyte', form[1], self.expr(form[2], env)]
        if h == 'mem-read':
            return ['mread', self.expr(form[1], env), self.expr(form[2], env)]
        if h == 'band' and isinstance(form[2], int):
            self.need('mod')
            self.need('div')
            self.need('mul')
            return self.band_const(self.expr(form[1], env), form[2])
        if h == 'bor' and isinstance(form[2], int) and form[2] & (form[2] - 1) == 0:
            self.need('mod')
            return ['+', ['hmod', self.expr(form[1], env), form[2]], form[2]]
        if h == 'band':
            return self.bitop_expr(0, form[1], form[2], env)
        if h == 'bor':
            return self.bitop_expr(1, form[1], form[2], env)
        if h == 'bxor':
            return self.bitop_expr(2, form[1], form[2], env)
        if h == '*':
            self.need('mul')
            return ['hmul', self.expr(form[1], env), self.expr(form[2], env)]
        if h in ('quotient', '/'):
            self.need('div')
            return ['hdiv', self.expr(form[1], env), self.expr(form[2], env)]
        if h in ('modulo', 'mod', 'remainder'):
            self.need('mod')
            return ['hmod', self.expr(form[1], env), self.expr(form[2], env)]
        if h == '<=':
            return ['not', ['>', self.expr(form[1], env), self.expr(form[2], env)]]
        if h == '>=':
            return ['not', ['<', self.expr(form[1], env), self.expr(form[2], env)]]
        if h == 'zero?':
            return ['=', self.expr(form[1], env), 0]
        if h == 'eq?':
            return ['=', self.expr(form[1], env), self.expr(form[2], env)]
        if h == 'neq?':
            return ['not', ['=', self.expr(form[1], env), self.expr(form[2], env)]]
        if h == 'even?':
            return ['=', ['bitop', 0, self.expr(form[1], env), 1], 0]
        if h == 'odd?':
            return ['=', ['bitop', 0, self.expr(form[1], env), 1], 1]
        if h == 'shl':
            self.need('mul')
            return ['hmul', self.expr(form[1], env), 2]
        if h == 'shr':
            self.need('div')
            return ['hdiv', self.expr(form[1], env), 2]
        if h == 'wlow':
            lo, hi, extra = self.word_expr(form[1], env)
            self.emit(extra)
            return lo
        if h == 'whigh':
            lo, hi, extra = self.word_expr(form[1], env)
            self.emit(extra)
            return hi
        if h in ('wbytes', 'w+', 'w-', 'w*', 'w/', 'wmod', 'wband', 'wbor',
                 'wxor', 'wshl', 'wshr', 'w=', 'w<', 'w>', 'w<=', 'w>=',
                 'w<>', 'vector-ref', 'call-word'):
            lo, hi, extra = self.word_expr(form, env)
            self.emit(extra)
            return lo
        if h == 'screen!':
            raise SystemExit('screen! in expression position')
        if h == 'quote':
            return 0
        return [self.names.get(h)] + [self.expr(a, env) for a in form[1:]]

    def set_form_local(self, addr, value, env):
        if isinstance(value, str) and value in env and env[value][0] == 'abs':
            return [self.set_local(addr, self.local(env[value][1]))]
        return [self.set_local(addr, self.expr(value, env))]

    def lower_branch(self, addr, value, env):
        out = []
        self.sinks.append(out)
        out.extend(self.set_form_local(addr, value, env))
        self.sinks.pop()
        return out

    # -- word expressions --------------------------------------------
    def word_expr(self, form, env):
        if isinstance(form, int):
            return form & 0xFF, (form >> 8) & 0xFF, []
        if isinstance(form, tuple) and form[0] == 'string':
            lo, hi = self.data.string(form[1])
            return lo, hi, []
        if isinstance(form, str):
            if form in env:
                kind = env[form]
                if kind[0] == 'wordabs':
                    return self.local(kind[1]), self.local(kind[2]), []
                if kind[0] == 'word':
                    return kind[1], kind[2], []
                if kind[0] == 'abs':
                    return self.local(kind[1]), 0, []
                if kind[0] == 'byte':
                    return kind[1], 0, []
            if form in self.global_vars:
                return self.local(self.global_vars[form]), 0, []
            if form in self.word_vars:
                kind, lo, hi = self.word_vars[form]
                if kind == 'abs':
                    return self.local(lo), self.local(hi), []
                return lo, hi, []
            kind, lo, hi = self.word_of(form)
            if kind == 'abs':
                return self.local(lo), self.local(hi), []
            return lo, hi, []
        if not isinstance(form, list) or not form:
            return 0, 0, []
        h = head(form)
        if h == 'if':
            test = self.expr(form[1], env)
            tl = self.fresh_local()
            th = self.fresh_local()
            then_lo, then_hi, then_st = self.word_expr(form[2], env)
            else_lo, else_hi, else_st = self.word_expr(form[3], env) if len(form) > 3 else (0, 0, [])
            st = [['if', test,
                   ['begin'] + then_st + [self.set_local(tl, then_lo),
                                          self.set_local(th, then_hi)],
                   ['begin'] + else_st + [self.set_local(tl, else_lo),
                                          self.set_local(th, else_hi)]]]
            return self.local(tl), self.local(th), st
        if h == 'let-word':
            env2 = dict(env)
            st = []
            for name, value in form[1]:
                lo, hi, extra = self.word_expr(value, env2)
                st.extend(extra)
                pair = self.fresh_word_local()
                env2[name] = ('wordabs', pair[0], pair[1])
                st.append(self.set_local(pair[0], lo))
                st.append(self.set_local(pair[1], hi))
            if len(form) == 2:
                return 0, 0, st
            for f in form[2:-1]:
                st.extend(self.stmt(f, env2))
            lo, hi, extra = self.word_expr(form[-1], env2)
            st.extend(extra)
            return lo, hi, st
        if h == 'wbytes':
            lo = self.expr(form[1], env)
            hi = self.expr(form[2], env)
            return lo, hi, []
        if h == 'w+':
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            hi = self.fresh_local()
            st = sa + sb + [
                self.set_local(lo, ['+', al, bl]),
                self.set_local(hi, ['+', ah, bh]),
                ['if', ['<', self.local(lo), al],
                 self.set_local(hi, ['1+', self.local(hi)])]]
            return self.local(lo), self.local(hi), st
        if h == 'w-':
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            hi = self.fresh_local()
            st = sa + sb + [
                self.set_local(lo, ['-', al, bl]),
                self.set_local(hi, ['-', ah, bh]),
                ['if', ['<', al, bl],
                 self.set_local(hi, ['-', self.local(hi), 1])]]
            return self.local(lo), self.local(hi), st
        if h == 'wxor':
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            hi = self.fresh_local()
            st = sa + sb + [
                self.set_local(lo, ['bitop', 2, al, bl]),
                self.set_local(hi, ['bitop', 2, ah, bh])]
            return self.local(lo), self.local(hi), st
        if h in ('wband', 'wbor'):
            op = 0 if h == 'wband' else 1
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            hi = self.fresh_local()
            st = sa + sb + [
                self.set_local(lo, ['bitop', op, al, bl]),
                self.set_local(hi, ['bitop', op, ah, bh])]
            return self.local(lo), self.local(hi), st
        if h == 'wshl':
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            hi = self.fresh_local()
            cnt = self.fresh_local()
            old = self.fresh_local()
            st = sa + sb + [
                self.set_local(lo, al),
                self.set_local(hi, ah),
                self.set_local(cnt, bl),
                ['while', ['>', self.local(cnt), 0],
                 ['begin',
                  self.set_local(old, self.local(lo)),
                  self.set_local(lo, ['+', self.local(lo), self.local(lo)]),
                  self.set_local(hi, ['+', self.local(hi), self.local(hi)]),
                  ['if', ['>', self.local(old), 127],
                   self.set_local(hi, ['1+', self.local(hi)])],
                  self.set_local(cnt, ['-', self.local(cnt), 1])]]]
            return self.local(lo), self.local(hi), st
        if h == 'wshr':
            self.need('div')
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            hi = self.fresh_local()
            cnt = self.fresh_local()
            old = self.fresh_local()
            st = sa + sb + [
                self.set_local(lo, al),
                self.set_local(hi, ah),
                self.set_local(cnt, bl),
                ['while', ['>', self.local(cnt), 0],
                 ['begin',
                  self.set_local(old, self.local(hi)),
                  self.set_local(hi, ['hdiv', self.local(hi), 2]),
                  self.set_local(lo, ['hdiv', self.local(lo), 2]),
                  ['if', ['=', ['bitop', 0, self.local(old), 1], 1],
                   self.set_local(lo, ['+', self.local(lo), 128])],
                  self.set_local(cnt, ['-', self.local(cnt), 1])]]]
            return self.local(lo), self.local(hi), st
        if h == 'w*':
            self.need('mul')
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            hi = self.fresh_local()
            st = sa + sb + [
                self.set_local(lo, ['hmul', al, bl]),
                self.set_local(hi, 'hmh')]
            if ah != 0:
                st.append(self.set_local(
                    hi, ['+', self.local(hi), ['hmul', ah, bl]]))
            if bh != 0:
                st.append(self.set_local(
                    hi, ['+', self.local(hi), ['hmul', al, bh]]))
            return self.local(lo), self.local(hi), st
        if h in ('w/', 'wmod'):
            self.need('div')
            self.need('mod')
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            hi = self.fresh_local()
            st = sa + sb + [
                self.set_local(lo, ['hdiv', al, bl]),
                self.set_local(hi, 0)]
            if h == 'wmod':
                st.append(self.set_local(lo, ['hmod', al, bl]))
            return self.local(lo), self.local(hi), st
        if h in ('w=', 'w<', 'w>', 'w<=', 'w>=', 'w<>'):
            al, ah, sa = self.word_expr(form[1], env)
            bl, bh, sb = self.word_expr(form[2], env)
            lo = self.fresh_local()
            st = sa + sb + [self.set_local(lo, 0)]
            if h == 'w=':
                st += [['if', ['=', ah, bh],
                        ['if', ['=', al, bl], self.set_local(lo, 1)]]]
            elif h == 'w<':
                st += [['if', ['<', ah, bh], self.set_local(lo, 1)],
                       ['if', ['=', ah, bh],
                        ['if', ['<', al, bl], self.set_local(lo, 1)]]]
            elif h == 'w>':
                st += [['if', ['>', ah, bh], self.set_local(lo, 1)],
                       ['if', ['=', ah, bh],
                        ['if', ['>', al, bl], self.set_local(lo, 1)]]]
            elif h == 'w<=':
                st += [['if', ['<', ah, bh], self.set_local(lo, 1)],
                       ['if', ['=', ah, bh],
                        ['if', ['not', ['>', al, bl]], self.set_local(lo, 1)]]]
            elif h == 'w>=':
                st += [['if', ['>', ah, bh], self.set_local(lo, 1)],
                       ['if', ['=', ah, bh],
                        ['if', ['not', ['<', al, bl]], self.set_local(lo, 1)]]]
            else:
                st += [['if', ['not', ['=', ah, bh]], self.set_local(lo, 1)],
                       ['if', ['=', ah, bh],
                        ['if', ['not', ['=', al, bl]], self.set_local(lo, 1)]]]
            return self.local(lo), 0, st
        if h == 'wlow':
            lo, hi, st = self.word_expr(form[1], env)
            return lo, 0, st
        if h == 'whigh':
            lo, hi, st = self.word_expr(form[1], env)
            return hi, 0, st
        if h == 'vector-ref':
            name = form[1]
            if not (isinstance(name, str) and name in self.vector_base):
                raise SystemExit('vector-ref needs a literal vector variable')
            base = self.vector_base[name]
            idx = self.expr(form[2], env)
            self.need('mul')
            off = ['hmul', 2, idx]
            return (['abyte', base, ['+', 3, off]],
                    ['abyte', base, ['+', 4, off]], [])
        if h == 'call-word':
            name = self.names.get(form[1])
            args = []
            st = []
            for a in form[2:]:
                lo, hi, extra = self.word_expr(a, env)
                st.extend(extra)
                args.extend([lo, hi])
            lo = self.fresh_local()
            hi = self.fresh_local()
            st += [self.set_local(lo, [name] + args),
                   self.set_local(hi, 'wrh')]
            return self.local(lo), self.local(hi), st
        if h == 'set-word!':
            raise SystemExit('set-word! in expression position')
        if h in self.word_procs:
            return self.word_expr(['call-word'] + form, env)
        return self.expr(form, env), 0, []

    # -- screen ------------------------------------------------------
    def screen(self, row, col, value, env):
        if isinstance(row, int) and isinstance(col, int):
            addr = self.screen_base + row * 40 + col
            page = (addr >> 8) & 0xFF
            low = addr & 0xFF
            return ['mw', page, low, self.expr(value, env)]
        self.need('screen')
        return ['k0scr', self.expr(row, env), self.expr(col, env),
                self.expr(value, env)]

    # -- helper definitions ------------------------------------------
    def helper_defs(self):
        out = []
        if 'mul' in self.helpers:
            self.globals.append('hmr')
            self.globals.append('hmh')
            out.append(['defun', 'hmul', ['ma', 'mb'],
                        ['begin', ['set!', 'hmr', 0], ['set!', 'hmh', 0],
                         ['while', ['>', 'mb', 0],
                          ['set!', 'hmr', ['+', 'hmr', 'ma']],
                          ['if', ['<', 'hmr', 'ma'],
                           ['set!', 'hmh', ['1+', 'hmh']]],
                          ['set!', 'mb', ['-', 'mb', 1]]], 'hmr']])
        if 'div' in self.helpers:
            self.globals.append('hdq')
            out.append(['defun', 'hdiv', ['da', 'db'],
                        ['begin', ['set!', 'hdq', 0],
                         ['while', ['not', ['<', 'da', 'db']],
                          ['set!', 'da', ['-', 'da', 'db']],
                          ['set!', 'hdq', ['1+', 'hdq']]], 'hdq']])
        if 'mod' in self.helpers:
            out.append(['defun', 'hmod', ['na', 'nb'],
                        ['begin', ['while', ['not', ['<', 'na', 'nb']],
                                   ['set!', 'na', ['-', 'na', 'nb']]], 'na']])
        if 'screen' in self.helpers:
            out.append(['defun', 'k0scr', ['sr', 'sc', 'sv'],
                        ['begin',
                         ['set!', 'zsl', ['abyte', self.ROW_LO, 'sr']],
                         ['set!', 'zsh', ['abyte', self.ROW_HI, 'sr']],
                         ['set!', 'zsl', ['+', 'zsl', 'sc']],
                         ['if', ['<', 'zsl', 'sc'], ['set!', 'zsh', ['1+', 'zsh']]],
                         ['mw', ['+', 'zpg', 'zsh'], 'zsl', 'sv'], 0]])
        return out


# ---------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------


def flat(form):
    if isinstance(form, list):
        return '(' + ' '.join(flat(x) for x in form) + ')'
    return str(form)


def write_form(out, form, indent=0):
    line = ' ' * indent + flat(form)
    if len(line) <= 190 or not isinstance(form, list) or not form:
        out.append(line)
        return
    out.append(' ' * indent + '(' + str(form[0]))
    for x in form[1:]:
        write_form(out, x, indent + 1)
    out.append(' ' * indent + ')')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('source')
    ap.add_argument('output')
    ap.add_argument('data')
    ap.add_argument('--app', default='scribe')
    ap.add_argument('--screen-base', type=lambda x: int(x, 0),
                    default=0x8000)
    args = ap.parse_args()

    forms = parse(open(args.source).read())
    if args.app == 'scribe2':
        data = Data(base=0x1E00, font_base=0x9000)
    elif args.app == 'easel':
        # Below $C000: above Easel's code end ($7AFF) and below the $7E00
        # area used by the host compiler's absolute variables.
        data = Data(base=0x7B00)
    elif args.app == 'abacus':
        data = Data(base=0xAC00)
    else:
        data = Data(base=0x9E00)
    names = Names()
    lower = Lower(names, data, screen_base=args.screen_base)
    out_forms = lower.program(forms)
    lines = []
    for form in out_forms:
        write_form(lines, form)
    with open(args.output, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    segments = []
    for seg in data.segments():
        path = args.data + '.%04X.bin' % seg['base']
        with open(path, 'wb') as f:
            f.write(seg['bytes'])
        segments.append({'base': seg['base'], 'file': path,
                         'size': len(seg['bytes'])})
    with open(args.data, 'w') as f:
        json.dump({'segments': segments}, f, indent=1)
    print('forms', len(out_forms), 'globals', len(lower.globals),
          'symbols', len(names.used), 'arena', lower.arena_used,
          'data', sum(s['size'] for s in segments))


if __name__ == '__main__':
    main()
