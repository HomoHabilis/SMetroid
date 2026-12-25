; What lives in the opening (pictures: wild.py).
;   hopper, toad   sit until Samus is near, crouch, and leap at her in high bows
;   skimmer        glides to and fro under the clouds and swoops on her. Parameters: ends of its way, found by build.py
;   leech          hangs from the ceiling, lets go when she comes by, and crawls after her
index   = $0E54
e_x     = $0F7A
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
lists   = $0FB0                 ; of a leaper: its five lists
strong  = $0FB2                 ; how hard it leaps
s_x     = $0AF6
s_y     = $0AFA

.a16
.i16
.segment "BANKA4"
.export hopper_init, toad_init, leap_main, skimmer_init, skimmer_main, leech_init, leech_main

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

; fall by vy; carry set if something was hit
sink:   lda vy,x
        clc
        adc #$0028
        cmp #$0500
        bmi :+
        lda #$0500
:       sta vy,x
        jsr split
        jsl $A0C786
        ldx index
        rts

; ---- hopper and toad. State: 0 sitting, 1 crouching, 2 in the air, 3 landing. Offsets in its lists: right, then 2 for left
hopper_init:
        ldx index
        lda #.loword(hopper_lists)
        sta lists,x
        lda #$FC00
        sta strong,x
        bra :+
toad_init:
        ldx index
        lda #.loword(toad_lists)
        sta lists,x
        lda #$FC90
        sta strong,x
:       stz state,x
        stz vx,x
        lda e_x,x               ; not all at the same time
        and #$001F
        clc
        adc #20
        sta count,x
        lda #0
        jmp pose

pose:   jsr look                ; A: step * 4
        rtl
look:   sta $12
        lda s_x
        cmp e_x,x
        bcs :+
        inc $12
        inc $12
:       lda lists,x
        clc
        adc $12
        tay
        lda a:$0000,y
        jmp begin

leap_main:
        ldx index
        lda state,x
        asl a
        tay
        lda leaps,y
        sta $12
        jmp ($0012)
leaps:  .word .loword(sitting), .loword(crouching), .loword(flying), .loword(landing)

sitting:
        dec count,x
        beq :+
        rtl
:       lda #24
        sta count,x
        lda #128                ; too far away to care
        jsr beside
        bcs @no
        lda s_y
        sec
        sbc e_y,x
        clc
        adc #112
        cmp #176
        bcs @no
        inc state,x
        lda #18
        sta count,x
        lda #4
        jmp pose
@no:    lda #0
        jmp pose

crouching:
        dec count,x
        beq :+
        rtl
:       inc state,x
        lda strong,x
        sta vy,x
        lda #$0130
        sta vx,x
        lda s_x
        cmp e_x,x
        bcs :+
        lda #$FED0
        sta vx,x
:       lda #$0022
        jsl $8090CB
        ldx index
        lda #8
        jmp pose

flying: lda vx,x
        jsr split
        jsl $A0C6AB
        ldx index
        bcc :+
        stz vx,x
:       lda vy,x
        pha
        jsr sink
        pla
        bcc @air
        asl a
        bcs @roof
        inc state,x
        stz vy,x
        lda #14
        sta count,x
        lda #4
        jmp pose
@roof:  stz vy,x
@air:   lda vy,x
        cmp #$0028              ; the moment it begins to fall
        bcs :+
        lda #12
        jmp pose
:       rtl

landing:
        dec count,x
        bne :+
        stz state,x
        lda #34
        sta count,x
        lda #0
        jmp pose
:       rtl

hopper_lists: .word .loword(hop0r), .loword(hop0l), .loword(hop1r), .loword(hop1l), .loword(hop2r), .loword(hop2l), .loword(hop3r), .loword(hop3l)
toad_lists: .word .loword(toad0r), .loword(toad0l), .loword(toad1r), .loword(toad1l), .loword(toad2r), .loword(toad2l), .loword(toad3r), .loword(toad3l)

; ---- the skimmer. State: 0 to the right, 1 to the left, 2 swooping
skimmer_init:
        ldx index
        stz state,x
        lda e_y,x
        sta home_y,x
        stz count,x
        show glide
        rtl

skimmer_main:
        ldx index
        lda state,x
        cmp #2
        beq @dive
        inc count,x
        tay
        bne @left
        inc e_x,x
        lda e_x,x
        cmp par2,x
        bcc @watch
        inc state,x
        bra @watch
@left:  dec e_x,x
        lda par1,x
        cmp e_x,x
        bcc @watch
        stz state,x
@watch: lda count,x
        cmp #70
        bcc @no
        lda #60
        jsr beside
        bcs @no
        lda s_y
        sec
        sbc e_y,x
        cmp #24
        bmi @no
        cmp #144
        bcs @no
        lda #2
        sta state,x
        lda #$0480
        sta vy,x
        lda #$0120
        sta vx,x
        lda s_x
        cmp e_x,x
        bcs :+
        lda #$FEE0
        sta vx,x
:       lda #$0066
        jsl $8090CB
        ldx index
        show swoop
@no:    rtl

@dive:  lda vx,x
        jsr split
        jsl $A0C6AB
        ldx index
        lda vy,x                ; down fast, slower and slower, and up again
        sec
        sbc #$0018
        sta vy,x
        jsr split
        jsl $A0C786
        ldx index
        bcc :+
        lda vy,x                ; it touched the ground
        bmi :+
        lda #$FE00
        sta vy,x
:       lda vy,x
        bpl @end
        cmp #$FD00
        bcs :+
        lda #$FD00
        sta vy,x
:       lda home_y,x
        cmp e_y,x
        bcc @end
        sta e_y,x
        stz count,x
        stz state,x
        lda e_x,x               ; back between the ends of its way
        cmp par2,x
        bcc :+
        inc state,x
:       show glide
@end:   rtl

; ---- the leech. State: 0 hanging, 1 stretching, 2 falling, 3 crawling
leech_init:
        ldx index
        stz state,x
        stz vy,x
        show hang
        rtl

leech_main:
        ldx index
        lda state,x
        asl a
        tay
        lda leeches,y
        sta $12
        jmp ($0012)
leeches: .word .loword(hanging), .loword(stretching), .loword(dropping), .loword(crawling)

hanging:
        lda #36
        jsr beside
        bcs @no
        lda s_y
        cmp e_y,x
        bcc @no
        inc state,x
        lda #22
        sta count,x
        show stretch
@no:    rtl

stretching:
        dec count,x
        bne :+
        inc state,x
        show drop
:       rtl

dropping:
        jsr sink
        bcc :+
        inc state,x
        stz vy,x
        lda #$0021
        jsl $8090CB
        ldx index
        jsr toward
:       rtl

toward: lda #$0060              ; creep to where she is
        sta vx,x
        lda s_x
        cmp e_x,x
        bcs :+
        lda #$FFA0
        sta vx,x
        show creep_l
        bra @on
:       show creep_r
@on:    lda #50
        sta count,x
        rts

crawling:
        dec count,x
        bne :+
        jsr toward
:       lda vx,x
        jsr split
        jsl $A0C6AB
        ldx index
        jsr sink
        bcc :+
        stz vy,x
:       rtl

.macro still name, map
name:   .word $0040, .loword(map), $812F
.endmacro
still hop0r, m_hopper0r
still hop0l, m_hopper0l
still hop1r, m_hopper1r
still hop1l, m_hopper1l
still hop2r, m_hopper2r
still hop2l, m_hopper2l
still hop3r, m_hopper3r
still hop3l, m_hopper3l
still toad0r, m_toad0r
still toad0l, m_toad0l
still toad1r, m_toad1r
still toad1l, m_toad1l
still toad2r, m_toad2r
still toad2l, m_toad2l
still toad3r, m_toad3r
still toad3l, m_toad3l
still stretch, m_leech1r
still drop, m_leech2r
still hang, m_leech0r
glide:  .word $0009, .loword(m_skimmer1r), $0006, .loword(m_skimmer0r), $0007, .loword(m_skimmer1r), $000A, .loword(m_skimmer2r), $80ED, .loword(glide)
swoop:  .word $0022, .loword(m_skimmer3r), $0006, .loword(m_skimmer0r), $0005, .loword(m_skimmer1r), $0007, .loword(m_skimmer2r), $0005, .loword(m_skimmer1r)
        .word $80ED, .loword(swoop)
creep_r: .word $000A, .loword(m_leech3r), $000A, .loword(m_leech4r), $80ED, .loword(creep_r)
creep_l: .word $000A, .loword(m_leech3l), $000A, .loword(m_leech4l), $80ED, .loword(creep_l)

.include "wild.inc"
