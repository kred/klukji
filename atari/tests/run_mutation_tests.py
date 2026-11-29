#!/usr/bin/env python3
"""Small mutation check against the current unit + semantic suites.

Each mutant is compiled in an isolated copy so the production compiler is
never modified. A mutant is killed if either suite fails.
"""
import os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.dirname(ROOT)
TMP = os.path.join(ROOT, "tmp", "mutation")
BASE = os.path.join(TMP, "base")

MUTANTS = [
 ("bne-opcode", '(define (bne! label) (long-branch! #xF0 label))',
                 '(define (bne! label) (long-branch! #xD0 label))'),
 ("relative-fixup", '(- target (+ lo-position 1))', '(- target (+ lo-position 2))'),
 ("fold-minus", '((-)  (set! value (platform-bitwise-and (- a b) #xFF)))',
                '((-)  (set! value (platform-bitwise-and (- b a) #xFF)))'),
 ("value-classifier", '(if (or (platform-exact-int? expr) (char? expr) (symbol? expr) (expression-form? expr))',
                      '(if (expression-form? expr)'),
 ("or-variadic", '''(for-each
                  (lambda (e)
                    (lda-zp! TEMP1) (bne! done)
                    (compile-expr e) (sta-zp! TEMP1))
                  (cddr expr))''', ''),
 ("call-conflicts", '''(define (call-conflict? a b graph)
  (or (reachable? a b graph) (reachable? b a graph)
      ;; Dynamic funcall may target any procedure used as a value, so both
      ;; the caller and the target must not alias any other procedure.
      (memv a funcall-procedures)
      (memv b funcall-procedures)
      (assoc a used-procedure-ids)
      (assoc b used-procedure-ids)))''',
                    '(define (call-conflict? a b graph) #f)'),
 ("screen-bound", '(lda-zp! TEMP1) (cmp-imm! 24) (bcs! invalid)',
                  '(lda-zp! TEMP1) (cmp-imm! 23) (bcs! invalid)'),
 ("bank-mask", '(and-imm! #xC3)\n           (ora-zp! TEMP2)', '(and-imm! #xC0)\n           (ora-zp! TEMP2)'),
 ("let-restore", '(set! let-next saved-next)', '#t'),
 ("let-arena", '(when (>= next let-limit)', '(when (> next let-limit)'),
]

def prepare():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(BASE)
    shutil.copy(os.path.join(ATARI, "compiler.scm"), BASE)
    for f in ("build-game", "compiler-tests", "hw-lib.scm", "tetris-atari.scm"):
        src = os.path.join(ATARI, f)
        if os.path.exists(src):
            shutil.copy(src, BASE)
    t = os.path.join(BASE, "tests")
    os.makedirs(t)
    for f in ("run_semantic_tests.py", "emu6502.py", "empty.scm"):
        shutil.copy(os.path.join(ROOT, f), t)

def run_suite(mutant_dir):
    for cmd in (["./compiler-tests"], [sys.executable, "tests/run_semantic_tests.py"]):
        r = subprocess.run(cmd, cwd=mutant_dir, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        if r.returncode != 0:
            return False
    return True

def main():
    prepare()
    killed = 0
    rows = []
    for name, old, new in MUTANTS:
        d = os.path.join(TMP, name)
        shutil.copytree(BASE, d)
        p = os.path.join(d, "compiler.scm")
        s = open(p).read()
        if old not in s:
            rows.append((name, "UNMATCHED", False))
            continue
        open(p, "w").write(s.replace(old, new, 1))
        alive = run_suite(d)
        if not alive:
            killed += 1
        rows.append((name, "KILLED" if not alive else "SURVIVED", not alive))
        print(("KILLED   " if not alive else "SURVIVED ") + name)
    shutil.rmtree(TMP)
    total = len(rows)
    print(f"---\\nmutation: {killed}/{total} killed ({100*killed/total:.0f}%)")
    return 1 if killed < total * 0.8 else 0

if __name__ == "__main__":
    sys.exit(main())
