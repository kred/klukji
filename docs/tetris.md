# Tetris Guide

`atari/tetris-atari.scm` is the example game: a complete seven-piece Tetris
built with the compiler and the hardware library. This guide is a source tour
and design reference. The [book](book/10-tetris.md) has the gentler version.

## Rules and controls

- 10×20 playfield; seven tetrominoes; four rotations each.
- Randomized seven-bag; every piece appears once per bag.
- Gravity uses a faster NES-inspired curve (30 frames/cell at level 0).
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
| Music on/off | — | M |
| Start/restart | Fire | Space/Return |

## Memory map

| Address | Use |
|---|---|
| `$0600-$0617` | word/string runtime scratch (page 6) |
| `$0618-$061A` | closure call ID and saved pointer |
| `$0620-$062B` | `funcall` argument block |
| `$0800-$08C7` | board, 200 bytes |
| `$08D0-$08D6` | seven-bag |
| `$08DA-$08DC` | keyboard scan/repeat state |
| `$08DE-$08E1` | pause/last key/repaint/soft-drop state |
| `$0900-$0937` | shape table, 56 bytes |
| `$0940-$094F` | sequencer note table |
| `$0950-$096F` | voice records |
| `$0970-$097F` | sequencer globals and saved vector |
| `$0980-$098F` | display-list builder state |
| `$0990-$099F` | effect overlay and IRQ scratch |
| `$0A00-$0ACF` | packed music score (208 bytes) |
| `$0B00-$1AFF` | closure table |
| `$2000-$6EA0` | code |
| `$8000-$83BF` | screen |
| `$8400-$87BF` | draw buffer |
| `$8800-$8BFF` | font |
| `$8C00-$8CFF` | display-list area (32 bytes used, 255 max) |
| `$9000-$97FF` | PMG |

The generated code is 20,129 bytes (`$2000-$6EA0`); the `.xex` file is
20,097 bytes including its load header. The game uses 73 of 75 user zero-page
bytes (`$84-$CC`; two free). The compiler's whole-program dead procedure elimination drops unused
hardware-library routines, and its second pass relaxes long branches and
applies local peepholes. The game source itself is unchanged by those passes.

## Source organization

The file is one outer list. The major sections are:

1. board state and scratch globals;
2. `clear-board`, shape table, seven-bag;
3. the packed score and sound-effect overlay;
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
level 0: 30
1: 28
2: 26
3: 24
4: 22
5: 20
6: 18
7: 16
8: 14
9: 12
10: 10
11: 9
12: 8
13: 7
14: 6
15: 5
16: 4
17: 3
18: 2
19+: 1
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
  columns and up by 1, 2, 3 rows. This is a simple but effective kick set. A
  failed rotation does not reset the lock timer; only a successful one does.
- Hold swaps the current piece with the held piece once per spawn; the hold
  preview is code 8 (flat landed bevel).

## Lock, line clear, score

`lock-piece`:

1. erases the ghost;
2. writes the four cells into the board;
3. repaints the cells directly below them so a newly covered cell loses its
   cyan cap;
4. calls `clear-lines`;
5. scores/updates lines/level/high score;
6. spawns the next piece;
7. redraws the whole board if a line cleared;
8. redraws next/hold, then the ghost, then the falling piece.

`clear-lines` scans bottom-up, compacts non-full rows, and returns the number
removed. Score is 10/30/50/80 for 1/2/3/4 lines. `lines` and `score` are
8-bit and saturate at 255 instead of wrapping; `level` is `lines / 10`, so
level 25 is the cap. The HUD shows three digits. There is no persistence of
the high score across a cold start.

The ghost is drawn before the piece so the piece wins when the ghost overlaps
its lower row. `sync-piece` erases the old ghost and old piece before drawing
the new pair. At the landing frame the ghost is suppressed, so the piece stays
visible through the lock window.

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

The game no longer advances music from the main loop. `init-music` loads a
packed three-voice score into `$0A00`: a 16-bar arrangement of Beethoven's
public-domain "Ode to Joy" (about 31 seconds per loop).

- voice 0: melody;
- voice 1: the POKEY timer channel, silent now that the old noise percussion
  is gone;
- voice 2: bass;
- voice 3: a quiet chord tone in the second half, also used by short effects.

`init-title` calls `music-play`, which installs the POKEY timer-2 vector at
`$0212` and enables a 122.65 Hz tick. The timer keeps the score running while
the title, play, pause, and game-over loops do their own work. The handler
saves A/X/Y and the compiler temporaries, so it can preempt any mainline
procedure safely. It uses the timer vector rather than the DLI vector, so a
DLI can coexist with music.

`M` toggles the score on and off from the title, play, pause, or game-over
screen. The title prompt repaints as `M MUSIC ON` / `M MUSIC OFF`.

Effects use `music-sfx!` while music is playing and briefly overlay voice 3:

```scheme
(define (sfx-rotate) (call music-sfx! 89 2 10 8))
(define (sfx-drop)   (call music-sfx! 48 4 12 10))
(define (sfx-clear)  (call music-sfx! 84 6 10 11))
```

`music-sfx!` is ignored when the timer is not installed, so an effect cannot
leave a stuck tone. The old `audio-tick` closure and the per-frame
`music-tick`/`tone-tick` calls are gone. The score is not disturbed by a long
line-clear or title animation.

## Title screen

`draw-title` clears the screen, draws a segmented frame, a 5×7 brick wordmark
(`TETRIS`), four sparkles, a tetromino lineup, and the `PRESS START` /
`M MUSIC ON` prompts. The wordmark uses separate 5×7 patterns for
T/E/T/R/I/S; the R has a real diagonal leg. The `title-layout` probe checks
the letter starts, the R's leg cells, and the sparkles.

## State loops

The game uses tail-called zero-argument procedures:

```scheme
(define (title-loop) ... (return (call title-loop)))
(define (game-loop) ... (return (call game-loop)))
(define (over-loop) ... (return (call over-wait)))
(define (over-wait) ... (return (call over-wait)))
```

The 6502 stack stays flat across transitions. Pause is a flag checked inside
`game-loop`, not a separate stack frame. `game-loop` checks `gameover` before
input, after input, and after gravity, so a blocked spawn cannot be moved or
paused for a frame. Space/Return restart on a fresh key edge; fire restarts on
a fresh fire edge, and a held start key cannot immediately hard-drop.

## Tests

The game/probe suites cover:

- seven-bag permutation and NEXT boundary;
- collision/floor/rotation/edge reach/shape identity;
- gravity curve and frame threshold;
- soft-drop cadence, hard drop, lock slide;
- line clear, scoring, level-up;
- ghost/hold/pause/state, including landing-frame ghost erasure;
- lock bevel propagation under a newly locked piece;
- score/line saturation at the 8-bit cap;
- PMG well alignment and priority;
- title layout/R leg/sparkles;
- sequencer/effect state, pitch/transpose, the 183-byte packed score, and the
  `M` music toggle with its title-prompt repaint.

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
- **Audio:** `init-music`, the `song` macro, and the timer-2 IRQ.
- **PMG well:** `init-well-mask` geometry and the library `init-pm`.

Keep the zero-page and `$8000` budgets in mind. Add a probe for every behavior
you rely on.
