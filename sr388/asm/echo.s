; Echo Recall. With it chosen, the Dash button leaves an echo of Samus where she is; the next press turns her into
; light that streaks back to it, through anything. The echo weighs as much as she does: it holds plates down.
; It takes the place of the X-Ray Scope (item bit $8000, choice 5) and is gone when she leaves the room.
; This is in the extension of the ROM; code there runs with bank $90 as data bank, so it reads the RAM as usual.

pose            = $0A1C
facing          = $0A1E
move_handler    = $0A58
draw_handler    = $0A5C
input_handler   = $0A60
pressed         = $8F
x_pos           = $0AF6
y_pos           = $0AFA
y_radius        = $0B00
btn_dash        = $09B6
chosen          = $09D2
clock           = $05B6
oam             = $0370
oam_next        = $0590
grapple_state   = $0D32
NO_GRAPPLE      = $C4F0

echo_room       = $7FFE80       ; room it was left in, 0: no echo
echo_x          = $7FFE82
echo_y          = $7FFE84
echo_kind       = $7FFE86       ; 0 standing, 2 crouching, 4 spinning, 6 ball
flying          = $7FFE88       ; frames left before she gives up
gate            = $7FFE8A       ; 0 not looked at yet, 1 shut, 2 open
gate_wait       = $7FFE8C
gate_room       = $7FFE8E
plate           = $7FFE90       ; 0 up, 1 half way, 2 down
plate_wait      = $7FFE92
echo_radius     = $7FFE94
move_type       = $0A1F
level           = $7F0002
level_bts       = $7F6402
trail           = $7FFEA0       ; eight places: x and y

FASTEST         = 14
SLOWEST         = 4
GHOST           = $0E           ; colours 7, written below. A room that uses the echo has at most three kinds of enemies
colours         = $7EC1E0

.import hang_move, spider_move
.export echo_nothing
.a16
.i16

.segment "HOOK_DRAW"            ; $90:EB3E, was JSL $938254
        jsl echo_frame | $EF0000

.segment "BANKEF"
echo_nothing:
        rtl

; Once a frame, before Samus is drawn
echo_frame:
        jsl $938254
        lda $0998               ; only while the game runs
        cmp #8
        beq :+
        rtl
:       lda $079B
        cmp gate_room
        beq :+
        sta gate_room           ; another room
        lda #0
        sta echo_room
        sta flying
        sta gate
        sta gate_wait
        sta plate
        sta plate_wait
:       jsr gate_check
        lda flying
        beq :+
        jmp fly
:       lda chosen
        cmp #5
        bne @draw
        lda pressed
        and btn_dash
        beq @draw
        jsr free_to_act
        bcc @draw
        lda echo_room
        beq @leave
        jsr start_flight
        rtl
@leave: jsr leave
@draw:  jsr draw_echo
        rtl

; Carry set if she moves in one of the usual ways
free_to_act:
        lda $0A78               ; time stands still
        ora $0A52               ; thrown back by a hit
        bne @no
        lda grapple_state
        cmp #NO_GRAPPLE
        bne @no
        lda pose                ; facing the player, when the game begins
        beq @no
        lda move_handler
        cmp #$A337
        beq @yes
        cmp #.loword(hang_move)
        beq @yes
        cmp #.loword(spider_move)
        beq @yes
@no:    clc
        rts
@yes:   sec
        rts

leave:  lda $079B
        sta echo_room
        lda x_pos
        sta echo_x
        lda y_pos
        sta echo_y
        ldx #6                  ; how much room there is for her
        lda y_radius
        sta echo_radius
        cmp #9
        bcc :+
        ldx #4
        cmp #14
        bcc :+
        ldx #2
        cmp #18
        bcc :+
        ldx #0
:       txa
        sta echo_kind
        lda #$0009
        jsl $809049
        rts

start_flight:
        lda #90
        sta flying
        lda #$E90E              ; neither moves nor listens to the buttons
        sta move_handler
        sta input_handler
        lda #$EB52
        sta draw_handler
        jsr stop
        lda echo_kind           ; small enough for the place she goes to
        cmp #6
        beq :+
        lda #4
:       jsr take_pose
        ldx #28
:       lda x_pos
        sta trail,x
        lda y_pos
        sta trail + 2,x
        dex
        dex
        dex
        dex
        bpl :-
        lda #$000A
        jsl $809049
        rts

; A = kind of pose
take_pose:
        tax
        lda facing
        and #$00FF
        cmp #4
        bne :+
        txa
        clc
        adc #8
        tax
:       lda f:poses + $EF0000,x
        cmp pose
        beq :+
        sta pose
        jsl $91F433
        jsl $91FB08
:       rts
poses:  .word $0029, $0027, $0019, $001D        ; facing right: falling, crouching, spinning, ball
        .word $002A, $0028, $001A, $0041

stop:   stz $0B2C
        stz $0B2E
        stz $0B36
        stz $0B42
        stz $0B44
        stz $0B46
        stz $0B48
        stz $0AF8
        stz $0AFC
        rts

fly:    lda move_handler
        cmp #$E90E
        beq :+
        jmp @lost               ; something else took over
:
        lda clock
        and #7
        asl a
        asl a
        tax
        lda x_pos
        sta trail,x
        lda y_pos
        sta trail + 2,x
        lda echo_x
        sec
        sbc x_pos
        jsr pace
        clc
        adc x_pos
        sta x_pos
        lda echo_y
        sec
        sbc y_pos
        jsr pace
        clc
        adc y_pos
        sta y_pos
        jsr stop
        lda #2                  ; nothing hurts her on the way
        sta $18A8
        lda flying
        dec a
        sta flying
        beq @there
        lda x_pos
        cmp echo_x
        bne @on
        lda y_pos
        cmp echo_y
        beq @there
@on:    jsr draw_trail
        jsr draw_echo
        rtl
@there: lda echo_x
        sta x_pos
        lda echo_y
        sta y_pos
        lda echo_kind
        jsr take_pose
        lda #2                  ; if there is no floor she falls
        sta $0B36
        lda #$A337
        sta move_handler
        lda #$E913
        sta input_handler
@lost:  lda #0
        sta flying
        sta echo_room
        rtl

; A = way to go on one axis, gives this frame's step: a quarter of it, within limits
pace:   cmp #0
        beq @done
        bmi @back
        jsr @step
@done:  rts
@back:  eor #$FFFF
        inc a
        jsr @step
        eor #$FFFF
        inc a
        rts
@step:  cmp #SLOWEST + 1
        bcc @done
        lsr a
        lsr a
        cmp #SLOWEST
        bcs :+
        lda #SLOWEST
:       cmp #FASTEST
        bcc :+
        lda #FASTEST
:       rts

draw_trail:
        lda clock               ; three pictures behind her
        dec a
        dec a
        jsr one
        lda clock
        sec
        sbc #4
        jsr one
        lda clock
        sec
        sbc #6
one:    and #7
        asl a
        asl a
        tax
        lda trail,x
        sta $20
        lda trail + 2,x
        jmp ghost

; Every other frame: it looks half transparent
draw_echo:
        lda echo_room
        beq @no
        lda clock
        lsr a
        bcs @no
        lda echo_x
        sta $20
        lda echo_y
        jmp ghost
@no:    rts

; A picture of Samus as she is now, in the colours of light, with her middle at $20, A
ghost:  sta $22
        ldx #30                 ; an enemy's hurt flash or a fade may have touched them
:       lda f:LIGHT_AT,x
        sta colours,x
        dex
        dex
        bpl :-
        lda oam_next
        sta $24
        lda $20
        sec
        sbc $0911
        clc
        adc #$0020
        cmp #$0140
        bcs @off
        sec
        sbc #$0020
        sta $20
        lda pose                ; every pose has its own middle
        asl a
        asl a
        asl a
        tax
        lda $91B62D,x
        and #$00FF
        sta $26
        lda $22
        sec
        sbc $0915
        sec
        sbc $26
        cmp #$00F8
        bcs @off
        sta $22
        tay
        ldx $20
        lda $0AC8
        jsl $8189AE
        lda $0ACA
        beq @tint
        ldy $22
        ldx $20
        jsl $8189AE
@tint:  ldx $24
@next:  cpx oam_next
        bcs @off
        lda oam + 2,x
        and #$F1FF
        ora #GHOST << 8
        sta oam + 2,x
        inx
        inx
        inx
        inx
        bra @next
@off:   rts

; ---- the plate and the gate of the room where the echo is learned
gate_check:
        lda $079D
        and #$00FF
        cmp #TRIAL
        beq :+
        rts
:       jsr plate_move
        lda gate_wait           ; the gate is still moving
        beq :+
        dec a
        sta gate_wait
        rts
:       lda plate
        cmp #2
        beq @down
@up:    lda gate
        cmp #1
        beq @done
        lda x_pos               ; not while she stands in it
        clc
        adc #12
        sec
        sbc #GATE_X * 16
        cmp #32 + 24
        bcc @done
        lda #1
        sta gate
        jsl gate_shut | $820000
        lda #$0008
        bra @sound
@down:  lda gate
        cmp #2
        beq @done
        lda #2
        sta gate
        jsl gate_open | $820000
        lda #$0007
@sound: jsl $80914D
        lda #44
        sta gate_wait
@done:  rts

; Carry set if something at A, X stands on the plate
; Once it is down its whole width counts, before that only the middle: she steps up on it before it gives way
on_plate:
        sec
        sbc #PLATE_X * 16
        cmp #48
        bcs @no
        pha
        lda plate
        cmp #1
        pla
        bcs :+
        cmp #10
        bcc @no
        cmp #38
        bcs @no
:
        cpx #PLATE_Y * 16 - 16
        bcc @no
        cpx #PLATE_Y * 16 + 16
        bcs @no
        sec
        rts
@no:    clc
        rts

; The plate goes down in two steps under a weight, and takes what stands on it along; up again without one.
; The game stands Samus on slope blocks by their shape, so each step has a shape of its own.
plate_move:
        lda plate_wait
        beq :+
        dec a
        sta plate_wait
        rts
:       lda x_pos
        ldx y_pos
        jsr on_plate
        bcs @down
        lda echo_room
        beq @up
        lda echo_y
        tax
        lda echo_x
        jsr on_plate
        bcs @down
@up:    lda plate
        beq :+
        dec a
        jmp @set
:       rts
@down:  lda plate
        cmp #2
        bne :+
        rts
:       lda x_pos
        ldx y_pos
        jsr on_plate
        bcc :+
        lda move_type           ; not in the middle of a jump over it
        and #$00FF
        cmp #2
        beq @fly
        cmp #3
        beq @fly
        lda y_pos
        clc
        adc #3
        ldx y_radius
        jsr above_floor
        sta y_pos
        sta $0B14
        bra :+
@fly:   lda echo_room
        bne :+
        rts
:       lda echo_room
        beq :+
        lda echo_y
        tax
        lda echo_x
        jsr on_plate
        bcc :+
        lda echo_y
        clc
        adc #3
        pha
        lda echo_radius
        tax
        pla
        jsr above_floor
        sta echo_y
:       lda plate
        inc a
@set:   sta plate
        asl a
        asl a
        asl a
        tax
        ldy #0
@block: lda f:shapes + $EF0000,x          ; shape and kind of its three blocks
        sta $20
        phx
        tyx
        sep #$20
        sta level_bts + (PLATE_Y * ROOM_W + PLATE_X),x
        rep #$20
        tya
        asl a
        tax
        lda level + 2 * (PLATE_Y * ROOM_W + PLATE_X),x
        and #$0FFF
        sta $22
        plx
        phx
        txa
        and #$FFF8
        tax
        lda f:shapes + $EF0006,x
        ora $22
        sta $22
        tya
        asl a
        tax
        lda $22
        sta level + 2 * (PLATE_Y * ROOM_W + PLATE_X),x
        plx
        inx
        inx
        iny
        cpy #3
        bne @block
        lda plate
        bne :+
        jsl plate_0 | $820000
        bra @wait
:       dec a
        bne :+
        jsl plate_1 | $820000
        bra @wait
:       jsl plate_2 | $820000
@wait:  lda #4
        sta plate_wait
@done:  rts
; A = height of something's middle, X = its radius: not into the floor (near the plate's ends it is thinner)
above_floor:
        stx $20
        sta $22
        clc
        adc $20
        cmp #PLATE_Y * 16 + 17
        lda $22
        bcc :+
        lda #PLATE_Y * 16 + 16
        sec
        sbc $20
:       rts
shapes: .word $08, $09, $48, $1000
        .word $0A, $0B, $4A, $1000
        .word 0, 0, 0, 0

; The game reads what follows this call through the caller's bank, which has to be one that shows the hardware too:
; not one of the extension.
.segment "BANK82"
gate_shut:
        jsl $8483D7
        .byte GATE_X, GATE_Y
        .word GATE_SHUT
        rtl
gate_open:
        jsl $8483D7
        .byte GATE_X, GATE_Y
        .word GATE_OPEN
        rtl
.repeat 3, N
.ident(.sprintf("plate_%d", N)):
        jsl $8483D7
        .byte PLATE_X, PLATE_Y
        .word .ident(.sprintf("PLATE_%d", N))
        rtl
.endrepeat
