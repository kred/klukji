.setcpu "6502"
.segment "CODE"
.org $BB80
    lda $B40D
    bne go2
    rts
go2:
    ldx #0
restloop:
    lda $5A00,x
    sta $7000,x
    lda $5B00,x
    sta $7200,x
    lda $5C00,x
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
    sta $B406
    sta $B40D
    lda #1
    sta $B407
    rts
