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

1. Fit Stage 0 under DOS 2.5. The listing has ~1 KB free without DOS;
   the code buffer and symbol tables need roughly 8-9 KB of reduction.
   Options measured in `atari/basic/README.md`: string code buffer,
   packed symbol metadata, smaller hash tables, fewer symbols.
2. Write K0 in S0 (`selfhost/k0/k0.s0`): reader, symbol table, codegen,
   XEX writer, driver. K0 must stay under 24 KB of generated code.
3. Bootstrap K0 with the BASIC compiler and verify K0-compiles-K0
   byte identity.
4. Add the `jsr` end-to-end probe (CIO vector) and the DOS/hardware run.
