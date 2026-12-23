; The grapple swing. The original can already go all the way round, but only after ten seconds of perfect
; pushing; build.py gives a push more force (SWING_PUSH). Here a fast swing leaves pictures of Samus behind her,
; and she is thrown the right way when she lets go above the point she hangs from.

swing_state     = $0D32         ; code of what the grapple beam does
speed           = $0D26         ; 1/65536 turns per frame
SWINGING        = $C79D
FAST            = $0300
clock           = $05B6
x_pos           = $0AF6
y_pos           = $0AFA
trail           = $7FFE30       ; where she was in the last eight frames: x and y

angle           = $0CFA         ; $8000 straight down, $C000 to the left, 0 above, $4000 to the right

.export swing_trail
.a16
.i16
; The game takes the sign of the speed for the side she flies to, which is only right in the lower half
.segment "HOOK_LETGO"           ; $9B:CB92, was LDA $0D26
        jsr side
.segment "BANK9B"
side:   lda angle
        clc
        adc #$4000
        eor #$8000
        eor speed
        rts

.segment "BANKB3"

; Called in place of the drawing of the beam, once she is drawn herself
swing_trail:
        jsl $94AFBA
        lda swing_state
        cmp #SWINGING
        beq :+
        rtl
:       lda clock
        and #7
        asl a
        asl a
        tax
        lda x_pos
        sta trail,x
        lda y_pos
        sta trail + 2,x
        lda speed
        bpl :+
        eor #$FFFF
        inc a
:       cmp #FAST
        bcc @no
        lda clock               ; one of two pictures, in turn: they look half transparent
        lsr a
        lda #<-3
        bcc :+
        lda #<-6
:       clc
        adc clock
        and #7
        asl a
        asl a
        tax
        lda trail,x
        sec
        sbc $0911
        pha
        lda $0A1C               ; every pose has its own middle
        asl a
        asl a
        asl a
        tay
        lda trail + 2,x
        sec
        sbc $0915
        pha
        tyx
        lda $91B62D,x
        and #$00FF
        sta $12
        pla
        sec
        sbc $12
        cmp #$00F8
        bcs @off
        tay
        plx
        phx
        phy
        lda $0AC8               ; upper half
        jsl $8189AE
        ply
        lda $0ACA               ; lower half
        beq @off
        plx
        phx
        jsl $8189AE
@off:   pla
@no:    rtl
