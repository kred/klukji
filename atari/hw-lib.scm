;;; hw-lib.scm -- small Atari 8-bit hardware library for the Scheme compiler.
;;; Video: ANTIC mode 4 multicolor text, 40x24, screen $8000, display list $8C00,
;;; character set $8800. Sound: POKEY. Input: joystick ports 1/2 and keys.

(
 ;; Banked-memory API. These procedures are deliberately emitted first so
 ;; their code stays below $4000 while $4000-$7FFF is switched to a bank.
 ;; Call them from any code; they restore primary memory before returning.
 ;; Bank page allocator: 16 banks x 64 pages, one bit per page.
 ;; Map at $8D00 (128 bytes), masks at $8D80 (8 bytes).
 (define (bank-init)
   (define bap 0)
   (while (< bap 128)
     (aset! 36096 bap 0)
     (set! bap (1+ bap)))
   (aset! 36224 0 1) (aset! 36224 1 2)
   (aset! 36224 2 4) (aset! 36224 3 8)
   (aset! 36224 4 16) (aset! 36224 5 32)
   (aset! 36224 6 64) (aset! 36224 7 128))

 (define (bank-alloc bank)
   (define bap 0)
   (define bai 0)
   (define bam 0)
   (define bac 0)
   (when (>= bank 16) (return 255))
   (while (< bap 64)
     (set! bai (+ (* bank 8) (quotient bap 8)))
     (set! bam (abyte 36224 (band bap 7)))
     (set! bac (abyte 36096 bai))
     (if (zero? (band bac bam))
         (begin
           (aset! 36096 bai (bor bac bam))
           (return bap))
         (set! bap (1+ bap))))
   (return 255))

 (define (bank-free bank page)
   (when (>= bank 16) (return 0))
   (when (>= page 64) (return 0))
   (set! bai (+ (* bank 8) (quotient page 8)))
   (set! bam (abyte 36224 (band page 7)))
   (set! bac (abyte 36096 bai))
   (aset! 36096 bai (band bac (- 255 bam)))
   (return 0))

 (define (bank-read bank page off)
   (when (>= page 64) (return 0))
   (bank! bank)
   ;; Banked RAM is visible at $4000 + page*256 + off.
   (set! bap (mem-read (+ page 64) off))
   (bank-base!)
   (return bap))

 (define (bank-write bank page off value)
   (when (>= page 64) (return 0))
   (bank! bank)
   (mem-write (+ page 64) off value)
   (bank-base!)
   (return 0))

 (define (bank-fill bank page off count value)
   (set! bam page) (set! bac off) (set! bai 0)
   (bank! bank)
   (while (and (< bai count) (< bam 64))
     (mem-write (+ bam 64) bac value)
     (set! bac (+ bac 1))
     (when (zero? bac) (set! bam (1+ bam)))
     (set! bai (1+ bai)))
   (bank-base!)
   (return 0))

 ;; Fill screen memory ($8000, 24 rows x 40 columns).
 (define (fill-screen value)
   (define row 0)
   (while (< row 24)
     (define col 0)
     (while (< col 40)
       (screen! row col value)
       (set! col (+ col 1)))
     (set! row (+ row 1))))

 ;; Fill the whole character set at $8800-$8BFF (four consecutive pages).
 (define (fill-chars value)
   (define i 0)
   (while (< i 255)
     (aset! 34816 i value)
     (aset! 35072 i value)
     (aset! 35328 i value)
     (aset! 35584 i value)
     (set! i (+ i 1)))
   (aset! 34816 255 value)
   (aset! 35072 255 value)
   (aset! 35328 255 value)
   (aset! 35584 255 value))

 (define (init-font)
   (call fill-chars 0)
   ;; Multicolor glyphs for ANTIC mode 4.
   ;; code 1: solid PF0 frame;
   ;; code 3: PF2 falling block, cyan top bevel, background right/bottom;
   ;; code 4: PF1 ghost outline; code 5: PF0 landed block with top bevel;
   ;; code 6: solid PF1 title block;
   ;; code 8: PF0 landed block without top bevel (covered cell);
   ;; code 10: 2x2 PF1 sparkle; code 11: flat PF1 logo brick.
   (aset! 34816 8 85)
   (aset! 34816 9 85)
   (aset! 34816 10 85)
   (aset! 34816 11 85)
   (aset! 34816 12 85)
   (aset! 34816 13 85)
   (aset! 34816 14 85)
   (aset! 34816 15 85)
   (aset! 34816 24 170)
   (aset! 34816 25 252)
   (aset! 34816 26 252)
   (aset! 34816 27 252)
   (aset! 34816 28 252)
   (aset! 34816 29 252)
   (aset! 34816 30 252)
   (aset! 34816 31 0)
   (aset! 34816 32 170)
   (aset! 34816 33 130)
   (aset! 34816 34 130)
   (aset! 34816 35 130)
   (aset! 34816 36 130)
   (aset! 34816 37 130)
   (aset! 34816 38 170)
   (aset! 34816 39 0)
   (aset! 34816 40 170)
   (aset! 34816 41 84)
   (aset! 34816 42 84)
   (aset! 34816 43 84)
   (aset! 34816 44 84)
   (aset! 34816 45 84)
   (aset! 34816 46 84)
   (aset! 34816 47 0)
   (aset! 34816 48 170)
   (aset! 34816 49 170)
   (aset! 34816 50 170)
   (aset! 34816 51 170)
   (aset! 34816 52 170)
   (aset! 34816 53 170)
   (aset! 34816 54 170)
   (aset! 34816 55 0)
   (aset! 34816 64 84)
   (aset! 34816 65 84)
   (aset! 34816 66 84)
   (aset! 34816 67 84)
   (aset! 34816 68 84)
   (aset! 34816 69 84)
   (aset! 34816 70 84)
   (aset! 34816 71 0)
   (aset! 34816 83 40)
   (aset! 34816 84 40)
   (aset! 34816 88 168)
   (aset! 34816 89 168)
   (aset! 34816 90 168)
   (aset! 34816 91 168)
   (aset! 34816 92 168)
   (aset! 34816 93 168)
   (aset! 34816 94 168)
   (aset! 34816 95 0)
   ;; text glyph pixels use PF1 (2-bit value 2).
   (aset! 34816 129 168)
   (aset! 34816 130 136)
   (aset! 34816 131 136)
   (aset! 34816 132 136)
   (aset! 34816 133 168)
   (aset! 34816 137 32)
   (aset! 34816 138 160)
   (aset! 34816 139 32)
   (aset! 34816 140 32)
   (aset! 34816 141 168)
   (aset! 34816 145 168)
   (aset! 34816 146 8)
   (aset! 34816 147 168)
   (aset! 34816 148 128)
   (aset! 34816 149 168)
   (aset! 34816 153 168)
   (aset! 34816 154 8)
   (aset! 34816 155 168)
   (aset! 34816 156 8)
   (aset! 34816 157 168)
   (aset! 34816 161 136)
   (aset! 34816 162 136)
   (aset! 34816 163 168)
   (aset! 34816 164 8)
   (aset! 34816 165 8)
   (aset! 34816 169 168)
   (aset! 34816 170 128)
   (aset! 34816 171 168)
   (aset! 34816 172 8)
   (aset! 34816 173 168)
   (aset! 34816 177 168)
   (aset! 34816 178 128)
   (aset! 34816 179 168)
   (aset! 34816 180 136)
   (aset! 34816 181 168)
   (aset! 34816 185 168)
   (aset! 34816 186 8)
   (aset! 34816 187 32)
   (aset! 34816 188 32)
   (aset! 34816 189 32)
   (aset! 34816 193 168)
   (aset! 34816 194 136)
   (aset! 34816 195 168)
   (aset! 34816 196 136)
   (aset! 34816 197 168)
   (aset! 34816 201 168)
   (aset! 34816 202 136)
   (aset! 34816 203 168)
   (aset! 34816 204 8)
   (aset! 34816 205 168)
   (aset! 35072 9 32)
   (aset! 35072 10 136)
   (aset! 35072 11 168)
   (aset! 35072 12 136)
   (aset! 35072 13 136)
   (aset! 35072 25 168)
   (aset! 35072 26 128)
   (aset! 35072 27 128)
   (aset! 35072 28 128)
   (aset! 35072 29 168)
   (aset! 35072 33 160)
   (aset! 35072 34 136)
   (aset! 35072 35 136)
   (aset! 35072 36 136)
   (aset! 35072 37 160)
   (aset! 35072 41 168)
   (aset! 35072 42 128)
   (aset! 35072 43 160)
   (aset! 35072 44 128)
   (aset! 35072 45 168)
   (aset! 35072 57 168)
   (aset! 35072 58 128)
   (aset! 35072 59 136)
   (aset! 35072 60 136)
   (aset! 35072 61 168)
   (aset! 35072 65 136)
   (aset! 35072 66 136)
   (aset! 35072 67 168)
   (aset! 35072 68 136)
   (aset! 35072 69 136)
   (aset! 35072 73 168)
   (aset! 35072 74 32)
   (aset! 35072 75 32)
   (aset! 35072 76 32)
   (aset! 35072 77 168)
   (aset! 35072 97 128)
   (aset! 35072 98 128)
   (aset! 35072 99 128)
   (aset! 35072 100 128)
   (aset! 35072 101 168)
   (aset! 35072 105 136)
   (aset! 35072 106 168)
   (aset! 35072 107 168)
   (aset! 35072 108 136)
   (aset! 35072 109 136)
   (aset! 35072 113 136)
   (aset! 35072 114 168)
   (aset! 35072 115 136)
   (aset! 35072 116 136)
   (aset! 35072 117 136)
   (aset! 35072 121 168)
   (aset! 35072 122 136)
   (aset! 35072 123 136)
   (aset! 35072 124 136)
   (aset! 35072 125 168)
   (aset! 35072 129 168)
   (aset! 35072 130 136)
   (aset! 35072 131 168)
   (aset! 35072 132 128)
   (aset! 35072 133 128)
   (aset! 35072 145 168)
   (aset! 35072 146 136)
   (aset! 35072 147 168)
   (aset! 35072 148 160)
   (aset! 35072 149 136)
   (aset! 35072 153 168)
   (aset! 35072 154 128)
   (aset! 35072 155 168)
   (aset! 35072 156 8)
   (aset! 35072 157 168)
   (aset! 35072 161 168)
   (aset! 35072 162 32)
   (aset! 35072 163 32)
   (aset! 35072 164 32)
   (aset! 35072 165 32)
   (aset! 35072 169 136)
   (aset! 35072 170 136)
   (aset! 35072 171 136)
   (aset! 35072 172 136)
   (aset! 35072 173 168)
   (aset! 35072 177 136)
   (aset! 35072 178 136)
   (aset! 35072 179 136)
   (aset! 35072 180 136)
   (aset! 35072 181 32)
   (aset! 35072 193 136)
   (aset! 35072 194 136)
   (aset! 35072 195 32)
   (aset! 35072 196 136)
   (aset! 35072 197 136)
   )
 ;; Fill the display list ($8C00, 32 bytes).
 (define (fill-dlist value)
   (define i 0)
   (while (< i 32)
     (aset! 35840 i value)
     (set! i (+ i 1))))

 ;; Set up ANTIC mode-4 display list, multicolor font, screen and palette.
 (define (init-video)
   (call fill-dlist 4)
   (aset! 35840 0 112) (aset! 35840 1 112) (aset! 35840 2 112)
   (aset! 35840 3 68)
   (aset! 35840 4 0) (aset! 35840 5 128)
   (aset! 35840 29 65)
   (aset! 35840 30 0) (aset! 35840 31 140)

   (call init-font)
   (call fill-screen 0)

   ;; ANTIC mode 4: PF0 coral/orange frame/landed, PF1 cyan HUD/bevels,
   ;; PF2 green falling piece, PF3 spare; COLBK dark navy.
   (poke 53270 44)                 ; PF0 = orange/coral
   (poke 53271 156)                ; PF1 = cyan
   (poke 53272 188)                ; PF2 = green
   (poke 53273 14)                 ; PF3 = white (spare)
   (poke 53274 132)                ; COLBK = dark navy

   ;; Correct OS shadows (COLOR0..4, SDMCTL, SDLST, CHBAS).
   (poke 708 44) (poke 709 156) (poke 710 188) (poke 711 14) (poke 712 132)
   (poke 559 34)                   ; SDMCTL = $22
   (poke 560 0) (poke 561 140)     ; SDLST = $8C00
   (poke 756 136)                  ; CHBAS = $88

   (poke 54274 0) (poke 54275 140) ; DLISTL/H = $8C00
   (poke 54281 136)                ; CHBASE = $88
   (poke 54272 34)                 ; DMACTL = $22
   ;; Enable VBI now that all shadows are correct; this keeps keyboard
   ;; repeat and console handling alive without losing our display.
   (poke 54286 64))                ; NMIEN = VBI only

 (define (clear-screen!)
   (call fill-screen 0))

 ;; Double-buffer support. Draw page 132 = $8400; display page 128 = $8000.
 ;; After drawing, call show-buffer! or show-screen!; the caller owns which
 ;; page is front. Buffer occupies $8400-$87BF; the display list is at $8C00.
 (define (draw-buffer!)
   (screen-page! 132))

 (define (draw-screen!)
   (screen-page! 128))

 (define (show-buffer!)
   (aset! 35840 4 0) (aset! 35840 5 132))

 (define (show-screen!)
   (aset! 35840 4 0) (aset! 35840 5 128))

 (define (set-hscroll! n) (poke 54276 n) (poke 35872 n))
 (define (set-vscroll! n) (poke 54277 n) (poke 35873 n))
 (define (set-chactl! n) (poke 54273 n) (poke 35874 n))
 (define (enable-dli!) (poke 54286 192))
 (define (disable-dli!) (poke 54286 64))

 ;; Player/missile graphics: PMBASE $9000, four 8-pixel players.
 ;; Visible player data starts at PMBASE+$400+32 ($9420), one byte/scanline.
 ;; DMACTL/SDMCTL $3A = display-list DMA + normal playfield + single-line
 ;; player DMA. The SDMCTL shadow at 559 must match, or the OS VBI restores
 ;; $22 and PMG flickers off. GRACTL=2 enables players; missiles stay off.
 ;; GTIA collision registers. Clear once per frame with clear-collisions!.
 (define (clear-collisions!) (poke 53278 0))

 (define (player-playfield-collision p)
   (if (= p 0) (return (peek 53252)))
   (if (= p 1) (return (peek 53253)))
   (if (= p 2) (return (peek 53254)))
   (if (= p 3) (return (peek 53255)))
   (return 0))

 (define (player-player-collision p)
   (if (= p 0) (return (peek 53260)))
   (if (= p 1) (return (peek 53261)))
   (if (= p 2) (return (peek 53262)))
   (if (= p 3) (return (peek 53263)))
   (return 0))

 (define (init-pm)
   (poke 54279 144)                 ; PMBASE = $90
   (poke 559 58) (poke 54272 58)    ; SDMCTL/DMACTL = $3A: 1-line player DMA
   (poke 53277 2)                   ; GRACTL = players only
   ;; The first 32 bytes of each player page are above the 192-line display;
   ;; clear the visible strip at data offset 32..223.
   (define pmi 0)
   (while (< pmi 192)
     (aset! 37888 (+ 32 pmi) 0) (aset! 38144 (+ 32 pmi) 0)
     (aset! 38400 (+ 32 pmi) 0) (aset! 38656 (+ 32 pmi) 0)
     (set! pmi (1+ pmi))))

 ;; Fill count visible scanlines of player p starting at screen scanline start.
 ;; The library hides the +32 PMG data offset; callers use screen rows/scanlines.
 (define (player-fill! p start count value)
   (define pfi 0)
   (while (< pfi count)
     (if (= p 0) (aset! 37888 (+ 32 (+ start pfi)) value))
     (if (= p 1) (aset! 38144 (+ 32 (+ start pfi)) value))
     (if (= p 2) (aset! 38400 (+ 32 (+ start pfi)) value))
     (if (= p 3) (aset! 38656 (+ 32 (+ start pfi)) value))
     (set! pfi (1+ pfi))))


 ;; PRIOR: bit 2 = playfield in front of all players, background last.
 (define (pm-priority! p)
   (poke 623 p) (poke 53275 p))

 (define (player-x! p x)
   (if (= p 0) (poke 53248 x))
   (if (= p 1) (poke 53249 x))
   (if (= p 2) (poke 53250 x))
   (if (= p 3) (poke 53251 x)))

 (define (player-color! p c)
   (if (= p 0) (poke 53266 c))
   (if (= p 1) (poke 53267 c))
   (if (= p 2) (poke 53268 c))
   (if (= p 3) (poke 53269 c)))

 (define (player-size! p s)
   (if (= p 0) (poke 53256 s))
   (if (= p 1) (poke 53257 s))
   (if (= p 2) (poke 53258 s))
   (if (= p 3) (poke 53259 s)))

 (define (player-solid! p)
   (call player-fill! p 0 8 255))

 (define (player-clear! p)
   (call player-fill! p 0 8 0))

 ;; Draw a filled rectangle on the character grid.
 (define (fill-rect! x y w h code)
   (define yy 0)
   (set! yy y)
   (while (< yy (+ y h))
     (define xx 0)
     (set! xx x)
     (while (< xx (+ x w))
       (screen! yy xx code)
       (set! xx (+ xx 1)))
     (set! yy (+ yy 1))))

 ;; Frame pacing: VCOUNT is the scanline counter divided by two.
 (define (wait-vblank)
   (define v 0)
   (set! v (peek 54283))
   (while (> v 0)
     (set! v (peek 54283))))

 (define (present!)
   (call wait-vblank)
   (return 0))

 ;; Joystick port 1 directions (PORTA low nibble, active low).
 (define (read-joystick)
   (return (band (peek 54016) 15)))

 ;; Joystick port 2 directions (PORTA high nibble, active low).
 (define (read-joystick2)
   (return (band (peek 54016) 240)))

 ;; Joystick port 1 fire is GTIA TRIG0 ($D010), active low.
 (define (joystick-fire?)
   (if (= (band (peek 53264) 1) 0) (return 1))
   (return 0))

 ;; Joystick port 2 fire is GTIA TRIG1 ($D011).
 (define (joystick2-fire?)
   (if (= (band (peek 53265) 1) 0) (return 1))
   (return 0))

 ;; Delay by N units of 180 inner iterations (useful only for short beeps).
 (define (delay n)
   (define i 0)
   (while (< i n)
     (define j 0)
     (while (< j 180)
       (set! j (+ j 1)))
     (set! i (+ i 1))))

 (define (plot x y code)
   (screen! y x code))

 (define (draw-hline x y len code)
   (define i 0)
   (while (< i len)
     (screen! y (+ x i) code)
     (set! i (+ i 1))))

 (define (draw-vline x y len code)
   (define i 0)
   (while (< i len)
     (screen! (+ y i) x code)
     (set! i (+ i 1))))

 (define (draw-box x y w h code)
   (call draw-hline x y w code)
   (call draw-hline x (+ y (- h 1)) w code)
   (call draw-vline x y h code)
   (call draw-vline (+ x (- w 1)) y h code))

 ;; Draw one multicolor text character (screen codes 0..63).
 (define (draw-char x y code)
   (screen! y x code))

 (define (draw-digit x y digit)
   (screen! y x (+ 16 (band digit 15))))

 ;; Draw a three-digit number at x..x+2.
 (define (draw-number x y n)
   (call draw-digit x y (quotient n 100))
   (call draw-digit (+ x 1) y (quotient (modulo n 100) 10))
   (call draw-digit (+ x 2) y (modulo n 10)))

 ;; Set a GTIA playfield color and its OS shadow.
 ;; reg: 0..3 = COLPF0..COLPF3, 4 = COLBK.
 (define (set-color! reg value)
   (if (= reg 0) (begin (poke 53270 value) (poke 708 value)))
   (if (= reg 1) (begin (poke 53271 value) (poke 709 value)))
   (if (= reg 2) (begin (poke 53272 value) (poke 710 value)))
   (if (= reg 3) (begin (poke 53273 value) (poke 711 value)))
   (if (= reg 4) (begin (poke 53274 value) (poke 712 value))))

 ;; --------------------------------------------------------------------
 ;; POKEY sound
 ;; --------------------------------------------------------------------

 (define audctl 0)

 (define (sound-init)
   (set! audctl 0)
   (poke 53768 0)                ; AUDCTL = 0
   (poke 53761 0) (poke 53763 0) (poke 53765 0) (poke 53767 0)
   (poke 2688 0) (poke 2689 0) (poke 2690 0) (poke 2691 0))

 ;; Pure tone: AUDC bits 4-7 = distortion 10, bits 0-3 = volume.
 (define (set-tone! channel freq volume)
   (define ctrl 0)
   (set! ctrl (+ 160 (band volume 15)))
   (if (= channel 0) (begin (poke 53760 freq) (poke 53761 ctrl)))
   (if (= channel 1) (begin (poke 53762 freq) (poke 53763 ctrl)))
   (if (= channel 2) (begin (poke 53764 freq) (poke 53765 ctrl)))
   (if (= channel 3) (begin (poke 53766 freq) (poke 53767 ctrl))))

 ;; Non-blocking one-shot tones. Timers live at $0A80-$0A83; tone-start
 ;; arms a voice, tone-tick expires it once per frame, tone-stop cancels it.
 (define (tone-start channel freq volume frames)
   (aset! 2688 channel frames)
   (call set-tone! channel freq volume))

 (define (tone-tick)
   (when (> (abyte 2688 0) 0)
     (aset! 2688 0 (1- (abyte 2688 0)))
     (when (zero? (abyte 2688 0)) (call silence-voice! 0)))
   (when (> (abyte 2688 1) 0)
     (aset! 2688 1 (1- (abyte 2688 1)))
     (when (zero? (abyte 2688 1)) (call silence-voice! 1)))
   (when (> (abyte 2688 2) 0)
     (aset! 2688 2 (1- (abyte 2688 2)))
     (when (zero? (abyte 2688 2)) (call silence-voice! 2)))
   (when (> (abyte 2688 3) 0)
     (aset! 2688 3 (1- (abyte 2688 3)))
     (when (zero? (abyte 2688 3)) (call silence-voice! 3))))

 (define (tone-stop channel)
   (aset! 2688 channel 0)
   (call silence-voice! channel))

 ;; 16-bit paired voices: pair 0 joins channels 0+1, pair 1 joins 2+3.
 ;; lo/hi are the low/high frequency bytes; keep AUDCTL state in audctl.
 (define (set-tone16! pair lo hi volume)
   (define ctrl 0)
   (set! ctrl (+ 160 (band volume 15)))
   (if (= pair 0)
       (begin
         (set! audctl (bor audctl 4))
         (poke 53768 audctl)
         (poke 53760 lo) (poke 53762 hi)
         (poke 53761 ctrl) (poke 53763 0)))
   (if (= pair 1)
       (begin
         (set! audctl (bor audctl 8))
         (poke 53768 audctl)
         (poke 53764 lo) (poke 53766 hi)
         (poke 53765 ctrl) (poke 53767 0))))

 (define (clear-tone16! pair)
   (if (= pair 0)
       (begin
         (set! audctl (band audctl 251))
         (poke 53768 audctl)
         (poke 53761 0) (poke 53763 0)))
   (if (= pair 1)
       (begin
         (set! audctl (band audctl 247))
         (poke 53768 audctl)
         (poke 53765 0) (poke 53767 0))))

 ;; Simple software volume envelope (one delay unit per volume step).
 (define (play-envelope channel freq volume)
   (define ev volume)
   (while (> ev 0)
     (call set-tone! channel freq ev)
     (call delay 1)
     (set! ev (1- ev)))
   (call silence-voice! channel))

 (define (silence-voice! channel)
   (if (= channel 0) (poke 53761 0))
   (if (= channel 1) (poke 53763 0))
   (if (= channel 2) (poke 53765 0))
   (if (= channel 3) (poke 53767 0)))

 (define (silence!)
   (call sound-init))

 (define (play-tone channel freq volume duration)
   (call set-tone! channel freq volume)
   (call delay duration)
   (call silence-voice! channel))

 ;; --------------------------------------------------------------------
 ;; Keyboard and joystick predicates
 ;; --------------------------------------------------------------------

 ;; Raw POKEY scan code ($D209), not ATASCII. $FF when no key was pressed.
 (define (read-kbcode)
   (return (peek 53769)))

 (define (read-skstat)
   (return (peek 53775)))

 ;; SKSTAT bit 2 is 0 while a non-modifier key is held.
 (define (any-key?)
   (if (= (band (peek 53775) 4) 0) (return 1))
   (return 0))

 ;; Decode the 6-bit POKEY scan code (KBCODE) to ATASCII for game keys.
 (define (decode-scan s)
   (if (= s 63) (return 65))       ; A
   (if (= s 58) (return 68))       ; D
   (if (= s 46) (return 87))       ; W
   (if (= s 62) (return 83))       ; S
   (if (= s 10) (return 80))       ; P
   (if (= s 40) (return 82))       ; R
   (if (= s 57) (return 72))       ; H
   (if (= s 33) (return 32))       ; Space
   (if (= s 12) (return 155))      ; Return
   (if (= s 28) (return 27))       ; Escape
   (return 0))

 ;; Keyboard state lives at $08DA-$08DC (below the shape table).
 ;; $08DA = last scan, $08DB = repeat counter, $08DC = temp scan.

 ;; Decoded POKEY KBCODE while held; read-key does not consume it.
 (define (read-key)
   (if (= (band (peek 53775) 4) 0)
       (return (call decode-scan (band (peek 53769) 63)))
       (begin
         (poke 2266 255)
         (poke 2267 0)
         (return 0))))

 ;; 1 on the initial press and every repeat interval, 0 between repeats.
 (define (key-repeat?)
   (if (not (= (band (peek 53775) 4) 0))
       (begin (poke 2266 255) (poke 2267 0) (return 0)))
   (poke 2268 (band (peek 53769) 63))
   (if (= (peek 2268) (peek 2266))
       (if (zero? (peek 2267))
           (begin (poke 2267 5) (return 1))
           (begin (poke 2267 (1- (peek 2267))) (return 0)))
       (begin
         (poke 2266 (peek 2268))
         (poke 2267 10)
         (return 1))))

 ;; Paddles: write POTGO ($D20B) to start a scan, then read POT0..7.
 (define (start-paddles)
   (poke 53771 0))

 (define (read-paddle n)
   (if (= n 0) (return (peek 53760)))
   (if (= n 1) (return (peek 53761)))
   (if (= n 2) (return (peek 53762)))
   (if (= n 3) (return (peek 53763)))
   (if (= n 4) (return (peek 53764)))
   (if (= n 5) (return (peek 53765)))
   (if (= n 6) (return (peek 53766)))
   (if (= n 7) (return (peek 53767)))
   (return 255))

 ;; GTIA CONSOL: bits 0..2 START/SELECT/OPTION, active low.
 (define (read-console)
   (return (band (peek 53279) 7)))

 (define (joystick-up?)
   (if (= (band (peek 54016) 1) 0) (return 1)) (return 0))
 (define (joystick-down?)
   (if (= (band (peek 54016) 2) 0) (return 1)) (return 0))
 (define (joystick-left?)
   (if (= (band (peek 54016) 4) 0) (return 1)) (return 0))
 (define (joystick-right?)
   (if (= (band (peek 54016) 8) 0) (return 1)) (return 0))
)
