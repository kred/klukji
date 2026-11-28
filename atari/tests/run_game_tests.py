#!/usr/bin/env python3
"""Emulator regression probes for compiled Tetris game logic.

Requires atari800 on PATH. Each case reuses the game's procedure section,
appends a tiny probe main, builds an XEX, runs it, and reads POKEY registers.
"""
import os, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.abspath(__file__))
ATARI = os.path.dirname(ROOT)
SRC = os.path.join(ATARI, "tetris-atari.scm")
BUILD = os.path.join(ATARI, "build-game")
LIB = os.path.join(ATARI, "hw-lib.scm")
TMP = os.path.join(ROOT, "tmp", "game")

MARK = " ;; -------------------------------------------------------------------\n (label START)"
CASES = {
 "bounds": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (poke 53760 (call cell-free? 0 20))
 (poke 53761 (call cell-free? 0 19))
 (poke 53762 (call can-place? 4 19 0 0))
 (poke 53763 (call can-place? 4 18 0 0))
 (poke 53764 (call can-place? 4 16 1 1))
 (poke 53765 (call can-place? 4 17 1 1))
 (label DONE) (goto DONE))
''', [0, 1, 0, 1, 1, 0]),
 "clear-two": ('''
 (define ti 0)
 (label START)
 (call init-shapes)
 (call init-bag)
 (call clear-board)
 (set! ti 0)
 (while (< ti 10)
   (when (or (< ti 4) (> ti 5))
     (aset! 2048 (+ 180 ti) 1)
     (aset! 2048 (+ 190 ti) 1))
   (set! ti (1+ ti)))
 (set! px 4) (set! py 0) (set! pt 0) (set! prot 0) (set! bagidx 0)
 (call hard-drop)
 (poke 53760 score)
 (poke 53761 lines)
 (poke 53762 (abyte 2048 190))
 (poke 53763 (abyte 2048 180))
 (poke 53764 level)
 (label DONE) (goto DONE))
''', [30, 2, 0, 0, 0]),
 "gravity-curve": ('''
 (label START)
 ;; A fresh game must use the faster level-0 interval.
 (call init-system)
 (call start-game)
 (set! t0 grav)
 (poke 53760 (call gravity-for 0))
 (poke 53761 (call gravity-for 1))
 (poke 53762 (call gravity-for 2))
 (poke 53763 (call gravity-for 5))
 (poke 53764 (call gravity-for 9))
 (poke 53765 (call gravity-for 10))
 (poke 53766 (call gravity-for 19))
 (poke 53767 t0)
 (label DONE) (goto DONE))
''', [30, 28, 26, 20, 12, 10, 1, 30]),
 "gravity-frames": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (set! pt 0) (set! px 4) (set! py 0) (set! prot 0)
 (set! grav 30) (set! tick 0) (set! locktimer 0)
 (set! t0 0)
 (while (< t0 29) (call update-gravity) (set! t0 (1+ t0)))
 (poke 53760 py)
 (call update-gravity)
 (poke 53761 py)
 (poke 53762 tick)
 (label DONE) (goto DONE))
''', [0, 1, 0]),
 "level-up": ('''
 (label START)
 (call init-shapes)
 (call init-bag)
 (call clear-board)
 (set! si 0)
 (while (< si 10)
   (when (or (< si 4) (> si 5))
     (aset! 2048 (+ 190 si) 1))
   (set! si (1+ si)))
 (set! lines 9) (set! level 0) (set! score 0)
 (set! px 4) (set! py 0) (set! pt 0) (set! prot 0) (set! bagidx 0)
 (call hard-drop)
 (poke 53760 lines)
 (poke 53761 level)
 (poke 53762 grav)
 (poke 53763 score)
 (poke 53764 (abyte 2048 190))
 (label DONE) (goto DONE))
''', [10, 1, 28, 10, 0]),
 "soft-drop-hold": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (set! pt 0) (set! px 4) (set! py 0) (set! prot 0)
 ;; Stale repeat counter: a fresh down press must still drop immediately.
 (set! joy 15) (set! lastj 15) (poke 2273 1)
 (set! joy 13)
 (call soft-drop-held) (poke 53760 py)
 (set! lastj 13)
 (call soft-drop-held) (poke 53761 py)
 (call soft-drop-held) (poke 53762 py)
 (call soft-drop-held) (poke 53763 py)
 (set! joy 15) (call soft-drop-held) (poke 53764 (peek 2273))
 (label DONE) (goto DONE))
''', [1, 1, 2, 2, 0]),
 "hard-drop": ('''
 (label START)
 (call init-shapes)
 (call init-bag)
 (call clear-board)
 (set! px 4) (set! py 0) (set! pt 0) (set! prot 0) (set! bagidx 0)
 (call hard-drop)
 (poke 53760 (abyte 2048 184))
 (poke 53761 (abyte 2048 194))
 (poke 53762 (abyte 2048 185))
 (poke 53763 (abyte 2048 195))
 (label DONE) (goto DONE))
''', [1, 1, 1, 1]),
 "hard-drop-after-move": ('''
 (label START)
 (call init-shapes)
 (call init-bag)
 (call clear-board)
 (set! pt 0) (set! px 4) (set! py 5) (set! prot 0)
 (set! t6 255)
 (call draw-piece-at pt prot px py 3)
 (call set-old-piece)
 ;; Simulate a left move earlier in the same frame: the screen still shows the
 ;; piece at px=4. hard-drop must erase the screen position, not px=0.
 (set! px 0)
 (call hard-drop)
 ;; O piece at px=4, py=5 occupies board (4,5); screen row 7, col 19.
 (poke 53760 (abyte 33280 43))
 (label DONE) (goto DONE))
''', [0]),
 "keyboard-map": ('''
 (label START)
 (set! joy 15) (set! fire 0)
 (set! key 65) (call merge-key) (poke 53760 joy)
 (set! joy 15) (set! key 68) (call merge-key) (poke 53761 joy)
 (set! joy 15) (set! key 87) (call merge-key) (poke 53762 joy)
 (set! joy 15) (set! key 83) (call merge-key) (poke 53763 joy)
 (set! fire 0) (set! key 32) (call merge-key) (poke 53764 fire)
 (label DONE) (goto DONE))
''', [11, 7, 14, 13, 1, 0]),
 "ghost-state": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (set! pt 0) (set! px 4) (set! py 0) (set! prot 0) (set! t6 255)
 (call draw-ghost)
 (poke 53760 t6)
 (poke 53761 t4)
 (poke 53762 t5)
 (poke 53763 t7)
 (label DONE) (goto DONE))
''', [0, 18, 4, 0]),
 "hold-state": ('''
 (label START)
 (call init-shapes)
 (call init-bag)
 (aset! 2256 0 0)
 (call clear-board)
 (set! pt 1) (set! px 4) (set! py 0) (set! prot 0)
 (set! hold-type 255) (set! hold-used 0) (set! bagidx 0)
 (call hold-piece)
 (poke 53760 hold-type)
 (poke 53761 pt)
 (poke 53762 hold-used)
 (call hold-piece)
 (poke 53763 hold-type)
 (poke 53764 pt)
 (label DONE) (goto DONE))
''', [1, 0, 1, 1, 0]),
 "well-mask": ('''
 (label START)
 (call init-system)
 (call start-game)
 ;; Blocks at x=60 (P0) and x=96 (P3) inside the well must collide with the
 ;; black PMG mask; this also verifies the scanline-16 data alignment.
 (screen! 2 15 1)
 (screen! 2 24 1)
 (call clear-collisions!)
 (call present!)
 (call present!)
 (call delay 2)
 (poke 53760 (if (> (call player-playfield-collision 0) 0) 1 0))
 (poke 53761 (if (> (call player-playfield-collision 3) 0) 1 0))
 (poke 53762 (peek 623))
 (poke 53763 (peek 559))
 (poke 53764 (abyte 37888 47))
 (poke 53765 (abyte 37888 48))
 (poke 53766 (abyte 37888 207))
 (poke 53767 (abyte 37888 208))
 (label DONE) (goto DONE))
''', [1, 1, 4, 58, 0, 255, 255, 0]),
 "next-preview": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (aset! 2256 0 0) (aset! 2256 1 1) (aset! 2256 2 2)
 (aset! 2256 3 3) (aset! 2256 4 4) (aset! 2256 5 5) (aset! 2256 6 6)
 (set! bagidx 6)
 ;; Dealing the seventh piece must pre-shuffle the next bag so NEXT is real.
 (call spawn-piece)
 (poke 53760 bagidx)
 (poke 53761 pt)
 (set! t0 (call next-type))
 (call spawn-piece)
 (poke 53762 (if (= t0 pt) 1 0))
 (label DONE) (goto DONE))
''', [0, 6, 1]),
 "pause-state": ('''
 (label START)
 (poke 2270 0) (poke 2271 0)
 (set! key 80) (call check-keys) (poke 53760 (peek 2270))
 (set! key 80) (call check-keys) (poke 53761 (peek 2270))
 (poke 2271 0)
 (set! key 80) (call check-keys) (poke 53762 (peek 2270))
 (label DONE) (goto DONE))
''', [1, 1, 0, 0, 0]),
 "bag-permutation": ('''
 (label START)
 (call init-bag)
 (set! t0 1)
 (set! si 0)
 (while (< si 7)
   (set! sj 0)
   (while (< sj 7)
     (when (and (neq? si sj)
                (= (abyte 2256 si) (abyte 2256 sj)))
       (set! t0 0))
     (set! sj (1+ sj)))
   (when (> (abyte 2256 si) 6) (set! t0 0))
   (set! si (1+ si)))
 (poke 53760 t0)
 (label DONE) (goto DONE))
''', [1, 0, 0, 0, 0]),
 "rotation-kicks": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (set! px 9) (set! py 0) (set! pt 1) (set! prot 1)
 (call rotate-piece)
 (poke 53760 px)
 (poke 53761 prot)
 (set! px 4) (set! py 19) (set! pt 1) (set! prot 0)
 (call rotate-piece)
 (poke 53762 px)
 (poke 53763 prot)
 (poke 53764 py)
 (label DONE) (goto DONE))
''', [6, 2, 4, 1, 16]),
 "edge-reach": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (set! t0 0)
 (set! t6 0)
 (while (< t6 7)
   (set! t7 0)
   (while (< t7 4)
     (set! t1 0)
     (set! t2 15)
     (set! t3 0)
     (while (< t3 4)
       (set! cb (call piece-byte t6 t7 t3))
       (set! cdx (call piece-dx cb))
       (when (> cdx t1) (set! t1 cdx))
       (when (< cdx t2) (set! t2 cdx))
       (set! t3 (1+ t3)))
     (when (not (zero? t2)) (set! t0 (1+ t0)))
     (set! pt t6) (set! prot t7) (set! py 0)
     (set! px 0)
     (when (zero? (call can-place? 0 0 t6 t7)) (set! t0 (1+ t0)))
     (set! px (- 9 t1))
     (when (zero? (call can-place? px 0 t6 t7)) (set! t0 (1+ t0)))
     (set! px (- 8 t1))
     (call move-right)
     (when (not (= px (- 9 t1))) (set! t0 (1+ t0)))
     (set! px 1)
     (call move-left)
     (call move-left)
     (when (not (zero? px)) (set! t0 (1+ t0)))
     (set! t7 (1+ t7)))
   (set! t6 (1+ t6)))
 (poke 53760 t0)
 (label DONE) (goto DONE))
''', [0]),
 "shape-sanity": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (set! t0 0)
 ;; J must spawn with its left column under the top cell, not as a Z.
 (set! t4 0)
 (set! t5 0)
 (set! t3 0)
 (while (< t3 4)
   (set! cb (call piece-byte 5 0 t3))
   (set! cdx (call piece-dx cb))
   (set! cdy (call piece-dy cb))
   (when (and (zero? cdx) (= cdy 1)) (set! t4 1))
   (when (and (= cdx 1) (zero? cdy)) (set! t5 1))
   (set! t3 (1+ t3)))
 (when (zero? t4) (set! t0 (1+ t0)))
 (when (not (zero? t5)) (set! t0 (1+ t0)))
 ;; S rotated twice must still be S, not a Z.
 (set! pt 3) (set! prot 0) (set! px 4) (set! py 0)
 (call rotate-piece)
 (call rotate-piece)
 (set! t4 0)
 (set! t3 0)
 (while (< t3 4)
   (set! cb (call piece-byte pt prot t3))
   (when (and (= (call piece-dx cb) 2) (zero? (call piece-dy cb)))
     (set! t4 1))
   (set! t3 (1+ t3)))
 (when (zero? t4) (set! t0 (1+ t0)))
 (poke 53760 t0)
 (label DONE) (goto DONE))
''', [0]),
 "hud-labels": ('''
 (label START)
 (call init-system)
 (call start-game)
 (set! t0 0)
 ;; SCORE, NEXT, HOLD and HI labels are horizontal.
 (when (not (= (peek 32809) 51)) (set! t0 (1+ t0)))
 (when (not (= (peek 32810) 35)) (set! t0 (1+ t0)))
 (when (not (= (peek 32811) 47)) (set! t0 (1+ t0)))
 (when (not (= (peek 32812) 50)) (set! t0 (1+ t0)))
 (when (not (= (peek 32813) 37)) (set! t0 (1+ t0)))
 (when (not (= (peek 32835) 46)) (set! t0 (1+ t0)))
 (when (not (= (peek 32836) 37)) (set! t0 (1+ t0)))
 (when (not (= (peek 32837) 56)) (set! t0 (1+ t0)))
 (when (not (= (peek 32838) 52)) (set! t0 (1+ t0)))
 (when (not (= (peek 33075) 40)) (set! t0 (1+ t0)))
 (when (not (= (peek 33076) 47)) (set! t0 (1+ t0)))
 (when (not (= (peek 33077) 44)) (set! t0 (1+ t0)))
 (when (not (= (peek 33078) 36)) (set! t0 (1+ t0)))
 (when (not (= (peek 33169) 40)) (set! t0 (1+ t0)))
 (when (not (= (peek 33170) 41)) (set! t0 (1+ t0)))
 (poke 53760 t0)
 (label DONE) (goto DONE))
''', [0]),
 "board-layout": ('''
 (label START)
 (call init-system)
 (call start-game)
 (set! t0 0)
 (when (not (= (peek 32822) 1)) (set! t0 (1+ t0)))
 (when (not (= (peek 32833) 1)) (set! t0 (1+ t0)))
 (when (not (= (peek 32863) 0)) (set! t0 (1+ t0)))
 (when (not (= (peek 32872) 0)) (set! t0 (1+ t0)))
 (when (not (= (peek 32874) 0)) (set! t0 (1+ t0)))
 (when (not (= (peek 33662) 1)) (set! t0 (1+ t0)))
 (when (not (= (peek 33673) 1)) (set! t0 (1+ t0)))
 ;; PAUSE and GAME OVER are horizontal in the row-12 message band.
 (call draw-pause)
 (when (not (= (peek 33265) 48)) (set! t0 (1+ t0)))
 (when (not (= (peek 33269) 37)) (set! t0 (1+ t0)))
 (call draw-over)
 (when (not (= (peek 33263) 39)) (set! t0 (1+ t0)))
 (when (not (= (peek 33271) 50)) (set! t0 (1+ t0)))
 (poke 53760 t0)
 (label DONE) (goto DONE))
''', [0]),
 "block-bevel": ('''
 (label START)
 (call init-system)
 (call clear-board)
 ;; Covered landed cells should not get a top highlight.
 (aset! 2048 182 1)
 (aset! 2048 192 1)
 (call draw-board)
 ;; Falling O: every mino gets the capped bevel.
 (call draw-piece-at 0 0 4 0 3)
 (poke 53760 (peek 32863))
 (poke 53761 (peek 32864))
 (poke 53762 (peek 33585))
 (poke 53763 (peek 33625))
 (poke 53764 (peek 32867))
 (poke 53765 (peek 32868))
 (poke 53766 (peek 32907))
 (poke 53767 (peek 32908))
 (label DONE) (goto DONE))
''', [0, 0, 5, 8, 3, 3, 3, 3]),
 "ghost-landing": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 ;; O is one row above its landing square; its ghost overlaps the lower row.
 (set! pt 0) (set! px 4) (set! py 17) (set! prot 0)
 (call draw-piece-at pt prot px py 3)
 (call set-old-piece)
 (set! t6 255)
 (call draw-ghost)
 ;; Landing frame: the piece must remain visible, not be erased by the ghost.
 (set! py 18)
 (call sync-piece)
 (poke 53760 (peek 33587))
 (poke 53761 (peek 33588))
 (poke 53762 (peek 33627))
 (poke 53763 (peek 33628))
 (label DONE) (goto DONE))
''', [3, 3, 3, 3]),
 "lock-bevel": ('''
 (label START)
 (call init-shapes)
 (call init-bag)
 (call clear-board)
 (set! t6 255)
 ;; A landed block at row 10 is exposed (code 5).
 (aset! 2048 104 1)
 (call draw-board)
 ;; Lock an O on rows 8-9, covering row 10.
 (set! pt 0) (set! px 4) (set! py 8) (set! prot 0)
 (call lock-piece)
 (poke 53760 (peek 33267))
 (poke 53761 (peek 33268))
 (poke 53762 (peek 33307))
 (poke 53763 (peek 33308))
 (label DONE) (goto DONE))
''', [8, 0, 0, 0]),
 "counter-saturate": ('''
 (label START)
 (call init-shapes)
 (call init-bag)
 (call clear-board)
 (set! si 0)
 (while (< si 10)
   (when (or (< si 4) (> si 5))
     (aset! 2048 (+ 180 si) 1)
     (aset! 2048 (+ 190 si) 1))
   (set! si (1+ si)))
 (set! lines 254) (set! score 250) (set! level 25)
 (set! px 4) (set! py 0) (set! pt 0) (set! prot 0) (set! bagidx 0)
 (call hard-drop)
 (poke 53760 score)
 (poke 53761 lines)
 (poke 53762 level)
 (poke 53763 highscore)
 (label DONE) (goto DONE))
''', [255, 255, 25, 255]),
 "music-state": ('''
 (label START)
 (call init-system)
 (call music-play)
 (set! t0 (peek 2416))
 (set! t1 (peek 2417))
 (set! t2 (peek 2418))
 (set! t3 (abyte 2384 0))
 (set! t4 (abyte 2560 0))
 (set! t5 (peek 2416))
 (call music-stop)
 (poke 53760 t0)
 (poke 53761 t1)
 (poke 53762 t2)
 (poke 53763 t3)
 (poke 53764 t4)
 (poke 53765 t5)
 (poke 53766 (abyte 2416 9))
 (label DONE) (goto DONE))
''', [1, 10, 13, 0, 129, 1, 183, 0]),
 "tone-sfx": ('''
 (label START)
 (call music-init)
 ;; No timer installed yet: the effect is refused, not left stuck.
 (call music-sfx! 64 5 10 9)
 (poke 53760 (abyte 2448 0))
 (poke 53761 (abyte 2448 1))
 ;; With the timer installed the effect fields are recorded.
 (call music-play)
 (call music-sfx! 64 5 10 9)
 (call music-stop)
 (poke 53762 (abyte 2448 0))
 (poke 53763 (abyte 2448 1))
 (poke 53764 (abyte 2448 2))
 (poke 53765 (abyte 2448 3))
 (label DONE) (goto DONE))
''', [0, 0, 5, 64, 10, 9]),
 "title-layout": ('''
 (label START)
 (call init-system)
 (call init-title)
 (set! t0 0)
 ;; Colorful frame.
 (when (not (= (peek 32768) 1)) (set! t0 (1+ t0)))
 (when (not (= (peek 32788) 6)) (set! t0 (1+ t0)))
 (when (not (= (peek 32798) 3)) (set! t0 (1+ t0)))
 ;; 5x7 logo letter starts: orange, cyan, green, orange, cyan, green.
 (when (not (= (peek 32850) 5)) (set! t0 (1+ t0)))
 (when (not (= (peek 32856) 11)) (set! t0 (1+ t0)))
 (when (not (= (peek 32862) 3)) (set! t0 (1+ t0)))
 (when (not (= (peek 32868) 5)) (set! t0 (1+ t0)))
 (when (not (= (peek 32874) 11)) (set! t0 (1+ t0)))
 (when (not (= (peek 32880) 3)) (set! t0 (1+ t0)))
 ;; R diagonal leg: the old P-shaped R had nothing here.
 (when (not (= (peek 33031) 5)) (set! t0 (1+ t0)))
 (when (not (= (peek 33072) 5)) (set! t0 (1+ t0)))
 (when (not (= (peek 33112) 5)) (set! t0 (1+ t0)))
 ;; Symmetric sparkles above and below the wordmark.
 (when (not (= (peek 32811) 10)) (set! t0 (1+ t0)))
 (when (not (= (peek 32844) 10)) (set! t0 (1+ t0)))
 (when (not (= (peek 33131) 10)) (set! t0 (1+ t0)))
 (when (not (= (peek 33164) 10)) (set! t0 (1+ t0)))
 (call music-stop)
 (poke 53760 t0)
 (label DONE) (goto DONE))
''', [0]),
 "hard-drop-clean": ('''
 (label START)
 (call init-system)
 (call start-game)
 (call clear-board)
 (set! pt 0) (set! px 4) (set! py 5) (set! prot 0)
 (call draw-piece-at pt prot px py 3)
 (call set-old-piece)
 (call draw-ghost)
 (call hard-drop)
 (set! t0 0)
 ;; Old O cells at board row 5/6 must be cleared to solid navy.
 (when (not (= (peek 33067) 0)) (set! t0 (1+ t0)))
 (when (not (= (peek 33068) 0)) (set! t0 (1+ t0)))
 (when (not (= (peek 33107) 0)) (set! t0 (1+ t0)))
 (when (not (= (peek 33108) 0)) (set! t0 (1+ t0)))
 ;; Landing top is a capped landed block; the covered cell below is flat.
 (when (not (= (peek 33587) 5)) (set! t0 (1+ t0)))
 (when (not (= (peek 33627) 8)) (set! t0 (1+ t0)))
 (poke 53760 t0)
 (label DONE) (goto DONE))
''', [0]),
 "lock-slide": ('''
 (label START)
 (call init-shapes)
 (call clear-board)
 (set! pt 0) (set! px 4) (set! py 18) (set! prot 0)
 (set! tick 0) (set! grav 10) (set! locktimer 5)
 (call move-left)
 (poke 53760 px)
 (poke 53761 locktimer)
 (call move-right)
 (poke 53762 px)
 (poke 53763 locktimer)
 (set! locktimer 6)
 (call update-gravity)
 (poke 53764 locktimer)
 (poke 53765 (abyte 2048 194))
 (call update-gravity)
 (poke 53766 locktimer)
 (poke 53767 (abyte 2048 194))
 (label DONE) (goto DONE))
''', [3, 0, 4, 0, 7, 0, 0, 1]),
 "title-prompts": ('''
 (label START)
 (call init-system)
 (call init-title)
 (set! t0 0)
 ;; Tetromino lineup and prompts.
 (when (not (= (peek 33253) 5)) (set! t0 (1+ t0)))
 (when (not (= (peek 33259) 6)) (set! t0 (1+ t0)))
 (when (not (= (peek 33307) 3)) (set! t0 (1+ t0)))
 (when (not (= (peek 33272) 6)) (set! t0 (1+ t0)))
 (when (not (= (peek 33279) 5)) (set! t0 (1+ t0)))
 (when (not (= (peek 33283) 3)) (set! t0 (1+ t0)))
 (when (not (= (peek 33503) 48)) (set! t0 (1+ t0)))
 (when (not (= (peek 33513) 52)) (set! t0 (1+ t0)))
 (when (not (= (peek 33583) 45)) (set! t0 (1+ t0)))
 (when (not (= (peek 33585) 45)) (set! t0 (1+ t0)))
 (when (not (= (peek 33592) 46)) (set! t0 (1+ t0)))
 ;; Music is running on the title page.
 (when (not (= (peek 2416) 1)) (set! t0 (1+ t0)))
 ;; M toggles the score off; the title repaint then shows MUSIC OFF.
 (set! key 77) (call check-keys)
 (when (not (= (peek 2416) 0)) (set! t0 (1+ t0)))
 (call draw-music-prompt)
 (when (not (= (peek 33592) 38)) (set! t0 (1+ t0)))
 (when (not (= (peek 33593) 38)) (set! t0 (1+ t0)))
 ;; The font's F glyph must exist, or OFF would render as blanks.
 (when (not (= (peek 35121) 168)) (set! t0 (1+ t0)))
 (when (not (= (peek 35123) 160)) (set! t0 (1+ t0)))
 (when (not (= (peek 35125) 128)) (set! t0 (1+ t0)))
 ;; Release and press again: the edge latch must allow music back on.
 (set! key 0) (call check-keys)
 (set! key 77) (call check-keys)
 (when (not (= (peek 2416) 1)) (set! t0 (1+ t0)))
 (call draw-music-prompt)
 (when (not (= (peek 33592) 46)) (set! t0 (1+ t0)))
 (call music-stop)
 (poke 53760 t0)
 (label DONE) (goto DONE))
''', [0]),
}

def run_case(name):
    source, expected = CASES[name]
    text = open(SRC).read()
    head = text[:text.index(MARK)]
    scm = os.path.join(TMP, name + ".scm")
    xex = os.path.join(TMP, name + ".xex")
    rec = os.path.join(TMP, name + ".dat")
    open(scm, "w").write(head + source)
    r = subprocess.run([BUILD, LIB, scm, xex], cwd=ATARI,
                       capture_output=True, text=True)
    if r.returncode:
        return False, "build: " + r.stdout + r.stderr
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    proc = subprocess.Popen([
        "atari800", "-xl", "-nobasic", "-nosound", "-windowed",
        "-pokeyrec", "-pokeyrec-interval", "20", "-pokeyrec-file", rec,
        "-run", xex], cwd=ATARI, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
    data = open(rec, "rb").read()
    last = list(data[-9:-1]) if len(data) >= 9 else []
    got = last[:len(expected)]
    return got == expected, f"expected {expected}, got {got}"

def main():
    if not shutil.which("atari800"):
        print("SKIP game tests: atari800 not found")
        return 0
    os.makedirs(TMP, exist_ok=True)
    failures = 0
    for name in CASES:
        ok, detail = run_case(name)
        print(("PASS " if ok else "FAIL ") + name + (": " + detail if not ok else ""))
        if not ok:
            failures += 1
    for f in os.listdir(TMP):
        os.remove(os.path.join(TMP, f))
    print(f"---\\ngame: {len(CASES)-failures} passed, {failures} failed")
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())
