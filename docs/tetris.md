# Tetris Guide

`atari/tetris-atari.scm` is the example game: a complete seven-piece Tetris
built with the compiler and the hardware library. This guide is a source tour
and design reference. The [book](book/10-tetris.md) has the gentler version.

## Rules and controls

- 10×20 playfield; seven tetrominoes; four rotations each.
- Randomized seven-bag; every piece appears once per bag.
- Gravity follows the NES curve (48 frames/cell at level 0).
- Level rises every ten cleared lines.
- Ghost landing preview, hold, next preview, score, lines, level, high score.
- Game over when a new piece cannot spawn.
- Lock delay: 8 frames; movement resets it.
- DAS: first move immediately, repeat every 4 frames.

| Action | Joystick | Keyboard |
|---|---|---|
| Move | Left/Right | A/D |
| Rotate | Up | W |
| Soft drop | Down (hold) | S (hold) |
| Hard drop | Fire | Space |
| Hold | — | H |
| Pause | — | P |
| Start/restart | Fire | Space/Return |

## Memory map

| Address | Use |
|---|---|
| `$0800-$08C7` | board, 200 bytes |
| `$08D0-$08D6` | seven-bag |
| `$08DE-$08E1` | pause/last key/repaint/soft-drop state |
| `$0900-$0937` | shape table, 56 bytes |
| `$0A00-$0A9F` | music/sequencer/tone timers |
| `$0AD0-$0AEF` | closure call state |
| `$0B00-$1AFF` | closure table |
| `$2000-$5788` | code |
| `$8000-$83BF` | screen |
| `$8400-$87BF` | draw buffer |
| `$8800-$8BFF` | font |
| `$8C00-$8C1F` | display list |
| `$9000-$97FF` | PMG |

The final image is 14,217 bytes (`$2000-$5788`) and uses 198 of 206 zero-page
bytes. The compiler's whole-program dead procedure elimination drops unused
hardware-library routines, and its second pass relaxes long branches and
applies local peepholes. The game source itself is unchanged by those passes.

## Source organization

The file is one outer list. The major sections are:

1. board state and scratch globals;
2. `clear-board`, shape table, seven-bag;
3. music data and sound effects;
4. shape access (`piece-byte`, `piece-dx`, `piece-dy`);
5. collision and cell helpers;
6. drawing (board, piece, ghost, HUD, frame, title);
7. line clear, scoring, gravity;
8. piece spawning, movement, rotation, hold, hard drop;
9. input and lock handling;
10. state loops and entry point.

## Board and pieces

The board is a flat byte array:

```scheme
(define (cell-free? cx cy)
  (when (>= cx 10) (return 0))
  (when (>= cy 20) (return 0))
  (if (zero? (abyte 2048 (+ (* cy 10) cx))) (return 1))
  (return 0))
```

`0` means empty, `1` means occupied. The board is 10×20, so a row index is
`y*10 + x`.

The shape table packs seven types × four rotations × four cells. Each cell is
`(dx << 2) | dy`, two cells per byte. The types are:

```text
0 O, 1 I, 2 T, 3 S, 4 Z, 5 J, 6 L
```

The table is normalized so the leftmost cell of each rotation is `dx=0`.
`piece-byte` extracts one cell; `piece-dx`/`piece-dy` split the nibble.

`can-place?` checks all four cells via `cell-free?`. It is the single
collision predicate used by movement, rotation, gravity, soft drop, and the
ghost.

## Spawn

`spawn-piece`:

```scheme
(set! pt (abyte 2256 bagidx))
(set! bagidx (1+ bagidx))
(when (>= bagidx 7)
  (call init-bag)
  (set! bagidx 0))
(set! px 4) (set! py 0) (set! prot 0)
(when (zero? (call can-place? px py pt prot))
  (set! gameover 1))
```

The piece starts at column 4, row 0, rotation 0. If it cannot be placed, the
game is over.

## Seven-bag and NEXT

`init-bag` fills `0..6` and performs a Fisher–Yates shuffle using POKEY
`RANDOM` (`53770`). The bag is seven bytes at `$08D0`.

The important invariant: after dealing the seventh piece, the next bag is
shuffled immediately and `bagidx` resets to 0. `next-type` is therefore
`bag[bagidx]` (bagidx always 0..6), and the NEXT preview is exactly the piece
the next spawn will use. The `next-preview` probe forces this boundary and
checks `[0,6,1]`.

## Gravity and level

`gravity-for` returns frames per cell:

```text
level 0: 48
1: 43
2: 38
3: 33
4: 28
5: 23
6: 18
7: 13
8: 8
9: 6
10-12: 5
13-15: 4
16-18: 3
19-28: 2
29+: 1
```

`level = lines / 10`. The game starts at level 0. After a clear, `lock-piece`
recomputes `grav` from the new level.

`update-gravity` increments `tick` once per frame; when `tick >= grav`, it
tries to move down one cell. The lock timer ticks independently. A grounded
piece locks after 8 frames; horizontal movement resets the timer.

## Soft drop, hard drop, rotation

- Soft drop moves one row immediately, then one row every other frame while
  down is held. It does not lock directly.
- Hard drop erases the piece at its old **screen** cells (`opt/opx/...`), moves
  to the lowest legal row, and calls `lock-piece`. Using the old screen state
  matters when a move or rotation happens earlier in the same frame; the
  logical position has already changed, but the screen has not.
- Rotation tries the current position, then kicks left/right by 1, 2, 3
  columns and up by 1, 2, 3 rows. This is a simple but effective kick set.
- Hold swaps the current piece with the held piece once per spawn; the hold
  preview is code 8 (flat landed bevel).

## Lock, line clear, score

`lock-piece`:

1. erases the ghost;
2. writes the four cells into the board;
3. calls `clear-lines`;
4. scores/updates lines/level/high score;
5. spawns the next piece;
6. redraws the board only if a line cleared;
7. redraws next/hold/piece/ghost.

`clear-lines` scans bottom-up, compacts non-full rows, and returns the number
removed. Score is 10/30/50/80 for 1/2/3/4 lines. `lines` and `score` are
8-bit; the HUD shows three digits. There is no persistence of the high score
across a cold start.

## Rendering

The screen is 40×24 characters. The frame is columns 14–25, rows 1–22; the
interior is columns 15–24, rows 2–21. The HUD is the left strip; NEXT/HOLD is
the right strip.

`draw-frame` draws the border once; `draw-board` fills the interior cells once
at startup and after a line clear. `sync-piece` compares the current piece with the old piece position
and redraws only changed cells. `draw-ghost`/`erase-ghost` manage the outline.

The block glyphs are beveled: code 3 (falling), code 5 (landed with cap), code
8 (landed without cap/preview), code 4 (ghost outline). Empty cells are code 0,
which shows the black PMG well during play.

## The black well

The playfield background is black, while the surrounding frame/HUD is navy.
Mode 4 has only one background color (`COLBK`), so the game uses PMG players
as a black mask behind the playfield:

- P0/P1/P2: 8 px at screen x 60/68/76;
- P3: 16 px at x 84;
- `COLPM0-3=0` (black);
- `PRIOR=4` (playfield in front);
- `DMACTL`/`SDMCTL=$3A` (single-line player DMA);
- `GRACTL=2` (players only).

The visible player data for screen scanline 0 starts at `$9420` (byte 32 of
the player page). The library's `player-fill!` accepts screen scanlines and
adds the offset; the game fills scanlines 16–175 (rows 2–21) with 255. Because
the playfield has priority, only empty cells show the black players.

`init-pm` is called by `start-game`/`reset-game`, not on the title screen. The
PMG mask is therefore invisible on the title page.

## Audio

Music tables are at `$0A00`; the sequencer state is at `$0A90`. The melody and
bass advance every 16 frames. Channels 1/2 (voices 2/3) play music; channel 0
(voice 1) rotation/drop; channel 3 (voice 4) line clear.

`audio-tick` is a zero-capture closure:

```scheme
(define audio-tick
  (lambda ()
    (call music-tick)
    (call tone-tick)))
```

The state loops call it with `funcall` once per frame.

## Title screen

`draw-title` clears the screen, draws a segmented frame, a 5×7 brick wordmark
(`TETRIS`), four sparkles, a tetromino lineup, and the `PRESS START`/`MUSIC ON`
prompts. The wordmark uses separate 5×7 patterns for T/E/T/R/I/S; the R has a
real diagonal leg. The `title-layout` probe checks the letter starts, the R's
leg cells, and the sparkles.

## State loops

The game uses tail-called zero-argument procedures:

```scheme
(define (title-loop) ... (return (call title-loop)))
(define (game-loop) ... (return (call game-loop)))
(define (over-loop) ... (return (call over-wait)))
(define (over-wait) ... (return (call over-wait)))
```

The 6502 stack stays flat across transitions. Pause is a flag checked inside
`game-loop`, not a separate stack frame.

## Tests

The game/probe suites cover:

- seven-bag permutation and NEXT boundary;
- collision/floor/rotation/edge reach/shape identity;
- gravity curve and frame threshold;
- soft-drop cadence, hard drop, lock slide;
- line clear, scoring, level-up;
- ghost/hold/pause/state;
- PMG well alignment and priority;
- title layout/R leg/sparkles;
- music/tone state.

Run:

```sh
make test-emulator
```

See [Testing](testing.md) for the probe mechanics.

## Customizing

- **Gravity:** `gravity-for` and the level formula.
- **Scoring:** `score-for`.
- **Controls:** `merge-key`, `handle-input`.
- **Visuals:** `init-font` glyphs, `draw-frame`, `draw-title`, palette in
  `init-video`.
- **Audio:** `init-music` tables and `music-tick`.
- **PMG well:** `init-well-mask` geometry and the library `init-pm`.

Keep the zero-page and `$8000` budgets in mind. Add a probe for every behavior
you rely on.
