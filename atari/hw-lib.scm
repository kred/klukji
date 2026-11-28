;;; hw-lib.scm -- small Atari 8-bit hardware library for the Scheme compiler.
;;; Video: ANTIC mode 4 multicolor text, 40x24, screen $8000, display list $8C00,
;;; character set $8800. Sound: POKEY. Input: joystick ports 1/2 and keys.

(
 ;; ------------------------------------------------------------------
 ;; Compile-time helpers: display lists and music scores.
 ;; ------------------------------------------------------------------

 ;; (display-list (blank 3) (mode 4 24)) builds and installs a display
 ;; list at $8C00.  Clauses are evaluated in order by the runtime
 ;; builder; the macro only turns the clause list into a begin form.
 (define-macro (display-list . clauses)
   (let loop ((cs clauses) (forms '()))
     (if (null? cs)
         `(begin
            (call dl-reset!)
            ,@(reverse forms)
            (call dl-jvb!)
            (call dl-install!))
         (let* ((c (car cs))
                (tag (car c))
                (args (cdr c)))
           (cond
            ((eq? tag 'blank)
             (unless (and (integer? (car args))
                          (<= 0 (car args) 255))
               (error "display-list: blank needs 0..255 scanlines" c))
             (loop (cdr cs) (cons `(call dl-blank! ,(car args)) forms)))
            ((eq? tag 'blank-dli)
             (unless (and (integer? (car args))
                          (<= 0 (car args) 255))
               (error "display-list: blank-dli needs 0..255 scanlines" c))
             (loop (cdr cs) (cons `(call dl-blank-dli! ,(car args)) forms)))
            ((eq? tag 'mode)
             (unless (and (integer? (car args))
                          (<= 2 (car args) 15)
                          (integer? (cadr args))
                          (<= 1 (cadr args) 255))
               (error "display-list: mode needs 2..15 and 1..255 rows" c))
             (loop (cdr cs) (cons `(call dl-mode! ,(car args) ,(cadr args)) forms)))
            ((eq? tag 'mode-dli)
             (unless (and (integer? (car args))
                          (<= 2 (car args) 15)
                          (integer? (cadr args))
                          (<= 1 (cadr args) 255))
               (error "display-list: mode-dli needs 2..15 and 1..255 rows" c))
             (loop (cdr cs) (cons `(call dl-mode-dli! ,(car args) ,(cadr args)) forms)))
            ((eq? tag 'lms)
             (unless (and (integer? (car args)) (<= 0 (car args) 255))
               (error "display-list: lms needs a 0..255 page" c))
             (loop (cdr cs) (cons `(call dl-lms! ,(car args)) forms)))
            ((eq? tag 'screen)
             (unless (and (integer? (car args)) (<= 0 (car args) 255))
               (error "display-list: screen needs a 0..255 page" c))
             (loop (cdr cs) (cons `(call dl-screen! ,(car args)) forms)))
            ((eq? tag 'screen-at)
             (unless (and (integer? (car args)) (<= 0 (car args) 255)
                          (integer? (cadr args)) (<= 0 (cadr args) 255))
               (error "display-list: screen-at needs two bytes" c))
             (loop (cdr cs)
                   (cons `(call dl-screen-at! ,(car args) ,(cadr args)) forms)))
            ((eq? tag 'dli)
             (loop (cdr cs) (cons `(call dl-dli!) forms)))
            (else
             (error "display-list: unknown clause" c)))))))

 ;; (song (voice 0 (inst 10) (vol 12) (c4 s) ... (loop))
 ;;       ...) loads a packed score into the $0A00 page and starts voices.
 ;; Note symbols are c, cs, d, ds, e, f, fs, g, gs, a, as, b followed by
 ;; an octave 0..7.  Durations are ticks, or s/e/q/h/w for 15/30/60/120/240.
 (define-macro (song . voices)
   (letrec
       ((check-nibble
         (lambda (x what)
           (unless (and (integer? x) (<= 0 x 15))
             (error (string-append "song: " (symbol->string what)
                                   " must be 0..15")))
           x))
        (shift-note
         (lambda (note n)
           (let ((lin (+ (* 12 (quotient note 16))
                         (modulo note 16) n)))
             (if (or (< lin 0) (> lin 95))
                 (error "song: transposed note out of range" note n))
             (+ (* 16 (quotient lin 12)) (modulo lin 12)))))
        (note-number
         (lambda (s)
           (let* ((text (symbol->string s))
                  (n (string-length text)))
             (and (>= n 2)
                  (let* ((letter (string-ref text 0))
                         (sharp? (and (> n 2)
                                      (char=? (string-ref text 1) #\s)))
                         (octchar (string-ref text (- n 1)))
                         (semi (case letter
                                 ((#\c) 0)
                                 ((#\d) 2)
                                 ((#\e) 4)
                                 ((#\f) 5)
                                 ((#\g) 7)
                                 ((#\a) 9)
                                 ((#\b) 11)
                                 (else #f))))
                    (and semi
                         (char-numeric? octchar)
                         (let ((oct (- (char->integer octchar) 48)))
                           (and (<= 0 oct 7)
                                (+ (* oct 16)
                                   (if sharp? (+ semi 1) semi))))))))))
        (duration
         (lambda (x)
           (cond ((number? x) x)
                 ((eq? x 's) 15)
                 ((eq? x 'e) 30)
                 ((eq? x 'q) 60)
                 ((eq? x 'h) 120)
                 ((eq? x 'w) 240)
                 (else (error "song: bad duration" x)))))
        (compile-events
         (lambda (events start)
           (let loop ((es events) (out '()) (trans 0))
             (cond
              ((null? es) (reverse (cons #x86 out)))
              ((and (symbol? (car es)) (note-number (car es)))
               (if (null? (cdr es))
                   (error "song: note needs a duration" (car es))
                   (let ((note (shift-note (note-number (car es)) trans))
                         (ticks (duration (cadr es))))
                     (loop (cddr es) (cons ticks (cons note out)) trans))))
              ((and (pair? (car es))
                    (symbol? (car (car es)))
                    (note-number (car (car es))))
               (let ((note (shift-note (note-number (car (car es))) trans))
                     (ticks (duration (cadr (car es)))))
                 (loop (cdr es) (cons ticks (cons note out)) trans)))
              ((or (eq? (car es) 'r)
                   (and (pair? (car es)) (eq? (car (car es)) 'r)))
               (let ((ticks (if (pair? (car es))
                                (duration (cadr (car es)))
                                (begin
                                  (if (null? (cdr es))
                                      (error "song: rest needs a duration"))
                                  (duration (cadr es))))))
                 (loop (if (pair? (car es)) (cdr es) (cddr es))
                       (cons ticks (cons #x80 out)) trans)))
              ((pair? (car es))
               (let ((cmd (car (car es))))
                 (case cmd
                   ((inst) (loop (cdr es)
                                 (cons (check-nibble (cadr (car es)) 'inst)
                                       (cons #x81 out)) trans))
                   ((vol) (loop (cdr es)
                                (cons (check-nibble (cadr (car es)) 'vol)
                                      (cons #x82 out)) trans))
                   ((decay) (loop (cdr es)
                                  (cons (check-nibble (cadr (car es)) 'decay)
                                        (cons #x83 out)) trans))
                   ((trans) (loop (cdr es) out (cadr (car es))))
                   ((loop) (loop (cdr es) (cons start (cons #x85 out)) trans))
                   ((end) (loop (cdr es) (cons #x86 out) trans))
                   (else (error "song: unknown command" (car es))))))
              (else (error "song: bad event" (car es)))))))
        (compile-voice
         (lambda (v start)
           (unless (and (pair? v) (eq? (car v) 'voice))
             (error "song: expected (voice n ...)" v))
           (let ((index (cadr v)) (events (cddr v)))
             (unless (and (integer? index) (<= 0 index 3))
               (error "song: voice must be 0..3" index))
             (cons index (compile-events events start))))))
     (let loop ((vs voices) (offset 0) (starts '()) (bytes '()))
       (if (null? vs)
           (let ((data (list->string (map integer->char (reverse bytes)))))
             (if (> (string-length data) 208)
                 (error "song: score exceeds 208 bytes (closure call block starts at $0AD0)")
                 `(begin
                    (wlow (call-word music-load ,data))
                    ,@(map (lambda (pair)
                             `(call music-start ,(car pair) ,(cdr pair)))
                           (reverse starts)))))
           (let* ((compiled (compile-voice (car vs) offset))
                  (index (car compiled))
                  (voice-bytes (cdr compiled)))
             (loop (cdr vs)
                   (+ offset (length voice-bytes))
                   (cons (cons index offset) starts)
                   (append (reverse voice-bytes) bytes)))))))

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
   ;; F, needed by the title's MUSIC OFF prompt.
   (aset! 35072 49 168)
   (aset! 35072 50 128)
   (aset! 35072 51 160)
   (aset! 35072 52 128)
   (aset! 35072 53 128)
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
     (set! i (1+ i))))

 ;; ------------------------------------------------------------------
 ;; ANTIC display-list builder
 ;; ------------------------------------------------------------------
 ;; State lives at $0980:
 ;;   0 cursor low      1 screen low       2 screen high
 ;;   3 first LMS offset (255 = none)       4 need LMS
 ;;   5 pending DLI     6 overflow
 ;;
 ;; Every mode 2..15 is supported.  Text modes consume 20 or 40 bytes per
 ;; mode line; map modes consume 10, 20, or 40.  The builder advances the
 ;; screen pointer itself and inserts an LMS before a line that would cross
 ;; a 4K boundary, which is required for full-screen bitmap modes.

 (define (dl-reset!)
   (aset! 2432 0 0)
   (aset! 2432 1 0)
   (aset! 2432 2 128)
   (aset! 2432 3 255)
   (aset! 2432 4 1)
   (aset! 2432 5 0)
   (aset! 2432 6 0)
   (aset! 2432 7 0))

 ;; True after an overflow or a layout error; dl-install! then refuses to
 ;; publish the malformed list.
 (define (dl-error?) (return (abyte 2432 6)))
 (define (dl-scanlines) (return (abyte 2432 7)))

 (define (dl-emit! byte)
   (when (zero? (abyte 2432 6))
     (aset! 35840 (abyte 2432 0) byte)
     (aset! 2432 0 (1+ (abyte 2432 0)))
     (when (zero? (abyte 2432 0))
       (aset! 2432 6 1))))

 (define (dl-antic-bytes mode)
   (cond ((= mode 2) 40)
         ((= mode 3) 40)
         ((= mode 4) 40)
         ((= mode 5) 40)
         ((= mode 6) 20)
         ((= mode 7) 20)
         ((= mode 8) 10)
         ((= mode 9) 10)
         ((= mode 10) 20)
         ((= mode 11) 20)
         ((= mode 12) 20)
         ((= mode 13) 40)
         ((= mode 14) 40)
         ((= mode 15) 40)
         (else 0)))

 (define (dl-antic-scanlines mode)
   (cond ((= mode 2) 8)
         ((= mode 3) 10)
         ((= mode 4) 8)
         ((= mode 5) 16)
         ((= mode 6) 8)
         ((= mode 7) 16)
         ((= mode 8) 8)
         ((= mode 9) 4)
         ((= mode 10) 4)
         ((= mode 11) 2)
         ((= mode 12) 1)
         ((= mode 13) 2)
         ((= mode 14) 1)
         ((= mode 15) 1)
         (else 0)))

 (define (dl-screen-add! count)
   (let ((lo (+ (abyte 2432 1) count)))
     (aset! 2432 1 (band lo 255))
     (aset! 2432 2 (+ (abyte 2432 2) (if (> lo 255) 1 0)))))

 (define (dl-mode-flags! mode rows dli-last)
   (when (or (< mode 2) (> mode 15))
     (aset! 2432 6 1)
     (return 0))
   (let ((bytes (call dl-antic-bytes mode))
         (n 0))
     (while (< n rows)
       (let ((op mode)
             (lms (abyte 2432 4))
             (last (= (1+ n) rows)))
         ;; A line may not straddle a 4K boundary: ANTIC's 12-bit screen
         ;; counter wraps inside the block, and an LMS cannot repair it.
         (when (and (= (band (abyte 2432 2) 15) 15)
                    (> (abyte 2432 1) (- 255 bytes)))
           (aset! 2432 6 1)
           (return 0))
         ;; A line that starts exactly on a 4K boundary needs an LMS because
         ;; the previous line's counter wrapped to the start of the block.
         (when (and (= (band (abyte 2432 2) 15) 0)
                    (= (abyte 2432 1) 0))
           (set! lms 1))
         (when (> (abyte 2432 7)
                  (- 255 (call dl-antic-scanlines mode)))
           (aset! 2432 6 1)
           (return 0))
         (aset! 2432 7 (+ (abyte 2432 7)
                          (call dl-antic-scanlines mode)))
         (when (not (zero? lms))
           (set! op (+ op 64))
           (when (= (abyte 2432 3) 255)
             (aset! 2432 3 (abyte 2432 0)))
           (aset! 2432 4 0))
         (when (or (and dli-last last)
                   (not (zero? (abyte 2432 5))))
           (set! op (bor op 128)))
         (when (not (zero? (abyte 2432 5)))
           (aset! 2432 5 0))
         (call dl-emit! op)
         (when (not (zero? (band op 64)))
           (call dl-emit! (abyte 2432 1))
           (call dl-emit! (abyte 2432 2)))
         (call dl-screen-add! bytes)
         (set! n (1+ n))))))

 (define (dl-mode! mode rows)
   (call dl-mode-flags! mode rows 0))

 (define (dl-mode-dli! mode rows)
   (call dl-mode-flags! mode rows 1))

 (define (dl-blank! count)
   (when (> count 0)
     (when (> (abyte 2432 7) (- 255 count))
       (aset! 2432 6 1)
       (return 0))
     (aset! 2432 7 (+ (abyte 2432 7) count))
     (let ((n count) (dli (abyte 2432 5)))
       (aset! 2432 5 0)
       (while (> n 0)
         (let ((k (if (> n 8) 8 n))
               (last (<= n 8)))
           (call dl-emit! (+ (* (- k 1) 16)
                             (if (and dli last) 128 0)))
           (set! n (- n k)))))))

 (define (dl-blank-dli! count)
   (aset! 2432 5 1)
   (call dl-blank! count))

 (define (dl-dli!) (aset! 2432 5 1))

 (define (dl-lms! page)
   (aset! 2432 1 0)
   (aset! 2432 2 page)
   (aset! 2432 4 1))

 (define (dl-screen! page) (call dl-lms! page))

 (define (dl-screen-at! hi lo)
   (aset! 2432 1 lo)
   (aset! 2432 2 hi)
   (aset! 2432 4 1))

 (define (dl-jvb!)
   (when (zero? (abyte 2432 6))
     (if (<= (abyte 2432 0) 252)
         (begin
           (call dl-emit! 65)
           (call dl-emit! 0)
           (call dl-emit! 140))
         (aset! 2432 6 1))))

 (define (dl-install!)
   (when (zero? (abyte 2432 6))
     (poke 560 0) (poke 561 140)
     (poke 54274 0) (poke 54275 140)))

 (define (dl-first-lms) (abyte 2432 3))

 (define (dl-patch-lms! page)
   (let ((off (abyte 2432 3)))
     (when (and (zero? (abyte 2432 6))
                (not (= off 255))
                (<= (+ off 2) 255))
       (aset! 35840 (+ off 1) 0)
       (aset! 35840 (+ off 2) page))))

 ;; Set up ANTIC mode-4 display list, multicolor font, screen and palette.
 (define (init-video)
   (call dl-reset!)
   (call dl-blank! 24)
   (call dl-mode! 4 24)
   (call dl-jvb!)
   (call dl-install!)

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
   (poke 756 136)                  ; CHBAS = $88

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
   (call dl-patch-lms! 132))

 (define (show-screen!)
   (call dl-patch-lms! 128))

 (define (set-hscroll! n) (poke 54276 n))
 (define (set-vscroll! n) (poke 54277 n))
 (define (set-chactl! n) (poke 54273 n) (poke 755 n))
 (define (set-chbase! page) (poke 54281 page) (poke 756 page))
 (define (set-dmactl! value) (poke 559 value) (poke 54272 value))
 (define (set-nmien! value) (poke 54286 value))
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
 ;; POKEY sound and interrupt-driven sequencer
 ;; --------------------------------------------------------------------
 ;; POKEY channels 0..3.  Channel 1 (AUDF2/AUDC2) is also timer 2, so
 ;; the sequencer reserves it for percussion and never writes AUDF2
 ;; while the timer is running.  The timer runs at 15.7 kHz / 128 =
 ;; about 122.65 Hz on NTSC, giving 8.15 ms per sequencer tick.
 ;;
 ;; State layout:
 ;;   $0940-$094F  note table (octave-3 AUDF+1 for C..B, 15.7 kHz)
 ;;   $0950-$096F  four voices, 8 bytes each
 ;;   $0970-$097F  sequencer globals
 ;;   $0980-$098F  display-list builder (see video section)
 ;;   $0990-$0993  effect overlay
 ;;   $0998-$099F  IRQ scratch
 ;;   $0A00-$0ACF  packed song events (closure call block starts at $0AD0)
 ;;
 ;; Voice fields: offset, ticks, note, volume, distortion, transpose,
 ;; packed (decay<<4 | base volume), envelope counter.
 ;; Globals: playing, song page, active mask, wide, current voice,
 ;; event guard, IRQ counter, saved timer vector low/high.

 (define audctl 0)
 (define music-installed 0)

 (define (sound-init)
   (set! audctl 0)
   (poke 53768 0)                ; AUDCTL = 0
   (poke 53761 0) (poke 53763 0) (poke 53765 0) (poke 53767 0))

 ;; Pure tone: AUDC bits 4-7 = distortion 10, bits 0-3 = volume.
 (define (set-tone! channel freq volume)
   (define ctrl 0)
   (set! ctrl (+ 160 (band volume 15)))
   (if (= channel 0) (begin (poke 53760 freq) (poke 53761 ctrl)))
   (if (= channel 1) (begin (poke 53762 freq) (poke 53763 ctrl)))
   (if (= channel 2) (begin (poke 53764 freq) (poke 53765 ctrl)))
   (if (= channel 3) (begin (poke 53766 freq) (poke 53767 ctrl))))

 ;; 16-bit paired voices: pair 0 joins channels 0+1, pair 1 joins 2+3.
 ;; lo/hi are the low/high frequency bytes; keep AUDCTL state in audctl.
 (define (set-tone16! pair lo hi volume)
   (define ctrl 0)
   (set! ctrl (+ 160 (band volume 15)))
   (if (= pair 0)
       (begin
         (set! audctl (bor audctl 16))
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
         (set! audctl (band audctl 239))
         (poke 53768 audctl)
         (poke 53761 0) (poke 53763 0)))
   (if (= pair 1)
       (begin
         (set! audctl (band audctl 247))
         (poke 53768 audctl)
         (poke 53765 0) (poke 53767 0))))

 (define (silence-voice! channel)
   (if (= channel 0) (poke 53761 0))
   (if (= channel 1) (poke 53763 0))
   (if (= channel 2) (poke 53765 0))
   (if (= channel 3) (poke 53767 0)))

 (define (silence!)
   (call sound-init))

 ;; Simple software volume envelope (one delay unit per volume step).
 (define (play-envelope channel freq volume)
   (define ev volume)
   (while (> ev 0)
     (call set-tone! channel freq ev)
     (call delay 1)
     (set! ev (1- ev)))
   (call silence-voice! channel))

 (define (play-tone channel freq volume duration)
   (call set-tone! channel freq volume)
   (call delay duration)
   (call silence-voice! channel))

 ;; ------------------------------------------------------------------
 ;; Sequencer
 ;; ------------------------------------------------------------------

 ;; Reset the note table, voices, and sequencer globals.  Safe to call
 ;; before music-play; it does not install the timer vector.
 (define (music-init)
   ;; Clearing $0950-$097F while the timer is installed would lose the saved
   ;; vector and leave IRQEN enabled.  The flag is initialized to 0 at load.
   (when (not (zero? music-installed)) (call music-stop))
   (call sound-init)
   ;; AUDF+1 for C3..B3 tuned to the real 15.7 kHz clock.
   (aset! 2368 0 120)
   (aset! 2368 1 114)
   (aset! 2368 2 106)
   (aset! 2368 3 100)
   (aset! 2368 4 96)
   (aset! 2368 5 90)
   (aset! 2368 6 84)
   (aset! 2368 7 80)
   (aset! 2368 8 76)
   (aset! 2368 9 72)
   (aset! 2368 10 68)
   (aset! 2368 11 64)
   (aset! 2368 12 0)
   (aset! 2368 13 0)
   (aset! 2368 14 0)
   (aset! 2368 15 0)
   (let ((i 0))
     (while (< i 48)
       (aset! 2384 i 0)
       (set! i (1+ i))))
   (let ((i 0))
     (while (< i 16)
       (aset! 2448 i 0)
       (set! i (1+ i))))
   (aset! 2416 1 10)              ; song page $0A
   (return 0))

 ;; Copy a packed score (up to 208 bytes) into the song page.  The closure
 ;; call block at $0AD0-$0AEF must not be overwritten.
 (define-word (music-load score)
   (php) (sei)
   (let ((i 0)
         (n (string-length score)))
     ;; Never cross into the closure call block at $0AD0.
     (when (> n 208) (set! n 208))
     (while (< i n)
       (aset! 2560 i (string-ref score i))
       (set! i (1+ i)))
     (aset! 2416 9 n))
   (plp)
   (return-word 0))

 ;; Start one voice at a byte offset in the song page.
 (define (music-start voice offset)
   (when (or (> voice 3) (>= offset (abyte 2416 9))) (return 0))
   (php) (sei)
   (let ((base (+ 80 (* voice 8))))
     (mem-write 9 base offset)
     (mem-write 9 (+ base 1) 0)
     (mem-write 9 (+ base 2) 0)
     (mem-write 9 (+ base 3) 12)
     (mem-write 9 (+ base 4) 10)
     (mem-write 9 (+ base 5) 0)
     (mem-write 9 (+ base 6) 204)  ; decay 12, base volume 12
     (mem-write 9 (+ base 7) 0)
     (mem-write 9 114
               (bor (mem-read 9 114)
                    (cond ((= voice 0) 1)
                          ((= voice 1) 2)
                          ((= voice 2) 4)
                          (else 8)))))
   (plp)
   (return 0))

 (define (music-playing?) (return (abyte 2416 0)))
 (define (music-irq-count) (return (abyte 2416 6)))

 ;; Install the timer-2 vector and enable the ~123 Hz tick.  The old
 ;; vector is saved so music-stop can restore it.
 (define (music-play)
   (when (zero? (abyte 2416 0))
     (php) (sei)
     (aset! 2416 7 (peek 530))
     (aset! 2416 8 (peek 531))
     (vector! 530 music-irq)
     (aset! 2416 0 1)
     (set! music-installed 1)
     (mem-write 210 8 (if (zero? (abyte 2419 0)) 1 9)) ; 15 kHz + optional pair
     (mem-write 210 2 127)        ; AUDF2 timer divisor
     (mem-write 210 3 0)          ; keep percussion silent for now
     (poke 16 (bor (peek 16) 2))  ; POKMSK shadow: timer 2
     (mem-write 210 14 (peek 16)) ; IRQEN
     (mem-write 210 9 0)          ; STIMER starts all dividers
     (plp))
   (return 0))

 ;; Pair channels 2+3 (zero-based) into a 16-bit voice on track 2.
 ;; Track 3 and the effect overlay are unavailable while wide is on.
 (define (music-wide! on)
   (aset! 2419 0 (if (zero? on) 0 1))
   (when (not (zero? (abyte 2416 0)))
     (mem-write 210 8 (if (zero? on) 1 9)))
   (return 0))

 (define (music-stop)
   (when (not (zero? (abyte 2416 0)))
     (php) (sei)
     (aset! 2416 0 0)
     (set! music-installed 0)
     (poke 16 (band (peek 16) 253))
     (mem-write 210 14 (peek 16))
     (mem-write 210 8 0)
     (poke 530 (abyte 2416 7))
     (poke 531 (abyte 2416 8))
     (call sound-init)
     (plp))
   (return 0))

 ;; IRQ entry: the OS has already pushed A.  Save X/Y and the four
 ;; compiler temporaries, run the tick, restore everything, discard the
 ;; OS copy of A, and return.
 (define (music-irq)
   (txa) (pha)
   (tya) (pha)
   (lda 128) (pha)
   (lda 129) (pha)
   (lda 130) (pha)
   (lda 131) (pha)
   (call music-tick)
   (pla) (sta 131)
   (pla) (sta 130)
   (pla) (sta 129)
   (pla) (sta 128)
   (pla) (tay)
   (pla) (tax)
   (pla)
   (rti))

 (define (music-silence-current)
   (cond ((= (abyte 2416 4) 0) (mem-write 210 1 0))
         ((= (abyte 2416 4) 1) (mem-write 210 3 0))
         ((= (abyte 2416 4) 2)
          (mem-write 210 5 0)
          (when (not (zero? (abyte 2419 0))) (mem-write 210 7 0)))
         (else (mem-write 210 7 0))))

 (define (music-write-current-volume)
   (cond ((= (abyte 2416 4) 0)
          (mem-write 210 1
                     (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                          (mem-read 9 (+ (abyte 2460 0) 3)))))
         ((= (abyte 2416 4) 1)
          (mem-write 210 3
                     (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                          (mem-read 9 (+ (abyte 2460 0) 3)))))
         ((= (abyte 2416 4) 2)
          (mem-write 210 5
                     (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                          (mem-read 9 (+ (abyte 2460 0) 3))))
          (when (not (zero? (abyte 2419 0))) (mem-write 210 7 0)))
         (else
          (mem-write 210 7
                     (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                          (mem-read 9 (+ (abyte 2460 0) 3)))))))

 ;; One tick of the effect overlay on channel 3.  While it is active,
 ;; voice 3 is skipped and its track resumes when the effect expires.
 (define (music-sfx-tick)
   (when (> (abyte 2448 0) 0)
     (aset! 2448 0 (1- (abyte 2448 0)))
     (when (zero? (abyte 2448 0))
       (mem-write 210 7 0)
       (mem-write 9 105 0))))

 (define (music-tick)
   (when (not (zero? (abyte 2416 0)))
     (aset! 2416 6 (1+ (abyte 2416 6)))
     (call music-sfx-tick)
     (aset! 2416 4 0)
     (while (< (abyte 2416 4) 4)
       (when (and (or (not (= (abyte 2416 4) 3))
                      (zero? (abyte 2419 0)))
                  (or (not (= (abyte 2416 4) 3))
                      (zero? (abyte 2448 0))))
         (call music-tick-voice))
       (aset! 2416 4 (1+ (abyte 2416 4))))))

 ;; Apply the volume decay for the current voice.  The packed field is
 ;; decay in the high nibble and the note's starting volume in the low.
 (define (music-decay-voice)
   (aset! 2463 0 (mem-read 9 (+ (abyte 2460 0) 6)))
   (when (> (quotient (abyte 2463 0) 16) 0)
     (if (> (mem-read 9 (+ (abyte 2460 0) 7)) 0)
         (mem-write 9 (+ (abyte 2460 0) 7)
                    (1- (mem-read 9 (+ (abyte 2460 0) 7))))
         (begin
           (when (> (mem-read 9 (+ (abyte 2460 0) 3)) 0)
             (mem-write 9 (+ (abyte 2460 0) 3)
                        (1- (mem-read 9 (+ (abyte 2460 0) 3))))
             (call music-write-current-volume))
           (mem-write 9 (+ (abyte 2460 0) 7)
                      (quotient (abyte 2463 0) 16))))))

 (define (music-tick-voice)
   (aset! 2460 0 (+ 80 (* (abyte 2416 4) 8)))
   (when (not (zero? (band (abyte 2416 2)
                           (cond ((= (abyte 2416 4) 0) 1)
                                 ((= (abyte 2416 4) 1) 2)
                                 ((= (abyte 2416 4) 2) 4)
                                 (else 8)))))
     (if (> (mem-read 9 (+ (abyte 2460 0) 1)) 0)
         (begin
           (mem-write 9 (+ (abyte 2460 0) 1)
                      (1- (mem-read 9 (+ (abyte 2460 0) 1))))
           (call music-decay-voice))
         (begin
           (aset! 2461 0 0)
           (while (and (zero? (mem-read 9 (+ (abyte 2460 0) 1)))
                       (< (abyte 2461 0) 8))
             (aset! 2456 0 (mem-read 9 (abyte 2460 0)))
             (aset! 2457 0 (mem-read 10 (abyte 2456 0)))
             (cond
              ((< (abyte 2457 0) 128)
               (aset! 2458 0 (mem-read 10 (+ (abyte 2456 0) 1)))
               (when (zero? (abyte 2458 0)) (aset! 2458 0 1))
               (mem-write 9 (+ (abyte 2460 0) 1) (abyte 2458 0))
               (mem-write 9 (+ (abyte 2460 0) 2) (abyte 2457 0))
               (mem-write 9 (abyte 2460 0) (+ (abyte 2456 0) 2))
               (aset! 2462 0 (abyte 2457 0))
               (call music-note-on)
               (aset! 2461 0 8))
              ((= (abyte 2457 0) 128)
               (aset! 2458 0 (mem-read 10 (+ (abyte 2456 0) 1)))
               (when (zero? (abyte 2458 0)) (aset! 2458 0 1))
               (mem-write 9 (+ (abyte 2460 0) 1) (abyte 2458 0))
               (mem-write 9 (abyte 2460 0) (+ (abyte 2456 0) 2))
               (call music-silence-current)
               (aset! 2461 0 8))
              ((= (abyte 2457 0) 129)
               (mem-write 9 (+ (abyte 2460 0) 4)
                          (band (mem-read 10 (+ (abyte 2456 0) 1)) 15))
               (mem-write 9 (abyte 2460 0) (+ (abyte 2456 0) 2))
               (aset! 2461 0 (1+ (abyte 2461 0))))
              ((= (abyte 2457 0) 130)
               (aset! 2463 0 (mem-read 9 (+ (abyte 2460 0) 6)))
               (mem-write 9 (+ (abyte 2460 0) 6)
                          (bor (band (abyte 2463 0) 240)
                               (band (mem-read 10 (+ (abyte 2456 0) 1)) 15)))
               (mem-write 9 (abyte 2460 0) (+ (abyte 2456 0) 2))
               (aset! 2461 0 (1+ (abyte 2461 0))))
              ((= (abyte 2457 0) 131)
               (aset! 2463 0 (mem-read 9 (+ (abyte 2460 0) 6)))
               (mem-write 9 (+ (abyte 2460 0) 6)
                          (bor (band (abyte 2463 0) 15)
                               (* 16
                                  (band (mem-read 10 (+ (abyte 2456 0) 1))
                                        15))))
               (mem-write 9 (abyte 2460 0) (+ (abyte 2456 0) 2))
               (aset! 2461 0 (1+ (abyte 2461 0))))
              ((= (abyte 2457 0) 133)
               (mem-write 9 (abyte 2460 0)
                          (mem-read 10 (+ (abyte 2456 0) 1)))
               (aset! 2461 0 (1+ (abyte 2461 0))))
              (else
               (mem-write 9 114
                          (band (mem-read 9 114)
                                (cond ((= (abyte 2416 4) 0) 254)
                                      ((= (abyte 2416 4) 1) 253)
                                      ((= (abyte 2416 4) 2) 251)
                                      (else 247))))
               (call music-silence-current)
               (aset! 2461 0 8))))
           ;; A malformed score must not lock the IRQ in a jump loop.
           (when (zero? (mem-read 9 (+ (abyte 2460 0) 1)))
             (mem-write 9 114
                        (band (mem-read 9 114)
                              (cond ((= (abyte 2416 4) 0) 254)
                                    ((= (abyte 2416 4) 1) 253)
                                    ((= (abyte 2416 4) 2) 251)
                                    (else 247))))
             (call music-silence-current))))))

 ;; Current voice in 2416/4, base in 2460, note in 2462.
 ;; The song macro applies (trans n) when it packs notes, so this routine
 ;; only validates the packed note code and looks up the 15 kHz table.
 ;; The note table is indexed by semitone; octave 3 is the base.
 (define (music-note-on)
   (if (or (>= (abyte 2462 0) 128)
           (>= (band (abyte 2462 0) 15) 12))
       (call music-silence-current)
       (begin
         (aset! 2459 0 (abyte 2368 (band (abyte 2462 0) 15)))
         (aset! 2458 0 (quotient (abyte 2462 0) 16))
         (while (< (abyte 2458 0) 3)
           (if (> (abyte 2459 0) 127)
               (begin (aset! 2459 0 255)
                      (aset! 2458 0 3))
               (begin (aset! 2459 0 (* (abyte 2459 0) 2))
                      (aset! 2458 0 (1+ (abyte 2458 0))))))
         (while (> (abyte 2458 0) 3)
           (aset! 2459 0 (quotient (abyte 2459 0) 2))
           (aset! 2458 0 (1- (abyte 2458 0))))
         (when (zero? (abyte 2459 0)) (aset! 2459 0 1))
         (aset! 2463 0 (mem-read 9 (+ (abyte 2460 0) 6)))
         (mem-write 9 (+ (abyte 2460 0) 3) (band (abyte 2463 0) 15))
         (mem-write 9 (+ (abyte 2460 0) 7) (quotient (abyte 2463 0) 16))
         (cond
          ((= (abyte 2416 4) 1)
           ;; Timer channel: frequency is fixed; only volume/distortion.
           (mem-write 210 3
                      (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                           (mem-read 9 (+ (abyte 2460 0) 3)))))
          ((= (abyte 2416 4) 0)
           (mem-write 210 0 (1- (abyte 2459 0)))
           (mem-write 210 1
                      (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                           (mem-read 9 (+ (abyte 2460 0) 3)))))
          ((= (abyte 2416 4) 2)
           (if (not (zero? (abyte 2419 0)))
               (call music-note-on-wide)
               (begin
                 (mem-write 210 4 (1- (abyte 2459 0)))
                 (mem-write 210 5
                            (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                                 (mem-read 9 (+ (abyte 2460 0) 3)))))))
          (else
           (mem-write 210 6 (1- (abyte 2459 0)))
           (mem-write 210 7
                      (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                           (mem-read 9 (+ (abyte 2460 0) 3)))))))))

 ;; 16-bit divisor for track 2.  The octave-3 table value is shifted
 ;; into a low/high pair, then one is subtracted for AUDF.
 (define (music-note-on-wide)
   (aset! 2459 0 (abyte 2368 (band (abyte 2462 0) 15)))
   (aset! 2458 0 (quotient (abyte 2462 0) 16))
   (aset! 2463 0 0)
   (while (< (abyte 2458 0) 3)
     (aset! 2462 0 (if (>= (abyte 2459 0) 128) 1 0))
     (aset! 2459 0 (* (abyte 2459 0) 2))
     (aset! 2463 0 (bor (* (abyte 2463 0) 2) (abyte 2462 0)))
     (aset! 2458 0 (1+ (abyte 2458 0))))
   (while (> (abyte 2458 0) 3)
     (aset! 2459 0 (bor (quotient (abyte 2459 0) 2)
                        (if (>= (abyte 2463 0) 1) 128 0)))
     (aset! 2463 0 (quotient (abyte 2463 0) 2))
     (aset! 2458 0 (1- (abyte 2458 0))))
   (if (zero? (abyte 2459 0))
       (begin
         (aset! 2459 0 255)
         (aset! 2463 0 (1- (abyte 2463 0))))
       (aset! 2459 0 (1- (abyte 2459 0))))
   (mem-write 210 4 (abyte 2459 0))
   (mem-write 210 6 (abyte 2463 0))
   (mem-write 210 5
              (bor (* 16 (mem-read 9 (+ (abyte 2460 0) 4)))
                   (mem-read 9 (+ (abyte 2460 0) 3))))
   (mem-write 210 7 0))

 ;; Effect overlay on channel 3.  ticks is in sequencer ticks.
 (define (music-sfx! note ticks distortion volume)
   (when (or (not (zero? (abyte 2419 0)))
             (zero? music-installed))
     (return 0))
   (php) (sei)
   (aset! 2448 0 (if (zero? ticks) 1 ticks))
   (aset! 2448 1 note)
   (aset! 2448 2 distortion)
   (aset! 2448 3 volume)
   (aset! 2456 0 note)
   (aset! 2457 0 (band note 15))
   (aset! 2458 0 (quotient note 16))
   (when (and (< (abyte 2457 0) 12) (< (abyte 2458 0) 8))
     (aset! 2459 0 (abyte 2368 (abyte 2457 0)))
     (while (< (abyte 2458 0) 3)
       (if (> (abyte 2459 0) 127)
           (begin (aset! 2459 0 255)
                  (aset! 2458 0 3))
           (begin (aset! 2459 0 (* (abyte 2459 0) 2))
                  (aset! 2458 0 (1+ (abyte 2458 0))))))
     (while (> (abyte 2458 0) 3)
       (aset! 2459 0 (quotient (abyte 2459 0) 2))
       (aset! 2458 0 (1- (abyte 2458 0))))
     (when (zero? (abyte 2459 0)) (aset! 2459 0 1))
     (when (> (abyte 2459 0) 255) (aset! 2459 0 255))
     (mem-write 210 6 (1- (abyte 2459 0)))
     (mem-write 210 7 (bor (* 16 (band distortion 15))
                           (band volume 15))))
   (plp)
   (return 0))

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
   (if (= s 37) (return 77))       ; M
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
