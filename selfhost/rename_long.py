#!/usr/bin/env python3
"""Give long Klukji identifiers unique eight-character names.

The Atari compiler stores names in eight bytes.  This script renames only
identifiers that are longer than eight characters or whose first eight
characters collide with another definition.  Short local variables keep
their names, so the result stays recognizable and self-compiles.
"""
import re, sys

MAP = {
 'collect-proc':'c-colp','collect-var':'c-colv',
 'compile-var':'c-var','compile-word-var':'c-wvar','compile-word':'c-word',
 'compile-word-stmt':'c-wstmt','word-test':'w-test','word-list1':'w-lst1','next-word':'nxt-w',
 'compile-expr':'c-expr','compile-stmt':'c-stmt','compile-proc':'c-proc',
 'compile-defs':'c-defs','compile-pass':'c-pass',
 'emit-save':'e-save','emit-save-rt':'e-srt','emit-restore':'e-rest',
 'emit-rest-rt':'e-rrt','emit-branch':'e-br','emit-runtime':'e-run',
 'slabel-addr':'sl-adr','slabel-add':'sl-add','slabel-find':'sl-fnd',
 'stmt-set':'s-set','stmt-setw':'s-setw','stmt-return':'s-ret',
 'stmt-returnw':'s-retw','stmt-label':'s-lab','stmt-goto':'s-goto',
 'stmt-while':'s-whl','stmt-begin':'s-beg','stmt-when':'s-when',
 'stmt-unless':'s-unl','stmt-poke':'s-poke','stmt-aset':'s-aset',
 'stmt-memwrite':'s-memw','stmt-cond':'s-cond',
 'def-count':'d-cnt','proc-count':'p-cnt','glob-count':'g-cnt',
 'local-count':'l-cnt','local-next':'l-nxt','cur-params':'c-parm',
 'label-seq':'l-seq','bind-count':'b-cnt','slabel-count':'sl-cnt',
 'init-addr':'i-addr','total-size':'t-size','frame-next':'f-nxt',
 'name-store':'n-stor','make-names':'m-names','close-out':'cl-out',
 'reset-tok':'r-tok','next-token':'n-tok','def-word?':'d-word?',
 'label-new':'l-new','label-def':'l-def','local-find':'l-find',
 'glob-find':'g-find','proc-find':'p-find','local-add':'l-add',
 'find-byte-var':'f-var','store-var':'st-var','store-word-var':'st-wvar',
 'expr-band':'x-band','expr-zero':'x-zero','expr-peek':'x-peek',
 'expr-abyte':'x-abyt','expr-memread':'x-memr','push-word':'pu-w',
 'word-bytes':'w-byt','word-high':'w-hi','word-compare':'w-cmp',
 'proc-param-addr':'p-padr','expr-wlow':'x-wlo','expr-whigh':'x-whi',
 'save-target':'sv-tgt','glob-init':'g-init','write-hdr':'w-hdr',
 'write-runad':'w-run',
}

def main(src, dst):
    text = open(src).read()
    # longer keys first
    for old in sorted(MAP, key=len, reverse=True):
        new = MAP[old]
        text = re.sub(r'(?<![A-Za-z0-9!?*+/<>=_-])' + re.escape(old) +
                      r'(?![A-Za-z0-9!?*+/<>=_-])', new, text)
    open(dst, 'w').write(text)
    # report remaining long definition names
    names = []
    for m in re.finditer(r'\(define-abs(?:-word)?\s+(?:\(\s*([A-Za-z0-9!?*+/<>=_-]+)|([A-Za-z0-9!?*+/<>=_-]+))', text):
        n = m.group(1) or m.group(2)
        if n not in names: names.append(n)
    bad = [n for n in names if len(n) > 8]
    groups = {}
    for n in names: groups.setdefault(n[:8], []).append(n)
    coll = {k:v for k,v in groups.items() if len(v) > 1}
    print('definitions', len(names), 'long', bad, 'collisions', coll)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
