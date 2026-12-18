;;; scribe2.scm -- a 64-column, 320x192 screen editor for the Atari 8-bit.
;;;
;;; The screen is ANTIC mode 15 (GRAPHICS 8): 320x192 pixels, one bit per
;;; pixel.  A 5x8 cell holds a 4x6 public-domain glyph plus a one-pixel gap,
;;; so the grid is 64 columns by 24 rows.  The top row is a title bar, rows
;;; 1..21 are the document window, and rows 22/23 are status and help bars.
;;;
;;; The document is 168 lines of 64 columns at $6600-$8FFF.  Two tables at
;;; $9300 map logical lines to physical 64-byte slots and slots to addresses;
;;; a free stack at $9540 makes line insert/delete cheap.  The bitmap is at
;;; $A000 with the usual 16-byte hole at $AFF0 and a second LMS at $B000.
;;; The display list is at $BE10, the font at $9000-$92FF, and the
;;; shift/mask/row tables at $9600-$98FF, with the shifted-high table at
;;; $9F00.  The compiler's static arena lives at $9900-$9DFF.
;;;
;;; Keys: arrows move, RETURN splits a line, BACKSPACE deletes left,
;;; CTRL+D deletes a line, CTRL+S saves, CTRL+O opens, CTRL+T toggles the
;;; light/dark theme, CTRL+N starts a new document, CTRL+H shows help, and
;;; CTRL+Q stops at the "press RESET" screen.

(
 ;; ------------------------------------------------------------------
 ;; State.  The editor's hot state stays in zero page; the drawing
 ;; scratch lives in the static arena so the parameter and expression
 ;; temporaries keep room to work.
 ;; ------------------------------------------------------------------
 (define cur-line 0)           ; absolute line, 0..167
 (define cur-col 0)            ; column, 0..63
 (define top-line 0)           ; first visible line
 (define old-line 0)
 (define old-col 0)
 (define old-top 0)
 (define modified 0)
 (define theme 0)              ; 0 dark, 1 light
 (define key 0)
 (define n 0)
 (define ok 0)
 (define last 0)
 (define len 0)
 (define done 0)
 (define line-count 1)
 (define free-sp 167)
 (define new-slot 0)
 (define slot 0)
 (define-abs c 0)
 (define-abs g 0)
 (define-abs ch 0)
 (define-abs pat 0)
 (define-abs off 0)
 (define-abs boff 0)
 (define-abs idx 0)
 (define-abs mhi 0)
 (define-abs mlo 0)
 (define-abs oldhi 0)
 (define-abs newhi 0)
 (define-abs oldlo 0)
 (define-abs newlo 0)
 (define-abs ridx 0)
 (define-abs col 0)
 ;; Cached screen state: only changed status cells are repainted, and the
 ;; title/help bars are skipped when their contents and bitmap are intact.
 (define-abs st-line 255)
 (define-abs st-col 255)
 (define-abs st-mod 255)
 (define-abs st-theme 255)
 (define-abs st-valid 0)
 (define-abs shown-mod 255)
 (define-abs title-dirty 1)
 (define-abs help-dirty 1)
 (define-abs-word ba 0)
 (define-abs-word paddr 0)
 (define-abs-word rowbase 0)
 (define-abs-word fontbase 0)
 (define-abs-word fname "D1:NOTES.TXT")
 (define-abs-word msg " ")

 ;; ------------------------------------------------------------------
 ;; Memory map constants.
 ;; ------------------------------------------------------------------
 ;; $9300 line map, $93C0 slot low, $9480 slot high, $9540 free stack.
 ;; $6600 document, $9000 font, $9F00 shifted high, $9600 shifted low,
 ;; $9700 row low, $97C0 row high, $9880 masks, $9E00 line cache,
 ;; $9E40 column byte, $9E80 column bit, $A000 bitmap, $BE10 display list.

 (define-macro (text x y s)
   `(begin (set-word! msg ,s)
           (call bmp-text ,x ,y (wlow msg) (whigh msg) 0)))
 (define-macro (text-inv x y s)
   `(begin (set-word! msg ,s)
           (call bmp-text ,x ,y (wlow msg) (whigh msg) 1)))

 ;; ------------------------------------------------------------------
 ;; Buffer table.  The logical-to-slot map, slot address tables, and free
 ;; stack are split into byte arrays so every index stays below 256.
 ;; ------------------------------------------------------------------
 (define (init-buffer-table)
   (let ((i 0))
     (while (< i 168)
       (aset! 37632 i i)                  ; logical line -> physical slot
       (set! i (1+ i))))
   (let-word ((addr 26112))               ; $6600
     (let ((i 0))
       (while (< i 168)
         (aset! 37824 i (wlow addr))      ; slot -> address low
         (aset! 38016 i (whigh addr))     ; slot -> address high
         (set-word! addr (w+ addr 64))
         (set! i (1+ i)))))
   (let ((i 1))
     (while (< i 168)
       (aset! 38208 (- i 1) i)            ; free slot stack
       (set! i (1+ i))))
   (set! line-count 1)
   (set! free-sp 167)
   (return 0))

 (define (buf-addr line col)
   (set! slot (abyte 37632 line))
   (set-word! ba (wbytes (abyte 37824 slot) (abyte 38016 slot)))
   (set-word! ba (w+ ba (wbytes col 0)))
   (return 0))

 (define (buf-get line col)
   (call buf-addr line col)
   (return (mem-read (whigh ba) (wlow ba))))

 (define (buf-put line col value)
   (call buf-addr line col)
   (mem-write (whigh ba) (wlow ba) value)
   (return 0))

 ;; Fill the 168 x 64 document area with spaces.  It is 42 full pages.
 (define (clear-buffer)
   (let ((p 0) (o 0))
     (while (< p 42)
       (set! o 0)
       (while (< o 255)
         (mem-write (+ 102 p) o 32)       ; $66 + p
         (set! o (1+ o)))
       (mem-write (+ 102 p) 255 32)
       (set! p (1+ p)))))

 (define (clear-line line)
   (let ((c 0))
     (while (< c 64)
       (call buf-put line c 32)
       (set! c (1+ c)))))

 (define (copy-line from to)
   (let ((c 0))
     (while (< c 64)
       (call buf-put to c (call buf-get from c))
       (set! c (1+ c)))))

 (define (line-len line)
   (let ((n 64))
     (while (> n 0)
       (if (not (= (call buf-get line (- n 1)) 32))
           (return n))
       (set! n (1- n)))
     (return 0)))

 (define (insert-line at)
   (if (zero? free-sp) (return 0))
   (set! free-sp (1- free-sp))
   (set! new-slot (abyte 38208 free-sp))
   (let ((n 166))
     (while (>= n at)
       (aset! 37632 (+ n 1) (abyte 37632 n))
       (set! n (1- n))))
   (aset! 37632 at new-slot)
   (call clear-line at)
   (set! line-count (1+ line-count))
   (return 1))

 (define (delete-line at)
   (aset! 38208 free-sp (abyte 37632 at))
   (set! free-sp (1+ free-sp))
   (let ((n at))
     (while (< n 167)
       (aset! 37632 n (abyte 37632 (+ n 1)))
       (set! n (1+ n))))
   (aset! 37632 167 255)
   (set! line-count (1- line-count))
   (return 0))

 ;; ------------------------------------------------------------------
 ;; Font and video.  The four 192-byte chunks hold 96 glyphs, each eight
 ;; rows of a five-bit pattern.  The shift tables turn a pattern and a
 ;; bit offset into the two bytes that cover the five-pixel cell.
 ;; ------------------------------------------------------------------
 (define (copy-font-0 lo hi)
   (let ((i 0))
     (while (< i 192)
       (aset! 36864 i (call str-byte lo hi i))     ; $9000
       (set! i (1+ i)))))
 (define (copy-font-1 lo hi)
   (let ((i 0))
     (while (< i 192)
       (aset! 37056 i (call str-byte lo hi i))     ; $90C0
       (set! i (1+ i)))))
 (define (copy-font-2 lo hi)
   (let ((i 0))
     (while (< i 192)
       (aset! 37248 i (call str-byte lo hi i))     ; $9180
       (set! i (1+ i)))))
 (define (copy-font-3 lo hi)
   (let ((i 0))
     (while (< i 192)
       (aset! 37440 i (call str-byte lo hi i))     ; $9240
       (set! i (1+ i)))))

 (define (s2-init-font)
   (call copy-font-0 (wlow font-chunk0) (whigh font-chunk0))
   (call copy-font-1 (wlow font-chunk1) (whigh font-chunk1))
   (call copy-font-2 (wlow font-chunk2) (whigh font-chunk2))
   (call copy-font-3 (wlow font-chunk3) (whigh font-chunk3)))

 (define (init-shift-tables)
   (let ((o 0) (p 0) (i 0))
     (while (< o 8)
       (set! p 0)
       (while (< p 32)
         (set! i (+ (* o 32) p))
         (let-word ((v 0))
           (set-word! v (wshr (wshl (wbytes p 0) 11) o))
           (aset! 40704 i (whigh v))             ; $9F00
           (aset! 38400 i (wlow v)))             ; $9600
         (set! p (1+ p)))
       (set! o (1+ o))))
   ;; Masks for a five-bit cell at each of the eight bit offsets.
   (aset! 39040 0 248) (aset! 39040 1 124)
   (aset! 39040 2 62)  (aset! 39040 3 31)
   (aset! 39040 4 15)  (aset! 39040 5 7)
   (aset! 39040 6 3)   (aset! 39040 7 1)
   (aset! 39048 0 0)   (aset! 39048 1 0)
   (aset! 39048 2 0)   (aset! 39048 3 0)
   (aset! 39048 4 128) (aset! 39048 5 192)
   (aset! 39048 6 224) (aset! 39048 7 240)
   (let ((i 0))
     (while (< i 8)
       (aset! 39056 i (- 255 (abyte 39040 i)))   ; inverse high
       (aset! 39064 i (- 255 (abyte 39048 i)))   ; inverse low
       (set! i (1+ i))))
   ;; Font row bases: $9000 + g*96, one 96-byte row per glyph row.
   (let-word ((addr 36864))
     (let ((g 0))
       (while (< g 8)
         (aset! 39072 g (wlow addr))             ; $98A0
         (aset! 39080 g (whigh addr))            ; $98A8
         (set-word! addr (w+ addr 96))
         (set! g (1+ g))))))

 (define (init-row-table)
   (let-word ((addr 40960))               ; $A000
     (let ((r 0))
       (while (< r 102)
         (aset! 38656 r (wlow addr))      ; $9700 row low
         (aset! 38848 r (whigh addr))     ; $97C0 row high
         (set-word! addr (w+ addr 40))
         (set! r (1+ r)))
       (set-word! addr 45056)             ; $B000
       (set! r 102)
       (while (< r 192)
         (aset! 38656 r (wlow addr))
         (aset! 38848 r (whigh addr))
         (set-word! addr (w+ addr 40))
         (set! r (1+ r))))))

 (define (init-column-tables)
   (let ((c 0) (b 0) (o 0))
     (while (< c 64)
       (aset! 40512 c b)                  ; $9E40 column byte
       (aset! 40576 c o)                  ; $9E80 column bit
       (set! o (+ o 5))
       (if (>= o 8)
           (begin (set! o (- o 8)) (set! b (1+ b))))
       (set! c (1+ c)))))

 (define (row-address r)
   (set-word! paddr (wbytes (abyte 38656 r) (abyte 38848 r)))
   (return 0))

 ;; Build a 202-byte mode-15 display list at $BE10.  Three blank lines
 ;; (24 scanlines) center the 192-line bitmap; LMS reloads at $A000 and
 ;; $B000 keep every 40-byte line inside one 4K block.
 (define (s2-init-video)
   (aset! 48656 0 112) (aset! 48656 1 112) (aset! 48656 2 112)
   (let ((p 3) (r 0))
     (while (< r 192)
       (if (= r 0)
           (begin (aset! 48656 p 79)
                  (aset! 48656 (+ p 1) 0)
                  (aset! 48656 (+ p 2) 160)
                  (set! p (+ p 3)))
           (if (= r 102)
               (begin (aset! 48656 p 79)
                      (aset! 48656 (+ p 1) 0)
                      (aset! 48656 (+ p 2) 176)
                      (set! p (+ p 3)))
               (begin (aset! 48656 p 15)
                      (set! p (1+ p)))))
       (set! r (1+ r)))
     (aset! 48656 p 65)
     (aset! 48656 (+ p 1) 16)
     (aset! 48656 (+ p 2) 190))
   (poke 560 16) (poke 561 190)          ; SDLST = $BE10
   (poke 559 34) (poke 54272 34)         ; SDLST DMA + normal playfield
   (poke 54286 64)                       ; VBI for the OS keyboard handler
   (call apply-theme)
   (call clear-bitmap))

 (define (apply-theme)
   (if (zero? theme)
       (begin (call set-color! 4 0) (call set-color! 1 14))
       (begin (call set-color! 4 14) (call set-color! 1 0))))

 (define (clear-bitmap)
   (let ((r 0))
     (while (< r 24)
       (call clear-screen-row r)
       (set! r (1+ r))))
   (set! st-valid 0)
   (set! title-dirty 1)
   (set! help-dirty 1))

 ;; ------------------------------------------------------------------
 ;; Glyph plotting.  pat is a five-bit row; the shift tables already
 ;; place it at the cell's bit offset, and the masks preserve the
 ;; neighbouring cells and the rest of the scanline.
 ;; ------------------------------------------------------------------
 (define (plot-glyph-row c)
   (set! off (abyte 40576 c))
   (set! boff (abyte 40512 c))
   (set! idx (+ (* off 32) pat))
   (set! mhi (abyte 39040 off))
   (set! mlo (abyte 39048 off))
   (set-word! paddr (w+ rowbase (wbytes boff 0)))
   (set! oldhi (mem-read (whigh paddr) (wlow paddr)))
   (set! newhi (bor (band oldhi (abyte 39056 off))
                    (band (abyte 40704 idx) mhi)))
   (mem-write (whigh paddr) (wlow paddr) newhi)
   (if (> off 3)
       (begin
         (set-word! paddr (w+ paddr 1))
         (set! oldlo (mem-read (whigh paddr) (wlow paddr)))
         (set! newlo (bor (band oldlo (abyte 39064 off))
                          (band (abyte 38400 idx) mlo)))
         (mem-write (whigh paddr) (wlow paddr) newlo)))
   (return 0))

 (define (bmp-cell col row glyph inverse)
   (set! g 0)
   (while (< g 8)
     (set! ridx (+ (* row 8) g))
     (set-word! rowbase (wbytes (abyte 38656 ridx) (abyte 38848 ridx)))
     (set-word! fontbase (wbytes (abyte 39072 g) (abyte 39080 g)))
     (set-word! paddr (w+ fontbase (wbytes glyph 0)))
     (set! pat (mem-read (whigh paddr) (wlow paddr)))
     (if (not (zero? inverse))
         (set! pat (- 31 pat)))
     (call plot-glyph-row col)
     (set! g (1+ g)))
   (return 0))

 (define (bmp-char col row ch inverse)
   (if (< ch 32) (set! ch 32))
   (if (> ch 127) (set! ch 127))
   (call bmp-cell col row (- ch 32) inverse)
   (return 0))

 (define (bmp-text x y lo hi inverse)
   (let ((i 0) (n (call str-length lo hi)))
     (while (< i n)
       (call bmp-char (+ x i) y (call str-byte lo hi i) inverse)
       (set! i (1+ i))))
   (return 0))

 ;; Fill one 320-pixel scanline of a text row with a byte value.
 (define (fill-screen-row row value)
   (set! g 0)
   (while (< g 8)
     (set! ridx (+ (* row 8) g))
     (set-word! paddr (wbytes (abyte 38656 ridx) (abyte 38848 ridx)))
     (set! c 0)
     (while (< c 40)
       (mem-write (whigh paddr) (wlow paddr) value)
       (set-word! paddr (w+ paddr 1))
       (set! c (1+ c)))
     (set! g (1+ g)))
   (return 0))

 (define (bmp-bar row)
   (call fill-screen-row row 255)
   (return 0))

 (define (clear-screen-row row)
   (call fill-screen-row row 0)
   (return 0))

 ;; Draw one 64-column document line.  The characters are cached first so
 ;; the eight scanline passes do not re-read the buffer 512 times.  The row
 ;; is cleared once and only cells up to the last non-space character are
 ;; plotted, which keeps typing in a short line responsive.
 (define (bmp-line line srow)
   (let ((extent 0))
     (set! col 0)
     (while (< col 64)
       (set! ch (call buf-get line col))
       (if (< ch 32) (set! ch 32))
       (if (> ch 127) (set! ch 127))
       (aset! 40448 col ch)                ; $9E00 line cache
       (if (not (= ch 32)) (set! extent (1+ col)))
       (set! col (1+ col)))
     (call clear-screen-row srow)
     (if (> extent 0)
         (begin
           (set! g 0)
           (while (< g 8)
             (set! ridx (+ (* srow 8) g))
             (set-word! rowbase (wbytes (abyte 38656 ridx) (abyte 38848 ridx)))
             (set-word! fontbase (wbytes (abyte 39072 g) (abyte 39080 g)))
             (set! col 0)
             (while (< col extent)
               (set! ch (abyte 40448 col))
               (if (not (= ch 32))
                   (begin
                     (set-word! paddr (w+ fontbase (wbytes (- ch 32) 0)))
                     (set! pat (mem-read (whigh paddr) (wlow paddr)))
                     (call plot-glyph-row col))
                   0)
               (set! col (1+ col)))
             (set! g (1+ g))))))
   (return 0))

 (define (draw-editor-line line srow)
   (if (>= line line-count)
       (call clear-screen-row srow)
       (call bmp-line line srow))
   (return 0))

 (define (draw-editor)
   (let ((r 1))
     (while (< r 22)
       (call draw-editor-line (+ top-line (- r 1)) r)
       (set! r (1+ r)))))

 (define (draw-title)
   (call bmp-bar 0)
   (text-inv 1 0 "SCRIBE V2")
   (let ((i 0) (n (call filename-length)))
     (while (and (< i n) (< i 40))
       (call bmp-char (+ 12 i) 0 (call filename-char i) 1)
       (set! i (1+ i))))
   (if (not (zero? modified))
       (text-inv 63 0 "*"))
   (set! shown-mod modified)
   (set! title-dirty 0))

 ;; Repaint the whole title bar only when its filename or bitmap changed;
 ;; otherwise only add or remove the modified marker cell.
 (define (sync-title)
   (if (not (zero? title-dirty))
       (call draw-title)
       (if (not (= shown-mod modified))
           (begin
             (if (not (zero? modified))
                 (text-inv 63 0 "*")
                 (call bmp-char 63 0 32 1))
             (set! shown-mod modified)))))

 (define (s2-digit-inv x y digit)
   (call bmp-char x y (+ 48 (band digit 15)) 1))

 (define (s2-number-inv x y n)
   (call s2-digit-inv x y (quotient n 100))
   (call s2-digit-inv (+ x 1) y (quotient (modulo n 100) 10))
   (call s2-digit-inv (+ x 2) y (modulo n 10)))

 (define (status-mod)
   (set-word! msg (if (not (zero? modified)) "MOD" "   "))
   (call bmp-text 23 22 (wlow msg) (whigh msg) 1))

 (define (status-theme)
   (set-word! msg (if (zero? theme) "DARK " "LIGHT"))
   (call bmp-text 30 22 (wlow msg) (whigh msg) 1))

 (define (draw-status)
   (if (zero? st-valid)
       (begin
         (call bmp-bar 22)
         (text-inv 0 22 "LINE     COL     INS")
         (set! st-valid 1)
         (set! st-line 255)
         (set! st-col 255)
         (set! st-mod 255)
         (set! st-theme 255))
       0)
   (if (not (= cur-line st-line))
       (call s2-number-inv 5 22 (+ cur-line 1))
       0)
   (if (not (= cur-col st-col))
       (call s2-number-inv 13 22 (+ cur-col 1))
       0)
   (if (not (= modified st-mod)) (call status-mod) 0)
   (if (not (= theme st-theme)) (call status-theme) 0)
   (set! st-line cur-line)
   (set! st-col cur-col)
   (set! st-mod modified)
   (set! st-theme theme))

 (define (draw-help)
   (if (not (zero? help-dirty))
       (begin
         (call bmp-bar 23)
         (text-inv 0 23 "^S SAVE ^O OPEN ^N NEW ^T THEME ^H HELP ^Q QUIT")
         (set! help-dirty 0))))

 (define (draw-cursor)
   (call bmp-char cur-col (+ (- cur-line top-line) 1)
         (call buf-get cur-line cur-col) 1))

 (define (erase-cursor)
   (if (and (>= old-line top-line) (<= old-line (+ top-line 20)))
       (call bmp-char old-col (+ (- old-line top-line) 1)
             (call buf-get old-line old-col) 0)))

 (define (redraw)
   (call sync-title)
   (call draw-editor)
   (call draw-status)
   (call draw-help)
   (call draw-cursor))

 (define (redraw-line line)
   (if (and (>= line top-line) (<= line (+ top-line 20)))
       (call draw-editor-line line (+ (- line top-line) 1))))

 (define (redraw-current)
   (call redraw-line cur-line)
   (call sync-title)
   (call draw-status)
   (call draw-cursor))

 ;; ------------------------------------------------------------------
 ;; Editing.
 ;; ------------------------------------------------------------------
 (define (scroll-view)
   (if (< cur-line top-line) (set! top-line cur-line))
   (if (> cur-line (+ top-line 20))
       (set! top-line (- cur-line 20)))
   (if (> top-line 147) (set! top-line 147)))

 (define (move-done)
   (call scroll-view)
   (if (not (= old-top top-line))
       (call redraw)
       (begin
         (call erase-cursor)
         (call draw-status)
         (call draw-cursor))))

 (define (insert-char-2 c)
   (let ((i 63))
     (while (> i cur-col)
       (call buf-put cur-line i (call buf-get cur-line (- i 1)))
       (set! i (1- i))))
   (call buf-put cur-line cur-col c)
   (if (< cur-col 63) (set! cur-col (1+ cur-col)))
   (set! modified 1))

 (define (insert-char c)
   (if (>= (call line-len cur-line) 64)
       (begin
         (call newline)
         (call insert-char-2 c))
       (call insert-char-2 c))
   (call scroll-view)
   (call redraw-current))

 (define (newline)
   (if (< cur-line 167)
       (begin
         (set! ok (call insert-line (+ cur-line 1)))
         (if (not (zero? ok))
             (begin
               (let ((i cur-col))
                 (while (< i 64)
                   (call buf-put (+ cur-line 1) (- i cur-col)
                         (call buf-get cur-line i))
                   (call buf-put cur-line i 32)
                   (set! i (1+ i))))
               (set! cur-line (1+ cur-line))
               (set! cur-col 0)
               (set! modified 1)
               (set! old-top top-line)
               (call scroll-view)
               (if (not (= old-top top-line))
                   (call redraw)
                   (begin
                     (call redraw-line (- cur-line 1))
                     (call redraw-line cur-line)
                     (call draw-help)
                     (call sync-title)
                     (call draw-status)
                     (call draw-cursor))))))))

 (define (backspace)
   (if (> cur-col 0)
       (begin
         (set! cur-col (1- cur-col))
         (let ((i cur-col))
           (while (< i 63)
             (call buf-put cur-line i (call buf-get cur-line (1+ i)))
             (set! i (1+ i))))
         (call buf-put cur-line 63 32)
         (set! modified 1)
         (call redraw-current))
       (if (> cur-line 0)
           (begin
             (set! cur-line (1- cur-line))
             (set! cur-col (call line-len cur-line))
             (if (> cur-col 63) (set! cur-col 63))
             (call scroll-view)
             (call redraw-current)))))

 (define (delete-current-line)
   (if (> line-count 1)
       (begin
         (call delete-line cur-line)
         (if (>= cur-line line-count) (set! cur-line (- line-count 1)))
         (if (> (call line-len cur-line) 63) (set! cur-col 63))
         (set! modified 1)
         (call redraw))
       (begin
         (call clear-line cur-line)
         (set! cur-col 0)
         (set! modified 1)
         (call redraw-current))))

 (define (move-left)
   (set! old-line cur-line) (set! old-col cur-col) (set! old-top top-line)
   (if (> cur-col 0)
       (set! cur-col (1- cur-col))
       (if (> cur-line 0)
           (begin
             (set! cur-line (1- cur-line))
             (set! cur-col (call line-len cur-line))
             (if (> cur-col 63) (set! cur-col 63)))))
   (call move-done))

 (define (move-right)
   (set! old-line cur-line) (set! old-col cur-col) (set! old-top top-line)
   (if (and (< cur-col 63) (< cur-col (call line-len cur-line)))
       (set! cur-col (1+ cur-col))
       (if (< cur-line (- line-count 1))
           (begin
             (set! cur-line (1+ cur-line))
             (set! cur-col 0))))
   (call move-done))

 (define (move-up)
   (set! old-line cur-line) (set! old-col cur-col) (set! old-top top-line)
   (if (> cur-line 0) (set! cur-line (1- cur-line)))
   (if (> cur-col (call line-len cur-line))
       (set! cur-col (call line-len cur-line)))
   (if (> cur-col 63) (set! cur-col 63))
   (call move-done))

 (define (move-down)
   (set! old-line cur-line) (set! old-col cur-col) (set! old-top top-line)
   (if (< cur-line (- line-count 1)) (set! cur-line (1+ cur-line)))
   (if (> cur-col (call line-len cur-line))
       (set! cur-col (call line-len cur-line)))
   (if (> cur-col 63) (set! cur-col 63))
   (call move-done))

 ;; ------------------------------------------------------------------
 ;; File commands.  The 65-byte record buffer at $1D40 holds a full
 ;; 64-column line plus its $9B terminator; text-lib's CIO scratch moved
 ;; to $1DC0 so it no longer overwrites the terminator.
 ;; ------------------------------------------------------------------
 (define (last-line)
   (let ((n (- line-count 1)))
     (while (> n 0)
       (if (> (call line-len n) 0) (return n))
       (set! n (1- n)))
     (return 0)))

 (define (save-file)
   (set! help-dirty 1)
   (set! ok (call cio-open-buf 8))
   (if (>= ok 128)
       (begin
         (call draw-status)
         (text-inv 40 23 "SAVE ERR"))
       (begin
         (set! last (call last-line))
         (set! n 0)
         (set! ok 1)
         (while (and (< n (+ last 1)) (not (zero? ok)))
           (set! len (call line-len n))
           (let ((i 0))
             (while (< i len)
               (aset! 7488 i (call buf-get n i))
               (set! i (1+ i))))
           (aset! 7488 len 155)
           (set! ok (if (< (call cio-write-buffer (+ len 1)) 128) 1 0))
           (set! n (1+ n)))
         (call cio-close)
         (if (not (zero? ok))
             (begin
               (set! modified 0)
               (call draw-title)
               (call draw-status)
               (text-inv 40 23 "SAVED"))
             (begin
               (call draw-status)
               (text-inv 40 23 "SAVE ERR"))))))

 (define (load-file)
   (set! help-dirty 1)
   (set! ok (call cio-open-buf 4))
   (if (>= ok 128)
       (begin
         (call draw-status)
         (text-inv 40 23 "NO FILE"))
       (begin
         (call clear-buffer)
         (call init-buffer-table)
         (set! n 0)
         (set! done 0)
         (while (and (< n 168) (zero? done))
           (set! len (call cio-read-record 65))
           (if (>= cio-last 128)
               (set! done 1)
               (begin
                 (if (> len 65) (set! len 65))
                 (let ((i 0))
                   (while (< i len)
                     (if (= (abyte 7488 i) 155)
                         (set! i len)
                         (begin
                           (if (< i 64)
                               (call buf-put n i
                                     (if (>= (abyte 7488 i) 128)
                                         (- (abyte 7488 i) 128)
                                         (abyte 7488 i))))
                           (set! i (1+ i))))))
                 (set! n (1+ n)))))
         (call cio-close)
         (set! line-count n)
         (if (< line-count 1) (set! line-count 1))
         (set! free-sp (- 168 line-count))
         (let ((i 0))
           (while (< i free-sp)
             (aset! 38208 i (+ line-count i))
             (set! i (1+ i))))
         (set! cur-line 0)
         (set! cur-col 0)
         (set! top-line 0)
         (set! modified 0)
         (call redraw))))

 (define (new-file)
   (call clear-buffer)
   (call init-buffer-table)
   (set! cur-line 0)
   (set! cur-col 0)
   (set! top-line 0)
   (set! modified 0)
   (call redraw))

 ;; The filename prompt edits the CIO name buffer in place and draws with
 ;; the bitmap font, not the old 40-column screen helpers.
 (define (s2-filename-draw row)
   (call bmp-bar row)
   (text-inv 0 row "FILE: ")
   (let ((i 0) (n (call filename-length)))
     (while (< i n)
       (if (= i fn-pos)
           (call bmp-char (+ 6 i) row (call filename-char i) 1)
           (call bmp-char (+ 6 i) row (call filename-char i) 0))
       (set! i (1+ i))))
   (if (= fn-pos (call filename-length))
       (call bmp-char (+ 6 fn-pos) row 32 1)))

 (define (s2-prompt-filename row)
   (set! title-dirty 1)
   (set! help-dirty 1)
   (set! fn-len (call filename-length))
   (set! fn-pos fn-len)
   (call s2-filename-draw row)
   (while (= 1 1)
     (set! fn-key (call read-ch))
     (when (not (zero? fn-key))
       (cond
        ((= fn-key 155) (return 1))
        ((= fn-key 27) (return 0))
        ((= fn-key 126) (call filename-backspace))
        ((= fn-key 255) (call filename-delete))
        ((= fn-key 30) (if (> fn-pos 0) (set! fn-pos (1- fn-pos))))
        ((= fn-key 31) (if (< fn-pos fn-len) (set! fn-pos (1+ fn-pos))))
        ((= fn-key 21) (call filename-clear))
        ((and (>= fn-key 32) (< fn-key 127))
         (call filename-insert fn-key))
        (else 0))
       (call s2-filename-draw row))
     (call wait-vblank))
   (return 0))

 (define (save-command)
   (if (zero? (call s2-prompt-filename 23))
       (call redraw)
       (call save-file)))

 (define (load-command)
   (if (zero? (call s2-prompt-filename 23))
       (call redraw)
       (call load-file)))

 (define (toggle-theme)
   (set! theme (if (zero? theme) 1 0))
   (call apply-theme)
   (call draw-status))

 ;; ------------------------------------------------------------------
 ;; Help overlay and main loop.
 ;; ------------------------------------------------------------------
 (define (help-screen)
   (call clear-bitmap)
   (call bmp-bar 0)
   (text-inv 1 0 "SCRIBE V2 HELP")
   (text 2 2 "ARROWS MOVE CURSOR")
   (text 2 4 "RETURN INSERTS A LINE")
   (text 2 6 "BACKSPACE DELETES LEFT")
   (text 2 8 "CTRL+D DELETES A LINE")
   (text 2 10 "CTRL+S SAVES (ASKS NAME)")
   (text 2 12 "CTRL+O OPENS (ASKS NAME)")
   (text 2 14 "CTRL+T TOGGLES LIGHT/DARK")
   (text 2 16 "CTRL+N NEW DOCUMENT")
   (text 2 18 "CTRL+Q PRESS RESET FOR DOS")
   (text 2 21 "PRESS ANY KEY")
   (set! key 0)
   (while (zero? key) (set! key (call read-ch)))
   (call redraw))

 (define (quit)
   (call bmp-bar 23)
   (text-inv 4 23 "CTRL+Q PRESS RESET FOR DOS")
   (while (= 1 1) (call wait-vblank)))

 (define (handle-key)
   (cond
    ((= key 19) (call save-command))
    ((= key 15) (call load-command))
    ((= key 14) (call new-file))
    ((= key 20) (call toggle-theme))
    ((= key 17) (call quit))
    ((= key 8) (call help-screen))
    ((= key 155) (call newline))
    ((= key 126) (call backspace))
    ((= key 28) (call move-up))
    ((= key 29) (call move-down))
    ((= key 30) (call move-left))
    ((= key 31) (call move-right))
    ((= key 4) (call delete-current-line))
    ((and (>= key 32) (< key 127)) (call insert-char key))
    (else 0)))

 (define (main-loop)
   (call new-file)
   (while (= 1 1)
     (set! key (call read-ch))
     (if (not (zero? key)) (call handle-key))
     (call wait-vblank)))

 (label START)
 (call s2-init-font)
 (call init-shift-tables)
 (call init-row-table)
 (call init-column-tables)
 (call s2-init-video)
 (call init-buffer-table)
 (call filename-set (wlow fname) (whigh fname))
 (call main-loop)
)
