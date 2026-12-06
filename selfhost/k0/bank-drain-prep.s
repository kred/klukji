.setcpu "6502"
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
    lda $B408
    sta $B401
    ldx #0
qloadloop:
    lda $5000,x
    sta $7000,x
    lda $5100,x
    sta $7200,x
    lda $5200,x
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
