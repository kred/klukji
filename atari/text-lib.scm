;;; text-lib.scm -- text-mode, keyboard, and DOS CIO helpers.
;;; Compiled after hw-lib.scm; kept separate so game builds do not pay for
;;; globals and procedures they never use.

(
 ;; A plain 40x24, two-color text screen using the OS character set.
 ;; This is the mode native text tools used: no PMG, no custom font, and
 ;; screen codes 0..63 are ATASCII 32..95, 96..127 are lowercase, and
 ;; 128..255 invert the glyph.  Keep COLBK dark and COLPF1 bright.
 (define (init-text-video)
   ;; A fixed 32-byte mode-2 list at $8C00: three blanks, an LMS row, 23
   ;; rows, and JVB.  Build it directly so the library's display-list
   ;; builder state at $0980 (inside DOS 2.5) is not touched.
   (aset! 35840 0 112) (aset! 35840 1 112) (aset! 35840 2 112)
   (aset! 35840 3 66) (aset! 35840 4 0) (aset! 35840 5 128)
   (let ((i 0))
     (while (< i 23)
       (aset! 35840 (+ 6 i) 2)
       (set! i (1+ i))))
   (aset! 35840 29 65) (aset! 35840 30 0) (aset! 35840 31 140)
   (poke 560 0) (poke 561 140)     ; SDLST = $8C00
   (call fill-screen 0)
   (call set-chbase! 224)          ; OS ROM font at $E000
   (call set-color! 1 14)          ; COLPF1: white glyph luminance
   (call set-color! 2 132)         ; COLPF2: blue hue for the glyphs
   (call set-color! 4 0)           ; COLBK: black paper
   (poke 559 34)                   ; SDMCTL: DL + normal playfield
   (poke 54272 34)                 ; DMACTL
   (poke 54286 64))                ; NMIEN: VBI, so the OS scans keys

 ;; Fill one screen row with inverse video, the classic menu/status bar.
 (define (draw-bar row)
   (let ((c 0))
     (while (< c 40)
       (screen! row c 128)
       (set! c (1+ c)))))

 ;; ATASCII -> internal screen code for ANTIC text modes.  ATASCII 0..31
 ;; are the graphics/control glyphs, 32..95 are the upper-case page, and
 ;; 96..127 are the lower-case page.  The OS font uses those same slots.
 (define (atascii-screen c)
   (if (< c 32) (return (+ c 64)))
   (if (< c 96) (return (- c 32)))
   (return c))

 ;; Internal screen code -> ATASCII, ignoring the inverse-video bit.
 (define (screen-atascii c)
   (if (>= c 128) (set! c (- c 128)))
   (if (< c 64) (return (+ c 32)))
   (if (< c 96) (return (+ c 64)))
   (return c))

 ;; The screen editor's cursor is an inverted cell; no blinking.
 (define (invert-screen c)
   (if (>= c 128) (return (- c 128)))
   (return (+ c 128)))

 (define (draw-ascii x y c)
   (screen! y x (call atascii-screen c)))

 ;; Inverse digits, for numbers printed on an inverse menu bar.
 (define (draw-digit-inv x y digit)
   (screen! y x
            (call invert-screen
                  (call atascii-screen (+ 48 (band digit 15))))))

 (define (draw-number-inv x y n)
   (call draw-digit-inv x y (quotient n 100))
   (call draw-digit-inv (+ x 1) y (quotient (modulo n 100) 10))
   (call draw-digit-inv (+ x 2) y (modulo n 10)))

 ;; String arguments cross the ABI as low/high bytes.  Keep the assembled
 ;; pointer in one word slot; these helpers never recurse.
 (define-word text-ptr 0)

 ;; A string literal is laid out as tag, length low/high, then characters.
 ;; Reading the header directly avoids the heap-feature path and keeps a
 ;; text application free to use $7000-$7FFF for its own tables.
 (define (str-length lo hi)
   (set-word! text-ptr (wbytes lo hi))
   (return (mem-read (whigh text-ptr) (+ (wlow text-ptr) 1))))

 (define (str-byte lo hi i)
   (let-word ((p 0))
     (set-word! p (w+ (wbytes lo hi) (wbytes (+ i 3) 0)))
     (return (mem-read (whigh p) (wlow p)))))

 ;; Draw a Scheme string at x,y in normal video.
 (define (draw-text x y lo hi)
   (let ((i 0) (n (call str-length lo hi)))
     (while (< i n)
       (call draw-ascii (+ x i) y (call str-byte lo hi i))
       (set! i (1+ i)))))

 ;; Draw a Scheme string at x,y in inverse video.
 (define (draw-text-inv x y lo hi)
   (let ((i 0) (n (call str-length lo hi)))
     (while (< i n)
       (screen! y (+ x i)
                (call invert-screen
                      (call atascii-screen (call str-byte lo hi i))))
       (set! i (1+ i)))))

 ;; The OS keyboard IRQ puts a raw key code in CH ($02FC / 764): bits 7 and
 ;; 6 are Ctrl and Shift and the low bits are the hardware key.  It is not
 ;; ATASCII.  The OS K: handler converts it (using the XL/XE KEYDEF tables,
 ;; Caps Lock, Ctrl Lock, Shift, arrows, and the OS repeat) and leaves the
 ;; result in ATACHR ($02FB / 763).  Open K: once on IOCB #6, then call
 ;; GETCH only when CH is non-empty so the handler never blocks.  The "K:"
 ;; name shares the text-lib scratch area at $1DC2; IOCB #6 is $03A0 and
 ;; its ICCOM/ICSTA/ICBAL/ICBAH/ICBLL/ICBLH/ICAX1/ICAX2 fields are set for
 ;; each open.  DOS uses IOCB #7 for files, so the two never collide.
 (define key-ready 0)

 (define (read-ch)
   (if (= (peek 764) 255) (return 0))
   (if (zero? key-ready)
       (begin
         (set! key-ready 1)
         (poke 7618 75) (poke 7619 58) (poke 7620 0)  ; "K:"
         (poke 930 3)                                 ; ICCOM = OPEN
         (poke 932 194) (poke 933 29)                 ; ICBAL/H = $1DC2
         (poke 936 0) (poke 937 0)                    ; ICBLL/H = 0
         (poke 938 4) (poke 939 0)                    ; ICAX1 = read
         (poke 7616 96) (ldx 7616) (jsr 58454))       ; X = IOCB #6
       0)
   (poke 930 7)                                       ; ICCOM = GETCH
   (poke 7616 96) (ldx 7616) (jsr 58454)
   (return (peek 763)))

 ;; --------------------------------------------------------------------
 ;; DOS 2.5 file I/O through IOCB #7.
 ;;
 ;; CIO wants a 16-byte control block per channel.  IOCB #7 starts at
 ;; $03B0, so X=$70 selects it.  DOS often keeps IOCB #1 open for its own
 ;; work, so an application should use a high channel.  The filename goes to
 ;; $1D00-$1D3F, the one-record line buffer to $1D40-$1D80, and the two
 ;; scratch bytes used around the CIOV call to $1DC0/$1DC1.  DOS 2.5 owns
 ;; $0700-$1CFB, so these buffers sit between DOS and the program at $2000.
 ;; The line buffer is 65 bytes so a 64-column line and its EOL fit.
 ;;
 ;; ICCOM: 3=open, 5=get record, 11=put bytes, 12=close.
 ;; ICAX1: 4=read, 8=write.  Mode 8 truncates an existing file.
 ;; --------------------------------------------------------------------
 (define cio-last 0)

 (define (cio-call)
   (poke 7616 112)                 ; $1DC0: X = IOCB #7 * 16
   (ldx 7616)
   (jsr 58454)                     ; CIOV at $E456
   (sty 7617)                      ; $1DC1: saved Y status
   ;; Real DOS returns the status in Y; the small Python CIO harness
   ;; writes ICSTA instead.  Prefer ICSTA when it is nonzero.
   (set! cio-last (peek 947))
   (if (zero? cio-last) (set! cio-last (peek 7617)))
   (return cio-last))

 ;; Copy a Scheme string to $1D00 and terminate it with ATASCII EOL.
 (define (cio-name lo hi)
   (let ((i 0) (n (call str-length lo hi)))
     (while (< i n)
       (aset! 7424 i (call str-byte lo hi i))
       (set! i (1+ i)))
     (aset! 7424 i 155)
     (return 0)))

 ;; Open the name already in $1D00.  The filename prompt edits that buffer
 ;; directly, so an application can open a file without building a string.
 (define (cio-open-buf mode)
   (poke 946 3)                    ; ICCOM = open (IOCB #7)
   (poke 948 0) (poke 949 29)      ; ICBAL/H = $1D00
   (poke 954 mode) (poke 955 0)    ; ICAX1/2
   (poke 952 0) (poke 953 0)       ; ICBLL/H
   (return (call cio-call)))

 (define (cio-open lo hi mode)
   (call cio-name lo hi)
   (return (call cio-open-buf mode)))

 (define (cio-close)
   (poke 946 12)
   (return (call cio-call)))

 ;; Write len bytes from $1D40.  The caller appends EOL when wanted.
 (define (cio-write-buffer len)
   (poke 948 64) (poke 949 29)     ; ICBAL/H = $1D40
   (poke 952 len) (poke 953 0)
   (poke 946 11)
   (return (call cio-call)))

 ;; Read one EOL-terminated record into $1D40.  Returns the byte count;
 ;; check cio-last for EOF/error (values >= 128).
 (define (cio-read-record max)
   (define len 0)
   (poke 948 64) (poke 949 29)
   (poke 952 max) (poke 953 0)
   (poke 946 5)
   (call cio-call)
   (if (>= cio-last 128) (return 0))
   (set! len (peek 952))
   (if (> (peek 953) 0) (set! len 255))
   (return len))

  ;; Binary block I/O.  GET/PUT BYTES (ICCOM 7/11) do not stop at $9B, so
  ;; pictures and other binary files can move through CIO unchanged.
  (define cio-len 0)

  (define (cio-write-bytes page off len)
    (poke 948 off) (poke 949 page)
    (poke 952 len) (poke 953 0)
    (poke 946 11)
    (return (call cio-call)))

  (define (cio-read-bytes page off len)
    (poke 948 off) (poke 949 page)
    (poke 952 len) (poke 953 0)
    (poke 946 7)
    (call cio-call)
    (set! cio-len (peek 952))
    (return cio-last))

  ;; --------------------------------------------------------------------
  ;; Filename prompt.  $1D00 is already the CIO name buffer, so the prompt
  ;; edits it in place.  Applications keep a default name in a string and
  ;; call filename-set once; after that the title and CIO calls agree.
  ;; --------------------------------------------------------------------
  (define fn-pos 0)
  (define fn-len 0)
  (define fn-key 0)
  (define-word fn-label "FILE: ")

  (define (filename-length)
    (define i 0)
    (while (and (< i 40)
                (not (= (abyte 7424 i) 155))
                (not (= (abyte 7424 i) 0)))
      (set! i (1+ i)))
    (return i))

  (define (filename-char i)
    (return (abyte 7424 i)))

  ;; Draw the current filename as inverse text, clipped to max cells.
  (define (draw-filename-inv x y max)
    (let ((i 0) (n (call filename-length)))
      (while (and (< i n) (< i max))
        (screen! y (+ x i)
                 (call invert-screen
                       (call atascii-screen (call filename-char i))))
        (set! i (1+ i)))))

  (define (filename-set lo hi)
    (let ((i 0) (n (call str-length lo hi)))
      (if (> n 33) (set! n 33))
      (while (< i n)
        (aset! 7424 i (call str-byte lo hi i))
        (set! i (1+ i)))
      (aset! 7424 i 155)
      (set! fn-len i)
      (set! fn-pos i)
      (return 0)))

  (define (filename-clear)
    (aset! 7424 0 155)
    (set! fn-len 0)
    (set! fn-pos 0)
    (return 0))

  (define (filename-insert c)
    (if (>= fn-len 33) (return 0))
    (let ((i fn-len))
      (while (> i fn-pos)
        (aset! 7424 i (abyte 7424 (- i 1)))
        (set! i (1- i))))
    (aset! 7424 fn-pos c)
    (set! fn-pos (1+ fn-pos))
    (set! fn-len (1+ fn-len))
    (aset! 7424 fn-len 155)
    (return 0))

  (define (filename-backspace)
    (if (zero? fn-pos) (return 0))
    (set! fn-pos (1- fn-pos))
    (let ((i fn-pos))
      (while (< i fn-len)
        (aset! 7424 i (abyte 7424 (1+ i)))
        (set! i (1+ i))))
    (set! fn-len (1- fn-len))
    (aset! 7424 fn-len 155)
    (return 0))

  (define (filename-delete)
    (if (>= fn-pos fn-len) (return 0))
    (let ((i fn-pos))
      (while (< i fn-len)
        (aset! 7424 i (abyte 7424 (1+ i)))
        (set! i (1+ i))))
    (set! fn-len (1- fn-len))
    (aset! 7424 fn-len 155)
    (return 0))

  (define (filename-draw row)
    (call fill-rect! 0 row 40 1 128)
    (call draw-text-inv 0 row (wlow fn-label) (whigh fn-label))
    (let ((i 0))
      (while (< i fn-len)
        (if (= i fn-pos)
            (screen! row (+ 6 i)
                     (call invert-screen
                           (call atascii-screen (abyte 7424 i))))
            (call draw-ascii (+ 6 i) row (abyte 7424 i)))
        (set! i (1+ i))))
    (if (= fn-pos fn-len)
        (screen! row (+ 6 fn-pos) 128))
    (return 0))

  ;; Returns 1 when RETURN accepts the name, 0 when ESC cancels.
  (define (prompt-filename row)
    (set! fn-len (call filename-length))
    (set! fn-pos fn-len)
    (call filename-draw row)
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
        (call filename-draw row))
      (call wait-vblank))
    (return 0))

)
