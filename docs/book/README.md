# The Klukji Book

### A practical, beginner-friendly guide to the Scheme compiler, the Atari hardware, and the game

![The Atari title screen](../images/title.png)

This book is for programmers who want to understand how Klukji turns a small
language into real 6502 code on a real 8-bit machine — and for anyone who wants
to write a game for the Atari XL/XE without starting from assembly language.

You do not need to know 6502 assembly, Atari hardware registers, or compiler
theory before you begin. You do need to be comfortable with the idea of a
variable, a procedure, and a loop. If you have written a little JavaScript,
Python, C, or BASIC, you are ready.

The book is also a tour of this repository. By the end you will know:

- how Scheme source becomes a bootable `.xex` file;
- how the Atari's ANTIC, GTIA, and POKEY chips fit together;
- how to draw, animate, read input, and play sound;
- how procedures, tail calls, closures, and memory work in this compiler;
- how the included Tetris game is put together;
- how to test 6502 code without guessing.

## How to read this book

Read the chapters in order the first time. Each one builds on the previous one.
The later chapters are also usable as standalone tours; if you only want to
work on the game, start with [Chapter 10](10-tetris.md) after reading the
language basics.

Every chapter ends with **What you learned** and a few **Try it** exercises.
The exercises are deliberately small. The best way to learn an 8-bit machine
is to change one thing, build it, and look at the result.

Useful companions:

- [Language Reference](../reference/language.md) — exact forms and limits.
- [Library Reference](../reference/library.md) — every hardware procedure.
- [Atari Reference](../reference/atari.md) — memory map, registers, colors.
- [Compiler Internals](../compiler.md) — the full implementation.
- [Self-Hosting (K0)](../selfhost/README.md) — the compiler that runs on the
  Atari, with the end-user guide, language reference, and build steps.
- [Tetris Guide](../tetris.md) — a detailed source tour.
- [Testing](../testing.md) — how the project proves things work.

## Table of contents

1. [Welcome to the machine](01-welcome.md)
2. [Getting started](02-getting-started.md)
3. [The Atari 8-bit, gently](03-atari.md)
4. [Scheme in one sitting](04-scheme.md)
5. [Drawing, color, and sound](05-graphics-sound.md)
6. [Procedures, the stack, and tail calls](06-procedures.md)
7. [Memory, addresses, and banking](07-memory.md)
8. [First-class functions and closures](08-closures.md)
9. [How the compiler works](09-compiler.md)
10. [Tetris: a complete case study](10-tetris.md)
11. [Testing and debugging](11-testing.md)
12. [Where to go next](12-next.md)

## A note on scope

This is a book about a **specific, small implementation**, not about Scheme in
general. The compiler supports byte values, explicit 16-bit words, procedures,
lexical `let`, tail and non-tail recursion, first-class functions, closures,
lists, strings, vectors, characters, Atari OS floats, user macros, and direct
memory access.

The implementation deliberately keeps representations explicit. Bytes and
words are separate; collections and floats are 16-bit pointers; the heap is a
fixed 4 KB bump area with no garbage collector. Those limits keep the generated
6502 code understandable and the compiler small enough to study. Whenever a
limit matters, the book says so plainly and points to the exact reference
section.
