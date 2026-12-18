# Abacus: a 40-column spreadsheet

![Abacus with a small price sheet](../images/abacus.png)

*Abacus showing labels, numbers, and formulas. The selected cell is D2; the
line above the status bar shows its formula.*

Abacus is a small spreadsheet for the Atari XL/XE. It uses the same 40×24
mode-2 screen, OS ROM font, inverse bars, and DOS 2.5 CIO path as Scribe, but
the data model is a grid rather than a document. Six columns (A–F) and
eighteen rows (1–18) fit on one screen.

The point of the program is to show a complete, useful application in the
project Scheme subset: a screen editor, a small expression parser, a cached
evaluator with cycle detection, and a human-readable file format.

## Build and run

From the repository root:

```sh
make abacus
atari800 -xl -nobasic -run atari/abacus.com
```

Or from `atari/`:

```sh
make abacus.com
atari800 -xl -nobasic -run abacus.com
```

The program is linked at `$2000`. The current host build is 19,969 bytes of
code and ends at `$6E00`; the K0 build ends at `$987F` below its `$9900`
limit. The screen is at `$9E00`, and cell storage starts at `$A300`. It uses
72 of the 75 zero-page bytes.

## Keys

| Key | Action |
| --- | --- |
| Arrows | Move the selected cell |
| Return | Edit the selected cell |
| Printable character | Start a new cell value with that character |
| Backspace | Clear the selected cell |
| Return (while editing) | Commit the edit and recalculate |
| Esc (while editing) | Cancel the edit |
| `Ctrl+S` | Save; asks for a filename |
| `Ctrl+O` | Open; asks for a filename |
| `Ctrl+N` | New, empty sheet |
| `Ctrl+R` | Recalculate every cell |
| `Ctrl+H` | Show a one-line help reminder |
| `Ctrl+Q` | Stop with the "press RESET" message |

The filename prompt starts with the current name. Type over it, use Backspace,
or press `Ctrl+U` to clear it. Return accepts the name and Esc cancels.

## Screen layout

```text
row 0       inverse title bar: ABACUS, current filename, modified marker
row 1       column headers A-F
rows 2-19   18 data rows, six 6-character columns
row 20      inverse edit line: cell reference and cell contents/formula
row 21      selected cell value, or LABEL/ERR
row 22      inverse command bar
row 23      inverse message/help line
```

The selected cell is drawn in inverse video. Numbers are right-aligned; text
labels are left-aligned. The status line shows `LABEL` for a text cell,
`ERR` for a formula error, and the computed number otherwise.

## Cells and formulas

A cell can contain:

- a **number**, such as `12` or `0`;
- a **label**, any text that starts with a letter, such as `PENS` or `TOTAL`;
- a **formula**, starting with `=`, such as `=B2*C2` or `=SUM(B2:B3)`.

Formulas support:

| Form | Meaning |
| --- | --- |
| `=A1+B2`, `=A1-B2`, `=A1*B2`, `=A1/B2` | arithmetic |
| `=(A1+B2)*2` | parentheses and unary minus |
| `=ABS(A1)` | absolute value; usable inside a larger expression |
| `=SUM(A1:A6)` | sum of a rectangular range |
| `=AVG(A1:A6)` | integer average of a range |
| `=MIN(A1:A6)` | smallest value in a range |
| `=MAX(A1:A6)` | largest value in a range |

A range is written `first:last`, for example `B2:B3` or `A1:C4`. The four
range functions must be the **whole formula**; they cannot be combined with
other operators. `ABS` is an ordinary expression and can appear inside one.

A label used in a formula reads as zero. Numeric values are signed 16-bit
integers, from -32767 to 32767. Division truncates toward zero. Division by
zero, a malformed formula, an unknown function, or a self-referential cell
produces `ERR` in the cell. An error propagates to any formula that refers to
it.

Cells are evaluated on demand and cached. A visiting flag detects cycles, so
`A1 = =A1` shows `ERR` instead of looping. Committing an edit or pressing
`Ctrl+R` clears the cache and recalculates every non-empty cell.

## File format

`Ctrl+S` writes one line per non-empty cell:

```text
A1,ITEM
B1,QTY
B2,12
D2,=B2*C2
B4,=SUM(B2:B3)
```

The file is ordinary ATASCII text with `$9B` line endings. An existing file is
truncated. `Ctrl+O` reads the same format, ignores malformed lines, clears the
sheet, and recalculates. The default name is `D1:SHEET.SHT`, but any DOS
filename can be typed at the prompt.

## Design notes

The 108 cells are stored in fixed memory, 16 bytes each, at `$A300`. Values,
flags, and the edit buffer live in the following pages. Cell lookup uses page
arithmetic instead of a 16-bit multiply:

```text
page   = 163 + cell / 16
offset = (cell & 15) * 16
```

The evaluator is a recursive-descent parser over one cell's text. It uses a
small set of parser globals, saves them around nested cell evaluation, and
stores computed values in the value table. The range functions are handled
before the general expression parser so that a sweep over other cells cannot
disturb an expression that is already in progress.

There is no heap allocation and no floating point. The whole program is
self-contained 6502 code and ordinary RAM tables.

## Limits and next steps

- Six columns and eighteen rows only.
- At most 15 characters per cell.
- Signed 16-bit integers; no decimals, dates, or currency formatting.
- Range functions must be whole formulas; no `=SUM(A1:A6)*2`.
- No copy/fill, sorting, protected cells, or undo.
- Labels are not right-aligned and are limited to the six-character column.
- No floating point or Atari OS FP package calls.

Natural next steps are column-width changes, copy/fill, a formula bar that can
edit longer expressions, and optional fixed-point or FP values.

## Tests

```sh
make test-abacus
make test-real-apps   # needs atari800, atr, selfhost/dos25.atr
```

The headless test builds `abacus.com`, runs it in the project's 6502
interpreter with the CIO harness (raw keys in `CH`, OS `K:` translation in
`CioFiles`), and checks editing, arithmetic, every range function, labels,
error cells, cycle detection, save/load, save-as, Esc, and the help reminder.
`make test-real-apps` drives the real host binary under DOS 2.5 with keyboard
playback: typing cells and formulas, moving with the arrows, saving the sheet,
and checking the fetched file and clean disk.

## See also

- [Scribe](scribe.md) — the text editor that established the mode-2/CIO pattern
- [Easel](easel.md) — the four-colour paint program
- [Library Reference](../reference/library.md) — text and CIO helpers
- [Language Reference](../reference/language.md) — the subset used by the source
