;;; scribe.scm -- a 40-column screen editor for the Atari 8-bit.
;;;
;;; Scribe keeps its document in a 128-line, 40-column buffer at $6000.
;;; The visible 21-line window is drawn from that buffer into screen memory
;;; at $8000.  The file is ordinary ATASCII text with $9B line endings, so
;;; it can be listed from DOS, printed, or edited by other Atari tools.
;;;
;;; Keys: arrows move, RETURN opens a line, BACKSPACE deletes left,
;;; CTRL+D deletes a line, CTRL+S saves, CTRL+O opens, CTRL+N starts a new
;;; document, CTRL+H shows help, CTRL+Q stops at the "press RESET" screen.
;;;
;;; Memory: text $6000-$73FF (128 x 40), screen $8000, OS font $E000.
;;; The program must stay below $6000; the compiler checks that limit.

(
 ;; ------------------------------------------------------------------
 ;; Document buffer and view state.
 ;; ------------------------------------------------------------------
 (define cur-line 0)              ; absolute line, 0..127
 (define cur-col 0)               ; column, 0..39
 (define top-line 0)              ; first visible line
 (define old-line 0)
 (define old-col 0)
 (define old-top 0)
 (define modified 0)              ; nonzero after an edit
 (define key 0)
 (define n 0)
 (define ok 0)
 (define last 0)
 (define len 0)
 (define done 0)
 (define line-count 1)
 (define free-sp 127)
 (define new-slot 0)
 (define slot 0)
 (define-word ba 0)               ; scratch 16-bit buffer address
 (define-word lw 0)               ; line number as a word
 (define-word fname "D1:NOTES.TXT")
 (define-word msg " ")

 ;; String literals are word pointers.  Keep one word slot and let these
 ;; macros load it before each draw, rather than spending a zero-page word
 ;; on every caption.
 (define-macro (text x y s)
   `(begin (set-word! msg ,s)
           (call draw-text ,x ,y (wlow msg) (whigh msg))))
 (define-macro (text-inv x y s)
   `(begin (set-word! msg ,s)
           (call draw-text-inv ,x ,y (wlow msg) (whigh msg))))

 ;; ------------------------------------------------------------------
 ;; Buffer access.  Lines are fixed 40-byte records.  A 128-entry table
 ;; at $5F00 holds each line's low/high address so drawing does not pay
 ;; for a 16-bit multiply per character.
 ;; ------------------------------------------------------------------
 (define (init-buffer-table)
   (let ((i 0))
     (let-word ((addr 24576))
       (while (< i 128)
         (aset! 24064 i i)                 ; logical line -> physical slot
         (aset! 24192 (+ i i) (wlow addr)) ; slot -> address
         (aset! 24193 (+ i i) (whigh addr))
         (set-word! addr (w+ addr 40))
         (set! i (1+ i)))))
   ;; Slot 0 starts in use; slots 1..127 are the free stack at $5D80.
   (let ((i 1))
     (while (< i 128)
       (aset! 23936 (- i 1) i)
       (set! i (1+ i))))
   (set! line-count 1)
   (set! free-sp 127)
   (return 0))

 (define (buf-addr line col)
   (set! slot (abyte 24064 line))
   (set-word! ba (wbytes (abyte 24192 (+ slot slot))
                         (abyte 24193 (+ slot slot))))
   (set-word! ba (w+ ba (wbytes col 0)))
   (return 0))

 (define (buf-get line col)
   (call buf-addr line col)
   (return (mem-read (whigh ba) (wlow ba))))

 (define (buf-put line col value)
   (call buf-addr line col)
   (mem-write (whigh ba) (wlow ba) value)
   (return 0))

 (define (clear-buffer)
   (let ((p 0) (o 0))
     (while (< p 20)
       (set! o 0)
       (while (< o 255)
         (mem-write (+ 96 p) o 32)
         (set! o (1+ o)))
       (mem-write (+ 96 p) 255 32)
       (set! p (1+ p)))))

 (define (clear-line line)
   (let ((c 0))
     (while (< c 40)
       (call buf-put line c 32)
       (set! c (1+ c)))))

 (define (copy-line from to)
   (let ((c 0))
     (while (< c 40)
       (call buf-put to c (call buf-get from c))
       (set! c (1+ c)))))

 (define (line-len line)
   (let ((n 40))
     (while (> n 0)
       (if (not (= (call buf-get line (- n 1)) 32))
           (return n))
       (set! n (1- n)))
     (return 0)))

 (define (insert-line at)
   (if (zero? free-sp) (return 0))
   (set! free-sp (1- free-sp))
   (set! new-slot (abyte 23936 free-sp))
   (let ((n 126))
     (while (>= n at)
       (aset! 24064 (+ n 1) (abyte 24064 n))
       (set! n (1- n))))
   (aset! 24064 at new-slot)
   (call clear-line at)
   (set! line-count (1+ line-count))
   (return 1))

 (define (delete-line at)
   (aset! 23936 free-sp (abyte 24064 at))
   (set! free-sp (1+ free-sp))
   (let ((n at))
     (while (< n 127)
       (aset! 24064 n (abyte 24064 (+ n 1)))
       (set! n (1+ n))))
   (aset! 24064 127 255)
   (set! line-count (1- line-count))
   (return 0))

 ;; ------------------------------------------------------------------
 ;; Drawing.  Inverse bars are the classic 8-bit menu/status strip.
 ;; ------------------------------------------------------------------
 (define (draw-editor-line line row)
   (if (>= line line-count)
       (call fill-rect! 0 row 40 1 0)
       (let ((c 0))
         (while (< c 40)
           (screen! row c
                    (call atascii-screen (call buf-get line c)))
           (set! c (1+ c))))))

 (define (draw-editor)
   (let ((r 1))
     (while (< r 22)
       (call draw-editor-line (+ top-line (- r 1)) r)
       (set! r (1+ r)))))

 (define (draw-top)
   (call draw-bar 0)
   (text-inv 1 0 "SCRIBE")
   (call draw-filename-inv 10 0 28)
   (if (not (zero? modified))
       (text-inv 39 0 "*")))

 (define (draw-status)
   (call draw-bar 22)
   (text-inv 0 22 "LINE")
   (call draw-number 5 22 (+ cur-line 1))
   (text-inv 9 22 "COL")
   (call draw-number 13 22 (+ cur-col 1))
   (text-inv 17 22 "INS")
   (if (not (zero? modified))
       (text-inv 23 22 "MOD")))

 (define (draw-help)
   (call draw-bar 23)
   (text-inv 0 23 "^S SAVE ^O OPEN ^N NEW ^Q QUIT ^H HELP"))

 (define (draw-cursor)
   (screen! (+ (- cur-line top-line) 1) cur-col
            (call invert-screen
                  (call atascii-screen (call buf-get cur-line cur-col)))))

 (define (redraw)
   (call draw-top)
   (call draw-editor)
   (call draw-status)
   (call draw-help)
   (call draw-cursor))

 (define (redraw-line line)
   (if (and (>= line top-line) (<= line (+ top-line 20)))
       (call draw-editor-line line (+ (- line top-line) 1))))

 (define (redraw-current)
   (call redraw-line cur-line)
   (call draw-top)
   (call draw-status)
   (call draw-cursor))

 ;; Cursor moves redraw only the lines they touch.  A viewport scroll still
 ;; needs the full window.
 (define (move-done)
   (call scroll-view)
   (if (not (= old-top top-line))
       (call redraw)
       (begin
         (call redraw-line old-line)
         (call redraw-line cur-line)
         (call draw-status)
         (call draw-cursor))))

 ;; ------------------------------------------------------------------
 ;; Editing.
 ;; ------------------------------------------------------------------
 (define (scroll-view)
   (if (< cur-line top-line) (set! top-line cur-line))
   (if (> cur-line (+ top-line 20))
       (set! top-line (- cur-line 20)))
   (if (> top-line 107) (set! top-line 107)))

 (define (insert-char-2 c)
   (let ((i 39))
     (while (> i cur-col)
       (call buf-put cur-line i (call buf-get cur-line (- i 1)))
       (set! i (1- i)))
     (call buf-put cur-line cur-col c)
     (if (< cur-col 39) (set! cur-col (1+ cur-col)))
     (set! modified 1)))

 (define (insert-char c)
   (if (>= (call line-len cur-line) 40)
       (begin
         (call newline)
         (call insert-char-2 c))
       (call insert-char-2 c))
   (call scroll-view)
   (call redraw-current))

 (define (newline)
   (if (< cur-line 127)
       (begin
         (set! ok (call insert-line (+ cur-line 1)))
         (if (not (zero? ok))
             (begin
         (let ((i cur-col))
           (while (< i 40)
             (call buf-put (+ cur-line 1) (- i cur-col)
                   (call buf-get cur-line i))
             (call buf-put cur-line i 32)
             (set! i (1+ i))))
         (set! cur-line (1+ cur-line))
         (set! cur-col 0)
         (set! modified 1)
         (call scroll-view)
         (call redraw))))))

 (define (backspace)
   (if (> cur-col 0)
       (begin
         (set! cur-col (1- cur-col))
         (let ((i cur-col))
           (while (< i 39)
             (call buf-put cur-line i (call buf-get cur-line (1+ i)))
             (set! i (1+ i))))
         (call buf-put cur-line 39 32)
         (set! modified 1)
         (call redraw-current))
       (if (> cur-line 0)
           (begin
             (set! cur-line (1- cur-line))
             (set! cur-col (call line-len cur-line))
             (if (> cur-col 39) (set! cur-col 39))
             (call scroll-view)
             (call redraw-current)))))

 (define (delete-current-line)
   (if (> line-count 1)
       (begin
         (call delete-line cur-line)
         (if (>= cur-line line-count) (set! cur-line (- line-count 1)))
         (if (> (call line-len cur-line) 39) (set! cur-col 39))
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
             (if (> cur-col 39) (set! cur-col 39)))))
   (call move-done))

 (define (move-right)
   (set! old-line cur-line) (set! old-col cur-col) (set! old-top top-line)
   (if (and (< cur-col 39) (< cur-col (call line-len cur-line)))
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
   (if (> cur-col 39) (set! cur-col 39))
   (call move-done))

 (define (move-down)
   (set! old-line cur-line) (set! old-col cur-col) (set! old-top top-line)
   (if (< cur-line (- line-count 1)) (set! cur-line (1+ cur-line)))
   (if (> cur-col (call line-len cur-line))
       (set! cur-col (call line-len cur-line)))
   (if (> cur-col 39) (set! cur-col 39))
   (call move-done))

 ;; ------------------------------------------------------------------
 ;; File commands.  DOS 2.5 CIO wrappers live in hw-lib.scm.
 ;; ------------------------------------------------------------------
 (define (last-line)
   (let ((n (- line-count 1)))
     (while (> n 0)
       (if (> (call line-len n) 0) (return n))
       (set! n (1- n)))
     (return 0)))

 (define (save-file)
   (set! ok (call cio-open-buf 8))
   (if (>= ok 128)
       (begin
         (call draw-status)
         (text-inv 22 23 "SAVE ERR"))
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
               (call draw-top)
               (call draw-status)
               (text-inv 22 23 "SAVED"))
             (begin
               (call draw-status)
               (text-inv 22 23 "SAVE ERR"))))))

 (define (load-file)
   (set! ok (call cio-open-buf 4))
   (if (>= ok 128)
       (begin
         (call draw-status)
         (text-inv 22 23 "NO FILE"))
       (begin
         (call clear-buffer)
         (call init-buffer-table)
         (set! n 0)
         (set! done 0)
         (while (and (< n 128) (zero? done))
           (set! len (call cio-read-record 40))
           (if (>= cio-last 128)
               (set! done 1)
               (begin
                 (if (> len 40) (set! len 40))
                 (let ((i 0))
                   (while (< i len)
                     (if (= (abyte 7488 i) 155)
                         (set! i len)
                         (begin
                           (call buf-put n i
                                 (if (>= (abyte 7488 i) 128)
                                     (- (abyte 7488 i) 128)
                                     (abyte 7488 i)))
                           (set! i (1+ i))))))
                 (set! n (1+ n)))))
         (call cio-close)
         (set! line-count n)
         (if (< line-count 1) (set! line-count 1))
         (set! free-sp (- 128 line-count))
         (let ((i 0))
           (while (< i free-sp)
             (aset! 23936 i (+ line-count i))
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

 ;; Both commands ask for a name, pre-filled with the current one.  RETURN
 ;; accepts it, ESC leaves it unchanged, CTRL+U clears it for a new name.
 (define (save-command)
   (if (zero? (call prompt-filename 23))
       (call redraw)
       (call save-file)))

 (define (load-command)
   (if (zero? (call prompt-filename 23))
       (call redraw)
       (call load-file)))

 ;; ------------------------------------------------------------------
 ;; Help overlay and main loop.
 ;; ------------------------------------------------------------------
 (define (help-screen)
   (call fill-screen 0)
   (call draw-bar 0)
   (text-inv 1 0 "SCRIBE HELP")
   (text 2 2 "ARROWS MOVE CURSOR")
   (text 2 4 "RETURN INSERTS A LINE")
   (text 2 6 "BACKSPACE DELETES LEFT")
   (text 2 8 "CTRL+D DELETES A LINE")
   (text 2 10 "CTRL+S SAVES (ASKS NAME)")
   (text 2 12 "CTRL+O OPENS (ASKS NAME)")
   (text 2 14 "CTRL+U CLEARS A TYPED NAME")
   (text 2 16 "CTRL+N NEW DOCUMENT")
   (text 2 18 "CTRL+Q PRESS RESET FOR DOS")
   (text 2 21 "PRESS ANY KEY")
   (set! key 0)
   (while (zero? key) (set! key (call read-ch)))
   (call redraw))

 (define (quit)
   (call draw-bar 23)
   (text-inv 4 23 "CTRL+Q PRESS RESET FOR DOS")
   (while (= 1 1) (call wait-vblank)))

 (define (handle-key)
   (cond
    ((= key 19) (call save-command))
    ((= key 15) (call load-command))
    ((= key 14) (call new-file))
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
 (call init-text-video)
 (call init-buffer-table)
 (call filename-set (wlow fname) (whigh fname))
 (call main-loop)
)
