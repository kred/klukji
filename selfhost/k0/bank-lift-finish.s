.setcpu "6502"
; Restore the current form after a queued hidden defun was compiled.
.segment "CODE"
.org $BF00
    lda $B40D
    bne go1
    rts
go1:
    ldx #0
restloop:
    lda $0C00,x
    sta $7000,x
    lda $0D00,x
    sta $7200,x
    lda $0E00,x
    sta $7400,x
    inx
    txa
    cmp $B409
    bne restloop
    lda $B409
    sta $B401
    lda $B40A
    sta $B402
    lda $B40B
    sta $B403
    lda #0
    sta $B40D
    rts
