# Klukji documentation

This directory contains the documentation for Klukji. The top-level
[README](../README.md) is the quick start; everything below is for readers who
want to understand or extend the system.

## Start here

- **[The Book](book/README.md)** — a guided, beginner-friendly tour. It assumes
  no 6502 or Atari experience and ends with a complete Tetris case study.
- **[Language Reference](reference/language.md)** — every supported form,
  semantic rule, and limit.
- **[Library Reference](reference/library.md)** — complete hardware API.
- **[Atari Reference](reference/atari.md)** — memory map, display modes,
  registers, colors, PMG, POKEY, and banking.

## Implementation guides

- **[Compiler Internals](compiler.md)** — pipeline, ABI, code generation,
  closures, tail calls, and XEX layout.
- **[Tetris Guide](tetris.md)** — game architecture, rendering, audio, PMG
  mask, and source tour.
- **[Scribe](apps/scribe.md)** — the 40-column screen editor: keys, document
  model, CIO file I/O, filename prompt, and current limits.
- **[Abacus](apps/abacus.md)** — the 6×18 spreadsheet: labels, formulas,
  range functions, evaluation, and the text file format.
- **[Easel](apps/easel.md)** — the four-colour paint program: mode-E canvas,
  PMG cursor, tools, flood fill, and `.MIC` pictures.
- **[Atari 8-bit Programming Notes](reference/atari-programming-notes.md)** —
  source-backed hardware, 6502, editor-design, and verification notes.
- **[Testing](testing.md)** — suites, emulator probes, monitor recipes, and
  mutation testing.
- **[Project History](history.md)** — milestones and design decisions.

## Conventions used in the docs

- Addresses are hexadecimal with a `$` prefix: `$D200`.
- Decimal values are written without a prefix: `53760`.
- `A..B` and `$A-$B` are inclusive ranges.
- “Screen coordinates” mean character columns and rows (40×24), not pixels.
- “Cell” means one 4×8 mode-4 character cell.
- “PF0/PF1/PF2” mean the GTIA playfield color registers; “COLBK” is the
  background.
- Code snippets are written in the supported Scheme subset, not host CHICKEN
  Scheme. Host-side Python is only used by the test runner.

When in doubt, the source and the tests are the authority:

```sh
make test
make test-emulator
make test-mutation
```
