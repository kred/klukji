#!/usr/bin/env python3
"""Lower invert-branch-op from atari/compiler.scm to the bootstrap dialect.

Quoted opcode symbols become small integer ids; the case datums use the same
ids.  The failure path records an error instead of formatting a host string.
Usage: lower-invert.py OUTPUT.scm MAP.txt
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "atari", "compiler.scm")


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
        if c == "'":
            yield "'"
            i += 1
            continue
        j = i
        while j < n and not text[j].isspace() and text[j] not in "()'":
            j += 1
        yield text[i:j]
        i = j


def parse(text):
    stack = [[]]
    quotes = []
    quote = False
    for tok in tokenize(text):
        if tok == "'":
            quote = True
            continue
        if tok == '(':
            stack.append([])
            quotes.append(quote)
            quote = False
        elif tok == ')':
            done = stack.pop()
            if quotes.pop():
                done = ['quote', done]
            stack[-1].append(done)
        else:
            if tok.lstrip('-').isdigit():
                tok = int(tok)
            form = ['quote', tok] if quote else tok
            quote = False
            stack[-1].append(form)
    if len(stack) != 1:
        raise SystemExit("unbalanced source")
    return stack[0]


def extract(text, name):
    start = text.index('(define (' + name + ' ')
    depth = 0
    for i in range(start, len(text)):
        if text[i] == '(':
            depth += 1
        elif text[i] == ')':
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise SystemExit("unterminated definition: " + name)


def symbols(form, out):
    if not isinstance(form, list):
        return
    if form and form[0] == 'quote' and len(form) == 2 and isinstance(form[1], str):
        out.add(form[1])
    if form and form[0] == 'case':
        for clause in form[2:]:
            if isinstance(clause, list) and clause and isinstance(clause[0], list):
                for datum in clause[0]:
                    if isinstance(datum, str):
                        out.add(datum)
    for x in form:
        symbols(x, out)


def transform(form, ids):
    if not isinstance(form, list):
        return form
    if form and form[0] == 'quote' and len(form) == 2:
        return ids[form[1]]
    if form and form[0] == 'fail':
        return ['set!', 'err', 1]
    if form and form[0] == 'case':
        key = transform(form[1], ids)
        clauses = []
        for clause in form[2:]:
            if not isinstance(clause, list) or not clause:
                continue
            head = clause[0]
            body = [transform(x, ids) for x in clause[1:]]
            if head == 'else':
                body = body + [['return', 0]]
                clauses.append(['else'] + body)
            elif isinstance(head, list):
                datums = [ids[x] if isinstance(x, str) else x for x in head]
                if len(body) == 1:
                    body = [['return', body[0]]]
                clauses.append([datums] + body)
        return ['case', key] + clauses
    return [transform(x, ids) for x in form]


def emit(form, out):
    if isinstance(form, list):
        return '(' + ' '.join(emit(x, out) for x in form) + ')'
    return str(form)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    outpath, mappath = sys.argv[1:]
    source = open(SOURCE).read()
    text = extract(source, 'invert-branch-op')
    form = parse(text)[0]
    found = set()
    symbols(form, found)
    # Stable ids: opcode order from the source, NOP last.
    order = [s for s in ['BPL', 'BMI', 'BVC', 'BVS', 'BCC', 'BCS', 'BNE',
                         'BEQ', 'NOP'] if s in found]
    ids = {name: i + 1 for i, name in enumerate(order)}
    ids['NOP'] = 0
    native = transform(form, ids)
    native[0] = 'define-abs'
    native[2:] = [native[2], ['return', 0]]
    lines = ['(define-abs err 0)', emit(native, None)]
    for i in range(1, 9):
        lines.append(f'(poke {1535 + i} (call invert-branch-op {i}))')
    lines.append('(poke 1544 (call invert-branch-op 0))')
    lines.append('(poke 1545 err)')
    lines.append('(label DONE) (goto DONE)')
    open(outpath, 'w').write('\n'.join(lines) + '\n')
    with open(mappath, 'w') as f:
        for name in order:
            f.write(f'{name} {ids[name]}\n')
    print('lowered invert-branch-op:', ', '.join(f'{n}={ids[n]}' for n in order))
    return 0


if __name__ == '__main__':
    sys.exit(main())
