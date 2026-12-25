; Ledge hanging: Samus catches the edge of a ledge while falling towards it, hangs from
; one hand and can aim and fire with the other. She needs the Ledge Grip (the Space Jump of the original), and can also hold on to
; handholds: marked blocks of air that carry nobody.
;   Up / aim buttons   aim            Jump          climb up
;   Down               let go         away + Jump   leap off the wall

pose            = $0A1C
facing          = $0A1E         ; low byte: 8 right, 4 left
move_type       = $0A1F
move_handler    = $0A58
draw_handler    = $0A5C
input_handler   = $0A60
held            = $8B
pressed         = $8F
x_pos           = $0AF6
y_pos           = $0AFA
x_radius        = $0AFE
room_width      = $07A5
btn_jump        = $09B4
btn_aim_down    = $09BC
btn_aim_up      = $09BE
level           = $7F0002
level_bts       = $7F6402

hang_side       = $7FFE00       ; direction of the ledge: $0100 right, $0200 left
hang_wait       = $7FFE02       ; frames before a new grab is allowed
hang_block      = $7FFE04       ; offset of the ledge's block in the level data

HAND            = 14            ; the hand is this far above Samus's centre
GRAB_DEPTH      = 8             ; how far below the edge the hand may be when it catches

.import spider_try, slide_try
.export set_pose, stop, send, put, hang_move

.a16
.i16

; ---- runs after the normal movement of every frame
.segment "HOOK_MOVE"            ; $90:A347, was JSR $EEE7
        jsr after_move

.segment "BANK90"
after_move:
        jsr $EEE7
        jsr spider_try
        bcc :+
        rts
:       jsr slide_try
        lda hang_wait
        beq :+
        dec a
        and #$000F
        sta hang_wait
        rts
:       lda move_type
        and #$00FF
        cmp #2                  ; jumping
        beq @moving
        cmp #3                  ; spin jumping
        beq @moving
        cmp #6                  ; falling
        beq @moving
@no:    rts
@moving:
        lda $09A2               ; not without the Ledge Grip
        bit #$0200
        beq @no
        jsl ring_near | $EF0000 ; a ring is caught from below as well
        bcc :+
        pha
        jmp @take
:       lda $0B36               ; 2: moving down
        cmp #2
        bne @no
        lda y_pos
        sec
        sbc #HAND
        bmi @no
        pha
        and #$000F
        cmp #GRAB_DEPTH
        pla
        bcs @no
        lsr a
        lsr a
        lsr a
        lsr a
        beq @no
        tay                     ; row of the ledge
        lda facing
        and #$00FF
        cmp #8
        beq @right
        lda held
        bit #$0200
        beq @no
        lda x_pos
        sec
        sbc x_radius
        sbc #3
        bmi @no
        ldx #$0200
        bra @probe
@right: lda held
        bit #$0100
        beq @no
        lda x_pos
        clc
        adc x_radius
        adc #2
        ldx #$0100
@probe: phx
        lsr a
        lsr a
        lsr a
        lsr a
        sta $12
        sep #$20
        tya
        sta $4202
        lda room_width
        sta $4203
        rep #$20
        nop
        nop
        lda $4216
        clc
        adc $12
        asl a
        tax                     ; block of the ledge
        jsl is_solid | $EF0000
        bcc @drop
        phx
        txa
        sec
        sbc room_width
        sbc room_width
        tax
        jsl is_open | $EF0000   ; the block above it
        plx
        bcc @drop
@take:  txa
        sta hang_block
        pla
        sta hang_side
        tya
        asl a
        asl a
        asl a
        asl a
        clc
        adc #HAND
        sta y_pos
        stz $0AFC
        jsr stop
        lda #.loword(hang_move)
        sta move_handler
        lda #.loword(hang_input)
        sta input_handler
        lda #.loword(hang_draw)
        sta draw_handler
        jsr choose_pose
        lda #$0005              ; same sound as a wall jump
        jsl $80914D
        rts
@drop:  plx
        rts

stop:   stz $0B2C               ; vertical speed
        stz $0B2E
        stz $0B36
        stz $0B42               ; horizontal speeds
        stz $0B44
        stz $0B46
        stz $0B48
        rts

; ---- one frame of hanging: position is kept, only the hold is checked
hang_move:
        php
        rep #$30
        lda hang_block
        tax
        jsl is_solid | $EF0000
        bcc @fall               ; the ledge was destroyed
        lda move_type
        and #$00FF
        cmp #6
        bne @out                ; something else took over
        jsr stop
        plp
        rts
@fall:  jsr let_go
        plp
        rts
@out:   jsr restore
        plp
        rts

let_go: jsr restore
        lda #2
        sta $0B36
        lda #12
        sta hang_wait
        rts

restore:
        lda #$A337
        sta move_handler
        lda #$E913
        sta input_handler
        lda #$EB52
        sta draw_handler
        rts

; ---- buttons while hanging
hang_input:
        php
        rep #$30
        lda pressed
        bit btn_jump
        bne @jump
        bit #$0400
        beq @aim
        lda hang_side           ; down alone lets go, down and away aims
        eor #$0300
        and held
        bne @aim
        jsr let_go
        plp
        rts
@aim:   jsr choose_pose
        plp
        rts
@jump:  jsr restore
        lda #10
        sta hang_wait
        lda hang_side
        eor #$0300
        and held
        bne @away
        jsl is_ring | $EF0000   ; from a ring, on and through it in a somersault
        bcs @on
        lda hang_side           ; climb: straight up, facing the ledge
        cmp #$0100
        beq :+
        lda #$004E
        bra :++
:       lda #$004D
:       jsr set_pose
        jsl $9098BC
        plp
        rts
@on:    jsr set_pose
        jsl $9098BC
        plp
        rts
@away:  cmp #$0100
        beq :+
        lda #$001A
        bra :++
:       lda #$0019
:       jsr set_pose
        jsl $909949
        plp
        rts

; Falling poses, facing away from the ledge
choose_pose:
        ldx #0
        lda held
        bit #$0800
        beq @not_up
        ldx #2                  ; straight up
        lda hang_side
        eor #$0300
        and held
        beq @have
        ldx #4                  ; up and away
        bra @have
@not_up:
        bit btn_aim_up
        beq :+
        ldx #4
        bra @have
:       bit btn_aim_down
        beq :+
        ldx #6
        bra @have
:       bit #$0400
        beq @have
        ldx #6
@have:  lda hang_side
        cmp #$0200
        beq :+                  ; ledge on the left: face right
        txa
        clc
        adc #8
        tax
:       lda a:.loword(poses),x
set_pose:
        cmp pose
        beq :+
        sta pose
        jsl $91F433
        jsl $91FB08
:       rts

; ---- the hand on the ledge, drawn behind Samus
hang_draw:
        php
        rep #$30
        jsr $EB52
        lda move_handler
        cmp #.loword(hang_move)
        beq :+
        lda #$EB52
        sta draw_handler
        plp
        rts
:       ldy #.loword(ARM_TILES)
        jsr send
        ldy #.loword(ARM_MAPS)
        lda hang_side
        cmp #$0200
        beq :+
        ldy #.loword(ARM_MAPS + 22)
:       lda #$0800              ; Samus palette
        jsr put
        plp
        rts

; Copies 128 bytes, Y in bank $92, to where the grapple beam's pictures are: unused while hanging
; or on the ground
send:   ldx $0330
        lda #128
        sta $D0,x
        tya
        sta $D2,x
        lda #$9292
        sta $D4,x
        lda #$6200
        sta $D5,x
        txa
        clc
        adc #7
        sta $0330
        rts

; Draws the sprites at Y in bank $92 around Samus's middle. A = colours
put:    sta $16
        lda x_pos
        sec
        sbc $0911
        sta $14
        lda y_pos
        sec
        sbc $0915
        sta $12
        phb
        pea $9292
        plb
        plb
        jsl $81879F
        plb
        rts

poses:  .word $0067, $002B, $006D, $006F        ; facing right: ahead, up, diagonal up, diagonal down
        .word $0068, $002C, $006E, $0070        ; facing left

.segment "BANKEF"
; Carry set, and a somersault's pose in A, if she holds a ring and pushes towards it
is_ring:
        lda hang_side
        and held
        beq @no
        lda hang_block
        tax
        lda level,x
        and #$F000
        bne @no
        lda hang_side
        cmp #$0100
        beq :+
        lda #$001A
        sec
        rtl
:       lda #$0019
        sec
        rtl
@no:    clc
        rtl

; Is a ring within reach, before Samus or right over her, and does she want to go that way? Carry set: A = side,
; X = block, Y = its row; and she is drawn to where the ring is in her hand.
ring_near:
        lda facing
        and #$00FF
        cmp #8
        beq :+
        lda #$0200
        bra :++
:       lda #$0100
:       sta $14
        and held
        beq @no
        lda y_pos
        sec
        sbc #HAND
        bmi @no
        pha
        and #$000F
        cmp #12
        pla
        bcs @no
        lsr a
        lsr a
        lsr a
        lsr a
        tay
        sep #$20
        sta $4202
        lda room_width
        sta $4203
        rep #$20
        lda x_radius
        inc a
        inc a
        sta $16
        lda $4216
        sta $18                 ; the row's first block
        lda $14                 ; first at arm's length, then overhead
        cmp #$0100
        beq :+
        lda x_pos
        clc
        sbc $16
        bra :++
:       lda x_pos
        clc
        adc $16
:       jsr @look
        bcs @found
        lda x_pos
        jsr @look
        bcs @found
@no:    clc
        rtl
@found: lda $1A                 ; its column
        asl a
        asl a
        asl a
        asl a
        clc
        adc #8
        pha
        lda $14
        cmp #$0100
        beq :+
        pla
        sec
        adc $16
        bra :++
:       pla
        sec
        sbc $16
:       sta x_pos
        sta $0B10
        lda $14
        sec
        rtl
@look:  lsr a
        lsr a
        lsr a
        lsr a
        sta $1A
        clc
        adc $18
        tax
        lda level_bts,x
        and #$00FF
        cmp #HOLD
        bne :+
        txa
        asl a
        tax
        lda level,x
        and #$F000
        bne :+
        sec
        rts
:       clc
        rts

; X = block. Carry set if a hand can hold on to it.
is_solid:
        lda level,x
        and #$F000
        cmp #$8000
        beq @yes
        cmp #$C000              ; can be shot
        beq @yes
        cmp #$E000              ; grapple
        beq @yes
        cmp #$F000              ; can be bombed
        beq @yes
        cmp #0                  ; a handhold: air that is marked
        bne @no
        phx
        txa
        lsr a
        tax
        lda level_bts,x
        plx
        and #$00FF
        cmp #HOLD
        beq @yes
@no:    clc
        rtl
@yes:   sec
        rtl

; X = block. Carry set if Samus fits in it.
is_open:
        lda level,x
        and #$F000
        cmp #$8000
        bcs @no
        cmp #$1000              ; slope
        beq @no
        cmp #$5000              ; points to another block
        beq @no
        sec
        rtl
@no:    clc
        rtl

