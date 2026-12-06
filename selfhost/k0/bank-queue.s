.setcpu "6502"
; Bank-2 pending-form module at $4000.
; It first relocates the bank-0 drain service to $BB00/$BB80, then
; arms the pending flag when it sees the probe form (token 2 == 2305).
.segment "CODE"
.org $4000
    ldx #0
copyprep:
    lda drain_prep,x
    sta $BB00,x
    inx
    cpx #98
    bne copyprep
    ldx #0
copyfin:
    lda drain_fin,x
    sta $BB80,x
    inx
    cpx #65
    bne copyfin
    lda $B401
    cmp #5
    bne done
    lda $B702
    cmp #1
    bne done
    lda $B802
    cmp #9
    bne done
    lda #1
    sta $B405
    sta $B406
done:
    rts
; drain_prep/drain_fin below are byte-identical to
; bank-drain-prep.bin and bank-drain-finish.bin.
drain_prep:
    .byte $AD,$06,$B4,$D0,$01,$60,$AD,$01,$B4,$8D,$09,$B4,$AD,$02,$B4,$8D
    .byte $0A,$B4,$AD,$03,$B4,$8D,$0B,$B4,$A2,$00,$BD,$00,$70,$9D,$00,$5A
    .byte $BD,$00,$72,$9D,$00,$5B,$BD,$00,$74,$9D,$00,$5C,$E8,$8A,$CD,$09
    .byte $B4,$D0,$E7,$AD,$08,$B4,$8D,$01,$B4,$A2,$00,$BD,$00,$50,$9D,$00
    .byte $70,$BD,$00,$51,$9D,$00,$72,$BD,$00,$52,$9D,$00,$74,$E8,$8A,$CD
    .byte $08,$B4,$D0,$E7,$A9,$00,$8D,$02,$B4,$8D,$03,$B4,$A9,$01,$8D,$0D
    .byte $B4,$60
drain_fin:
    .byte $AD,$0D,$B4,$D0,$01,$60,$A2,$00,$BD,$00,$5A,$9D,$00,$70,$BD,$00
    .byte $5B,$9D,$00,$72,$BD,$00,$5C,$9D,$00,$74,$E8,$8A,$CD,$09,$B4,$D0
    .byte $E7,$AD,$09,$B4,$8D,$01,$B4,$AD,$0A,$B4,$8D,$02,$B4,$AD,$0B,$B4
    .byte $8D,$03,$B4,$A9,$00,$8D,$06,$B4,$8D,$0D,$B4,$A9,$01,$8D,$07,$B4
    .byte $60
