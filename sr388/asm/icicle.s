; An icicle that shakes when Samus is below, falls, shatters and grows back.
index   = $0E54
e_x     = $0F7A
e_y     = $0F7E
e_yr    = $0F84
e_props = $0F86
e_instr = $0F92
e_timer = $0F94
state   = $0FA8
count   = $0FAA
home_y  = $0FAC
speed   = $0FAE
e_loop  = $0F90

.a16
.i16
.segment "BANKA3"
.export icicle_init, icicle_main
.macro show list
        lda #.loword(list)
        sta e_instr,x
        lda #1
        sta e_timer,x
        stz e_loop,x
.endmacro

icicle_init:
        ldx index
        lda e_y,x
        sta home_y,x
        stz state,x
        show whole
        rtl

icicle_main:
        ldx index
        lda state,x
        asl a
        tay
        lda table,y
        sta $12
        jmp ($0012)
table:  .word .loword(waiting), .loword(shaking), .loword(falling), .loword(broken)

waiting:
        lda $0AFA
        cmp e_y,x
        bcc @no
        lda $0AF6
        sec
        sbc e_x,x
        bpl :+
        eor #$FFFF
        inc a
:       cmp #26
        bcs @no
        inc state,x
        lda #28
        sta count,x
@no:    rtl

shaking:
        lda count,x
        dec a
        sta count,x
        beq @go
        bit #1
        bne @end
        bit #2
        beq :+
        inc e_x,x
        rtl
:       dec e_x,x
@end:   rtl
@go:    inc state,x
        stz speed,x
        rtl

falling:
        lda speed,x
        clc
        adc #$0038
        cmp #$0580
        bcc :+
        lda #$0580
:       sta speed,x
        stz $12
        stz $14
        sep #$20
        sta $13                 ; fraction
        xba
        sta $14                 ; whole pixels
        rep #$20
        jsl $A0C786
        bcc @end
        ldx index
        inc state,x
        lda #150
        sta count,x
        lda e_props,x
        ora #$0400              ; no contact any more
        sta e_props,x
        show shatter
        lda #$000A
        jsl $8090CB
@end:   rtl

broken:
        dec count,x
        bne :+
        stz state,x
        lda home_y,x
        sta e_y,x
        lda e_props,x
        and #$FBFF
        sta e_props,x
        show grow
:       rtl

whole:  .word $0001, .loword(map_whole), $812F
grow:   .word $0008, .loword(map_g1), $0008, .loword(map_g2), $0001, .loword(map_whole), $812F
shatter:
        .word $0004, .loword(map_s1), $0004, .loword(map_s2), $0005, .loword(map_s3), $0005, .loword(map_s4)
        .word $0001, .loword(map_none), $812F

.macro  small xo, yo, tile
        .word (xo) & $1FF
        .byte (yo) & $FF
        .word $2100 | (tile)
.endmacro
.macro  big xo, yo, tile
        .word $8000 | ((xo) & $1FF)
        .byte (yo) & $FF
        .word $2100 | (tile)
.endmacro
map_none:  .word 0
map_whole: .word 2
        big -8, -16, $00
        big -8, 0, $02
map_g1: .word 1
        small -4, -16, $04
map_g2: .word 1
        big -8, -16, $02
map_s1: .word 5
        big -8, -6, $02
        small -10, 6, $05
        small 3, 5, $06
        small -4, 8, $07
        small 0, 0, $14
map_s2: .word 6
        small -14, 0, $05
        small 7, -2, $06
        small -7, -6, $07
        small 1, -9, $14
        small -10, 8, $15
        small 4, 8, $16
map_s3: .word 6
        small -19, -3, $05
        small 12, -5, $06
        small -9, -11, $15
        small 3, -13, $16
        small -13, 7, $15
        small 8, 7, $16
map_s4: .word 4
        small -23, 2, $15
        small 16, 1, $16
        small -11, -8, $16
        small 5, -9, $15
