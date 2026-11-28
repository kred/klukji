# Optimization

Klukji uses two late optimization passes. This document explains why they are
safe, what they save, and how they relate to established Scheme and 6502
practice.

## Is a second pass normal?

Yes. "Second pass" is assembler terminology: pass 1 builds a symbol table and
lays out code; pass 2 emits bytes and resolves fixups. Compilers add
optimization between those steps all the time.

Examples from Scheme and Lisp systems:

- **Scheme 48** has an optional optimizer that translates bytecode to CPS,
  optimizes, translates back, and then runs a pattern-directed peephole pass
  over bytecode. It reuses the bytecode parser and assembler instead of editing
  raw bytes.
- **CLISP** describes its compiler as two passes; pass 2 resolves variables,
  runs peephole simplification to a fixed point, threads jumps, and deletes
  unreferenced code.
- **SBCL** runs IR2 machine-level optimizations (jump threading, dead blocks,
  branch-to-conditional-move, fall-through jump deletion) and then an assembler
  that shrinks variable-length branches with `chooser` records.
- **Chez Scheme**, **CHICKEN**, **Gambit**, **Rabbit**, and **Orbit** all place
  source/CPS optimizations before instruction selection; the assembler handles
  branch ranges and layout. Chez's early peephole optimizer was eventually
  obviated by better instruction selection.
- **LLVM** uses `MachineInstr` records, a `PeepholeOptimizer` pass, and an MC
  assembler with `MCFixup` relaxation.

The common rule is: optimize **instruction records**, not raw bytes. A raw-byte
pass cannot tell an opcode from an operand or inline data. Klukji's first
byte-level optimizer made exactly that mistake and was removed.

## Klukji's passes

### 1. Whole-program dead procedure elimination

After validation, `remove-unused-procedures!` starts from executable top-level
forms and follows:

- direct `call`/`call-word` targets;
- procedure values, including lifted lambda names from `make-closure`;
- `dli!` handlers;
- definers of shared global variables (a procedure-local `define` allocates a
  global zero-page slot in this compiler).

Unreachable definitions are dropped. The compiler then recomputes parameter
slots, let arenas, closure IDs, and recursion cycles for the live program. At the optimizer
milestone this removed 41 definitions; the current feature build removes 59.

Because this is whole-program, a procedure entered by a hard-coded address from
outside the XEX is not supported.

### 2. Instruction-record second pass

`optimize-code!` decodes the emitted bytes into records:

```text
opcode name | operand (numeric or symbolic) | labels | original offset
```

Opcodes are symbolic in the optimizer (`LDA-IMM`, `STA-ZP`, `JMP-ABS`, `RTS`,
...). Numeric bytes exist only in the single `opcode-table` and at the
decode/encode boundary. Membership tests use `memv`, and opcode-table lookups
use `assv`, so the pass does not depend on implementation-specific `eq?`
behavior for numbers or symbols. For example:

```scheme
(define (conditional-branch? op)
  (memv op '(BPL BMI BVC BVS BCC BCS BNE BEQ)))
```

instead of a list of `#x10 #x30 ...` bytes.

Inline string, vector, and float bytes are recorded in `data-ranges` during
emission and copied through as opaque blobs. They are never decoded.

The pass iterates to a fixed point:

1. **Peepholes** — `PHA`/`PLA`, redundant `LDA` after `STA` or a materialized
   constant, `LDA m`/`STA m`, and `CMP`/`CPX`/`CPY #0` → `SEC`. Deletions are
   blocked when any label enters the instruction.
2. **Branch relaxation** — the generator emits every conditional branch as
   `inverse-branch skip; JMP target; skip`. When `target` fits in the signed
   eight-bit range, the branch is inverted again and the `JMP` disappears.
   Shrinking is monotone, so a fixed point finds the maximum set.
3. **Jump cleanup** — thread `JMP` chains, delete `JMP` to the next
   instruction, replace `JMP` to a bare `RTS`/`RTI` with that return, and turn
   `JSR target; RTS` into `JMP target`.
4. **Dead tails** — delete unlabeled instructions after `JMP`, `RTS`, or
   `RTI` up to the next label.

Labels are attached to instructions and move with them. A label on a deleted
instruction is carried to the next live instruction. Relative, absolute,
low-byte, and high-byte fixups are rebuilt from the new layout and checked for
range.

## Measured result

The Tetris source did not change.

```text
before:                 19,503 bytes, $2000-$6C2E, 73/75 zero page
dead procedure pass:    16,254 bytes (41 definitions removed)
second pass:            14,217 bytes, $2000-$5788, 67/75 zero page
saved:                   5,286 bytes (27.1%)
```

Those figures are from the optimizer milestone, before the universal display
builder and interrupt-driven sequencer changed the game. With those features
the current build is:

```text
before second pass:     23,379 bytes
dead procedure pass:    58 definitions removed
second pass:            20,085 bytes, $2000-$6E74, 73/75 zero page
saved:                   3,294 bytes
```

Current second-pass details:

```text
825 branches relaxed
 37 jumps threaded
  1 jump removed
 24 tail calls (JSR+RTS -> JMP)
 78 jump-to-return rewrites
349 peepholes
 29 dead instructions
3,294 bytes saved
```

Second-pass details from the optimizer milestone:

```text
508 branches relaxed
 19 jumps threaded
  2 jumps removed
 22 tail calls (JSR+RTS -> JMP)
 29 jump-to-return rewrites
231 peepholes
 21 dead instructions
2,037 bytes saved after dead procedure elimination
```

## Why not more?

The pass deliberately has no liveness analysis, no alias analysis, and no basic
block reordering. Patterns that need them are left alone:

- `LDA m; CLC; ADC #1; STA m` → `INC m` needs carry/overflow/A liveness.
- `CMP #0` deletion (rather than `SEC`) needs proof that carry is dead on every
  following path; the compiler's greater-than sequence uses both Z and C, so
  the pass only replaces it with `SEC`.
- Hardware reads and writes are never forwarded or removed. POKEY `RANDOM`,
  ANTIC `VCOUNT`, GTIA collision registers, `WSYNC`, and `HITCLR` are volatile.
- Local peepholes assume ordinary RAM and that interrupt handlers preserve
  A and flags, the normal Atari VBI/DLI convention. They never touch zero-page
  hardware shadows or code bytes.
- The layout changes, so hard-coded code addresses or self-modifying patches
  into the generated image are not supported.
- Basic block reordering and far-branch trampolines can shorten more branches
  but require a CFG and address-taken analysis.

Future work, in value order:

1. Basic-block placement so more branches fit in ±127.
2. Shared trampolines for far branches.
3. Flag/carry liveness for `INC`/`DEC` and `CMP #0` deletion.
4. 16-bit increment/decrement and compare-to-zero sequences.
5. Store-run tables for large constant-filled regions such as fonts and title
   layouts.

## References

Scheme and Lisp compilers:

- [Scheme 48 paper](https://prescheme.org/papers/tractable-native-code-scheme-system.pdf)
- [CLISP compiler](https://gitlab.com/gnu-clisp/clisp/-/blob/master/src/compiler.lisp)
- [SBCL IR2 optimizer](https://github.com/sbcl/sbcl/blob/master/src/compiler/ir2opt.lisp)
- [SBCL assembler](https://github.com/sbcl/sbcl/blob/master/src/compiler/assem.lisp)
- [Chez implementation notes](https://github.com/cisco/ChezScheme/blob/main/IMPLEMENTATION.md)
- [CHICKEN optimizer](http://code.call-cc.org/githtml/chicken-core/chicken-5/files/optimizer.scm.html)
- [Orbit dissertation](https://ccs.neu.edu/home/shivers/cs6983/papers/kranz-diss-tr632.pdf)
- [Rabbit, Chapter 8](https://en.wikisource.org/wiki/Rabbit:_A_Compiler_for_Scheme/Chapter_8)

6502 and assembler practice:

- [LLVM-MOS late optimizer](https://github.com/llvm-mos/llvm-mos/blob/main/llvm/lib/Target/MOS/MOSLateOptimization.cpp)
- [64tass manual](https://tass64.sourceforge.net/)
- [ca65 manual](https://cc65.github.io/doc/ca65.html)
- [Oscar64 optimizer notes](https://github.com/drmortalwombat/oscar64/blob/main/oscar64.md)
- [NESdev 6502 optimizations](https://www.nesdev.org/wiki/6502_assembly_optimisations)
- [6502 instruction reference](https://www.pagetable.com/c64ref/6502/)
- [Atari ANTIC registers](https://user.xmission.com/~trevin/atari/antic_regs.html)
- [Atari GTIA registers](https://user.xmission.com/~trevin/atari/gtia_regs.html)
- [Atari POKEY registers](https://user.xmission.com/~trevin/atari/pokey_regs.html)
