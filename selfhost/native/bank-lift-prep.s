.setcpu "6502"
; Bank-0 pending-form prep for the bank-2 lifter.
; Saves the current form, asks the bank-2 module (mode 1) to copy the
; next queued hidden defun to $BC00/$BD00/$BE00, then loads it as the
; current token form.
.segment "CODE"
.org $BB00
    lda $B406
    bne go1
    rts
go1:
    lda $B401
    sta $B409
    lda $B402
    sta $B40A
    lda $B403
    sta $B40B
    ldx #0
saveloop:
    lda $7000,x
    sta $0C00,x
    lda $7200,x
    sta $0D00,x
    lda $7400,x
    sta $0E00,x
    inx
    txa
    cmp $B409
    bne saveloop
    lda #1
    sta $B436
    jsr $B980
    lda #0
    sta $B436
    lda $B408
    bne load
    lda $B409
    sta $B401
    lda $B40A
    sta $B402
    lda $B40B
    sta $B403
    lda #0
    sta $B40D
    rts
load:
    sta $B401
    ldx #0
qloadloop:
    lda $BC00,x
    sta $7000,x
    lda $BD00,x
    sta $7200,x
    lda $BE00,x
    sta $7400,x
    inx
    txa
    cmp $B408
    bne qloadloop
    lda #0
    sta $B402
    sta $B403
    lda #1
    sta $B40D
    rts
