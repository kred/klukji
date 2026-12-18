# 7. Memory, addresses, and banking

A 6502 program is never far from memory. The good news is that the compiler
gives you clean primitives for the common cases. The bad news is that the
address space is finite and zero page is especially precious.

## The address space

The 6502 sees 64 KB, `$0000-$FFFF`. On an Atari XL/XE:

- `$0000-$00FF` is zero page, fast one-byte addresses.
- `$0100-$01FF` is the hardware stack.
- `$0200-$07FF` is low RAM; DOS 2.5 uses `$0700-$1CFB` when resident, while
  page 6 (`$0600-$06FF`) stays free for user programs.
- `$0800-$9FFF` is general RAM (with the screen/font/PMG occupying the upper
  part).
- `$A000-$BFFF` is RAM unless a cartridge is mapped there.
- `$C000-$CFFF` is boot/ROM on the XL/XE; writes are ignored and reads return
  ROM contents, so code, fonts, tables, and data must not live there.
- `$D000-$D7FF` is hardware (GTIA, ANTIC, POKEY, PIA).
- `$D800-$DFFF` is the OS floating-point ROM.
- `$E000-$FFFF` is the OS ROM.

The project's exact map is in the [Atari Reference](../reference/atari.md).
The important program regions are:

```text
$0600  word/string scratch and heap pointer (through $0617)
$0618  closure call state (through $061A)
$0620  funcall argument block (through $062B)
$0800  board
$0900  shape table
$0940  sequencer state, display builder, effects
$0A00  packed music score
$0B00  closure table
$2000  code
$7000  Klukji heap (when used)
$8000  visible screen
$8800  font
$8C00  display list
$9000  PMG
$D4    OS float registers FR0/FR1
$D800  OS floating-point ROM
```

## Literal addresses: `peek`, `poke`, `abyte`, `aset!`

The simplest memory access uses a literal address:

```scheme
(define color 0)
(set! color (peek 53270))   ; read GTIA COLPF0
(poke 53270 44)             ; write GTIA COLPF0
```

`peek` and `poke` require a literal absolute address. The compiler emits a
direct load or store, which is fast and compact.

For a table with an 8-bit index, use `abyte` and `aset!`:

```scheme
(define i 0)
(set! i (abyte 2048 5))     ; board[5]
(aset! 2048 5 1)            ; board[5] := 1
```

`abyte` and `aset!` take a literal base address and a runtime index. The index
is an 8-bit value; the compiler emits absolute indexed addressing. The base is
still fixed, which is what makes the code small.

`screen!` is the special case for screen memory:

```scheme
(screen! row col code)
```

It computes `$8000 + row*40 + col` with clipping. The screen pointer is shared
through `$CF/$D0`, so double buffering can switch between `$8000` and `$8400`
without changing every call site.

## The heap and floating point

Lists, `(vector ...)`, quoted lists, and float literals allocate from a 4 KB
bump heap at `$7000-$7FFF`:

```text
$7000  first heap object
$060A  heap pointer
$8000  one past the last valid heap byte
```

`cons` and the other constructors call `%%alloc`. It returns the old heap
pointer and advances by the requested size. If the new pointer would reach
`$8000`, it returns `0`. There is no free and no garbage collector, so a
long-running program must allocate carefully.

Heap objects are tagged:

```text
0  cons     tag, car lo/hi, cdr lo/hi
1  string   tag, length lo/hi, bytes
2  vector   tag, length lo/hi, 16-bit elements
3  float    tag, six-byte Atari FP value
```

String literals and `#(...)` literals are emitted in the code segment, not the
heap. They are immutable. Use `(vector ...)` when you need `vector-set!`.

Floats call the Atari OS decimal floating-point package. `FR0` is at
`$D4-$D9`, `FR1` at `$E0-$E5`, and the routines are at `$D800-$DB28`. A float
operation copies two heap floats into `FR0`/`FR1`, calls the ROM routine, and
allocates a new heap float for the result. Float programs therefore require
the Atari OS; the small semantic-test CPU does not have the FP ROM.

When the compiler uses heap features, generated code must end below `$7000`.
The linker checks this. The current Tetris build ends at `$6EA0` and does not
use the heap.

## Computed addresses: `mem-read` and `mem-write`

Sometimes the page is computed at runtime. The pair:

```scheme
(mem-read page offset)
(mem-write page offset value)
```

builds the address `page*256 + offset`. Both operands are 8-bit expressions, so
the address can range over `$0000-$FFFF`. This is what the bank library uses:

```scheme
(mem-write (+ page 64) off value)   ; $4000 + page*256 + off
```

The literal-base primitives are faster, but `mem-read`/`mem-write` are the
natural choice for data-driven addresses such as banked pages or a screen
pointer held in a variable.

## Tables

The game's shape table is a compact example. Seven pieces, four rotations, four
cells per piece. Each cell is a 4-bit pair `(dx << 2) | dy`, and two cells are
packed into one byte. The table is 56 bytes at `$0900`. A lookup is:

```scheme
(define (piece-byte type rot cell)
  (set! bx (+ (* type 16) (+ (* rot 4) cell)))
  (set! by (abyte 2304 (quotient bx 2)))
  (if (even? bx)
      (set! by (quotient by 16))
      (set! by (band by 15)))
  (return (+ (* (quotient by 4) 16) (band by 3))))
```

The table is read-only data written during initialization; no lists or vectors
are needed. This is a recurring pattern in 8-bit code: pack data, index it with
arithmetic, and keep it byte-sized.

## Zero page

Zero page is the fast 256-byte region at `$0000-$00FF`. The compiler reserves:

| Range | Use |
|---|---|
| `$80-$83` | expression temporaries |
| `$84-$CE` | user globals, byte/word parameters, let arenas |
| `$CF/$D0` | screen pointer (high byte, low byte always 0) |
| `$D1-$D3` | closure runtime (next id, pointer, argument block pointer) |
| `$D4-$E5` | OS FP registers FR0/FR1 (float programs) |
| `$E6-$FF` | OS FP workspace (float programs) |

The exact user range is an allocation detail; the compiler reports how many
bytes are used and fails if it runs out. Word variables and word parameters
consume two bytes. The current game uses 73 of 75 user bytes (`$84-$CE`, last
byte `$CC`).
Zero-page exhaustion is a real design constraint, not a theoretical one.

Word-expression scratch, string runtime scratch, and the heap pointer live
outside zero page in page 6 at `$0600-$0617`. Closure call state is at
`$0618-$061A`, and the `funcall` argument block is at `$0620-$062B`. DOS 2.5
owns `$0700-$1CFB`, so page 6 is the safe home for this runtime scratch.

When you add a feature, prefer reusing a small set of scratch globals over
declaring many new ones. The game uses `si`, `sj`, `bx`, `by`, and `t0`-`t7`
for short-lived work. These are ordinary globals shared by convention: only
leaf loops use them, or the caller resets them before the next use. Call-graph
coloring applies to parameter slots and `let` arenas, not globals.

## Banked memory

A stock 64 KB machine has no free RAM above the screen. 130XE, RAMBO, and
Compy 320XE machines have extra RAM that appears in the `$4000-$7FFF` window
when a bank is selected. The compiler and library support three models:

| Build model | Machines |
|---|---|
| `xl` / `atari800` | 64 KB, no banking |
| `xe` / `130xe` | Atari 130XE |
| `rambo` | RAMBO expansions |
| `320xe` | Compy-Shop 320XE |

Build with:

```sh
./build-game -m xe hw-lib.scm tetris-atari.scm game.xex
```

The bank API:

```scheme
(call bank-init)                 ; clear the page bitmap
(call bank-alloc bank)           ; page 0..63, or 255 if full
(call bank-free bank page)
(call bank-read bank page off)   ; byte
(call bank-write bank page off value)
(call bank-fill bank page off count value)
```

`bank-read`, `bank-write`, and `bank-fill` live below `$4000` and restore the
base bank before returning, so callers above `$4000` are safe. Direct `bank!`
is rejected at or above `$4000`; it would pull the running code out of memory.
The low-level `bank!`/`bank-base!` forms exist for code that is known to be
safe, such as the library routines themselves.

`peek-page` and `poke-page` provide raw `$4000 + page*256 + off` access without
the allocator. They are compiler primitives; use them only when you understand
the bank state.

## The `$8000` boundary

The generated code starts at `$2000`. The screen, font, display list, bank
map, and PMG memory live above `$8000`; heap-using programs also reserve
`$7000-$7FFF`. The linker rejects code that grows into those regions. The
current game ends at `$6EA0`, leaving 352 bytes before the heap and about
4.3 KB before `$8000`. Watch this budget when adding features; a few hundred
bytes per feature adds up quickly.

Part of that headroom comes from the compiler's late passes. Whole-program
dead procedure elimination removes library routines the game never reaches.
The second pass decodes the generated instructions with symbolic labels,
relaxes long branches, removes redundant stack and load instructions, and then
recomputes every address. Both passes are conservative and covered by the
same semantic and emulator tests; the game source does not need to change to
benefit from them.

## What you learned

- `peek`/`poke` use literal addresses; `abyte`/`aset!` use a literal base and
  an 8-bit index.
- `mem-read`/`mem-write` build an address from page and offset bytes.
- Zero page is a finite, shared resource; the compiler diagnoses exhaustion.
- Banked memory is available on expanded machines through a safe library API.
- Packed tables and fixed memory layouts are normal on an 8-bit machine.

## Try it

1. Fill the 200-byte board with a pattern using `aset!`.
2. Read it back with `abyte` and count non-zero cells.
3. Use `mem-read`/`mem-write` to copy a byte from page 8 to page 9.
4. Build the game for `-m xe` and inspect the bank API code in
   `atari/hw-lib.scm`.
