#!/usr/bin/env python3
"""Lower a compact software binary-float layer to K0 S0.

Float format (two bytes):

  low byte   mantissa fraction, 8 bits
  high byte  bit 7 sign, bits 6..0 biased exponent

A nonzero value is (256 + low) / 256 * 2 ** (exponent - 64), so the
mantissa is normalized to [1, 2).  Zero is encoded as two zero bytes.
Float values are passed low byte first; operations return the low byte
in A and the high byte in global ``frh``.

Supported forms: f+ f- f* f/ fneg, f= f< f>, int->f, f->int,
define-float variables/functions, set-float!, let-float, return-float.
"""
import math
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
        elif re.fullmatch(r'-?\d+\.\d+', t):
            stack[-1].append(('float', t))
        else:
            stack[-1].append(int(t) if re.fullmatch(r'-?\d+', t) else t)
    return stack[0]


def head(x):
    return x[0] if isinstance(x, list) and x else None


def encode_float(text):
    value = float(text)
    if value == 0.0:
        return 0, 0
    sign = 1 if value < 0 else 0
    m, e = math.frexp(abs(value))
    m *= 2.0
    e -= 1
    mant = int(round(m * 256.0))
    if mant >= 512:
        mant //= 2
        e += 1
    if mant < 256:
        mant = 256
    exp = e + 64
    if exp < 1 or exp > 127:
        raise SystemExit('float literal out of range: ' + text)
    return mant - 256, exp | (sign << 7)


HELPER_SOURCE = r"""
(defun fshr16 (al ah n)
  (begin
    (while (> n 0)
      (set! ftL 0)
      (set! fx al)
      (while (> fx 1) (set! fx (- fx 2)) (set! ftL (1+ ftL)))
      (set! fx ah)
      (while (> fx 1) (set! fx (- fx 2)))
      (if (= fx 1) (set! ftL (+ ftL 128)))
      (set! ftH 0)
      (set! fx ah)
      (while (> fx 1) (set! fx (- fx 2)) (set! ftH (1+ ftH)))
      (set! al ftL)
      (set! ah ftH)
      (set! n (- n 1)))
    (set! frh ah)
    al))

(defun fshl16 (al ah n)
  (begin
    (while (> n 0)
      (set! fx 0)
      (if (> al 127) (set! fx 1))
      (set! al (+ al al))
      (set! ah (+ ah ah))
      (set! ah (+ ah fx))
      (set! n (- n 1)))
    (set! frh ah)
    al))

(defun fpack ()
  (begin
    (if (= frH 0)
        (if (= frL 0)
            (begin (set! frh 0) (ret 0))
            0)
        0)
    (while (> frH 1)
      (set! ftL (fshr16 frL frH 1))
      (set! ftH frh)
      (set! frL ftL)
      (set! frH ftH)
      (set! feR (1+ feR)))
    (while (= frH 0)
      (if (= frL 0)
          (begin (set! frh 0) (ret 0))
          0)
      (set! ftL (fshl16 frL frH 1))
      (set! ftH frh)
      (set! frL ftL)
      (set! frH ftH)
      (set! feR (- feR 1)))
    (set! frh feR)
    (if (= fsR 1) (set! frh (+ frh 128)))
    frL))

(defun falign ()
  (begin
    (set! feR feA)
    (if (> feA feB)
        (begin
          (set! fc (- feA feB))
          (if (> fc 8)
              (begin (set! fbL 0) (set! fbH 0))
              (begin
                (set! ftL (fshr16 fbL fbH fc))
                (set! ftH frh)
                (set! fbL ftL)
                (set! fbH ftH))))
        (if (< feA feB)
            (begin
              (set! feR feB)
              (set! fc (- feB feA))
              (if (> fc 8)
                  (begin (set! faL 0) (set! faH 0))
                  (begin
                    (set! ftL (fshr16 faL faH fc))
                    (set! ftH frh)
                    (set! faL ftL)
                    (set! faH ftH))))
            0))))

(defun faddc ()
  (begin
    (set! frL (+ faL fbL))
    (set! frH (+ faH fbH))
    (if (< frL faL) (set! frH (1+ frH)))
    (set! fsR fsA)))

(defun fsubc ()
  (begin
    (if (> faH fbH)
        (begin
          (set! frL (- faL fbL))
          (set! frH (- faH fbH))
          (if (< faL fbL) (set! frH (- frH 1)))
          (set! fsR fsA))
        (if (< faH fbH)
            (begin
              (set! frL (- fbL faL))
              (set! frH (- fbH faH))
              (if (< fbL faL) (set! frH (- frH 1)))
              (set! fsR fsB))
            (if (> faL fbL)
                (begin
                  (set! frL (- faL fbL))
                  (set! frH 0)
                  (set! fsR fsA))
                (if (< faL fbL)
                    (begin
                      (set! frL (- fbL faL))
                      (set! frH 0)
                      (set! fsR fsB))
                    (begin
                      (set! frL 0)
                      (set! frH 0)
                      (set! fsR 0))))))))

(defun fadd (al ah bl bh)
  (begin
    (if (= ah 0) (begin (set! frh bh) (ret bl)))
    (if (= bh 0) (begin (set! frh ah) (ret al)))
    (set! fsA 0)
    (if (> ah 127) (begin (set! fsA 1) (set! feA (- ah 128))) (set! feA ah))
    (set! fsB 0)
    (if (> bh 127) (begin (set! fsB 1) (set! feB (- bh 128))) (set! feB bh))
    (set! faL al)
    (set! faH 1)
    (set! fbL bl)
    (set! fbH 1)
    (falign)
    (if (= fsA fsB) (faddc) (fsubc))
    (fpack)))

(defun fsub (al ah bl bh)
  (begin
    (if (= bh 0)
        (fadd al ah bl bh)
        (if (> bh 127)
            (fadd al ah bl (- bh 128))
            (fadd al ah bl (+ bh 128))))))

(defun fneg (al ah)
  (begin
    (if (= ah 0)
        (begin (set! frh 0) (ret 0))
        (if (> ah 127)
            (begin (set! frh (- ah 128)) (ret al))
            (begin (set! frh (+ ah 128)) (ret al))))))

(defun fmulp ()
  (begin
    (set! p0 0)
    (set! p1 0)
    (set! p2 0)
    (set! cL fbL)
    (set! cH fbH)
    (while (not (and (= cH 0) (= cL 0)))
      (set! p0 (+ p0 faL))
      (if (< p0 faL) (set! p1 (1+ p1)))
      (set! p1 (+ p1 faH))
      (if (< p1 faH) (set! p2 (1+ p2)))
      (if (= cL 0)
          (begin (set! cL 255) (set! cH (- cH 1)))
          (set! cL (- cL 1))))))

(defun fmul (al ah bl bh)
  (begin
    (if (= ah 0) (begin (set! frh 0) (ret 0)))
    (if (= bh 0) (begin (set! frh 0) (ret 0)))
    (set! fsA 0)
    (if (> ah 127) (begin (set! fsA 1) (set! feA (- ah 128))) (set! feA ah))
    (set! fsB 0)
    (if (> bh 127) (begin (set! fsB 1) (set! feB (- bh 128))) (set! feB bh))
    (set! faL al)
    (set! faH 1)
    (set! fbL bl)
    (set! fbH 1)
    (fmulp)
    (set! frL p1)
    (set! frH p2)
    (set! feR (+ feA feB))
    (set! feR (- feR 64))
    (set! fsR 0)
    (if (not (= fsA fsB)) (set! fsR 1))
    (fpack)))

(defun fdivcmp ()
  (begin
    (set! fz 0)
    (if (> d2 0)
        (set! fz 1)
        (if (> d1 fbH)
            (set! fz 1)
            (if (= d1 fbH)
                (if (not (< d0 fbL)) (set! fz 1))
                0)))))

(defun fdivsub ()
  (begin
    (set! fx 0)
    (if (< d0 fbL) (set! fx 1))
    (set! d0 (- d0 fbL))
    (set! fy 0)
    (if (< d1 fbH) (set! fy 1))
    (set! d1 (- d1 fbH))
    (if (= fx 1)
        (if (= d1 0)
            (begin (set! d1 255) (set! fy 1))
            (set! d1 (- d1 1))))
    (if (= fy 1) (set! d2 (- d2 1)))
    (set! q0 (1+ q0))
    (if (= q0 0) (set! q1 (1+ q1)))))

(defun fdivq ()
  (begin
    (set! d0 0)
    (set! d1 faL)
    (set! d2 faH)
    (set! q0 0)
    (set! q1 0)
    (set! fz 1)
    (while (= fz 1)
      (fdivcmp)
      (if (= fz 1) (fdivsub) 0))))

(defun fdiv (al ah bl bh)
  (begin
    (if (= ah 0) (begin (set! frh 0) (ret 0)))
    (if (= bh 0) (begin (set! frh 0) (ret 0)))
    (set! fsA 0)
    (if (> ah 127) (begin (set! fsA 1) (set! feA (- ah 128))) (set! feA ah))
    (set! fsB 0)
    (if (> bh 127) (begin (set! fsB 1) (set! feB (- bh 128))) (set! feB bh))
    (set! faL al)
    (set! faH 1)
    (set! fbL bl)
    (set! fbH 1)
    (fdivq)
    (set! frL q0)
    (set! frH q1)
    (set! feR (+ feA 64))
    (set! feR (- feR feB))
    (set! fsR 0)
    (if (not (= fsA fsB)) (set! fsR 1))
    (fpack)))

(defun feq (al ah bl bh)
  (begin
    (set! frh 0)
    (if (= ah bh) (if (= al bl) (ret 1)) 0)
    (ret 0)))

(defun fltmag (al ah bl bh)
  (begin
    (set! feA ah)
    (if (> feA 127) (set! feA (- feA 128)))
    (set! feB bh)
    (if (> feB 127) (set! feB (- feB 128)))
    (if (< feA feB) (ret 1))
    (if (> feA feB) (ret 0))
    (if (< al bl) (ret 1))
    (ret 0)))

(defun flt (al ah bl bh)
  (begin
    (if (= ah 0)
        (if (= bh 0)
            (begin (set! frh 0) (ret 0))
            (if (> bh 127)
                (begin (set! frh 0) (ret 0))
                (begin (set! frh 0) (ret 1))))
        0)
    (if (= bh 0)
        (if (> ah 127)
            (begin (set! frh 0) (ret 1))
            (begin (set! frh 0) (ret 0)))
        0)
    (if (> ah 127)
        (if (> bh 127)
            (begin
              (set! frh 0)
              (if (= (fltmag al ah bl bh) 1) (ret 0) (ret 1)))
            (begin (set! frh 0) (ret 1)))
        (if (> bh 127)
            (begin (set! frh 0) (ret 0))
            (begin (set! frh 0) (ret (fltmag al ah bl bh)))))))

(defun fgt (al ah bl bh)
  (flt bl bh al ah))

(defun itof (n)
  (begin
    (if (= n 0) (begin (set! frh 0) (ret 0)))
    (set! frL n)
    (set! frH 0)
    (set! feR 72)
    (set! fsR 0)
    (fpack)))

(defun ftoi (al ah)
  (begin
    (if (= ah 0) (begin (set! frh 0) (ret 0)))
    (set! frL al)
    (set! frH 1)
    (set! feR ah)
    (if (> feR 127) (set! feR (- feR 128)))
    (while (< feR 72)
      (set! ftL (fshr16 frL frH 1))
      (set! ftH frh)
      (set! frL ftL)
      (set! frH ftH)
      (set! feR (1+ feR)))
    (set! frh 0)
    frL))
"""


GLOBALS = """
frh fsA fsB fsR feA feB feR faL faH fbL fbH frL frH ftL ftH fx fc
p0 p1 p2 cL cH d0 d1 d2 q0 q1 fy fz
""".split()


def render(x):
    if isinstance(x, list):
        return '(' + ' '.join(render(y) for y in x) + ')'
    return str(x)


def print_form(x):
    line = render(x)
    count = len(TOKEN.findall(line))
    if count > 255:
        raise SystemExit('float-lower: K0 form exceeds 255 tokens (%d)' % count)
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


class FloatLower:
    def __init__(self):
        self.tmp = 0
        self.local = 0
        self.sigs = {}
        self.vars = {}

    def pair(self, al, ah, stmts=None):
        return al, ah, [] if stmts is None else stmts

    def float_expr(self, x, env):
        if isinstance(x, tuple) and x[0] == 'float':
            lo, hi = encode_float(x[1])
            return lo, hi, []
        if isinstance(x, int):
            t = self.tmp
            self.tmp += 1
            lo, hi = f'ft{t}-l', f'ft{t}-h'
            return lo, hi, [['set!', lo, ['itof', x]],
                            ['set!', hi, 'frh']]
        if isinstance(x, str):
            if x in env:
                return env[x][0], env[x][1], []
            raise SystemExit('float-lower: unknown float ' + x)
        h = head(x)
        if h in ('f+', 'f-', 'f*', 'f/'):
            al, ah, sa = self.float_expr(x[1], env)
            bl, bh, sb = self.float_expr(x[2], env)
            t = self.tmp
            self.tmp += 1
            lo, hi = f'ft{t}-l', f'ft{t}-h'
            fn = {'f+': 'fadd', 'f-': 'fsub',
                  'f*': 'fmul', 'f/': 'fdiv'}[h]
            return lo, hi, sa + sb + [
                ['set!', lo, [fn, al, ah, bl, bh]],
                ['set!', hi, 'frh']]
        if h == 'fneg':
            al, ah, sa = self.float_expr(x[1], env)
            t = self.tmp
            self.tmp += 1
            lo, hi = f'ft{t}-l', f'ft{t}-h'
            return lo, hi, sa + [['set!', lo, ['fneg', al, ah]],
                                 ['set!', hi, 'frh']]
        if h in ('f=', 'f<', 'f>', 'f<=', 'f>=', 'f<>'):
            al, ah, sa = self.float_expr(x[1], env)
            bl, bh, sb = self.float_expr(x[2], env)
            t = self.tmp
            self.tmp += 1
            lo, hi = f'ft{t}-l', f'ft{t}-h'
            fn = {'f=': 'feq', 'f<': 'flt', 'f>': 'fgt',
                  'f<=': 'fgt', 'f>=': 'flt', 'f<>': 'feq'}[h]
            call = [fn, al, ah, bl, bh]
            if h in ('f<=', 'f>=', 'f<>'):
                call = ['not', call]
            return lo, hi, sa + sb + [
                ['set!', lo, call],
                ['set!', hi, 0]]
        if h == 'int->f':
            n, _unused, sn = self.float_expr_int(x[1], env)
            t = self.tmp
            self.tmp += 1
            lo, hi = f'ft{t}-l', f'ft{t}-h'
            return lo, hi, sn + [['set!', lo, ['itof', n]],
                                 ['set!', hi, 'frh']]
        if h == 'f->int':
            al, ah, sa = self.float_expr(x[1], env)
            t = self.tmp
            self.tmp += 1
            lo = f'ft{t}-l'
            return lo, 0, sa + [['set!', lo, ['ftoi', al, ah]]]
        if isinstance(h, str) and h in self.sigs:
            params = self.sigs[h]
            st = []
            args = []
            for arg, _p in zip(x[1:], params):
                al, ah, sa = self.float_expr(arg, env)
                st += sa
                args += [al, ah]
            t = self.tmp
            self.tmp += 1
            lo, hi = f'ft{t}-l', f'ft{t}-h'
            return lo, hi, st + [['set!', lo, [h] + args],
                                 ['set!', hi, 'frh']]
        raise SystemExit('float-lower: unsupported float expression ' + render(x))

    def float_expr_int(self, x, env):
        if isinstance(x, int):
            return x, None, []
        if isinstance(x, str) and x in env:
            return env[x][0], None, []
        return x, None, []

    def lower_body(self, forms, env):
        st = []
        for form in forms:
            if head(form) == 'let-float':
                env2 = dict(env)
                for b in form[1]:
                    al, ah, sa = self.float_expr(b[1], env2)
                    t = self.local
                    self.local += 1
                    nl, nh = f'fv{t}-l', f'fv{t}-h'
                    st += sa
                    st.append(['set!', nl, al])
                    st.append(['set!', nh, ah])
                    env2[b[0]] = (nl, nh)
                st += self.lower_body(form[2:], env2)
            elif head(form) == 'return-float':
                al, ah, sa = self.float_expr(form[1], env)
                st += sa
                st.append(['set!', 'frh', ah])
                st.append(['ret', al])
                return st
            else:
                al, ah, sa = self.float_expr(form, env)
                st += sa
                st.append(['set!', 'frh', ah])
                st.append(['ret', al])
                return st
        return st

    def is_float_expr(self, x, env):
        if isinstance(x, tuple) and x[0] == 'float':
            return True
        if isinstance(x, int):
            return False
        if isinstance(x, str):
            return x in env
        h = head(x)
        return h in ('f+', 'f-', 'f*', 'f/', 'fneg', 'f=', 'f<', 'f>',
                     'f<=', 'f>=', 'f<>', 'int->f', 'f->int') or (isinstance(h, str) and h in self.sigs)

    def lower_stmt(self, form, env):
        h = head(form)
        if h == 'set-float!':
            al, ah, sa = self.float_expr(form[2], env)
            return sa + [['set!', form[1] + '-l', al],
                         ['set!', form[1] + '-h', ah]]
        if h == 'poke' and len(form) == 3 and self.is_float_expr(form[2], env):
            al, ah, sa = self.float_expr(form[2], env)
            return sa + [['poke', form[1], al]]
        if h == 'while':
            cond = form[1]
            body = form[2:]
            st = []
            for x in body:
                st += self.lower_stmt(x, env)
            return [['while', cond] + st]
        return [form]


def main():
    forms = parse(open(sys.argv[1]).read())
    fl = FloatLower()
    for f in forms:
        if head(f) == 'define-float' and isinstance(f[1], list):
            fl.sigs[f[1][0]] = f[1][1:]
    runtime = parse(HELPER_SOURCE)

    for g in GLOBALS:
        print_form(['define', g, 0])
    for f in runtime:
        print_form(f)

    for f in forms:
        h = head(f)
        if h == 'define-float' and isinstance(f[1], str) and len(f) >= 3:
            name = f[1]
            al, ah, sa = fl.float_expr(f[2], fl.vars)
            print_form(['define', name + '-l', 0])
            print_form(['define', name + '-h', 0])
            for s in sa:
                print_form(s)
            print_form(['set!', name + '-l', al])
            print_form(['set!', name + '-h', ah])
            fl.vars[name] = (name + '-l', name + '-h')
        elif h == 'define-float' and isinstance(f[1], list):
            sig = f[1]
            name = sig[0]
            params = sig[1:]
            env = {}
            byte_params = []
            for p in params:
                env[p] = (p + '-l', p + '-h')
                byte_params += [p + '-l', p + '-h']
            st = fl.lower_body(f[2:], env)
            print_form(['defun', name, byte_params, ['begin'] + st])
        else:
            for s in fl.lower_stmt(f, fl.vars):
                print_form(s)


if __name__ == '__main__':
    main()
