; The one-eyed flyer. It hovers over Samus, throws balls of energy, and swoops down to grab her; she shakes
; herself free by pressing buttons. The three enemies after it in the room's list are its energy balls, the
; fourth is the hatch that shuts her in. Once beaten it stays away.
index   = $0E54
e_x     = $0F7A
e_xs    = $0F7C
e_y     = $0F7E
e_ys    = $0F80
e_props = $0F86
e_health = $0F8C
e_loop  = $0F90
e_instr = $0F92
e_timer = $0F94
state   = $0FA8
count   = $0FAA
vx      = $0FAC                 ; in 1/256 pixels
vy      = $0FAE
turn    = $0FB0                 ; which attack is next
effort  = $0FB2                 ; how much she has struggled
NEXT    = $40
HATCH   = $100

s_x     = $0AF6
s_y     = $0AFA
clock   = $05B6
light   = $7FFE30               ; step of the alarm light now in the palette
beaten  = $7ED87E               ; bit 0, saved with the game's list of taken items

LIFE    = 10000                 ; the game must not see its health run out: it is beaten below this
PITCH   = 34                    ; Samus hangs this far below it

.a16
.i16
.segment "BANKB3"
.export watch_init, watch_main, watch_touch, orb_init, orb_main, orb_shot, hatch_init, hatch_main

.macro show list
        lda #.loword(list)
        sta e_instr,x
        lda #1
        sta e_timer,x
        stz e_loop,x
.endmacro

watch_init:
        ldx index
        lda #$FFFF
        sta light
        stz state,x
        stz turn,x
        stz vx,x
        stz vy,x
        show open
        lda beaten
        bit #1
        beq :+
        lda #6
        sta state,x
        jsr vanish
        lda #3                  ; quiet music
        jsl $808FC1
:       rtl

vanish: lda e_props,x
        ora #$0500
        sta e_props,x
        rts

watch_main:
        ldx index
        jsr alarm
        lda state,x
        cmp #5
        bcs @go
        lda e_health,x
        cmp #LIFE
        bcs @go
        lda state,x             ; beaten
        cmp #4
        bne :+
        jsr let_go
:       ldx index
        lda e_props,x
        ora #$0400
        sta e_props,x
        lda #5
        sta state,x
        lda #150
        sta count,x
        show open
@go:    lda state,x
        asl a
        tay
        lda table,y
        sta $12
        jmp ($0012)
table:  .word .loword(asleep), .loword(hover), .loword(throw), .loword(swoop), .loword(lift), .loword(dying), .loword(gone)

asleep: lda s_x
        cmp #76
        bcc gone
        lda #1
        sta state,x
        sta state+HATCH,x       ; shut the hatch
        lda #110
        sta count,x
gone:   rtl

; ---- over her head, a little up and down
hover:  lda s_x
        sta $12
        lda count,x
        and #$0020
        lsr a
        clc
        adc #66
        sta $14
        lda #$0180
        sta $16
        jsr steer
        jsr fly
        dec count,x
        bne @end
        lda #72
        sta count,x
        lda turn,x
        eor #1
        sta turn,x
        beq :+
        lda #2
        sta state,x
        rtl
:       lda #3
        sta state,x
        lda #80
        sta count,x
        stz vx,x
        lda #$FFC0              ; draws back first
        sta vy,x
        lda #$0059
        jsl $8090CB
@end:   rtl

rest:   lda #1
        sta state,x
        lda e_health,x          ; quicker when it is hurt
        cmp #LIFE + 500
        lda #70
        bcc :+
        lda #110
:       sta count,x
        rtl

; ---- three balls of energy
throw:  lda e_x,x
        sta $12
        lda #72
        sta $14
        lda #$0080
        sta $16
        jsr steer
        jsr fly
        dec count,x
        beq rest
        lda count,x
        cmp #56
        beq @one
        cmp #36
        beq @two
        cmp #16
        bne @end
        ldy #3*NEXT
        bra @shoot
@one:   ldy #1*NEXT
        bra @shoot
@two:   ldy #2*NEXT
@shoot: tya
        clc
        adc index
        tay
        lda state,y
        bne @end
        lda e_x,x
        sta e_x,y
        lda e_y,x
        sta e_y,y
        lda #1
        sta state,y
@end:   rtl

; ---- down on her
swoop:  dec count,x
        beq rest
        lda count,x
        cmp #56
        bcs @fly
        bne :+
:       cmp #55
        bne @fly
        lda s_y
        sec
        sbc #PITCH - 8
        sta $14
        lda s_x
        sta $12
        jsr aim                 ; two pixels a frame ...
        lda vx,x                ; ... and half as much again
        jsr half_more
        sta vx,x
        lda vy,x
        jsr half_more
        sta vy,x
@fly:   lda e_y,x
        cmp #164
        bcc :+
        stz vy,x
:       jsr fly
        rtl

half_more:
        sta $12
        cmp #$8000
        ror a
        clc
        adc $12
        rts

; She touches it
watch_touch:
        ldx index
        lda state,x
        cmp #3
        bne @plain
        lda count,x
        cmp #55
        bcs @plain
        lda $18A8
        bne @end
        lda #4
        sta state,x
        stz count,x
        stz effort,x
        lda s_y                 ; down to where she stands
        sec
        sbc #PITCH
        sta e_y,x
        stz vy,x
        show closed
        lda #$000E
        jsl $8090CB
        jsr hold
        rtl
@plain: cmp #4
        bcs @end
        jsl $A0A477
@end:   rtl

; ---- up with her in its claws
lift:   lda #104
        sta $12
        lda #70
        sta $14
        lda #$0100
        sta $16
        jsr steer
        jsr fly
        jsr hold
        ldx index
        inc count,x
        lda count,x
        and #$0007
        bne :+
        inc $0A50               ; it squeezes
:       lda $8F
        beq :+
        inc effort,x
:       lda e_x,x               ; not where she would end up in a block
        cmp #90
        bcc @end
        cmp #116
        bcs @end
        lda e_y,x
        cmp #96
        bcs @end
        lda count,x
        cmp #200
        bcs @free
        lda effort,x
        cmp #8
        bcc @end
@free:  jsr let_go
        ldx index
        show open
        jmp rest
@end:   rtl

hold:   ldx index
        lda e_x,x
        sta s_x
        sta $0B10
        lda e_y,x
        clc
        adc #PITCH
        sta s_y
        sta $0B14
        lda #$E90E              ; she can neither move nor shoot
        sta $0A58
        sta $0A60
        stz $0A52
        stz $18AA
        stz $18A8
        lda #$0053
        bra pose

let_go: lda #$A337
        sta $0A58
        lda #$E913
        sta $0A60
        stz $0B2C
        stz $0B2E
        stz $0B42
        stz $0B44
        stz $0B46
        stz $0B48
        lda #2
        sta $0B36
        lda #90
        sta $18A8
        lda #$0029              ; falling
; A = a pose facing right; the one after it faces left
pose:   sta $12
        lda $0A1E
        and #$0004
        lsr a
        lsr a
        clc
        adc $12
        cmp $0A1C
        beq :+
        sta $0A1C
        phb
        pea $9090
        plb
        plb
        jsl $91F433
        jsl $91FB08
        plb
:       rts

; ---- the end
dying:  dec count,x
        beq @last
        lda #$0030
        sta vy,x
        lda clock
        and #$0008
        beq :+
        lda #$0100
        bra :++
:       lda #$FF00
:       sta vx,x
        jsr fly
        lda count,x
        and #$0007
        bne @end
        jsl $808111             ; a random number
        and #$003F
        sec
        sbc #32
        clc
        adc e_x,x
        sta $12
        lda $05E6
        and #$001F
        sec
        sbc #20
        clc
        adc e_y,x
        sta $14
        lda #$0003
        jsr explode
        lda #$0025
        jsl $8090CB
@end:   rtl
@last:  lda #6
        sta state,x
        jsr vanish
        lda beaten
        ora #1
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
        ldx index
        ply                     ; within reach, wherever it was
        phy
        lda drop_x,y
        clc
        adc #132
        sta $12
        lda #144
        sta $14
        lda $0F78,x
        jsl $A0920E
        ply
        dey
        dey
        bpl @drop
        ldx index
        lda #2
        sta state+HATCH,x       ; and the hatch opens
        lda #3
        jsl $808FC1
        rtl
drop_x: .word $FFD8, $FFEC, 0, 20, 40

; A = kind, at $12, $14
explode:
        sta $16
        stz $18
        jsl $B4BC26
        ldx index
        rts

; ---- flying: speed up towards $12, $14, at most $16 in each direction
steer:  lda e_x,x
        cmp $12
        lda vx,x
        jsr faster
        sta vx,x
        lda e_y,x
        cmp $14
        lda vy,x
        jsr faster
        sta vy,x
        rts
faster: bcs @back
        adc #$0012
        bmi @ok
        cmp $16
        bcc @ok
        lda $16
@ok:    rts
@back:  sbc #$0012
        bpl @ok
        eor #$FFFF
        inc a
        cmp $16
        bcc :+
        lda $16
:       eor #$FFFF
        inc a
        rts

fly:    lda vx,x
        jsr split
        lda e_xs,x
        clc
        adc $12
        sta e_xs,x
        lda e_x,x
        adc $14
        cmp #60                 ; stays inside
        bcs :+
        lda #60
:       cmp #196
        bcc :+
        lda #196
:       sta e_x,x
        lda vy,x
        jsr split
        lda e_ys,x
        clc
        adc $12
        sta e_ys,x
        lda e_y,x
        adc $14
        sta e_y,x
        rts

; A = speed, to $14.$12
split:  stz $12
        stz $14
        sep #$20
        sta $13
        rep #$20
        xba
        and #$00FF
        bit #$0080
        beq :+
        ora #$FF00
:       sta $14
        rts

; Speed towards $12, $14, two pixels a frame along the longer side
aim:    lda $12
        sec
        sbc e_x,x
        sta $12
        bpl :+
        eor #$FFFF
        inc a
:       sta $18
        lda $14
        sec
        sbc e_y,x
        sta $14
        bpl :+
        eor #$FFFF
        inc a
:       sta $1A
        cmp $18
        bcs :+
        lda $18
:       lsr a
        cmp #8
        bcs :+
        lda #8
:       sta $1C                 ; frames
        lda $18
        ldy $12
        jsr part
        sta vx,x
        lda $1A
        ldy $14
        jsr part
        sta vy,x
        rts
part:   xba                     ; A * 256 / frames, with the sign of Y
        and #$FF00
        sta $4204
        sep #$20
        lda $1C
        sta $4206
        rep #$20
        phx
        plx
        phx
        plx
        phx
        plx
        lda $4214
        cpy #0
        bpl :+
        eor #$FFFF
        inc a
:       rts

; ---- the red light goes up and down while it fights
alarm:  lda state,x
        beq @calm
        cmp #6
        beq @calm
        lda clock
        lsr a
        lsr a
        lsr a
        and #$0007
        cmp #4
        bcc @set
        eor #$0007
        bra @set
@calm:  lda #0
@set:   cmp light
        beq @end
        sta light
        asl a                   ; 96 bytes for each step
        asl a
        asl a
        asl a
        asl a
        sta $12
        asl a
        adc $12
        phx
        tax
        ldy #0
@copy:  lda f:$920000 + ALARM,x
        phx
        tyx
        sta $7EC080,x           ; walls and background
        plx
        lda f:$920000 + ALARM + 32,x
        phx
        tyx
        sta $7EC0A0,x
        plx
        lda f:$920000 + ALARM + 64,x
        phx
        tyx
        sta $7EC120,x           ; the flyer
        plx
        inx
        inx
        iny
        iny
        cpy #32
        bne @copy
        plx
@end:   rts

; ---- balls of energy: 0 waiting, 1 thrown, 2 flying, 3 going out
orb_init:
        ldx index
        stz state,x
        show nothing
        rtl
orb_main:
        ldx index
        lda state,x
        beq @idle
        cmp #1
        beq @start
        cmp #2
        beq @fly
        dec count,x
        bne @idle
        stz state,x
        show nothing
@idle:  rtl
@start: inc state,x
        lda #240
        sta count,x
        lda e_props,x
        and #$FAFF
        sta e_props,x
        lda s_x
        sta $12
        lda s_y
        sta $14
        jsr aim
        show orb
        lda #$0024
        jsl $8090CB
        rtl
@fly:   dec count,x
        beq out
        lda vx,x
        jsr split
        jsl $A0C6AB
        bcs out
        ldx index
        lda vy,x
        jsr split
        jsl $A0C786
        bcs out
        rtl
; Shot down: it leaves something behind
orb_shot:
        ldx index
        lda state,x
        cmp #2
        bne done
        lda e_x,x
        sta $12
        lda e_y,x
        sta $14
        lda $0F78,x
        jsl $A0920E
out:    ldx index
        lda #3
        sta state,x
        lda #14
        sta count,x
        lda e_props,x
        ora #$0400
        sta e_props,x
        show fizzle
done:   rtl

; ---- the hatch: 0 open, 1 shut it, 2 open it, 3 shut
hatch_init:
        ldx index
        stz state,x
        show nothing
        rtl
hatch_main:
        ldx index
        lda state,x
        cmp #1
        beq @shut
        cmp #2
        bne done
        stz state,x
        show opening
        lda #$0007
        ldy #$00FF              ; air
        bra @blocks
@shut:  lda #3
        sta state,x
        show shutting
        lda #$0008
        ldy #$80FF              ; solid
@blocks:
        phy
        jsl $80914D
        pla
        sta $7F0002 + 2*(6*16+1)
        sta $7F0002 + 2*(7*16+1)
        sta $7F0002 + 2*(8*16+1)
        sta $7F0002 + 2*(9*16+1)
        rtl

open:   .word $0008, .loword(m_watch0), $0008, .loword(m_watch1), $80ED, .loword(open)
closed: .word $0005, .loword(m_watch2), $0005, .loword(m_watch3), $80ED, .loword(closed)
nothing: .word $0010, .loword(m_none), $812F
orb:    .word $0004, .loword(m_orb0), $0004, .loword(m_orb1), $80ED, .loword(orb)
fizzle: .word $0004, .loword(m_orb2), $0004, .loword(m_orb3), $0004, .loword(m_orb4), $0001, .loword(m_none), $812F
shutting: .word $0006, .loword(m_hatch0), $0006, .loword(m_hatch1), $0001, .loword(m_hatch2), $812F
opening:  .word $0006, .loword(m_hatch1), $0006, .loword(m_hatch0), $0001, .loword(m_none), $812F

.macro  big xo, yo, tile, flip
        .word $8000 | ((xo) & $1FF)
        .byte (yo) & $FF
        .word $2100 | (tile) | (flip)
.endmacro
m_none: .word 0
.repeat 5, i
.ident(.sprintf("m_orb%d", i)):
        .word 1
        big -8, -8, i*2, 0
.endrepeat
m_hatch0: .word 2               ; two leaves of 32 pixels come together
        big -8, -32, $02, 0
        big -8, 16, $02, $8000
m_hatch1: .word 4
        big -8, -32, $00, 0
        big -8, -20, $02, 0
        big -8, 16, $00, $8000
        big -8, 4, $02, $8000
m_hatch2: .word 4
        big -8, -32, $00, 0
        big -8, -16, $02, 0
        big -8, 16, $00, $8000
        big -8, 0, $02, $8000
.include "watcher.inc"
