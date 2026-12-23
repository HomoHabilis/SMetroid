; A plant on a wall that spits fire. The enemy after it in the room's list is its fireball.
; Parameter 1: 0 looks right, 1 looks left. Parameter 2: frames before the first shot.
index   = $0E54
e_id    = $0F78
e_x     = $0F7A
e_y     = $0F7E
e_props = $0F86
e_instr = $0F92
e_timer = $0F94
state   = $0FA8
count   = $0FAA
left    = $0FB4
delay   = $0FB6
e_loop  = $0F90
BALL    = $40                   ; the next enemy's data

.a16
.i16
.segment "BANKA3"
.export plant_init, plant_main, fire_init, fire_main

.macro show list
        lda #.loword(list)
        sta e_instr,x
        lda #1
        sta e_timer,x
        stz e_loop,x
.endmacro
.macro turn right_list, left_list
        lda left,x
        cmp #1
        lda #.loword(right_list)
        bcc *+5
        lda #.loword(left_list)
        sta e_instr,x
        lda #1
        sta e_timer,x
        stz e_loop,x
.endmacro

plant_init:
        ldx index
        lda delay,x
        clc
        adc #40
        sta count,x
        turn shut_r, shut_l
        rtl

plant_main:
        ldx index
        dec count,x
        beq @fire
        lda count,x
        cmp #36
        bne @end
        turn open_r, open_l
@end:   rtl
@fire:  lda #250               ; longer than a fireball lives
        sta count,x
        lda $0AF6               ; only with Samus around
        sec
        sbc e_x,x
        bpl :+
        eor #$FFFF
        inc a
:       cmp #232
        bcs @quiet
        lda state+BALL,x
        bne @quiet
        turn spit_r, spit_l
        lda #1
        sta state+BALL,x
        lda left,x
        sta left+BALL,x
        bne :+
        lda e_x,x
        clc
        adc #20
        bra :++
:       lda e_x,x
        sec
        sbc #20
:       sta e_x+BALL,x
        lda e_y,x
        sta e_y+BALL,x
        rtl
@quiet: turn shut_r, shut_l
        rtl

fire_init:
        ldx index
        stz state,x
        show hidden
        rtl

fire_main:
        ldx index
        lda state,x
        beq @idle
        cmp #1
        beq @start
        cmp #2
        beq @fly
        dec count,x             ; burning out
        bne @idle
        stz state,x
        show hidden
@idle:  rtl
@start: inc state,x
        lda #200
        sta count,x
        lda e_props,x
        and #$FAFF              ; seen and felt
        sta e_props,x
        turn flame_r, flame_l
        lda #$0024
        jsl $8090CB
        rtl
@fly:   dec count,x
        beq @burst
        lda left,x
        bne :+
        lda #$8000              ; 1.5 pixels a frame
        sta $12
        lda #$0001
        bra :++
:       lda #$8000
        sta $12
        lda #$FFFE
:       sta $14
        jsl $A0C6AB
        bcc @idle
@burst: ldx index
        lda #3
        sta state,x
        lda #16
        sta count,x
        lda e_props,x
        ora #$0400
        sta e_props,x
        show burst
        rtl

spit_r: .word $000A, .loword(m_plant4r), $0008, .loword(m_plant3r), $0006, .loword(m_plant2r)          ; and on with the next list
shut_r: .word $001C, .loword(m_plant0r), $0012, .loword(m_plant1r), $80ED, .loword(shut_r)
open_r: .word $0004, .loword(m_plant1r), $000C, .loword(m_plant2r), $0014, .loword(m_plant3r), $812F
spit_l: .word $000A, .loword(m_plant4l), $0008, .loword(m_plant3l), $0006, .loword(m_plant2l)          ; and on with the next list
shut_l: .word $001C, .loword(m_plant0l), $0012, .loword(m_plant1l), $80ED, .loword(shut_l)
open_l: .word $0004, .loword(m_plant1l), $000C, .loword(m_plant2l), $0014, .loword(m_plant3l), $812F
hidden: .word $0010, .loword(m_none), $812F
flame_r: .word $0004, .loword(m_f0r), $0004, .loword(m_f1r), $80ED, .loword(flame_r)
flame_l: .word $0004, .loword(m_f0l), $0004, .loword(m_f1l), $80ED, .loword(flame_l)
burst:  .word $0004, .loword(m_b0), $0005, .loword(m_b1), $0005, .loword(m_b2), $0001, .loword(m_none), $812F

.macro  big xo, yo, tile, flip
        .word $8000 | ((xo) & $1FF)
        .byte (yo) & $FF
        .word $2100 | (tile) | (flip)
.endmacro
m_none: .word 0
.include "plant.inc"
m_f0r:  .word 2                 ; the fireball's own tiles: 32x16 flames, bursts
        big -16, -8, $00, 0
        big 0, -8, $02, 0
m_f1r:  .word 2
        big -16, -8, $04, 0
        big 0, -8, $06, 0
m_f0l:  .word 2
        big 0, -8, $00, $4000
        big -16, -8, $02, $4000
m_f1l:  .word 2
        big 0, -8, $04, $4000
        big -16, -8, $06, $4000
m_b0:   .word 1
        big -8, -8, $08, 0
m_b1:   .word 1
        big -8, -8, $0A, 0
m_b2:   .word 1
        big -8, -8, $0C, 0
