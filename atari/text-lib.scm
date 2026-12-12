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

 ;; String arguments cross the ABI as low/high bytes.  Keep the assembled
 ;; pointer in one word slot; these helpers never recurse.
 (define-word text-ptr 0)

 ;; Draw a Scheme string at x,y in normal video.
 (define (draw-text x y lo hi)
   (define i 0)
   (set-word! text-ptr (wbytes lo hi))
   (while (< i (string-length text-ptr))
     (call draw-ascii (+ x i) y (string-ref text-ptr i))
     (set! i (1+ i))))

 ;; Draw a Scheme string at x,y in inverse video.
 (define (draw-text-inv x y lo hi)
   (define i 0)
   (set-word! text-ptr (wbytes lo hi))
   (while (< i (string-length text-ptr))
     (screen! y (+ x i)
              (call invert-screen
                    (call atascii-screen (string-ref text-ptr i))))
     (set! i (1+ i))))

 ;; Full ATASCII from the OS keyboard handler.  CH ($02FC / 764) holds the
 ;; raw keyboard code, ATACHR ($02FB / 763) holds the translated ATASCII,
 ;; and clearing CH to 255 consumes the key.  The OS VBI must be enabled.
 (define (read-ch)
   (define k 0)
   (set! k (peek 764))
   (if (= k 255) (return 0))
   (set! k (peek 763))
   (poke 764 255)
   (return k))

 ;; --------------------------------------------------------------------
 ;; DOS 2.5 file I/O through IOCB #7.
 ;;
 ;; CIO wants a 16-byte control block per channel.  IOCB #7 starts at
 ;; $03B0, so X=$70 selects it.  DOS often keeps IOCB #1 open for its own
 ;; work, so an application should use a high channel.  The filename goes to
 ;; $1D00-$1D3F, the one-record line buffer to $1D40-$1D7F, and the two
 ;; scratch bytes used around the CIOV call to $1D80/$1D81.  DOS 2.5 owns
 ;; $0700-$1CFB, so these buffers sit between DOS and the program at $2000.
 ;;
 ;; ICCOM: 3=open, 5=get record, 11=put bytes, 12=close.
 ;; ICAX1: 4=read, 8=write.  Mode 8 truncates an existing file.
 ;; --------------------------------------------------------------------
 (define cio-last 0)

 (define (cio-call)
   (poke 7552 112)                 ; X = IOCB #7 * 16
   (ldx 7552)
   (jsr 58454)                     ; CIOV at $E456
   (sty 7553)
   ;; Real DOS returns the status in Y; the small Python CIO harness
   ;; writes ICSTA instead.  Prefer ICSTA when it is nonzero.
   (set! cio-last (peek 947))
   (if (zero? cio-last) (set! cio-last (peek 7553)))
   (return cio-last))

 ;; Copy a Scheme string to $1D00 and terminate it with ATASCII EOL.
 (define (cio-name lo hi)
   (define i 0)
   (set-word! text-ptr (wbytes lo hi))
   (set! i 0)
   (while (< i (string-length text-ptr))
     (aset! 7424 i (string-ref text-ptr i))
     (set! i (1+ i)))
   (aset! 7424 i 155)
   (return 0))

 (define (cio-open lo hi mode)
   (call cio-name lo hi)
   (poke 946 3)                    ; ICCOM = open (IOCB #7)
   (poke 948 0) (poke 949 29)      ; ICBAL/H = $1D00
   (poke 954 mode) (poke 955 0)    ; ICAX1/2
   (poke 952 0) (poke 953 0)       ; ICBLL/H
   (return (call cio-call)))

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

)
