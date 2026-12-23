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

START           = $0100         ; slower than this she just stops
FASTEST         = $0400
STANCE          = $0090         ; feet come together again below this
STOP            = $0040
FRICTION        = $0012
BRAKE           = $002C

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
        lda glide_dir
        lsr a
        lsr a                   ; 2 right, 1 left
        eor #3
        jsr set_pose
        lda #$E90E              ; the buttons wait
        sta input_handler
:       lda #1
        sta sliding
        bra @move
:       lda facing
        and #$00FF
        cmp glide_dir
        beq :--
        jmp slide_stop

@active:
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
        bra :++
:       stz $0B02
        jsr $9350
:       lda glide               ; stay on ground that falls away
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

; ---- the stance: her upper body over braced legs, with chips of ice flying.
; The pictures of the legs, the chips and their arrangement come from build.py, bank $92.
slide_draw:
        php
        rep #$30
        lda move_type
        and #$00FF
        bne @plain
        lda glide
        cmp #STANCE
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
        ldy #0                  ; how much lower the upper body is
        lda held                ; aiming or shooting: as the game draws it
        and btn_shot
        bne @asis
        lda pose
        cmp #3
        bcs @asis
        lda sliding
        lsr a
        beq :+
        ldy #3
:       lda facing
        and #$0004
        lsr a
        lsr a
        clc
        adc #$0053              ; twisted, looking over the shoulder
        sta pose
        stz frame
        bra @body
@asis:  jsr $C663               ; the cannon
        ldy #0
@body:  phy
        jsl $928000             ; pictures of both halves
        lda pose
        asl a
        tax
        phx
        jsr $8C1F               ; place on the screen
        plx
        lda $929263,x
        clc
        adc frame
        pha
        lda oam_y
        clc
        adc 3,s
        tay
        ldx oam_x
        pla
        jsl $8189AE
        ldy #.loword(LEGS)
        plx
        beq :+
        ldy #.loword(LEGS + 7)
:       sty $0721               ; other legs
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
