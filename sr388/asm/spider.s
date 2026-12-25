; Spider Ball: while an aim button is held, the morph ball clings to whatever it touches and rolls
; along floors, walls, ceilings and round corners. The direction pressed is kept while it is held,
; so holding right on a floor goes up the next wall. Jump or letting go of the button drops the ball.
;
; Directions: 0 down, 1 right, 2 up, 3 left. "Side" is the direction of the surface it clings to.

pose            = $0A1C
facing          = $0A1E
move_type       = $0A1F
move_handler    = $0A58
input_handler   = $0A60
held            = $8B
pressed         = $8F
x_pos           = $0AF6
y_pos           = $0AFA
room_width      = $07A5
btn_jump        = $09B4
btn_dash        = $09B6
btn_aim_down    = $09BC
btn_aim_up      = $09BE
level           = $7F0002
bts             = $7F6402
slope_tops      = $948B2B

side            = $7FFE10
spin            = $7FFE12       ; +1 anticlockwise inside a room, -1 clockwise, 0 still
last_pad        = $7FFE14

touched         = $7FFE16       ; block of an item the ball is in

px              = $12           ; point to test
py              = $14
cx              = $1A           ; ball to test: covers cx-7..cx+6, cy-7..cy+6
cy              = $1C
count           = $1E
ahead           = $20           ; direction of travel
steps           = $22

.import set_pose, stop
.export spider_try, spider_move

.a16
.i16
.segment "BANK90"

; Called after a normal movement. Carry set if the ball now clings to something.
spider_try:
        lda $09A2               ; it takes the place of the Spring Ball, whose bounce is not wanted
        and #$FFFD
        sta $09A2
        lda move_type
        and #$00FF
        cmp #$0004
        beq @ball
        cmp #$0008
        beq @ball
        cmp #$0011
        bcc @no
        cmp #$0014
        bcs @no
@ball:  jsr aim_held
        beq @no
        lda x_pos
        sta cx
        lda y_pos
        sta cy
        ; the game lets the ball a little into walls, move it out
        lda #2
        sta steps
@out:   lda #1
        jsr edge_hit
        bcc :+
        dec cx
:       lda #3
        jsr edge_hit
        bcc :+
        inc cx
:       dec steps
        bne @out
        stz ahead
@look:  lda ahead
        jsr shift
        lda ahead
        jsr edge_hit
        php
        lda ahead
        eor #2
        jsr shift
        plp
        bcs @cling
        inc ahead
        lda ahead
        cmp #4
        bne @look
@no:    clc
        rts
@cling: lda ahead
        sta side
        lda #0
        sta spin
        lda #$FFFF
        sta last_pad
        lda cx
        sta x_pos
        lda cy
        sta y_pos
        jsr stop
        lda #.loword(spider_move)
        sta move_handler
        lda #$E90E              ; the usual button handling is off
        sta input_handler
        jsr roll_pose
        sec
        rts

aim_held:                       ; not zero if she has the Spider Ball and an aim button is held
        lda $09A4
        and #$0002
        bne :+
        rts
:       lda btn_aim_up
        ora btn_aim_down
        and held
        rts

; ---- one frame of clinging
spider_move:
        php
        rep #$30
        lda move_type
        and #$00FF
        cmp #4
        beq :+
        jsr back_to_normal      ; something else took over
        plp
        rts
:       jsr aim_held
        beq @drop
        lda pressed
        and btn_jump
        bne @drop
        lda x_pos
        sta cx
        lda y_pos
        sta cy
        lda side                ; is the surface still there?
        jsr shift
        lda side
        jsr edge_hit
        bcs :+
@drop:  jsr drop
        plp
        rts
:       lda side
        eor #2
        jsr shift
        jsr steer
        lda spin
        beq @still
        lda #2
        sta steps
        lda #$FFFF
        sta touched
        lda held
        and btn_dash
        beq @step
        inc steps
@step:  jsr step
        dec steps
        bne @step
        lda touched
        bmi @still
        sta $0DC4
        lda #$EED3              ; what the game does when Samus runs into an item
        jsl $8484E7
@still: lda cx
        sta x_pos
        lda cy
        sta y_pos
        stz $0AF8
        stz $0AFC
        jsr stop
        jsr roll_pose
        plp
        rts

drop:   jsr back_to_normal
        lda #2
        sta $0B36
        lda facing
        and #$00FF
        cmp #4
        beq :+
        lda #$0031
        jmp set_pose
:       lda #$0032
        jmp set_pose

back_to_normal:
        lda #$A337
        sta move_handler
        lda #$E913
        sta input_handler
        rts

roll_pose:
        lda spin
        beq @still
        bmi :+
        lda #$001E
        jmp set_pose
:       lda #$001F
        jmp set_pose
@still: lda facing
        and #$00FF
        cmp #4
        beq :+
        lda #$001D
        jmp set_pose
:       lda #$0041
        jmp set_pose

; Which way to roll. Only decided again when the direction buttons change.
steer:  lda held
        and #$0F00
        cmp last_pad
        beq @done
        sta last_pad
        cmp #0
        beq @set
        lda side
        inc a
        and #3
        jsr is_held
        bne @plus
        lda side
        dec a
        and #3
        jsr is_held
        bne @minus
        lda side
        and #1
        beq @set                ; floor or ceiling, up or down: stay (A = 0)
        lda side                ; wall: towards it climbs, away from it goes down
        jsr is_held
        beq @away
        lda side
        cmp #1
        beq @plus
@minus: lda #$FFFF
        bra @set
@away:  lda side
        cmp #1
        beq @minus
@plus:  lda #1
@set:   sta spin
@done:  rts

is_held:
        asl a
        tax
        lda held
        and a:.loword(pad_bits),x
        rts
pad_bits: .word $0400, $0100, $0800, $0200

; ---- roll one pixel
step:   lda side
        clc
        adc spin
        and #3
        sta ahead
        jsr shift
        lda ahead
        jsr edge_hit
        bcs @blocked
        lda side                ; follow the surface down a slope
        jsr shift
        lda side
        jsr edge_hit
        bcs @undo
        lda side
        jsr shift
        lda side
        jsr edge_hit
        bcs @undo
        lda side                ; nothing there: round the corner
        eor #2
        jsr shift
        lda ahead
        eor #2
        sta side
        rts
@undo:  lda side
        eor #2
        jmp shift
@blocked:
        lda side                ; up a slope
        eor #2
        jsr shift
        lda ahead
        jsr edge_hit
        bcs @wall
        lda side
        eor #2
        jsr edge_hit
        bcs @wall
        rts
@wall:  lda side
        jsr shift
        lda ahead
        eor #2
        jsr shift
        lda ahead               ; a wall ahead becomes the surface
        sta side
        rts

; Move the tested ball one pixel in direction A
shift:  asl a
        tax
        lda cx
        clc
        adc a:.loword(dir_x),x
        sta cx
        lda cy
        clc
        adc a:.loword(dir_y),x
        sta cy
        rts
dir_x:  .word 0, 1, 0, $FFFF
dir_y:  .word 1, 0, $FFFF, 0

; Carry set if the ball's edge in direction A is inside something solid
edge_hit:
        asl a
        asl a
        asl a
        asl a                   ; 16 bytes for each direction
        sta count
@next:  ldx count
        lda a:.loword(edge_points),x
        cmp #$7FFF
        beq @free
        clc
        adc cx
        sta px
        lda a:.loword(edge_points)+2,x
        clc
        adc cy
        sta py
        txa
        clc
        adc #4
        sta count
        jsr point_hit
        bcc @next
        rts
@free:  clc
        rts
.define M7 $FFF9
edge_points:
        .word M7,6,  0,6,  6,6,  $7FFF,0
        .word 6,M7,  6,0,  6,6,  $7FFF,0
        .word M7,M7, 0,M7, 6,M7, $7FFF,0
        .word M7,M7, M7,0, M7,6, $7FFF,0

; Carry set if the point px, py is solid
point_hit:
        lda py
        lsr a
        lsr a
        lsr a
        lsr a
        sep #$20
        sta $4202
        lda room_width
        sta $4203
        rep #$20
        lda px
        lsr a
        lsr a
        lsr a
        lsr a
        clc
        adc $4216
        tay
        asl a
        tax
        lda level,x
        and #$F000
        cmp #$B000
        beq @special
        cmp #$8000
        bcs @end                ; carry is the answer
        cmp #$1000
        beq @slope
        clc
@end:   rts
@special:
        tyx
        lda bts,x
        and #$00FF
        cmp #$0045              ; an item: roll into it
        beq :+
        sec
        rts
:       tya
        sta touched
        clc
        rts
@slope: tyx
        lda bts,x
        and #$00FF
        sta $16
        and #$001F
        cmp #5
        bcc @half
        asl a
        asl a
        asl a
        asl a
        sta $18
        lda px
        and #$000F
        pha
        lda $16
        and #$0040
        beq :+
        pla
        eor #$000F
        bra :++
:       pla
:       ora $18
        tax
        lda slope_tops,x
        and #$001F
        sta $18
        lda $16
        and #$0080
        beq :+
        lda py
        eor #$000F
        bra :++
:       lda py
:       and #$000F
        cmp $18
        rts
@half:  sec                     ; half blocks count as whole ones
        rts
