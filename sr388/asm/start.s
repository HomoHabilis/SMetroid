; A new game starts beside the ship, without the intro and Ceres.
.a16
.i16
.segment "HOOK_NEW"             ; $82:EED9
        jsl new_game | $820000
        bra *+$12               ; to $82:EEEF
.segment "HOOK_TILESET"         ; $82:DF02, was LDX $E7A7,Y
        jsr tileset

.segment "BANK82"
new_game:
        lda #5
        sta $7ED914
        lda #6                  ; loading game data
        sta $0998
        stz $079F
        lda #START_STATION
        sta $078B
        lda f:$800000 + STATIONS + 14 * START_STATION + 4      ; what she carries, see room.STARTS
        pha
        and #$F7FF
        sta $09A2
        sta $09A4
        pla
        bit #$1000              ; whoever starts later in the game has missiles too, and energy tanks
        beq :+
        lda #299
        sta $09C2
        sta $09C4
        lda #15
        bra @missiles
:       and #$0800
        beq @missiles
        lda #10
@missiles:
        sta $09C6
        sta $09C8
        lda #0
        sta $7FFE02
        sta $7FFE20
        sta $7FFE24
        lda $0952               ; saved at once: whoever dies before the first save station comes back here, and not with an empty save
        jsl $818000
        rtl

; Tilesets from 29 on are ours
tileset:
        cpy #29*2
        bcs :+
        ldx $E7A7,y
        rts
:       ldx a:.loword(OUR_TILESETS - 29*2),y
        rts
