; The Listener (pictures: listener.py). Blind: it goes where it last heard something. Loud are shots where they strike,
; and close by where they are fired, landing on the feet, and running. Walking, standing and rolling are silent.
; It only gives way to a stone from the ceiling: whoever makes a noise under one leads it there, and while it lies stunned
; it can be hurt. The three enemies after it in the room's list are the stones. Fallen rock shuts the way in until it is beaten.
index   = $0E54
e_x     = $0F7A
e_xs    = $0F7C
e_y     = $0F7E
e_props = $0F86
e_health = $0F8C
e_loop  = $0F90
e_instr = $0F92
e_timer = $0F94
state   = $0FA8
count   = $0FAA
goal    = $0FAC                 ; where it is going
speed   = $0FAE                 ; in 1/256 pixels
face    = $0FB0                 ; 0 looks right, 2 left
quiet   = $0FB2                 ; frames without a noise
under   = $0FB4                 ; the stone over its goal, 0 none, else the offset of its enemy
airborne = $0FB6                ; Samus was in the air

s_x     = $0AF6
s_y     = $0AFA
beaten  = $7ED87E               ; bit 1
heard   = $7FFEA0               ; a noise reported by something that was hit, 0 none

LIFE    = 10000                 ; the game must not see its health run out: it is beaten below this
HALF    = 10400                 ; from here on it is faster
FLOOR   = 208
LEFT_END = 184
RIGHT_END = 408
HANG_Y  = 62                    ; of the stones
NEXT    = $40

.a16
.i16
.segment "BANKAF"
.export listen_init, listen_main, listen_shot, listen_touch, stone_init, stone_main, stone_shot, af_common

; the short routines and instructions that every bank with enemies has at $8000, copied by build.py
af_common: .res $50
i_goto: lda a:$0000,y           ; $80ED
        tay
        rtl
i_stay: dey                     ; $812F
        dey
        tya
        sta e_instr,x
        pla
        pea $C2AE
        rtl

.macro show list                ; two lists: looking right and left
        lda #.loword(list)
        jsr begin
.endmacro
begin:  clc
        adc face,x
        tay
        lda a:$0000,y
begin1: cmp e_loop,x            ; goes on if it is shown already
        beq :+
        sta e_loop,x
        sta e_instr,x
        lda #1
        sta e_timer,x
:       rts

listen_init:
        ldx index
        stz state,x
        stz quiet,x
        stz airborne,x
        stz e_loop,x
        lda #2
        sta face,x
        lda #0
        sta heard
        show l_down
        lda beaten
        bit #2
        beq :+
        lda #10
        sta state,x
        jsr vanish
:       rtl

vanish: lda e_props,x
        ora #$0500
        sta e_props,x
        rts

listen_main:
        ldx index
        lda state,x
        cmp #9
        bcs @go
        lda e_health,x
        cmp #LIFE
        bcs @go
        lda e_props,x           ; beaten
        ora #$0400
        sta e_props,x
        lda #9
        sta state,x
        lda #170
        sta count,x
        lda #$002E
        jsl $8090CB
        ldx index
@go:    lda state,x
        asl a
        tax
        jmp (.loword(table),x)
table:  .word .loword(asleep), .loword(waking), .loword(listening), .loword(alarmed), .loword(running), .loword(rearing)
        .word .loword(stunned), .loword(biting), .loword(prowling), .loword(dying), .loword(gone), .loword(empty)

asleep: ldx index
        lda s_x
        cmp #152                ; clear of the passage
        bcc empty
        inc state,x
        lda #100
        sta count,x
        jsl shut_way | $820000
        lda #$0008
        jsl $80914D
        ldx index
empty:  rtl

waking: ldx index
        lda count,x
        cmp #70
        bne :+
        show l_listen
        lda #$002D              ; a roar
        jsl $8090CB
        ldx index
        lda #5
        jsl $808FC1
        ldx index
:       dec count,x
        bne :+
        jmp listen
:       rtl

listen: lda #2
        sta state,x
        stz quiet,x
        show l_listen
        rtl

listening:
        ldx index
        jsr hear
        bcs startle
        inc quiet,x
        lda quiet,x
        cmp #150
        bcc @end
        lda #8                  ; nothing: it goes and looks, towards the farther wall
        sta state,x
        lda #110
        sta count,x
        stz face,x
        lda e_x,x
        cmp #(LEFT_END + RIGHT_END) / 2
        bcc :+
        lda #2
        sta face,x
:       show l_walk
@end:   rtl

; A: where the noise was
startle:
        jsr stone_near
        lda goal,x
        cmp #LEFT_END
        bcs :+
        lda #LEFT_END
:       cmp #RIGHT_END
        bcc :+
        lda #RIGHT_END
:       sta goal,x
        stz face,x
        cmp e_x,x
        bcs :+
        lda #2
        sta face,x
:       lda #3
        sta state,x
        lda #26
        jsr hurry
        sta count,x
        show l_stand
        lda #$0073
        jsl $8090CB
        rtl

; A frames, fewer when it is hurt
hurry:  pha
        lda e_health,x
        cmp #HALF
        pla
        bcs :+
        lsr a
        adc #3
:       rts

; Is there a stone over the noise at A? Then that is where it goes.
stone_near:
        sta goal,x
        stz under,x
        txy
        lda #3
        sta $18
@next:  tya
        clc
        adc #NEXT
        tay
        lda a:state,y
        bne @no
        lda a:e_x,y
        sec
        sbc goal,x
        bpl :+
        eor #$FFFF
        inc a
:       cmp #44
        bcs @no
        lda a:e_x,y
        sta goal,x
        tya
        sta under,x
        rts
@no:    dec $18
        bne @next
        rts

alarmed:
        ldx index
        dec count,x
        bne :+
        lda #4
        sta state,x
        stz speed,x
        show l_run
:       rtl

running:
        ldx index
        lda speed,x
        clc
        adc #$0020
        cmp #$0340
        bcc :+
        lda #$0340
:       sta speed,x
        jsr step
        lda clock
        and #$000F
        bne :+
        lda #$0021              ; its feet
        jsl $8090CB
        ldx index
:       lda face,x              ; there?
        bne @left
        lda e_x,x
        cmp goal,x
        bcs @there
        rtl
@left:  lda goal,x
        cmp e_x,x
        bcs @there
        rtl
@there: lda under,x
        beq @bite
        lda goal,x
        sta e_x,x
        lda #5
        sta state,x
        lda #30
        sta count,x
        show l_rear
        rtl
@bite:  lda #7
        sta state,x
        lda #34
        jsr hurry
        sta count,x
        show l_rear
        rtl
clock   = $05B6

; move by speed the way it looks
step:   lda speed,x
        and #$00FF
        xba
        sta $12
        lda speed,x
        xba
        and #$00FF
        sta $14
        lda face,x
        bne :+
        lda e_xs,x
        clc
        adc $12
        sta e_xs,x
        lda e_x,x
        adc $14
        sta e_x,x
        rts
:       lda e_xs,x
        sec
        sbc $12
        sta e_xs,x
        lda e_x,x
        sbc $14
        sta e_x,x
        rts

; it throws itself against the wall, and the stone comes down (stone_main stuns it)
rearing:
        ldx index
        dec count,x
        beq @wait
        lda count,x
        cmp #14
        bne @end
        ldy under,x
        lda #1
        sta a:state,y
        lda #0
        sta a:speed,y
        lda #$000A              ; the ground shakes
        sta $183E
        lda #$0010
        sta $1840
        lda #$0025
        jsl $8090CB
@end:   rtl
@wait:  inc count,x             ; until it is hit
        rtl

stunned:
        ldx index
        lda count,x
        and #$0007
        bne :+
        lda e_props,x
:       dec count,x
        bne :+
        lda #0
        sta heard
        lda #$002D
        jsl $8090CB
        ldx index
        jmp listen
:       rtl

biting: ldx index
        dec count,x
        bne :+
        jmp listen
:       rtl

prowling:
        ldx index
        jsr hear
        bcc :+
        jmp startle
:       lda #$00A0
        jsr hurry_on
        sta speed,x
        jsr step
        lda e_x,x
        cmp #LEFT_END
        bcc @end
        cmp #RIGHT_END
        bcs @end
        dec count,x
        beq @end
        rtl
@end:   jmp listen
hurry_on:
        pha
        lda e_health,x
        cmp #HALF
        pla
        bcs :+
        adc #$0060
:       rts

dying:  ldx index
        show l_down
        dec count,x
        beq @last
        lda count,x
        and #$0007
        bne @end
        jsl $808111
        and #$003F
        sec
        sbc #32
        clc
        adc e_x,x
        sta $12
        lda $05E5
        xba
        and #$001F
        sec
        sbc #12
        clc
        adc e_y,x
        sta $14
        lda #$0003
        jsr explode
        lda #$0025
        jsl $8090CB
@end:   rtl
@last:  lda #11
        sta state,x
        jsr vanish
        lda beaten
        ora #2
        sta beaten
        ldy #8                  ; what it leaves behind
@drop:  phy
        ldx index
        lda drop_x,y
        clc
        adc e_x,x
        sta $12
        lda e_y,x
        sta $14
        lda #$0015
        jsr explode
        ply
        phy
        ldx index
        lda drop_x,y
        clc
        adc e_x,x
        sta $12
        lda e_y,x
        sta $14
        lda $0F78,x
        jsl $A0920E
        ply
        dey
        dey
        bpl @drop
        jsl open_way | $820000
        jsl leave_bombs | $820000
        lda #3
        jsl $808FC1
        rtl
drop_x: .word $FFD8, $FFEC, 0, 20, 40

gone:   ldx index               ; it was beaten earlier: the bombs, if they still lie here
        lda #11
        sta state,x
        jsl leave_bombs | $820000
        lda #3
        jsl $808FC1
        rtl

; A = kind, at $12, $14
explode:
        sta $16
        stz $18
        jsl $B4BC26
        ldx index
        rts

; ---- its ears. Carry set: a noise, at A
hear:   lda heard
        beq :+
        pha
        lda #0
        sta heard
        pla
        sec
        rts
:       ldy #8                  ; shots
@shot:  lda $0C18,y
        beq @next
        and #$0F00
        cmp #$0700
        bcs @burst
        lda $0B64,y             ; just fired: still at her side
        sec
        sbc s_x
        clc
        adc #28
        cmp #56
        bcs @next
        lda s_x                 ; a shot that leaves her arm is only heard close by; where it strikes, anywhere
        sec
        sbc e_x,x
        clc
        adc #100
        cmp #200
        bcs @next
        lda s_x
        sec
        rts
@burst: lda $0B64,y
        sec
        rts
@next:  dey
        dey
        bpl @shot
        lda $0B00               ; a ball makes no noise
        cmp #8
        bcc @soft
        lda $0B36               ; 2: falling
        cmp #2
        beq @fall
        lda airborne,x
        beq :+
        stz airborne,x
        lda s_x                 ; landed
        sec
        rts
:       lda $0B42               ; the extra speed of running
        beq @none
        lda s_x
        sec
        rts
@fall:  lda $0B2E               ; a small step down is not heard
        cmp #2
        bcc @none
        sta airborne,x
@none:  clc
        rts
@soft:  stz airborne,x
        clc
        rts

listen_touch:
        ldx index
        lda state,x
        cmp #6
        bne :+
        rtl                     ; stunned it is harmless
:       jmp af_common + $23
listen_shot:
        ldx index
        lda state,x
        cmp #6
        bne :+
        jmp af_common + $2D     ; it lies open
:       lda s_x                 ; its plates hold, and it heard that
        sta heard
        lda #$0057
        jsl $8090CB
        rtl

; ---- a stone. State: 0 hanging, 1 falling, 2 broken, 3 a new one works loose
stone_init:
        ldx index
        stz state,x
        stz e_loop,x
        lda #.loword(whole)
        jsr begin1
        rtl

stone_shot:
        ldx index
        lda e_x,x
        sta heard
        rtl

stone_main:
        ldx index
        lda state,x
        beq @end
        dec a
        beq @fall
        dec a
        beq @broken
        dec count,x             ; it grows out of the ceiling
        bne @end
        stz state,x
        lda #.loword(whole)
        jsr begin1
@end:   rtl
@broken:
        dec count,x
        bne @end
        inc state,x
        lda #HANG_Y
        sta e_y,x
        lda e_props,x
        and #$FAFF
        sta e_props,x
        lda #50
        sta count,x
        lda #.loword(small)
        jsr begin1
        rtl
@fall:  lda speed,x
        clc
        adc #$0040
        sta speed,x
        xba
        and #$00FF
        clc
        adc e_y,x
        sta e_y,x
        cmp #146
        bcc @end
        inc state,x
        lda #360
        sta count,x
        lda e_x,x
        sta $12
        lda e_y,x
        sta $14
        lda #$0011
        jsr explode
        lda e_x,x
        clc
        adc #14
        sta $12
        lda e_y,x
        sta $14
        lda #$0015
        jsr explode
        jsr vanish
        lda #$0024
        jsl $8090CB
        ldy #0                  ; the one below it: the first enemy of the room
        lda a:state,y
        cmp #5
        bne @out
        lda #6
        sta a:state,y
        lda #190
        sta a:count,y
        tyx
        show l_down
@out:   rtl

.macro both name
name:   .word .loword(.ident(.concat(.string(name), "r"))), .loword(.ident(.concat(.string(name), "l")))
.endmacro
both l_stand
both l_listen
both l_walk
both l_run
both l_rear
both l_down
l_standr: .word $0040, .loword(m_stand_r), .loword(i_stay)
l_standl: .word $0040, .loword(m_stand_l), .loword(i_stay)
l_listenr: .word $002C, .loword(m_listen_r), $000C, .loword(m_stand_r), .loword(i_goto), .loword(l_listenr)
l_listenl: .word $002C, .loword(m_listen_l), $000C, .loword(m_stand_l), .loword(i_goto), .loword(l_listenl)
l_walkr: .word $000B, .loword(m_walk1_r), $0009, .loword(m_stand_r), $000B, .loword(m_walk2_r), $0009, .loword(m_stand_r), .loword(i_goto), .loword(l_walkr)
l_walkl: .word $000B, .loword(m_walk1_l), $0009, .loword(m_stand_l), $000B, .loword(m_walk2_l), $0009, .loword(m_stand_l), .loword(i_goto), .loword(l_walkl)
l_runr: .word $0005, .loword(m_run1_r), $0004, .loword(m_run2_r), $0005, .loword(m_run3_r), $0004, .loword(m_run2_r), .loword(i_goto), .loword(l_runr)
l_runl: .word $0005, .loword(m_run1_l), $0004, .loword(m_run2_l), $0005, .loword(m_run3_l), $0004, .loword(m_run2_l), .loword(i_goto), .loword(l_runl)
l_rearr: .word $0040, .loword(m_rear_r), .loword(i_stay)
l_rearl: .word $0040, .loword(m_rear_l), .loword(i_stay)
l_downr: .word $0040, .loword(m_down_r), .loword(i_stay)
l_downl: .word $0040, .loword(m_down_l), .loword(i_stay)
whole:  .word $0040, .loword(m_stone0), .loword(i_stay)
small:  .word $0040, .loword(m_stone1), .loword(i_stay)

.include "listener.inc"

; what spawns objects of the room has to be in a bank below $C0 that shows them its own bytes
.segment "BANK82"
shut_way:
        jsl $8483D7
        .byte 6, 6
        .word ROCKS_SHUT
        rtl
open_way:
        jsl $8483D7
        .byte 6, 6
        .word ROCKS_OPEN
        rtl
leave_bombs:
        lda $09A4               ; not twice
        and #$1000
        bne :+
        jsl $8483D7
        .byte 16, 12
        .word $EEE7
:       rtl
