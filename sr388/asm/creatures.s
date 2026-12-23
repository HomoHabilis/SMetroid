; What lives in the pillar ruins.
;   crab    a boulder until Samus is near, then it gets up and leaps at her. Parameters are not used.
;   beetle  walks to and fro. Parameters: ends of its way, found by build.py.
;   moth    flutters round a point, touches nobody. Parameters: where in its round it starts, how fast it is.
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
vx      = $0FAC                 ; in 1/256 pixels
vy      = $0FAE
home_x  = $0FB0
home_y  = $0FB2
par1    = $0FB4
par2    = $0FB6
s_x     = $0AF6
s_y     = $0AFA
sine    = $A0B443

HEALTH  = 60                    ; of a crab, as in build.py
NEAR    = 84
FAR     = 200

.a16
.i16
.segment "BANKA2"
.export crab_init, crab_main, beetle_init, beetle_main, moth_init, moth_main

.macro show list
        lda #.loword(list)
        jsr begin
.endmacro
begin:  sta e_instr,x
        lda #1
        sta e_timer,x
        stz e_loop,x
        rts

; carry clear if Samus is closer than A to the sides
beside: sta $12
        lda s_x
        sec
        sbc e_x,x
        bpl :+
        eor #$FFFF
        inc a
:       cmp $12
        rts

; ---- the crab. State: 0 asleep, 1 getting up, 2 on its legs, 3 in the air, 4 lying down
crab_init:
        ldx index
        stz state,x
        show boulder
        rtl

crab_main:
        ldx index
        lda state,x
        asl a
        tay
        lda states,y
        sta $12
        jmp ($0012)
states: .word .loword(asleep), .loword(rising), .loword(ready), .loword(leaping), .loword(lying)

asleep: lda e_health,x          ; a shot wakes it too
        cmp #HEALTH
        bcc @up
        lda s_y
        sec
        sbc e_y,x
        clc
        adc #72
        cmp #110
        bcs @no
        lda #NEAR
        jsr beside
        bcs @no
@up:    inc state,x
        lda #26
        sta count,x
        show getup
@no:    rtl

rising: dec count,x
        bne :+
        jsr wait
:       rtl

wait:   lda #2
        sta state,x
        lda #54
        sta count,x
        show standing
        rts

ready:  dec count,x
        beq @leap
        lda count,x
        cmp #14
        bne @no
        lda #FAR                ; she has gone
        jsr beside
        bcs @rest
        show crouch
@no:    rtl
@rest:  lda #4
        sta state,x
        lda #20
        sta count,x
        show liedown
        rtl
@leap:  inc state,x
        lda #$FB80
        sta vy,x
        lda s_x
        cmp e_x,x
        bcc :+
        lda #$0160
        sta vx,x
        show leap_r
        bra :++
:       lda #$FEA0
        sta vx,x
        show leap_l
:       lda #$0021              ; a thud of stone
        jsl $8090CB
        rtl

leaping:
        lda vx,x
        jsr split
        jsl $A0C6AB
        ldx index
        bcc :+
        stz vx,x
:       lda vy,x
        clc
        adc #$0030
        cmp #$0500
        bmi :+
        lda #$0500
:       sta vy,x
        jsr split
        jsl $A0C786
        ldx index
        bcc @fly
        lda vy,x
        stz vy,x
        asl a                   ; the ceiling
        bcs @fly
        jsr wait
@fly:   rtl

lying:  dec count,x
        bne :+
        stz state,x
        lda #HEALTH
        sta e_health,x
        show boulder
:       rtl

split:  stz $12                 ; speed in A to the distance the game's routines want
        stz $14
        sep #$20
        sta $13
        xba
        sta $14
        rep #$20
        bpl :+
        lda $14
        ora #$FF00
        sta $14
:       rts

; ---- the beetle
beetle_init:
        ldx index
        stz state,x
        show walk_r
        rtl

beetle_main:
        ldx index
        lda e_xs,x
        clc
        adc #$8000
        sta e_xs,x
        bcs @step
        rtl
@step:  lda state,x
        bne @left
        inc e_x,x
        lda e_x,x
        cmp par2,x
        bcs :+
        rtl
:       inc state,x
        show walk_l
        rtl
@left:  dec e_x,x
        lda par1,x
        cmp e_x,x
        bcs :+
        rtl
:       stz state,x
        show walk_r
        rtl

; ---- the moth
moth_init:
        ldx index
        lda e_x,x
        sta home_x,x
        lda e_y,x
        sta home_y,x
        lda par1,x
        sta count,x
        show flutter
        rtl

moth_main:
        ldx index
        lda count,x
        clc
        adc par2,x
        sta count,x
        lsr a
        jsr wave
        clc
        adc home_x,x
        sta e_x,x
        lda count,x             ; up and down faster than to the sides: figures of eight, and a tremble
        clc
        adc par1,x
        jsr wave
        jsr half
        clc
        adc home_y,x
        sta e_y,x
        lda count,x
        asl a
        asl a
        asl a
        jsr wave
        jsr half
        jsr half
        jsr half
        clc
        adc e_y,x
        sta e_y,x
        rtl

wave:   and #$00FF              ; 32 times the sine of A
        asl a
        phx
        tax
        lda f:sine,x
        plx
        jsr half
        jsr half
half:   cmp #$8000
        ror a
        rts

boulder: .word $0040, .loword(m_crab0r), $812F
getup:  .word $0005, .loword(m_crab0r), $0009, .loword(m_crab1r), $0001, .loword(m_crab2r), $812F
liedown: .word $000C, .loword(m_crab1r), $0001, .loword(m_crab0r), $812F
standing: .word $000A, .loword(m_crab4r), $0010, .loword(m_crab2r), $0010, .loword(m_crab3r), $0010, .loword(m_crab2r), $812F
crouch: .word $0010, .loword(m_crab4r), $812F
leap_r: .word $0010, .loword(m_crab5r), $812F
leap_l: .word $0010, .loword(m_crab5l), $812F
walk_r: .word $0006, .loword(m_beetle0r), $0006, .loword(m_beetle1r), $0006, .loword(m_beetle2r), $0006, .loword(m_beetle3r), $80ED, .loword(walk_r)
walk_l: .word $0006, .loword(m_beetle0l), $0006, .loword(m_beetle1l), $0006, .loword(m_beetle2l), $0006, .loword(m_beetle3l), $80ED, .loword(walk_l)
flutter: .word $0004, .loword(m_moth0r), $0003, .loword(m_moth1r), $0004, .loword(m_moth2r), $0003, .loword(m_moth1r), $80ED, .loword(flutter)

.include "creatures.inc"
