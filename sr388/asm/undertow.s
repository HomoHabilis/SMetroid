; The Undertow (pictures: undertow.py), the great serpent of the cistern. The first enemy of the room is its head, the next
; three are the clots it spits. The twelve joints of its neck are no enemies, only places and pictures kept in the memory
; of enemies that the room does not have: as enemies they would cost too much time. Its hide holds: it can only be hurt while the
; mouth is open, when it spits and for a while after it has struck. Now and then it dives, the water rises over the shores,
; and it hunts along the surface; whoever hangs from the rings is out of its reach.
index   = $0E54
e_x     = $0F7A
e_xs    = $0F7C
e_y     = $0F7E
e_ys    = $0F80
e_props = $0F86
e_health = $0F8C
e_map   = $0F8E
e_loop  = $0F90
e_instr = $0F92
e_timer = $0F94
e_colour = $0F96
e_tiles = $0F98
NEXT    = $40
; the head's own
state   = $0FA8
count   = $0FAA
goal_x  = $0FAC
goal_y  = $0FAE
vx      = $0FB0                 ; 1/256 pixels
vy      = $0FB2
face    = $0FB4                 ; 0 looks right, 2 left
turn    = $0FB6                 ; which attack is next
; more of it, in the memory of enemies that are not there
off     = state + 17 * NEXT      ; from the end of the neck to the middle of the skull
snake   = state + 17 * NEXT + 2  ; the body follows the head's path instead of reaching up from the ground
now     = state + 17 * NEXT + 4  ; place in the path
laps    = state + 17 * NEXT + 6
p_x     = state + 18 * NEXT      ; the bow of the upper neck: where it bends
p_y     = state + 18 * NEXT + 2
q_x     = state + 18 * NEXT + 4  ; where it ends
q_y     = state + 18 * NEXT + 6
t_i     = state + 18 * NEXT + 8  ; place in the path of the joint
sound   = state + 18 * NEXT + 10 ; its health when it last shut its mouth
m_x     = state + 19 * NEXT      ; where the bow begins, and the straight lower part ends
m_y     = state + 19 * NEXT + 2
old_x   = state + 19 * NEXT + 4
old_y   = state + 19 * NEXT + 6
aim_x   = state + 19 * NEXT + 8 ; where it strikes
aim_y   = state + 19 * NEXT + 10
low_x   = state + 19 * NEXT + 12 ; where the lower part begins, in sixteenths
low_y   = state + 19 * NEXT + 14
; a clot's
flying  = $0FA8

path    = $7FFC00               ; 128 places of the head
s_x     = $0AF6
s_y     = $0AFA
clock   = $05B6
beaten  = $7ED87E               ; bit 2
water   = $1978                 ; its height, where it goes, how fast, frames to wait
water_to = $197A
water_v = $197C
water_t = $1980

LIFE    = 10000                 ; the game must not see its health run out: it is beaten below this
HALF    = 10450
JOINTS  = 12
FIRST   = 4 * NEXT              ; the first joint, and what comes after the last one
AFTER   = FIRST + JOINTS * NEXT
THICK   = 10 * NEXT             ; from this one on they are thick
CLOTS   = NEXT                  ; the first clot's offset
ROOT_X  = 256
ROOT_Y  = 512
LOW     = 424                   ; the water between the attacks, and at its highest
HIGH    = 330
NECK    = 36

.a16
.i16
.segment "BANKAC"
.export under_init, under_main, under_shot, under_touch, clot_init, clot_main, clot_shot, ac_common

ac_common: .res $50             ; see listener.s
i_goto: lda a:$0000,y
        tay
        rtl
i_stay: dey
        dey
        tya
        sta e_instr,x
        pla
        pea $C2AE
        rtl

; shows list A in enemy X; goes on if it is shown already
begin:  cmp e_loop,x
        beq :+
        sta e_loop,x
        sta e_instr,x
        lda #1
        sta e_timer,x
:       rts
.macro show list                ; two lists: looking right and left
        ldy face
        lda a:.loword(list),y
        ldx #0
        jsr begin
.endmacro
.macro noise n
        lda #n
        jsl $8090CB
.endmacro
.macro quake n
        lda #$000A
        sta $183E
        lda #n
        sta $1840
.endmacro

; ---- the head
under_init:
        stz state
        stz e_loop
        stz vx
        stz vy
        stz turn
        stz snake
        stz now
        lda #2
        sta face
        lda #NECK
        sta off
        lda #ROOT_X
        sta e_x
        sta goal_x
        lda #600
        sta e_y
        sta goal_y
        show l_shut
        jsr fill_path
        lda beaten
        bit #4
        beq :+
        lda #GONE
        sta state
        lda e_props
        ora #$0500
        sta e_props
        lda #600                ; the cistern has run dry
        sta water
        rtl
:       jsl shut_exit | $820000
        lda e_props             ; the head is drawn there too
        ora #$0100
        sta e_props
        lda #.loword(draw_neck)
        sta $178C
        lda #$00AC
        sta $178E
        rtl

fill_path:
        ldx #508
:       lda e_x
        sta f:path,x
        lda e_y
        sta f:path+2,x
        dex
        dex
        dex
        dex
        bpl :-
        rts

under_main:
        lda state
        cmp #DYING
        bcs @go
        lda e_health
        cmp #LIFE
        bcs @go
        lda #DYING              ; beaten
        sta state
        lda #230
        sta count
        lda e_props
        ora #$0400
        sta e_props
        lda e_x
        sta goal_x
        lda e_y
        sec
        sbc #30
        sta goal_y
        noise $002E
@go:    lda state
        asl a
        tax
        jsr (.loword(table),x)
        lda state
        cmp #GONE
        bcs @end
        jsr move
        jsr note_path
        jsr neck
@end:   rtl
table:  .word .loword(asleep), .loword(rising), .loword(hover), .loword(spitting), .loword(rearing), .loword(striking), .loword(caught)
        .word .loword(diving), .loword(flooding), .loword(hunting), .loword(ebbing), .loword(dying), .loword(nothing)
ASLEEP = 0
RISING = 1
HOVER = 2
SPITTING = 3
REARING = 4
STRIKING = 5
CAUGHT = 6
DIVING = 7
FLOODING = 8
HUNTING = 9
EBBING = 10
DYING = 11
GONE = 12
nothing: rts

; until Samus has come down to the water
asleep: lda s_y
        cmp #270
        bcc @end
        lda #RISING
        sta state
        lda #200
        sta count
        jsl shut_entry | $820000
        quake 90
        lda #5
        jsl $808FC1
        noise $002D
@end:   rts

rising: lda count
        cmp #150
        bcs @wait
        lda #ROOT_X
        sta goal_x
        lda #250
        sta goal_y
@wait:  lda count
        cmp #70
        bne :+
        show l_wide
        noise $002D
        quake 30
:       lda count
        cmp #20
        bne :+
        show l_shut
:       dec count
        bne :+
        jmp rest
:       rts

; back to waiting, shorter when it is hurt
rest:   lda #HOVER
        sta state
        lda e_health
        sta sound
        lda #84
        ldy e_health
        cpy #HALF
        bcs :+
        lda #46
:       sta count
        show l_shut
        rts

; over the water, a head's length from Samus
hover:  jsr look
        lda s_x
        cmp #ROOT_X
        bcs :+
        adc #108
        bra :++
:       sbc #108
:       jsr within
        sta goal_x
        lda clock
        lsr a
        lsr a
        and #$001E
        tay
        lda s_y
        sec
        sbc #40
        clc
        adc a:.loword(sway),y
        cmp #210
        bcs :+
        lda #210
:       cmp #350
        bcc :+
        lda #350
:       sta goal_y
        dec count
        bne @end
        inc turn
        lda turn
        and #3
        asl a
        ldy e_health
        cpy #HALF
        bcs :+
        adc #8
:       tay
        lda a:.loword(plan),y
        sta state
        cmp #SPITTING
        beq @spit
        cmp #DIVING
        beq @dive
        lda #34                 ; it draws back before it strikes
        sta count
        lda e_y
        sec
        sbc #44
        sta goal_y
        lda face
        bne :+
        lda e_x
        sec
        sbc #46
        bra :++
:       lda e_x
        clc
        adc #46
:       sta goal_x
        show l_half
        noise $005E
@end:   rts
@spit:  lda #92
        sta count
        show l_half
        noise $002F
        rts
@dive:  lda #80
        sta count
        lda #620
        sta goal_y
        lda #ROOT_X
        sta goal_x
        noise $002D
        rts
plan:   .word REARING, SPITTING, REARING, DIVING        ; the second one comes first
        .word SPITTING, REARING, REARING, DIVING
sway:   .word 0, 3, 6, 8, 9, 8, 6, 3, 0, .loword(-3), .loword(-6), .loword(-8), .loword(-9), .loword(-8), .loword(-6), .loword(-3)

within: cmp #150
        bcs :+
        lda #150
:       cmp #362
        bcc :+
        lda #362
:       rts

look:   lda s_x
        cmp e_x
        lda #0
        bcs :+
        lda #2
:       sta face
        rts

spitting:
        jsr look
        jsr enough
        bcs :+
        dec count
        bne :+
        jmp rest
:       lda count
        cmp #64
        bne :+
        show l_wide
        lda count
:       ldy #0
        cmp #60
        beq @one
        iny
        cmp #46
        beq @one
        iny
        cmp #32
        beq @one
        lda count               ; the picture turns with it
        cmp #64
        bcs :+
        show l_wide
        rts
:       show l_half
        rts
@one:   jmp throw

; it strikes where she was a moment before: whoever moves when the jaws open wide gets away
rearing:
        lda count
        cmp #14
        bne :+
        lda s_x
        sta aim_x
        lda s_y
        sta aim_y
        show l_wide
        noise $002D
:       dec count
        bne @end
        lda #STRIKING
        sta state
        lda #16
        sta count
        lda aim_x
        cmp #64
        bcs :+
        lda #64
:       cmp #448
        bcc :+
        lda #448
:       sec
        sbc e_x                 ; there in 16 frames
        jsr times16
        sta vx
        lda aim_y
        cmp #240
        bcs :+
        lda #240
:       cmp #392
        bcc :+
        lda #392
:       sec
        sbc e_y
        jsr times16
        sta vy
@end:   rts
times16:
        asl a
        asl a
        asl a
        asl a
        rts

striking:
        dec count
        bne @end
        lda #CAUGHT
        sta state
        lda #84
        ldy e_health
        cpy #HALF
        bcs :+
        lda #64
:       sta count
        stz vx
        stz vy
        lda e_x
        sta goal_x
        lda e_y
        sta goal_y
        quake 18
        noise $0025
@end:   rts

caught: jsr enough
        bcs :+
        dec count
        beq :+
        rts
:       jmp rest
; carry: it has been hurt so much since it opened its mouth that it shuts it
enough: lda sound
        sec
        sbc e_health
        cmp #350
        rts

; down, and then the water comes up
diving: dec count
        bne @end
        lda #FLOODING
        sta state
        lda #230
        sta count
        lda #1
        sta snake
        jsr fill_path
        lda #HIGH
        ldy #.loword(-$0080)
        jsr flow
        quake 200
        noise $0018
@end:   rts

; the water goes to A at speed Y
flow:   sta water_to
        sty water_v
        lda #1
        sta water_t
        rts

flooding:
        dec count
        bne @end
        lda #HUNTING
        sta state
        lda #3
        ldy e_health
        cpy #HALF
        bcs :+
        lda #5
:       sta laps
        lda #470
        sta e_y
        lda s_x                 ; first away from her, so that it is seen
        cmp #ROOT_X
        lda #0
        bcc :+
        lda #2
:       sta face
        show l_shut
        noise $002D
@end:   rts

; along the surface and back, and down before the walls
hunting:
        lda e_x
        cmp #120
        bcc @deep
        cmp #392
        bcs @deep
        lda #HIGH-8
        bra :+
@deep:  lda #410
:       sta goal_y
        lda #$0340
        ldy face
        beq :+
        lda #.loword(-$0340)
:       sta vx
        lda e_x
        ldy face
        beq @right
        cmp #54
        bcs @on
        stz face
        bra @lap
@right: cmp #458
        bcc @on
        lda #2
        sta face
@lap:   dec laps
@on:    lda laps
        bne @show
        lda e_x                 ; enough: down in the middle
        cmp #230
        bcc @show
        cmp #282
        bcs @show
        lda #EBBING
        sta state
        lda #150
        sta count
        lda #ROOT_X
        sta goal_x
        lda #620
        sta goal_y
        lda #LOW
        ldy #$0100
        jsr flow
        rts
@show:  lda e_x                 ; its jaws open where it passes under the rings
        cmp #150
        bcc @shut
        cmp #362
        bcs @shut
        show l_half
        rts
@shut:  show l_shut
        rts

ebbing: dec count
        bne @end
        stz snake
        lda #RISING
        sta state
        lda #150
        sta count
@end:   rts

dying:  lda clock
        and #$0003
        bne :+
        lda e_x                 ; it writhes
        eor #6
        sta e_x
:       show l_wide
        lda count
        cmp #70
        bcs :+
        lda #640                ; and sinks
        sta goal_y
:       lda count
        and #$0007
        bne @on
        jsl $808111             ; on any part of it
        and #$0007
        xba
        lsr a
        lsr a
        beq :+                  ; (joints 4 to 10)
        clc
        adc #FIRST - NEXT
:       tay
        lda $05E5
        and #$001F
        sec
        sbc #16
        clc
        adc a:e_x,y
        sta $12
        lda a:e_y,y
        sta $14
        lda #$0003
        jsr explode
        noise $0025
@on:    dec count
        bne @end
        lda #GONE
        sta state
        lda e_props
        ora #$0500
        sta e_props
        lda beaten
        ora #4
        sta beaten
        lda #600                ; the cistern runs dry
        ldy #$0100
        jsr flow
        jsl open_both | $820000
        ldy #10                 ; what it leaves behind
@drop:  phy
        lda a:.loword(drop_x),y
        sta $12
        lda #400
        sta $14
        lda $0F78
        jsl $A0920E
        ply
        dey
        dey
        bpl @drop
        lda #3
        jsl $808FC1
@end:   rts
drop_x: .word 60, 84, 108, 400, 424, 448

explode:                        ; A = kind, at $12, $14
        sta $16
        stz $18
        jsl $B4BC26
        rts

; ---- moving
move:   lda state
        cmp #STRIKING
        beq @go                 ; straight
        cmp #HUNTING
        beq @up
        lda goal_x
        sec
        sbc e_x
        ldy vx
        jsr pull
        sta vx
@up:    lda goal_y
        sec
        sbc e_y
        ldy vy
        jsr pull
        sta vy
@go:    lda vx
        and #$00FF
        xba
        clc
        adc e_xs
        sta e_xs
        lda vx
        jsr whole
        adc e_x
        sta e_x
        lda vy
        and #$00FF
        xba
        clc
        adc e_ys
        sta e_ys
        lda vy
        jsr whole
        adc e_y
        sta e_y
        rts
whole:  xba                     ; keeps the carry
        and #$00FF
        bit #$0080
        beq :+
        ora #$FF00
:       rts

; the speed (Y) towards something A pixels away: a sixteenth of the way, taken up softly
pull:   sty $12
        cmp #$8000
        bcs @minus
        cmp #64
        bcc :+
        lda #64
:       bra @on
@minus: cmp #.loword(-64)
        bcs @on
        lda #.loword(-64)
@on:    jsr times16
        sec
        sbc $12                 ; an eighth of the difference
        jsr half
        jsr half
        jsr half
        clc
        adc $12
        rts
half:   cmp #$8000
        ror a
        rts

note_path:
        lda now
        clc
        adc #4
        and #$01FF
        sta now
        tax
        lda e_x
        sta f:path,x
        lda e_y
        sta f:path+2,x
        rts

; ---- the neck
neck:   lda e_x
        sta old_x
        lda e_y
        sta old_y
        lda snake
        beq @bow
        jmp follow
@bow:   lda clock               ; the upper and the lower half take turns: together they would slow the game down
        lsr a
        bcc @high
        jmp @low
@high:  lda #NECK               ; its end changes sides when the head turns
        ldy face
        beq :+
        lda #.loword(-NECK)
:       cmp off
        beq @there
        sec
        sbc off
        bmi :+
        lda off
        clc
        adc #6
        sta off
        bra @there
:       lda off
        sec
        sbc #6
        sta off
@there: lda e_x
        sec
        sbc off
        sta q_x
        lda e_y
        clc
        adc #6
        sta q_y
        lda e_x                 ; the lower part leans half as far as the head, and back from where it looks
        sec
        sbc #ROOT_X
        jsr half
        clc
        adc #ROOT_X
        sec
        sbc off
        sta m_x
        sec
        sbc #ROOT_X
        jsr half
        jsr half
        clc
        adc m_x
        sta p_x
        lda e_y
        sec
        sbc #24
        sta p_y
        lda e_y
        clc
        adc #72
        cmp #ROOT_Y-20
        bcc :+
        lda #ROOT_Y-20
:       sta m_y
; from the head down. All in sixteenths of a pixel, and only by adding: this runs in every frame.
; The bow q, p, m in six steps: the first step is (p-q)/3 + (q-2p+m)/36, and each next one (q-2p+m)/18 longer
        lda q_x
        ldy p_x
        ldx m_x
        jsr bow
        sta $28                 ; how the step grows
        sty $2C                 ; the step
        lda q_y
        ldy p_y
        ldx m_y
        jsr bow
        sta $2A
        sty $2E
        lda q_x
        jsr times16
        sta $30
        lda q_y
        jsr times16
        sta $32
        ldx #FIRST
@upper: lda $30                 
        jsr sixteenth
        sta $18
        lda $32
        jsr sixteenth
        sta $1A
        jsr place
        lda $30
        clc
        adc $2C
        sta $30
        lda $32
        clc
        adc $2E
        sta $32
        lda $2C
        clc
        adc $28
        sta $2C
        lda $2E
        clc
        adc $2A
        sta $2E
        txa
        clc
        adc #NEXT
        tax
        cpx #THICK
        bne @upper
        lda $30
        sta low_x
        lda $32
        sta low_y
        rts
@low:   lda e_x + THICK - NEXT
        sta old_x
        lda e_y + THICK - NEXT
        sta old_y
        lda low_x
        sta $30
        lda low_y
        sta $32
        ldx #THICK
        lda #ROOT_X             ; and straight down to the root, six steps again
        sec
        sbc m_x
        jsr sixth
        sta $2C
        lda #ROOT_Y
        sec
        sbc m_y
        jsr sixth
        sta $2E
@lower: lda $30
        jsr sixteenth
        sta $18
        txa                     ; it is never quite still
        lsr a
        lsr a
        lsr a
        lsr a
        clc
        adc clock
        lsr a
        lsr a
        and #$001E
        tay
        lda a:.loword(sway),y
        jsr half
        clc
        adc $18
        sta $18
        lda $32
        jsr sixteenth
        sta $1A
        jsr place
        lda $30
        clc
        adc $2C
        sta $30
        lda $32
        clc
        adc $2E
        sta $32
        txa
        clc
        adc #NEXT
        tax
        cpx #AFTER
        bne @lower
        rts

; from A by way of Y to X: the growth of the step in A, the first step in Y
bow:    sty $14
        stx $16
        sec
        sbc $14
        sta $12                 ; q - p
        lda $16
        sec
        sbc $14
        clc
        adc $12                 ; q - 2p + m, times 16 / 18
        sta $16
        jsr half
        jsr half
        jsr half
        eor #$FFFF
        sec
        adc $16
        sta $16
        jsr half                ; half of that belongs to the first step
        sta $18
        lda #0                  ; and (p - q) * 16 / 3
        sec
        sbc $12
        sta $12
        asl a
        asl a
        clc
        adc $12
        sta $14
        lda $12
        jsr half
        jsr half
        clc
        adc $14
        clc
        adc $18
        tay
        lda $16
        rts
sixth:  sta $12                 ; A * 16 / 6
        asl a
        sta $14
        lda $12
        jsr half
        clc
        adc $14
        sta $14
        lda $12
        jsr half
        jsr half
        jsr half
        clc
        adc $14
        rts
sixteenth:
        jsr half
        jsr half
        jsr half
        jmp half

; joint X to $18, $1A, with the picture for its slant
place:  lda $18
        sta e_x,x
        lda $1A
        cmp #ROOT_Y-22          ; in the ground, not to be drawn
        bcc :+
        lda #700
:       sta e_y,x
        lda $18                 ; upright or level?
        sec
        sbc old_x
        bpl :+
        eor #$FFFF
        inc a
:       sta $1C
        lda $1A
        sec
        sbc old_y
        bpl :+
        eor #$FFFF
        inc a
:       cmp $1C
        lda #0
        bcc :+
        lda #4
        clc
:       cpx #THICK
        bcc :+
        adc #7                  ; (the carry is set, here and below)
        cpx #THICK
        bne :+
        adc #7
:       ora face
        tay
        lda a:.loword(joints),y
        sta e_map,x
        lda $18
        sta old_x
        lda $1A
        sta old_y
        rts

; each joint where the head was a moment ago
follow: ldx #FIRST
        lda now
        sec
        sbc #40
        and #$01FF
        sta t_i
@joint: phx
        ldx t_i
        lda f:path,x
        sta $18
        lda f:path+2,x
        sta $1A
        plx
        jsr place
        lda #20
        cpx #THICK - NEXT
        bcc :+
        lda #32
:       eor #$FFFF
        sec
        adc t_i
        and #$01FF
        sta t_i
        txa
        clc
        adc #NEXT
        tax
        cpx #AFTER
        bne @joint
        rts

under_touch:
        lda state
        cmp #CAUGHT
        bne :+
        rtl                     ; its teeth are in the rock
:       jmp ac_common + $23
under_shot:
        lda e_loop              ; is its mouth open?
        cmp #.loword(l_shutr)
        beq :+
        cmp #.loword(l_shutl)
        beq :+
        jmp ac_common + $2D
:       lda #$0057
        jsl $8090CB
        rtl

; the game calls this when all enemies and Samus are drawn, so it is behind them. The game's own way to draw takes too long for
; ninety sprites: that costs a third of a frame, and the game would slow down
draw_neck:
        jsl draw_all | $EF0000
        rtl

; ---- the clots
clot_init:
        ldx index
        stz e_loop,x
        lda e_colour
        sta e_colour,x
        lda e_tiles
        sta e_tiles,x
        lda #.loword(l_clot)
        jsr begin
rest_clot:
        stz flying,x
        lda e_props,x
        ora #$0500
        sta e_props,x
        rtl

; clot Y (0 to 2) flies in a bow to Samus, or a little past her
throw:  tya
        asl a
        tay
        lda a:.loword(aside),y
        sta $1C
        tya
        lsr a
        xba
        lsr a
        lsr a
        clc
        adc #CLOTS
        tax
        lda #1
        sta flying,x
        lda e_props,x
        and #$FAFF
        sta e_props,x
        lda #20                 ; the mouth
        ldy face
        beq :+
        lda #.loword(-20)
:       clc
        adc e_x
        sta e_x,x
        lda e_y
        clc
        adc #12
        sta e_y,x
        lda s_x                 ; 48 frames: a 48th of the way is a good five 256ths each frame
        clc
        adc $1C
        sec
        sbc e_x,x
        jsr times5
        sta vx,x
        lda s_y
        sec
        sbc e_y,x
        sec
        sbc #108                ; and what it falls in that time
        jsr times5
        sta vy,x
        lda #$0020
        jsl $8090CB
        rts
aside:  .word 0, 44, .loword(-44)
times5: sta $12
        asl a
        asl a
        clc
        adc $12
        rts

clot_main:
        ldx index
        lda flying,x
        bne :+
        rtl
:       lda vy,x
        clc
        adc #$0018
        sta vy,x
        lda vx,x
        and #$00FF
        xba
        clc
        adc e_xs,x
        sta e_xs,x
        lda vx,x
        jsr whole
        adc e_x,x
        sta e_x,x
        lda vy,x
        and #$00FF
        xba
        clc
        adc e_ys,x
        sta e_ys,x
        lda vy,x
        jsr whole
        adc e_y,x
        sta e_y,x
        lda e_x,x
        cmp #52
        bcc burst
        cmp #460
        bcs burst
        lda e_y,x
        bmi :+
        cmp #408
        bcs burst
:       rtl
burst:  lda e_x,x
        sta $12
        lda e_y,x
        sta $14
        lda #$0011
        jsr explode
        ldx index
        jmp rest_clot

clot_shot:                      ; it may leave something
        ldx index
        lda flying,x
        beq :+
        lda e_x,x
        sta $12
        lda e_y,x
        sta $14
        lda $0F78,x
        jsl $A0920E
        ldx index
        jmp burst
:       rtl

.macro both name
name:   .word .loword(.ident(.concat(.string(name), "r"))), .loword(.ident(.concat(.string(name), "l")))
.endmacro
both l_shut
both l_half
both l_wide
l_shutr: .word $0040, .loword(m_shut_r), .loword(i_stay)
l_shutl: .word $0040, .loword(m_shut_l), .loword(i_stay)
l_halfr: .word $0040, .loword(m_half_r), .loword(i_stay)
l_halfl: .word $0040, .loword(m_half_l), .loword(i_stay)
l_wider: .word $0040, .loword(m_wide_r), .loword(i_stay)
l_widel: .word $0040, .loword(m_wide_l), .loword(i_stay)
joints: .word .loword(m_neck_r), .loword(m_neck_l), .loword(m_neck_up_r), .loword(m_neck_up_l), .loword(m_coil_r), .loword(m_coil_l), .loword(m_coil_up_r), .loword(m_coil_up_l)
        .word .loword(m_top_r), .loword(m_top_l), .loword(m_top_up_r), .loword(m_top_up_l)
l_clot: .word $0005, .loword(m_spit0_r), $0005, .loword(m_spit1_r), .loword(i_goto), .loword(l_clot)

.include "undertow.inc"

; what spawns objects of the room has to be in a bank below $C0 that shows them its own bytes
.segment "BANK82"
shut_exit:
        jsl $8483D7
        .byte 3, 22
        .word ROCKS_SHUT
        rtl
shut_entry:
        jsl $8483D7
        .byte 30, 6
        .word ROCKS_SHUT
        rtl
open_both:
        jsl $8483D7
        .byte 3, 22
        .word ROCKS_OPEN
        jsl $8483D7
        .byte 30, 6
        .word ROCKS_OPEN
        rtl

; see draw_neck. Y is the place of the next sprite, X where the tables are read, which lie in this bank: see undertow.py
.segment "BANKEF"
SPRITES = $0590                 ; where the next sprite goes, 4 bytes each
start   = $22
at_x    = $26                   ; its upper left corner on the screen, 56 and 48 pixels from the middle
at_y    = $28
.macro one_sprite n
        clc
        lda f:$EF0002 + 4 * n,x
        adc $18
        sta $0370 + 4 * n,y
        clc
        lda f:$EF0004 + 4 * n,x
        adc $1A
        sta $0372 + 4 * n,y
.endmacro
draw_all:
        lda state
        cmp #GONE
        bcc :+
        rtl
:       lda SPRITES
        sta start
        lda e_colour
        ldy $0F9C               ; it flashes when it is hurt
        beq :+
        ldy clock
        sty $16
        lsr $16
        lsr $16
        bcc :+
        lda #0
:       clc
        adc e_tiles
        sta $1A
        jsr head
        lda e_colour            ; only the head flashes: all of it would be too bright
        clc
        adc e_tiles
        sta $1A
        ldx #FIRST
@joint: lda e_x,x               ; 24 pixels to each side
        sec
        sbc $0911
        sta $14
        clc
        adc #24
        cmp #256 + 48
        bcs @next
        lda e_y,x
        sec
        sbc $0915
        cmp #.loword(-24)       ; (above or below it does no harm, but the game shows no lines from 256 on)
        bcs :+
        cmp #248
        bcs @next
:       xba
        and #$FF00
        clc
        adc $14
        sec
        sbc #$3038              ; the tables count from 56 pixels to the left and 48 above
        sta $18
        phx
        ldy e_map,x             ; the empty map, and then where the tables are
        lda $14
        sec
        sbc #24
        cmp #256 - 48 + 1
        bcs @side
        lda a:$0002,y
        tax
        ldy SPRITES
        cpy #$0200 - 4 * 9      ; (no more than fit)
        bcs @full
        lda f:$EF0000,x
        jsr block
        bra @drawn
@side:  lda $14
        sec
        sbc #56
        sta at_x
        lda a:$0004,y
        tax
        ldy SPRITES
        cpy #$0200 - 4 * 9
        bcs @full
        jsr by_columns
@drawn: sty SPRITES
@full:  plx
@next:  txa
        clc
        adc #NEXT
        tax
        cpx #AFTER
        beq :+
        jmp @joint
:       ldx start               ; and all of them are large
@size:  cpx SPRITES
        bcs @end                ; (also when all places were taken and begun again)
        lda f:$81859F,x
        sta $16
        txa
        and #$001F
        bne @one
        txa
        clc
        adc #$0020
        cmp SPRITES
        beq @eight
        bcs @one
@eight: tax
        lda ($16)
        ora #$AAAA
        sta ($16)
        bra @size
@one:   lda ($16)
        ora f:$8183A1,x
        sta ($16)
        inx
        inx
        inx
        inx
        bra @size
@end:   rtl

; the head, 48 pixels to each side
head:   lda e_x
        sec
        sbc $0911
        sta $14
        sec
        sbc #56
        sta at_x
        clc
        adc #56 + 48
        cmp #256 + 96
        bcs @out
        lda e_y
        sec
        sbc $0915
        sta $12
        sec
        sbc #48
        sta at_y
        clc
        adc #96
        cmp #240 + 96
        bcs @out
        ldy SPRITES             ; (no more than fit)
        cpy #$0200 - 4 * 25
        bcs @out
        lda at_y
        xba
        and #$FF00
        clc
        adc at_x
        sta $18
        ldx e_map
        lda $12                 ; (up to 32 lines above or below the screen nothing is shown)
        sec
        sbc #6
        cmp #233
        bcs @edge
        lda $14
        sec
        sbc #48
        cmp #256 - 96 + 1
        bcs @side
        lda f:$AC0002,x
        tax
        jsr quick
        bra @done
@side:  lda f:$AC0004,x
        tax
        jsr by_columns
        bra @done
@edge:  lda f:$AC0002,x
        tax
        jsr slow
@done:  sty SPRITES
@out:   rts

; at the left or right side of the screen: whole columns are left out
by_columns:
        lda f:$EF0000,x
        bne :+
        rts
:       sta $16
        lda $18
        sta $1C
        lda f:$EF0002,x
        clc
        adc at_x
        cmp #256
        bcc @on
        cmp #.loword(-15)
        bcs @part
        lda $16                 ; not to be seen
        asl a
        asl a
        sta $16
        txa
        clc
        adc $16
        clc
        adc #4
        tax
        bra by_columns
@part:  lda $18                 ; (what the place lacks on the left has been taken from the height)
        clc
        adc #$0100
        sta $1C
        phx
        tyx
        lda $16
        sta $1E
@bits:  lda f:$81859F,x
        sta $12
        lda ($12)
        ora f:$81839F,x
        sta ($12)
        inx
        inx
        inx
        inx
        dec $1E
        bne @bits
        plx
@on:    inx
        inx
@sprite:
        clc
        lda f:$EF0002,x
        adc $1C
        sta $0370,y
        clc
        lda f:$EF0004,x
        adc $1A
        sta $0372,y
        inx
        inx
        inx
        inx
        iny
        iny
        iny
        iny
        dec $16
        bne @sprite
        inx
        inx
        bra by_columns

; all blocks of a table
quick:  lda f:$EF0000,x
        bne :+
        rts
:       jsr block
        txa
        clc
        adc $16
        tax
        inx
        inx
        bra quick
; one block of A sprites. Place and picture are one addition each; written out, as counting would take as long as drawing
block:  sta $16
        cmp #6
        bcc @four
        beq @six
        one_sprite 8
        one_sprite 7
        one_sprite 6
@six:   one_sprite 5
        one_sprite 4
@four:  one_sprite 3
        one_sprite 2
        one_sprite 1
        one_sprite 0
        tya
        asl $16
        asl $16
        adc $16
        tay
        rts

; at the upper or lower edge, one by one
slow:   lda f:$EF0000,x
        bne :+
        rts
:       sta $16
@sprite:
        lda f:$EF0003,x
        and #$00FF
        clc
        adc at_y
        cmp #240
        bcc :+
        cmp #.loword(-15)
        bcc @next
:       sta $12
        lda f:$EF0002,x
        and #$00FF
        clc
        adc at_x
        cmp #256
        bcc @on
        cmp #.loword(-15)
        bcc @next
        sta $0370,y
        phx                     ; partly beyond the left side
        tyx
        lda f:$81859F,x
        sta $18
        lda ($18)
        ora f:$81839F,x
        sta ($18)
        plx
        bra :+
@on:    sta $0370,y
:       lda $12
        sta $0371,y
        clc
        lda f:$EF0004,x
        adc $1A
        sta $0372,y
        iny
        iny
        iny
        iny
@next:  inx
        inx
        inx
        inx
        dec $16
        bne @sprite
        inx
        inx
        bra slow
