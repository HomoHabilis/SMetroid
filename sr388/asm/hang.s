; Ledge hanging: Samus catches the edge of a ledge while falling towards it, hangs from
; one hand and can aim and fire with the other.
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

hang_side       = $7FFE00       ; direction of the ledge: $0100 right, $0200 left
hang_wait       = $7FFE02       ; frames before a new grab is allowed
hang_block      = $7FFE04       ; offset of the ledge's block in the level data

HAND            = 14            ; the hand is this far above Samus's centre
GRAB_DEPTH      = 8             ; how far below the edge the hand may be when it catches

.import spider_try
.export set_pose, stop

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
:       lda hang_wait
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
        lda $0B36               ; 2: moving down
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
        jsr is_solid
        bcc @drop
        phx
        txa
        sec
        sbc room_width
        sbc room_width
        tax
        jsr is_open             ; the block above it
        plx
        bcc @drop
        txa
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
        clc
        rts
@yes:   sec
        rts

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
        rts
@no:    clc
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
        jsr is_solid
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
:       ldx $0330               ; tiles go where the grapple beam's are, unused while hanging
        lda #ARM_SIZE
        sta $D0,x
        lda #.loword(arm_tiles)
        sta $D2,x
        lda #$9090
        sta $D4,x
        lda #$6200
        sta $D5,x
        txa
        clc
        adc #7
        sta $0330
        lda x_pos
        sec
        sbc $0911
        sta $14
        lda y_pos
        sec
        sbc $0915
        sta $12
        lda #$0800              ; Samus palette
        sta $16
        ldy #.loword(arm_left)
        lda hang_side
        cmp #$0200
        beq :+
        ldy #.loword(arm_right)
:       jsl $81879F
        plp
        rts

poses:  .word $0067, $002B, $006D, $006F        ; facing right: ahead, up, diagonal up, diagonal down
        .word $0068, $002C, $006E, $0070        ; facing left

.macro  piece xo, yo, tile, attr
        .word (xo) & $1FF
        .byte (yo) & $FF
        .word (tile) | (attr)
.endmacro
AX = -15                        ; top left corner of the 16x16 arm, ledge on the left
AY = -20
arm_left:
        .word 4
        piece AX,   AY,   $20, $2800
        piece AX+8, AY,   $21, $2800
        piece AX,   AY+8, $22, $2800
        piece AX+8, AY+8, $23, $2800
arm_right:
        .word 4
        piece -AX-8,  AY,   $20, $6800
        piece -AX-16, AY,   $21, $6800
        piece -AX-8,  AY+8, $22, $6800
        piece -AX-16, AY+8, $23, $6800

arm_tiles:
        .incbin "arm.bin"
ARM_SIZE = * - arm_tiles
