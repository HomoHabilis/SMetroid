; Ice: Samus keeps gliding when she stops running or lands at speed, braced like a skier with both
; feet across the direction of travel.
;   Away from the travel   brake harder     Direction of travel   run on without losing speed
;   Jump, aim, shoot       as usual

pose            = $0A1C
frame           = $0A96
facing          = $0A1E         ; low byte: 8 right, 4 left
move_type       = $0A1F
draw_handler    = $0A5C
input_handler   = $0A60
held            = $8B
btn_shot        = $09B2
x_pos           = $0AF6
y_pos           = $0AFA
clock           = $05B6
oam_x           = $0B04
oam_y           = $0B06

glide           = $7FFE20       ; speed kept, in 1/256 pixels
glide_dir       = $7FFE22       ; low byte of "facing" when it was gained
sliding         = $7FFE24       ; 0 no, 1 gliding, 2 braking
turned          = $7FFE26       ; how far she is into the stance: 0 not, 6 gliding, 16 braking

START           = $0100         ; slower than this she just stops
FASTEST         = $0400
STANCE          = $00C0         ; feet come together again below this
STOP            = $0040
FRICTION        = $0012
BRAKE           = $0022

.import set_pose, send, put
.export slide_try, slide_stop

.a16
.i16
.segment "BANK90"

; Called after a normal movement
slide_try:
        ldx $079D               ; the rooms with ice, one bit each
        lda #ICE_ROOMS << 1
:       lsr a
        dex
        bpl :-
        lsr a
        bcs @ice
        lda sliding
        bne :+
        rts
:       jmp slide_stop
@ice:   lda move_type
        and #$00FF
        tax
        jsl $B30000 + settle
        lda sliding
        beq :+
        jmp @active
:
        cpx #0
        beq :+
        cpx #14                 ; turning on the ground
        bne :++
:       jmp @stopped
:
        ; remember the speed while she runs or is in the air
        ldy #0
        cpx #1
        bne :+
        lda held                ; no direction pressed: the game would let her run on a little
        bit #$0300
        bne @gain
        ldx #14
        bra @stopped
:       cpx #2
        beq @gain
        cpx #3
        beq @gain
        cpx #6
        bne @keep
@gain:  lda $0B41               ; both speeds as 8.8 numbers
        and #$FF00
        sta $12
        lda $0B45
        and #$00FF
        ora $12
        sta $12
        lda $0B45
        and #$FF00
        sta $14
        lda $0B49
        and #$00FF
        ora $14
        clc
        adc $12
        cmp #FASTEST
        bcc :+
        lda #FASTEST
:       tay
        lda facing
        and #$00FF
        sta glide_dir
@keep:  tya
        sta glide
@quit:  rts

@stopped:
        lda glide
        cmp #START
        bcs :+
        rts
:       cpx #14                 ; turning back on ice is braking: keep facing ahead until slow
        bne :++
        jsr ahead
:       lda #1
        sta sliding
        bra @move
:       lda facing
        and #$00FF
        cmp glide_dir
        beq :--
        jmp slide_stop

@active:
        cpx #14                 ; back is pressed while she glides: brake
        bne :+
        jsr ahead
        bra @move
:
        cpx #0
        beq @move
        cpx #5                  ; crouching slides too
        beq @move
        cpx #15
        beq @move
        cpx #1
        beq @on
        cpx #2
        beq @on
        cpx #3
        bne @end
@on:    lda facing              ; running or jumping on: hand the speed back to the game
        and #$00FF
        cmp glide_dir
        bne @end
        lda glide
        xba
        and #$00FF
        sta $0B46
        lda glide
        xba
        and #$FF00
        sta $0B48
@end:   jmp slide_stop

@move:  lda x_pos
        pha
        lda y_pos
        pha
        lda glide
        xba
        and #$FF00
        sta $14
        lda glide
        xba
        and #$00FF
        sta $12
        lda glide_dir
        cmp #8
        bne :+
        lda #1
        sta $0B02
        jsr $93B1               ; move right, stopping at walls and following slopes
        bra @moved
:       lda $12                 ; this one wants a negative distance
        eor #$FFFF
        sta $12
        lda $14
        eor #$FFFF
        inc a
        sta $14
        bne :+
        inc $12
:       stz $0B02
        jsr $9350
@moved: lda glide               ; stay on ground that falls away
        xba
        and #$00FF
        inc a
        sta $12
        stz $14
        jsr $9440
        pla
        sta $14                 ; height before
        pla
        cmp x_pos
        bne :+
        lda glide
        cmp #START
        bcs slide_stop          ; a wall
:       lda y_pos
        cmp $14
        beq @flat
        bpl @down
        lda #BRAKE              ; uphill costs more
        bra @slow
@flat:  lda #FRICTION
        bra @slow
@down:  lda #0
@slow:  sta $12
        lda #1
        sta sliding
        lda glide_dir           ; back is held: brake
        cmp #8
        beq :+
        lda #$0100
        bra :++
:       lda #$0200
:       and held
        beq :+
        lda #2
        sta sliding
        lda #BRAKE
        sta $12
        ldy #$E90E
        bra :++
:       ldy #$E913
:       lda held
        bit $09B4               ; jumping is always possible
        beq :+
        ldy #$E913
:       sty input_handler
        lda glide
        sec
        sbc $12
        bcc slide_stop
        cmp #STOP
        bcc slide_stop
        sta glide
        lda #.loword(slide_draw)
        sta draw_handler
        rts

slide_stop:
        lda #0
        sta sliding
        sta glide
        sta turned
        lda #$E90E
        cmp input_handler
        bne :+
        lda #$E913
        sta input_handler
:       lda draw_handler
        cmp #.loword(slide_draw)
        bne :+
        lda #$EB52
        sta draw_handler
:       rts

ahead:                          ; face the way she glides
        lda glide_dir
        lsr a
        lsr a                   ; 2 right, 1 left
        eor #3
        jsr set_pose
        lda #$E90E              ; the buttons wait
        sta input_handler
        rts

; ---- the stance: her upper body over braced legs, with chips of ice flying.
; The pictures of the legs, the chips and their arrangement come from build.py, bank $92.
slide_draw:
        php
        rep #$30
        lda move_type
        and #$00FF
        bne @plain
        jsl $B30000 + slide_turn
        bcs @stance
@plain: jsr $EB52
        plp
        rts
@stance:
        jsr $BAFC
        jsr $8A4C
        jsr chips
        lda $18AA               ; blinks after being hurt
        bne @visible
        lda $18A8
        beq @visible
        lda clock
        lsr a
        bcc @visible
        jmp @done
@visible:
        lda pose
        pha
        lda frame
        pha
        jsl $B30000 + slide_step
        pha
        lda held                ; aiming or shooting: as the game draws it
        and btn_shot
        bne @asis
        lda pose
        cmp #3
        bcs @asis
        lda facing
        and #$0004
        lsr a
        lsr a
        clc
        adc #$0053
        sta pose
        asl a
        tax
        stz frame
        jsr $8C1F               ; place on the screen
        lda 1,s
        tax
        jsl $B30000 + slide_body
        bra @body
@asis:  jsr $C663               ; the cannon
        lda pose
        asl a
        tax
        jsr $8C1F
        ldx oam_x
        ldy oam_y
@body:  phx
        phy
        jsl $928000             ; pictures of both halves
        lda pose
        asl a
        tax
        lda $929263,x
        clc
        adc frame
        ply
        plx
        jsl $8189AE
        pla
        clc
        adc #.loword(SLIDE_STEPS)
        sta $0721               ; other legs
        pla
        sta frame
        pla
        sta pose
        ldy #.loword(LEG_MAPS)
        lda facing
        bit #$0004
        beq :+
        ldy #.loword(LEG_MAPS + 22)
:       lda #$0800
        jsr put
@done:  jsr $87BD
        plp
        rts

chips:  ldy #.loword(CHIP_TILES)
        jsr send
        lda facing
        and #$0004
        asl a
        asl a
        sta $12
        lda clock               ; sixteen steps of flight for each direction, 32 bytes each
        and #$000F
        ora $12
        xba
        lsr a
        lsr a
        lsr a
        adc #.loword(CHIP_MAPS)
        tay
        lda #$0200
        jmp put

; These two only count, so they live where there is room.
.segment "BANKB3"

; Braking undoes a turn. The game must not take that turn for the pose before this one, or
; the next turn finds no picture for it and she freezes. X is the kind of movement, and is kept.
settle: cpx #14
        beq :+
        lda $0A23
        and #$00FF
        cmp #14
        bne :+
        lda pose
        sta $0A20
        lda facing
        sta $0A22
:       rtl
slide_turn:                     ; carry: draw the stance
        lda glide               ; go one step towards the stance for this moment
        cmp #STANCE
        bcs :+
        lda turned
        sbc #1                  ; two back, the carry is clear
        beq @none
        bmi @none
        bra @step
:       lda sliding
        lsr a
        lda #6
        bcs :+
        lda #16
:       cmp turned
        beq @yes
        lda turned
        bcc :+
        inc a
        bra @step
:       dec a
@step:  sta turned
@yes:   sec
        rtl
@none:  clc
        rtl

slide_step:                     ; A: place of the picture in SLIDE_STEPS
        lda turned              ; which picture: 3 to 6 and 11 to 14 repeat
        lsr a
        cmp #3
        bcc @one
        bne :+
        lda clock
        lsr a
        lsr a
        lsr a
        and #3
        clc
        adc #3
        bra @one
:       clc
        adc #3
        cmp #11
        bcc @one
        lda clock
        lsr a
        and #3
        clc
        adc #11
@one:   asl a
        asl a
        asl a                   ; 16 bytes each: 7 for the legs, then pose, frame, x and y of the upper body
        asl a
        rtl

slide_body:                     ; her upper body for picture X: sets pose and frame, X and Y: place on the screen
        lda f:$920000 + SLIDE_STEPS + 9,x
        sta frame
        lda facing              ; the poses for the left follow those for the right
        and #$0004
        lsr a
        lsr a
        clc
        adc f:$920000 + SLIDE_STEPS + 7,x
        sta pose
        lda facing
        bit #$0004
        beq :+
        lda oam_x
        sec
        sbc f:$920000 + SLIDE_STEPS + 11,x
        bra :++
:       lda oam_x
        clc
        adc f:$920000 + SLIDE_STEPS + 11,x
:       pha
        lda oam_y
        clc
        adc f:$920000 + SLIDE_STEPS + 13,x
        tay
        plx
        rtl
