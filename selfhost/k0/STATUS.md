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
