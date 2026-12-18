# 10. Tetris: a complete case study

![Tetris gameplay](../images/gameplay.png)

The game is the largest example in the repository. This chapter walks through
its design and points at the exact procedures to read. The
[Tetris Guide](../tetris.md) has the full source tour; this is the guided
version.

## The rules

The game is a standard seven-piece falling-block game:

- the board is 10 cells wide and 20 cells tall;
- seven tetromino shapes, each with four rotations;
- a seven-bag randomizer deals every piece once per bag;
- pieces fall on a timer, can be moved and rotated, and lock when grounded;
- a full row clears and the rows above fall down;
- score is 10/30/50/80 for 1/2/3/4 lines;
- the level is `lines / 10`;
- gravity uses a faster NES-inspired curve: 30 frames per cell at level 0,
  28, 26, 24, 22, 20, 18, 16, 14, 12, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1;
- a ghost shows the landing position;
- hold and next previews are available;
- the game ends when a new piece cannot spawn.

The controls are in the root README. The game starts on a title page and uses
tail-called loops for the title, play, pause, game-over, and restart states.

## Memory layout

The game data is deliberately placed in fixed, readable regions:

| Address | Use |
|---|---|
| `$0600-$0617` | word/string runtime scratch (page 6) |
| `$0618-$061A` | closure call state |
| `$0620-$062B` | `funcall` argument block |
| `$0800-$08C7` | board, 200 bytes |
| `$08D0-$08D6` | seven-bag |
| `$08DA-$08DC` | keyboard scan/repeat state |
| `$08DE-$08E1` | pause/key/soft-drop state |
| `$0900-$0937` | shape table |
| `$0940-$094F` | sequencer note table |
| `$0950-$096F` | voice records |
| `$0970-$097F` | sequencer globals and saved vector |
| `$0980-$098F` | display-list builder state |
| `$0990-$099F` | effect overlay and IRQ scratch |
| `$0A00-$0ACF` | packed music score (208 bytes) |
| `$0B00-$1AFF` | closure table |
| `$2000-$6EA0` | code |
| `$8000-$83BF` | visible screen |
| `$8400-$87BF` | draw buffer |
| `$8800-$8BFF` | font |
| `$8C00-$8CFF` | display-list area |
| `$9000-$97FF` | PMG data |

The board is one byte per cell: `0` empty, `1` occupied. There is no separate
color array; landed cells are all the same color.

## Shapes

The shape table is 56 bytes:

```text
7 types × 4 rotations × 4 cells, packed two 4-bit cells per byte
```

Each cell encodes `(dx << 2) | dy`, where `dx` and `dy` are 0..3. The table is
normalized so every rotation's leftmost cell has `dx = 0`; this lets the game
use `px` 0 for the left wall without negative anchors. `piece-byte`,
`piece-dx`, and `piece-dy` unpack a cell.

A piece is placed by asking whether all four cells are free:

```scheme
(define (can-place? cx cy type rot)
  (set! si 0)
  (while (< si 4)
    (set! cb (call piece-byte type rot si))
    (set! cdx (call piece-dx cb))
    (set! cdy (call piece-dy cb))
    (when (zero? (call cell-free? (+ cx cdx) (+ cy cdy)))
      (return 0))
    (set! si (1+ si)))
  (return 1))
```

`cell-free?` checks the 10×20 bounds and the board byte. This one predicate is
used by movement, rotation kicks, gravity, soft drop, and the ghost.

## Gravity and lock delay

Gravity is a frame counter:

```scheme
(define (update-gravity)
  (set! tick (1+ tick))
  (when (>= tick grav)
    (set! tick 0)
    (if (not (zero? (call can-place? px (1+ py) pt prot)))
        (set! py (1+ py))))
  ;; lock timer ...
  )
```

At level 0, `grav` is 30, about half a second per cell at 60 Hz. Every ten
lines, `level` rises and `gravity-for` returns the next interval. The curve is
NES-inspired but starts faster than the original 48-frame table; the original
10-frame prototype was too fast for comfortable play.

The lock timer is independent of gravity. A grounded piece gets eight frames
to be moved or rotated; movement resets the timer. This is what makes
last-moment slides possible. A blocked soft drop does **not** call `lock-piece`
directly; it waits for the lock window.

DAS (delayed auto-shift) repeats every four frames after the first move. The
first press moves immediately.

## The seven-bag and the NEXT preview

The bag is a seven-byte array:

1. fill it with `0..6`;
2. Fisher–Yates shuffle using POKEY `RANDOM`;
3. deal pieces from `bag[bagidx]`.

The subtle part is the bag boundary. After the seventh piece is dealt, the game
immediately shuffles the next bag and resets `bagidx` to 0:

```scheme
(set! pt (abyte 2256 bagidx))
(set! bagidx (1+ bagidx))
(when (>= bagidx 7)
  (call init-bag)
  (set! bagidx 0))
```

This makes `next-type` a simple `bag[bagidx]`: the NEXT preview always shows
the piece that will actually spawn next. The `next-preview` probe forces the
seventh piece and checks this invariant.

## Hard drop, line clear, scoring

Hard drop erases the piece at its old **screen** position (`opt/opx/...`), not
the post-input logical position, moves `py` to the lowest legal row, and calls
`lock-piece`. The distinction matters when a move or rotation happens earlier
in the same frame; using the new position would leave the old green cells on
screen. `lock-piece`:

1. erases the ghost;
2. writes the four cells into the board;
3. clears full lines;
4. scores the clear;
5. updates lines, level, gravity, high score;
6. spawns the next piece;
7. redraws the board only if a line cleared;
8. redraws next/hold and the new piece/ghost.

`clear-lines` scans bottom-up, compacts non-full rows, and returns the number
of rows removed. The board is only 200 bytes, so a full scan is cheap.

Score is intentionally simple:

```scheme
(10, 30, 50, 80)
```

The high score is kept for the session. (It is not persisted across resets;
there is no disk I/O in the game.)

## Rendering

The game uses dirty rendering:

- `draw-frame` draws the border once; `draw-board` fills the 10×20 interior
  cells once at startup and after a line clear;
- `sync-piece` compares the current piece position/rotation with the old one
  and redraws only those cells;
- `draw-ghost`/`erase-ghost` manage the landing outline;
- `present!` waits for vertical blank.

The screen is a character grid. Each cell is a 4×8 glyph. The block glyphs are
beveled: a 3×6 body, a cyan top cap, and a background-colored right/bottom
shadow. That is why a 2×2 O reads as four tiles instead of two bars.

The playfield frame is columns 14–25, rows 1–22. The interior is columns
15–24, rows 2–21. The HUD is in the left strip, NEXT/HOLD in the right strip.

## The black well and PMG

The background outside the playfield is navy (`COLBK=$84`). The playfield
interior is black. There is no fifth playfield color in mode 4, so the game
uses the four PMG players as a **black mask behind the playfield**:

- P0/P1/P2: 8 px at screen x 60/68/76;
- P3: 16 px at x 84;
- `COLPM0-3=0` (black);
- `PRIOR=4` puts the playfield in front of the players;
- `DMACTL`/`SDMCTL=$3A` selects single-line player DMA;
- the visible data is filled for screen scanlines 16–175 (text rows 2–21).

Because the playfield has priority, blocks, ghost, and text stay visible; only
empty cells show the black players. The library hides the PMG registers and
the +32 data offset. The game calls `init-pm`, `player-x!/size!/color!`,
`player-fill!`, and `pm-priority!`.

The frame, HUD, and title remain navy. The PMG mask is enabled only when a game
starts, so the title screen is unaffected.

## Audio

The game loads a packed three-voice score in `init-music` and starts it with
`music-play`. It is a 16-bar arrangement of Beethoven's public-domain "Ode to
Joy", about 31 seconds per loop:

- voice 0: melody;
- voice 1: the timer channel, silent now that the noise percussion is gone;
- voice 2: bass;
- voice 3: a quiet chord tone in the second half, also borrowed by effects.

The sequencer runs from the POKEY timer-2 interrupt at 122.65 Hz. The title,
game, pause, and game-over loops do **not** call an audio procedure; the
interrupt advances the score while they draw, read input, or wait. The handler
saves the registers and compiler temporaries it uses, so it is safe to preempt
the main loop. It uses the timer vector, not the DLI vector, so a DLI can run
at the same time.

Press `M` to turn the score off or back on; the title prompt changes between
`M MUSIC ON` and `M MUSIC OFF`. Effects call `music-sfx!` and briefly overlay
voice 3. The old per-frame `audio-tick` closure and tone timers are gone.

## Title screen and state loops

The title page has:

- a 5×7 brick wordmark (`TETRIS`) in coral/cyan/green;
- a real diagonal leg on the R;
- four 2×2 sparkles;
- a tetromino lineup;
- `PRESS START` and `M MUSIC ON/OFF` prompts.

The R was originally drawn as a P-shaped block, which made the title read
"Tetpis". The current wordmark uses a separate 5×7 pattern for each letter;
the `title-layout` probe checks the R's leg cells.

The state loops are zero-argument procedures connected by tail calls:

```scheme
(define (title-loop) ... (return (call title-loop)))
(define (game-loop) ... (return (call game-loop)))
(define (over-loop) ... (return (call over-wait)))
```

The 6502 stack stays flat across transitions.

## What you learned

- The board is 200 bytes; the shape table is 56 packed bytes.
- `can-place?` is the core collision predicate.
- Gravity and lock delay are separate timers.
- The seven-bag pre-shuffles at the seventh piece so NEXT is accurate.
- Dirty rendering and VBLANK pacing keep the frame cheap.
- PMG players provide a black well without a DLI or a fifth playfield color.
- Tail calls connect the state loops; the game uses no closures.

## Try it

1. Change the gravity table and feel the difference.
2. Change the score values in `score-for`.
3. Add a new visual state: flash the frame when a line clears.
4. Add a level-up chime with `(call music-sfx! 84 6 10 11)` while music is playing.
5. Run `make test-emulator` and find the `well-mask` and `next-preview` probes.
