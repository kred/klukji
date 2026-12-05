# K0 status

Stage 0 (`atari/basic/S0BAS.LST`) now implements the S0 subset documented
in `S0.md`:

- tokenizer, symbol table, two-pass codegen, XEX writer
- `define`, `defun`, parameters, calls
- `set!`, `if`, `while`, `begin`
- `+ - 1+ 1- < > = and or not band bor bxor shl shr`
- `peek`, `poke`, `aset!`, `abyte`, `screen!` (read/write), `jsr`
- globals `$0400-$05FF`, expression temp `$0600`, parameter slots
  `$0700-$07FF`, code `$2000-$7FFF`

Evidence:

```text
python3 selfhost/k0/run-cio-probe.py
cio-probe: first source byte = $3B (expect $3B)
```


```text
python3 selfhost/k0/run-s0-tests.py
ok   beginproc
ok   core
ok   forward
ok   hello
ok   memory
ok   procs
ok   screen
s0-tests: 7/7 passed
```

Open items, in order:

1. Confirm Stage 0 under DOS 2.5. The code buffer and hash tables are
   now BASIC strings; free memory is 8,620 bytes without DOS, which
   should leave roughly 3 KB after DOS. Remaining ideas if needed:
   fewer symbols, name pools, compact listing lines.
2. Write K0 in S0 (`selfhost/k0/k0.s0`): reader, symbol table, codegen,
   XEX writer, driver. K0 must stay under 24 KB of generated code.
3. Bootstrap K0 with the BASIC compiler and verify K0-compiles-K0
   byte identity.
4. Add the DOS/hardware run.


## K0 minimal milestone

K0 now has its own CIO reader, integer parser, poke emitter and XEX writer.
Built by the BASIC compiler, it compiles `hello.s0`:

```text
python3 selfhost/k0/build-k0.py
K0BASIC.XEX: 2376 bytes
k0: hello XEX sets $0600 = 7 (expect 7)
```

The next step is the full S0 front end in K0 (keywords, symbols, two passes,
procedures, control flow), then K0 compiling `k0.s0` itself.


## M2: tokenizer, symbols, expressions, define/set!/poke

`selfhost/k0/k0m2.s0` replaces the fixed poke parser with:

- a token scanner (keywords, integers, symbols, comments),
- a 128-entry column-major symbol table (global addresses),
- expression codegen for `+ - 1+ 1- < > = and or not`,
- branch fixups, `define`, `set!`, `poke`.

Stage 0 was extended to multi-line forms, 160 symbols, 48 labels, and a
nested-`abyte` base stack.

```text
python3 selfhost/k0/run-s0-tests.py
s0-tests: 8/8 passed

K0M2.XEX: 9349 bytes
m2-core.s0 -> pokes $0900..$0909 = [8,6,9,7,1,0,1,1,1,1]
```

Next: `if`/`while`/`begin`, then `defun`/parameters/calls with the
two-pass procedure layout.


## M3a: control flow

K0M2 now tokenizes and compiles `if`, `while`, `begin`, with relative
branches plus 16-bit `JMP` fixups. Stage 0 is at 192 symbols; S0 8/8.

```text
K0M3.XEX: 11921 bytes
m3-test.s0 -> $0900 = 12   (if 7, while to 10, begin +2)
```

Next: `defun`/parameters/calls and the two-pass procedure layout.


## M3b: procedures, two-pass layout, self-compile

`selfhost/k0/k0m4.s0` is the current K0.  It adds:

- `defun`, parameters (static per-procedure slots), calls, forward calls,
  entry JMP + zero loop + `RTS`,
- two passes with pass-1 procedure addresses checked in pass 2,
- multi-line forms (paren-balanced accumulation across input lines),
- `aset!`, `abyte`, `jsr`, `ldx`,
- keyword matchers for `aset! abyte jsr ldx`,
- nested `if/else` dispatch for `genop1/genop2/st1/st2/misc` so nested
  compiles cannot retrigger an outer keyword branch.

Stage 0 is at 224 symbols.  K0M4 built by Stage 0 is 16,455 bytes and
221 symbols.

Evidence:

```text
python3 selfhost/k0/run-s0-tests.py
s0-tests: 8/8 passed

python3 selfhost/k0/run-m4-tests.py atari/tests/tmp/k4/K0M4.XEX
m4-tests: 23/23 passed

python3 selfhost/k0/self-compile.py ...
OK: atari/tests/tmp/self/OUT.XEX 16487 bytes, steps 74000000
```

The self-compiled image (`K0SELF.XEX`, 15,682 bytes) now reads source
input, but still fails.  Instrumenting each form (windowed to 255 forms
because `lg` is a byte) showed that pass-1 and pass-2 form sizes match;
the earlier "drift" was the window wrapping and overwriting the first
entries.  Two real bugs were fixed while chasing it:

- `genab` used `tal/tah`, the same scratch as `setf`/`pokef` targets, so
  `(set! ch (abyte 2048 0))` stored into `$0800` (the CIO byte buffer)
  instead of `ch`.  `genab` now uses `ml/mh`.
- `if1b`/`if2b` consulted the global `he`, which nested `if`s overwrite;
  they now read the saved `HE[ip]`.

That else-join bug is fixed.  The cause was the global `st` flag:
nested `statf` calls clear it, so the outer `statf` fell through to
`genexp` and consumed the else's `(begin` header.  `statf` now decides
expression-vs-statement from `sop` before dispatching and no longer uses
`st3`.  `m4-elsebegin.s0` now returns 9 and the suite is 24/24.

The self-built `K0SELF` (16,487 bytes) now reads the whole source,
compiles `m4-test.s0` to a working 55-byte XEX, and passes 14/23 K0
tests.  All failures are `if`/`while` programs: K0SELF emits branch/JMP
labels that target `cll+0` (label id 0) instead of the placed labels.
`newlab`, `place`, `if1a` and `if1b` in K0SELF all look correct
individually, so the next step is to trace the label id/`ip` used by
`br`/`jmp` while K0SELF compiles `m4-if.s0`.


Key fixes found on the way to the self-compile:

- `symadd2` stored name columns 4-7 at the wrong offsets (>4-char names),
- keyword dispatch checked only token values, so symbols with ids 2/3/etc.
  were compiled as `set!`/`poke`,
- `beginf`/`wh2` shared the `go` flag, so nested control stopped the outer
  loop,
- `defun` code was flushed before fixups were applied,
- `genexp` chained independent `if`s on a moving `tp`,
- `and`/`or`/`not` labels were stored in `nlab`/`bn` and clobbered by
  nested expressions (now a small label stack at `$1BA8`),
- `misc` ran after a nested `begin`, recompiling the inner keyword,
- `if` with an else sent the false path to the then label,
- `br` never stored fixup kind 1, so branches were patched as absolute
  16-bit addresses (the direct cause of the first broken K0SELF).

Next: finish the self-built compiler (store after `if` in `begin`, then
byte-identical second generation), then Tetris lowering and DOS 2.5.
