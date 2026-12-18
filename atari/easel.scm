;;; easel.scm -- a small four-colour paint program for the Atari 8-bit.
;;;
;;; The canvas is 160x160 pixels in ANTIC mode E (GRAPHICS 15), one
;;; scanline per mode line, four colours.  Four mode-2 text rows at the
;;; bottom hold the title, status, and key reminders.  A 16-byte gap
;;; between the two halves of the bitmap keeps every 40-byte line from
;;; crossing the $B000 4K boundary; the display list reloads the scan
;;; pointer with LMS at $A000.
;;;
;;; Drawing writes straight to the bitmap at $A000 (with the second block at
;;; $B000).  A PMG player at $8400 is the cursor, so it never disturbs picture
;;; memory.  Pictures are saved as ordinary 160x192
;;; MicroPainter/Koala-style files: 7680 bytes of screen data followed by
;;; background, PF0, PF1, and PF2 colour bytes.  The bottom 32 lines are
;;; blank because the text window lives there on screen.
;;;
;;; Memory:
;;;   $8500-$88FF  flood-fill stack, 512 (x,y) pairs
;;;   $8000-$83FF  PMG base, player 0 data at $8400
;;;   $A000-$AFEF  bitmap, lines 0..101
;;;   $B000-$B90F  bitmap, lines 102..159
;;;   $BA00-$BA9F  four text rows
;;;   $8C00-$8CB0  display list
;;; The program must end below $7000 (the compiler reserves the heap).

(
 ;; ------------------------------------------------------------------
 ;; State.  Most of it lives in the static arena so the pointer-heavy
 ;; drawing code keeps enough zero-page room for its locals.
 ;; ------------------------------------------------------------------
 (define-abs cur-x 80)
 (define-abs cur-y 80)
 (define-abs old-x 80)
 (define-abs old-y 80)
 (define-abs color 2)
 (define-abs tool 0)                ; 0 pencil, 1 line, 2 box, 3 fill box,
                                     ; 4 circle, 5 bucket
 (define-abs drawing 0)             ; pencil toggle
 (define-abs anchor-x 0)
 (define-abs anchor-y 0)
 (define-abs anchor-set 0)
 (define-abs key 0)
 (define-abs ok 0)
 (define-abs i 0)
 (define-abs j 0)
 (define-abs len 0)
 (define-abs modified 0)
 (define-abs save-err 0)
 (define-abs px 0)
 (define-abs py 0)
 (define-abs target 0)
 (define-abs bottom 0)
 (define-abs right 0)
 (define-abs top 0)
 (define-abs left 0)
 (define-abs steps 0)
 (define-abs adx 0)
 (define-abs ady 0)
 (define-abs b 0)
 (define-abs sn 0)
 (define-abs sq 0)
 (define-abs m 0)
 (define-abs c 0)
 (define-abs fill-x 0)
 (define-abs fill-y 0)
 (define-abs minx 0)
 (define-abs maxx 0)
 (define-abs miny 0)
 (define-abs maxy 0)
 (define-abs-word fname "D1:EASEL.MIC")
 (define-abs-word msg " ")
 (define-abs-word masks #(64 16 4 1))
 (define-abs-word paddr 0)
 (define-abs-word sp 0)
 (define-abs-word staddr 0)
 (define-abs-word wx 0)
 (define-abs-word wy 0)
 (define-abs-word total 0)

 (define-macro (text x y s)
   `(begin (set-word! msg ,s)
           (call draw-text ,x ,y (wlow msg) (whigh msg))))
 (define-macro (text-inv x y s)
   `(begin (set-word! msg ,s)
           (call draw-text-inv ,x ,y (wlow msg) (whigh msg))))

 ;; ------------------------------------------------------------------
 ;; Video setup: mode-E canvas, four text rows, fixed display list.
 ;; ------------------------------------------------------------------
 (define (init-easel-video)
   (aset! 35840 0 112) (aset! 35840 1 112) (aset! 35840 2 112)
   ;; First bitmap block: line 0 has LMS to $A000, then 101 more lines.
   (aset! 35840 3 78) (aset! 35840 4 0) (aset! 35840 5 160)
   (let ((p 0))
     (while (< p 101)
       (aset! 35840 (+ 6 p) 14)
       (set! p (1+ p))))
   ;; Second block starts at $A000 so no mode line crosses the 4K edge.
   (aset! 35840 107 78) (aset! 35840 108 0) (aset! 35840 109 176)
   (let ((p 0))
     (while (< p 57)
       (aset! 35840 (+ 110 p) 14)
       (set! p (1+ p))))
   ;; Four text rows at $BA00.
   (aset! 35840 167 66) (aset! 35840 168 0) (aset! 35840 169 186)
   (aset! 35840 170 2) (aset! 35840 171 2)
   (aset! 35840 172 2)
   (aset! 35840 173 65) (aset! 35840 174 0) (aset! 35840 175 140)
   (poke 560 0) (poke 561 140)
   (poke 756 224) (poke 54281 224)
   ;; COLBK black, PF0 orange, PF1 white, PF2 cyan.
   (poke 708 44) (poke 709 14) (poke 710 156) (poke 711 14)
   (poke 712 0)
   (poke 53270 44) (poke 53271 14) (poke 53272 156)
   (poke 53273 14) (poke 53274 0)
   (poke 559 34) (poke 54272 34)
   (poke 54286 64)
   (screen-page! 186))

 ;; ------------------------------------------------------------------
 ;; Pixel arithmetic.  x is 0..159, y is 0..159.  A screen row is 40
 ;; bytes; 102 rows fit below $A000, the next row starts at $A000.
 ;; ------------------------------------------------------------------
 (define (screen-addr x y)
   (if (< y 102)
       (set-word! paddr (w+ 40960 (w+ (w* y 40) (quotient x 4))))
       (set-word! paddr (w+ 45056
                            (w+ (w* (- y 102) 40) (quotient x 4)))))
   (return 0))

 (define (pixel-mask x)
   (return (wlow (vector-ref masks (band x 3)))))

 (define (pixel-at x y)
   (call screen-addr x y)
   (set! b (mem-read (whigh paddr) (wlow paddr)))
   (set! m (call pixel-mask x))
   (return (band 3 (quotient b m))))

 (define (plot-pixel x y col)
   (if (or (>= x 160) (>= y 160)) (return 0))
   (call screen-addr x y)
   (set! m (call pixel-mask x))
   (set! b (mem-read (whigh paddr) (wlow paddr)))
   (set! b (bor (band b (band 255 (- 255 (* 3 m)))) (* col m)))
   (mem-write (whigh paddr) (wlow paddr) b)
   (return 0))

 ;; ------------------------------------------------------------------
 ;; Cursor: a two-pixel-wide PMG bar.  PMBASE is $8000, so player 0
 ;; lives at $8400; the 160 canvas scanlines start after the 24 blank
 ;; display-list lines.  The bar never touches picture memory.
 ;; ------------------------------------------------------------------
 (define (cursor-move!)
   (poke 53248 (+ 48 cur-x))
   (return 0))

 (define (init-cursor)
   (poke 54279 128)                 ; PMBASE = $80
   (poke 559 58) (poke 54272 58)    ; SDMCTL/DMACTL = $3A
   (poke 53277 2)                   ; GRACTL = players
   (poke 53275 0)                   ; players in front of playfields
   (poke 53266 14)                  ; COLPM0 = white
   (let ((p 0))
     (while (< p 255)
       (aset! 33792 p 0)            ; $8400: player 0 data
       (set! p (1+ p)))
     (aset! 33792 255 0))
   (let ((y 0))
     (while (< y 160)
       (aset! 33792 (+ 56 y) 192)   ; $C0: two leftmost pixels
       (set! y (1+ y))))
   (call cursor-move!)
   (return 0))

 ;; ------------------------------------------------------------------
 ;; Signed 16-bit helpers for the line and circle tools.
 ;; ------------------------------------------------------------------
 (define-word (sless a b)
   (return-word (if (w< (wxor a 32768) (wxor b 32768)) 1 0)))

 (define-word (sdiv a b)
   (if (w= b 0) (return-word 0))
   (let-word ((aa 0) (bb 0))
     (let ((neg 0))
       (if (w> a 32767)
           (begin (set-word! aa (w- 0 a)) (set! neg 1))
           (set-word! aa a))
       (if (w> b 32767)
           (begin (set-word! bb (w- 0 b)) (set! neg (if (zero? neg) 1 0)))
           (set-word! bb b))
       (if (zero? neg)
           (return-word (w/ aa bb))
           (return-word (w- 0 (w/ aa bb)))))))

 (define (signed-byte d)
   (return (wbytes d (if (> d 127) 255 0))))

 (define (dist a b)
   (let ((d 0))
     (if (>= a b)
         (set! d (- a b))
         (set! d (- b a)))
     (return d)))

 (define (draw-line x0 y0 x1 y1 col)
   (let-word ((dx 0) (dy 0) (sx 0) (sy 0) (tx 0) (ty 0))
     (set! adx (call dist x0 x1))
     (set! ady (call dist y0 y1))
     (set! steps (if (> adx ady) adx ady))
     (set-word! dx (call signed-byte (- x1 x0)))
     (set-word! dy (call signed-byte (- y1 y0)))
     (if (zero? steps)
         (begin (call plot-pixel x0 y0 col) (return 0)))
     (set! i 0)
     (while (<= i steps)
       (set-word! tx (w+ (wbytes x0 0)
                         (call-word sdiv (w* dx i) steps)))
       (set-word! ty (w+ (wbytes y0 0)
                         (call-word sdiv (w* dy i) steps)))
       (call plot-pixel (wlow tx) (wlow ty) col)
       (set! i (1+ i)))
     (return 0)))

 (define (draw-rect x0 y0 x1 y1 col filled)
   (set! minx (if (< x0 x1) x0 x1))
   (set! maxx (if (> x0 x1) x0 x1))
   (set! miny (if (< y0 y1) y0 y1))
   (set! maxy (if (> y0 y1) y0 y1))
   (if (not (zero? filled))
       (begin
         (set! fill-y miny)
         (while (<= fill-y maxy)
           (set! fill-x minx)
           (while (<= fill-x maxx)
             (call plot-pixel fill-x fill-y col)
             (set! fill-x (1+ fill-x)))
           (set! fill-y (1+ fill-y))))
       (begin
         (call draw-line minx miny maxx miny col)
         (call draw-line minx maxy maxx maxy col)
         (call draw-line minx miny minx maxy col)
         (call draw-line maxx miny maxx maxy col)))
   (return 0))

 (define (circle-points cx cy x y col)
   (call plot-pixel (wlow (w+ (wbytes cx 0) x))
                     (wlow (w+ (wbytes cy 0) y)) col)
   (call plot-pixel (wlow (w+ (wbytes cx 0) x))
                     (wlow (w- (wbytes cy 0) y)) col)
   (call plot-pixel (wlow (w- (wbytes cx 0) x))
                     (wlow (w+ (wbytes cy 0) y)) col)
   (call plot-pixel (wlow (w- (wbytes cx 0) x))
                     (wlow (w- (wbytes cy 0) y)) col)
   (call plot-pixel (wlow (w+ (wbytes cx 0) y))
                     (wlow (w+ (wbytes cy 0) x)) col)
   (call plot-pixel (wlow (w+ (wbytes cx 0) y))
                     (wlow (w- (wbytes cy 0) x)) col)
   (call plot-pixel (wlow (w- (wbytes cx 0) y))
                     (wlow (w+ (wbytes cy 0) x)) col)
   (call plot-pixel (wlow (w- (wbytes cx 0) y))
                     (wlow (w- (wbytes cy 0) x)) col)
   (return 0))

 (define (draw-circle cx cy radius col)
   (let-word ((x 0) (y 0) (d 0))
     (set-word! x radius)
     (set-word! y 0)
     (set-word! d (w- 1 radius))
     (while (= (call-word sless x y) 0)
       (call circle-points cx cy (wlow x) (wlow y) col)
       (set-word! y (w+ y 1))
       (if (w> d 32767)
           (set-word! d (w+ d (w+ (w* y 2) 1)))
           (begin
             (set-word! x (w- x 1))
             (set-word! d (w+ d (w+ (w* (w- y x) 2) 1))))))
     (return 0)))

 ;; ------------------------------------------------------------------
 ;; Flood fill.  A 512-entry stack of (x,y) pairs at $7A00 keeps the
 ;; routine iterative; large areas are intentionally bounded.
 ;; ------------------------------------------------------------------
 (define (push-pixel x y)
   (if (w>= sp 512) (return 0))
   (set-word! staddr (w+ 34048 (w* sp 2)))
   (mem-write (whigh staddr) (wlow staddr) x)
   (set-word! staddr (w+ staddr 1))
   (mem-write (whigh staddr) (wlow staddr) y)
   (set-word! sp (w+ sp 1))
   (return 0))

 (define (pop-pixel)
   (set-word! sp (w- sp 1))
   (set-word! staddr (w+ 34048 (w* sp 2)))
   (set! px (mem-read (whigh staddr) (wlow staddr)))
   (set-word! staddr (w+ staddr 1))
   (set! py (mem-read (whigh staddr) (wlow staddr)))
   (return 0))

 (define (bucket-fill x y col)
   (set! target (call pixel-at x y))
   (if (= target col) (return 0))
   (set-word! sp 0)
   (call push-pixel x y)
   (while (w> sp 0)
     (call pop-pixel)
     (if (= (call pixel-at px py) target)
         (begin
           (call plot-pixel px py col)
           (if (> px 0) (call push-pixel (- px 1) py))
           (if (< px 159) (call push-pixel (1+ px) py))
           (if (> py 0) (call push-pixel px (- py 1)))
           (if (< py 159) (call push-pixel px (1+ py))))))
   (return 0))

 ;; ------------------------------------------------------------------
 ;; Canvas clear.
 ;; ------------------------------------------------------------------
 (define (clear-canvas)
   (let ((y 0) (j 0))
     (while (< y 160)
       (call screen-addr 0 y)
       (set! j 0)
       (while (< j 40)
         (mem-write (whigh paddr) (wlow paddr) 0)
         (set-word! paddr (w+ paddr 1))
         (set! j (1+ j)))
       (set! y (1+ y))))
   (call cursor-move!)
   (return 0))

 ;; ------------------------------------------------------------------
 ;; Text UI.
 ;; ------------------------------------------------------------------
 (define (draw-title)
   (call draw-bar 0)
   (text-inv 1 0 "EASEL")
   (call draw-filename-inv 7 0 31)
   (if (not (zero? modified))
       (text-inv 39 0 "*")))

 (define (draw-tool-name)
   (cond
    ((= tool 0) (text-inv 19 1 "PENCIL"))
    ((= tool 1) (text-inv 19 1 "LINE"))
    ((= tool 2) (text-inv 19 1 "RECT"))
    ((= tool 3) (text-inv 19 1 "FILLED"))
    ((= tool 4) (text-inv 19 1 "CIRCLE"))
    (else (text-inv 19 1 "BUCKET"))))

 (define (draw-status)
   (call draw-bar 1)
   (text-inv 0 1 "C")
   (call draw-digit-inv 1 1 color)
   (text-inv 3 1 "X")
   (call draw-number-inv 5 1 cur-x)
   (text-inv 10 1 "Y")
   (call draw-number-inv 12 1 cur-y)
   (call draw-tool-name)
   (if (and (= tool 0) (not (zero? drawing)))
       (text-inv 28 1 "DRAW"))
   (if (not (zero? anchor-set))
       (text-inv 35 1 "ANCH")))

 (define (draw-help)
   (call draw-bar 2)
   (text-inv 0 2 "ARROWS MOVE  SPACE DRAW  P L R F C B")
   (call draw-bar 3)
   (text-inv 0 3 "0-3 COLOR X CLEAR S SAVE O LOAD Q QUIT"))

 (define-macro (message s)
   `(begin (call draw-bar 3)
           (set-word! msg ,s)
           (call draw-text-inv 0 3 (wlow msg) (whigh msg))))

 (define (draw-screen)
   (call draw-title)
   (call draw-status)
   (call draw-help)
   (call cursor-move!))

 ;; ------------------------------------------------------------------
 ;; File I/O.  A .MIC file is 7,680 screen bytes plus four colours.
 ;; The canvas is the top 160 lines; the bottom 32 lines are blank.
 ;; ------------------------------------------------------------------
 (define (save-file)
   (set! ok (call cio-open-buf 8))
   (if (>= ok 128)
       (message "SAVE ERR")
       (begin
         (set! save-err 0)
         ;; DOS 2.5 block I/O is safest when a request does not cross its
         ;; 125-byte sector.  Five-byte chunks divide both 40 and 125.
         (set! sn 0)
         (while (< sn 160)
           (call screen-addr 0 sn)
           (set! sq 0)
           (while (< sq 8)
             (set! c 0)
             (while (< c 5)
               (aset! 7488 c (mem-read (whigh paddr) (wlow paddr)))
               (set-word! paddr (w+ paddr 1))
               (set! c (1+ c)))
             (call cio-write-buffer 5)
             (if (>= cio-last 128) (set! save-err 1))
             (set! sq (1+ sq)))
           (set! sn (1+ sn)))
         ;; 32 blank lines make the file a standard 160x192 picture.
         (set! c 0)
         (while (< c 5)
           (aset! 7488 c 0)
           (set! c (1+ c)))
         (set! sn 0)
         (while (< sn 255)
           (call cio-write-buffer 5)
           (if (>= cio-last 128) (set! save-err 1))
           (set! sn (1+ sn)))
         (call cio-write-buffer 5)
         (if (>= cio-last 128) (set! save-err 1))
         (aset! 7488 0 (peek 712))
         (aset! 7488 1 (peek 708))
         (aset! 7488 2 (peek 709))
         (aset! 7488 3 (peek 710))
         (call cio-write-buffer 4)
         (if (>= cio-last 128) (set! save-err 1))
         (call cio-close)
         (if (zero? save-err)
             (begin
               (set! modified 0)
               (call draw-title)
               (message "SAVED"))
             (message "SAVE ERR")))))

 (define (load-file)
   (set! ok (call cio-open-buf 4))
   (if (>= ok 128)
       (message "NO FILE")
       (begin
         (set! sn 0)
         (while (and (< sn 160) (< ok 128))
           (call screen-addr 0 sn)
           (set! sq 0)
           (while (and (< sq 8) (< ok 128))
             (set! ok (call cio-read-bytes 29 64 5))
             (if (< ok 128)
                 (begin
                   (set! c 0)
                   (while (< c 5)
                     (mem-write (whigh paddr) (wlow paddr) (abyte 7488 c))
                     (set-word! paddr (w+ paddr 1))
                     (set! c (1+ c)))))
             (set! sq (1+ sq)))
           (set! sn (1+ sn)))
         ;; Discard the 32 lines that live under the text window.
         (set! sn 0)
         (while (and (< sn 255) (< ok 128))
           (set! ok (call cio-read-bytes 29 64 5))
           (set! sn (1+ sn)))
         (if (< ok 128)
             (set! ok (call cio-read-bytes 29 64 5)))
         (if (< ok 128)
             (begin
               (set! ok (call cio-read-bytes 29 64 4))
               (if (< ok 128)
                   (begin
                     (call set-color! 4 (abyte 7488 0))
                     (call set-color! 0 (abyte 7488 1))
                     (call set-color! 1 (abyte 7488 2))
                     (call set-color! 2 (abyte 7488 3))))))
         (call cio-close)
         (if (>= ok 128)
             (begin
               (call clear-canvas)
               (message "LOAD ERR"))
             (begin
               (set! modified 0)
               (call draw-title)
               (call draw-status)
               (call cursor-move!)
               (message "LOADED"))))))

 (define (save-command)
   (if (zero? (call prompt-filename 3))
       (call draw-screen)
       (call save-file)))

 (define (load-command)
   (if (zero? (call prompt-filename 3))
       (call draw-screen)
       (call load-file)))

 ;; ------------------------------------------------------------------
 ;; Tools and keys.
 ;; ------------------------------------------------------------------
 (define (anchor-or-draw)
   (if (zero? anchor-set)
       (begin
         (set! anchor-x cur-x)
         (set! anchor-y cur-y)
         (set! anchor-set 1)
         (call draw-status)
         (message "ANCHOR SET"))
       (begin
         (if (= tool 1) (call draw-line anchor-x anchor-y cur-x cur-y color))
         (if (= tool 2) (call draw-rect anchor-x anchor-y cur-x cur-y color 0))
         (if (= tool 3) (call draw-rect anchor-x anchor-y cur-x cur-y color 1))
         (if (= tool 4)
             (call draw-circle anchor-x anchor-y
                   (if (> (call dist anchor-x cur-x)
                          (call dist anchor-y cur-y))
                       (call dist anchor-x cur-x)
                       (call dist anchor-y cur-y))
                   color))
         (set! anchor-set 0)
         (set! modified 1)
         (call draw-status)
         (call cursor-move!))))

 (define (space-key)
   (if (= tool 0)
       (begin
         (set! drawing (if (zero? drawing) 1 0))
         (call draw-status)
         (if (not (zero? drawing))
             (message "DRAW ON")
             (message "DRAW OFF")))
       (if (= tool 5)
           (begin
             (call bucket-fill cur-x cur-y color)
             (set! modified 1)
             (call cursor-move!))
           (call anchor-or-draw))))

 (define (move-cursor dx dy)
   (set! old-x cur-x)
   (set! old-y cur-y)
   (if (= dx 255)
       (if (> cur-x 0) (set! cur-x (1- cur-x))))
   (if (= dx 1)
       (if (< cur-x 159) (set! cur-x (1+ cur-x))))
   (if (= dy 255)
       (if (> cur-y 0) (set! cur-y (1- cur-y))))
   (if (= dy 1)
       (if (< cur-y 159) (set! cur-y (1+ cur-y))))
   (if (and (= tool 0) (not (zero? drawing)))
       (begin
         (call draw-line old-x old-y cur-x cur-y color)
         (set! modified 1)))
   (call cursor-move!)
   (call draw-status))

 (define (set-tool n)
   (set! tool n)
   (set! anchor-set 0)
   (call draw-status)
   (call draw-help))

 (define (help-screen)
   (call fill-screen 0)
   (call draw-bar 0)
   (text-inv 1 0 "EASEL HELP")
   (text 2 2 "P PENCIL  L LINE  R RECT  F FILLED")
   (text 2 4 "C CIRCLE  B BUCKET  SPACE DRAW")
   (text 2 6 "ARROWS MOVE THE CURSOR")
   (text 2 8 "PENCIL: SPACE TOGGLES FREEHAND")
   (text 2 10 "LINE/BOX/CIRCLE: SPACE SETS ANCHOR")
   (text 2 12 "0-3 CHOOSE COLOUR  X CLEARS")
   (text 2 14 "S SAVE  O LOAD  Q QUIT")
   (text 2 18 "SAVES 160X192 .MIC WITH PALETTE")
   (text 2 22 "PRESS ANY KEY")
   (set! key 0)
   (while (zero? key) (set! key (call read-ch)))
   (call draw-screen))

 (define (quit)
   (call draw-bar 3)
   (text-inv 4 3 "CTRL+Q PRESS RESET FOR DOS")
   (while (= 1 1) (call wait-vblank)))

 (define (handle-key)
   (cond
    ((= key 28) (call move-cursor 0 255))
    ((= key 29) (call move-cursor 0 1))
    ((= key 30) (call move-cursor 255 0))
    ((= key 31) (call move-cursor 1 0))
    ((= key 32) (call space-key))
    ((= key 48) (set! color 0) (call draw-status))
    ((= key 49) (set! color 1) (call draw-status))
    ((= key 50) (set! color 2) (call draw-status))
    ((= key 51) (set! color 3) (call draw-status))
    ((= key 80) (call set-tool 0))
    ((= key 76) (call set-tool 1))
    ((= key 82) (call set-tool 2))
    ((= key 70) (call set-tool 3))
    ((= key 67) (call set-tool 4))
    ((= key 66) (call set-tool 5))
    ((= key 88) (call clear-canvas) (set! modified 1)
                (message "CLEARED"))
    ((= key 19) (call save-command))
    ((= key 15) (call load-command))
    ((= key 8) (call help-screen))
    ((= key 17) (call quit))
    (else 0)))

 (define (main-loop)
   (call clear-canvas)
   (call draw-screen)
   (while (= 1 1)
     (set! key (call read-ch))
     (if (not (zero? key)) (call handle-key))
     (call wait-vblank)))

 (label START)
 (call init-easel-video)
 (call init-cursor)
 (call filename-set (wlow fname) (whigh fname))
 (call main-loop)
)
