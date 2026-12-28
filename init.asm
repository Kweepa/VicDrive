; Start-up: run once, from where the road's bitmap goes.
!zone init

i_vic   !byte 14, TOPLINE / 2, $80 | 20, (ROADROW + CROWS) << 1, 0, V5_ROM, 0, 0, 0, 0, 0, 0, 0, 0, $1f, 8

init    ldx #$ff
        txs
        cld
        lda #$7f
        sta $911e               ; VIA interrupts off, RESTORE's too
        sta $912e
        sta $9122               ; joystick right (VIA2 PB7) as input
        inx
        txa
        sta $9120               ; keyboard columns low, for good: see read_joy
-       sta 0,x
        inx
        bne -
        inc seed

        ldx #15
-       lda i_vic,x
        sta $9000,x
        dex
        bpl -

; the tables
        ldx #31
-       lda i_notes,x
        sta notes,x
        dex
        bpl -
        ldx #15
-       lda i_taba,x
        sta TABA,x
        lda i_tabb,x
        sta TABB,x
        lda i_rinit,x
        sta r_init,x
        dex
        bpl -
        ldx #i_signed_end - i_signed - 1
-       lda i_signed,x
        sta signed,x
        dex
        bpl -
        ldx #35
-       lda i_sizes,x
        sta szoff,x
        dex
        bpl -
        ldx #32                 ; 8192 / n
.div    stx t0
        lda #0
        sta t1
        sta t2
        lda #$20
        sta cnt                 ; cnt:t2 what's left
        ldy #0                  ; t1:Y so far
-       lda t2
        sec
        sbc t0
        sta t2
        lda cnt
        sbc #0
        bcc +
        sta cnt
        iny
        bne -
        inc t1
        bne -
+       tya
        sta ZLO,x
        lda t1
        sta ZHI,x
        dex
        bne .div

                                ; nibbles to colour RAM: the track and tune
        lda #<SEG_LEN
        sta t0
        lda #>SEG_LEN
        sta t1
        lda #<i_segs
        sta t2
        lda #>i_segs
        sta t2+1
        ldx #0                  ; 256 bytes
        jsr .nibbles
        lda #<PAT
        sta t0
        lda #>PAT
        sta t1
        lda #<i_pats
        sta t2
        lda #>i_pats
        sta t2+1
        ldx #NPAT * 8
        jsr .nibbles

        ldx #0                  ; the copying code: lda buf+22+c, sta to both lines
.col    stx t2
        txa
        lsr
        lsr
        lsr
        cmp #CARCOL             ; columns in order, but the player's 3 at the end
        bcc ++
        adc #3-1
        cmp #20
        bcc ++
        sbc #20 - CARCOL
++      tay
        ldx t2
        clc
        adc #buf+22
        sta COPY+1,x
        lda #<BM
        sta t0
        lda #>BM
        sta t1
        tya
        beq +
-       lda t0
        clc
        adc #CROWS * 8
        sta t0
        bcc ++
        inc t1
++      dey
        bne -
+       lda #$a5
        sta COPY,x
        lda #$9d
        sta COPY+2,x
        sta COPY+5,x
        lda t0
        sta COPY+3,x
        clc
        adc #1
        sta COPY+6,x
        lda t1
        sta COPY+4,x
        adc #0
        sta COPY+7,x
        txa
        clc
        adc #8
        tax
        cpx #160
        bne .col
        lda #$60
        sta COPY,x

        jmp .race

.nibbles
        ldy #0
-       lda (t2),y
        sta (t0),y
        lsr
        lsr
        lsr
        lsr
        inc t0
        sta (t0),y
        inc t0
        bne +
        inc t1
+       inc t2
        bne +
        inc t2+1
+       dex
        bne -
        rts

i_rinit !byte 32, 0, ROWS, 0, 1, 0, ROWS-1, 0, 62, 32
        !byte <(FRAMET - HEIGHT * 71 - 2), >(FRAMET - HEIGHT * 71 - 2)     ; the bottom entry lasts through the frame's end too
        !byte 0, 0
; ---------- to the race. The last of this runs in the stack page's spare end ----------
.race   inc mlo                 ; just two: the engine and tyres have the others
        lda #1 + GAMEVOICES
        sta mhi
        ldx #0
-       lda #$20
        sta SCREEN,x
        lda #CCOL | 8
        sta COLOUR+64,x         ; multicolour
        inx
        bne -
        ldx #(ROADROW - 1) * 20 - 1
        lda #1                  ; the sky's rows: white letters
-       sta COLOUR,x
        dex
        bpl -
        ldx #19
-       txa                     ; the skyline
        clc
        adc #MTCHR
        cpx #10                 ; (10 characters, twice over)
        bcc +
        sbc #10
+       sta SCREEN+(ROADROW-1)*20,x
        dex
        bpl -
        ldx #3                  ; the player's colour
        lda #PCOL | 8
-       sta COLOUR + (ROADROW+CROWS-4)*20 + 8,x
        sta COLOUR + (ROADROW+CROWS-3)*20 + 8,x
        sta COLOUR + (ROADROW+CROWS-2)*20 + 8,x
        sta COLOUR + (ROADROW+CROWS-1)*20 + 8,x
        dex
        bpl -
        lda #<(SCREEN + ROADROW*20)     ; characters down each column
        sta t0
        lda #>(SCREEN + ROADROW*20)
        sta t1
        lda #CHR0
        sta cnt
        ldx #CROWS
.r      ldy #0
        lda cnt
-       sta (t0),y
        clc
        adc #CROWS
        iny
        cpy #20
        bne -
        inc cnt
        lda t0
        clc
        adc #20
        sta t0
        bcc +
        inc t1
+       dex
        bne .r
        ldx #19                 ; the HUD's labels: nothing writes over them
-       lda i_hud,x
        sta SCREEN,x
        lda i_bcd,x
        sta bcd,x
        dex
        bpl -
        lda #$3a                ; 0:00.00
        sta SCREEN+34
        lda #$2e
        sta SCREEN+37
        ldx #4                  ; traffic starts here and there
-       lda i_lanes,x
        sta ol2,x
        sta otg,x
        lda i_ahead,x
        sta ozh,x
        inc on,x
        dex
        bpl -
        ldx #7                  ; and sign1
-       lda i_masks,x
        sta masks,x
        dex
        bpl -
        lda #16                 ; the first raster list goes in the second's place
        sta lsel
        lda #V5_ROM
        sta n5
        lda #<((ROADROW - 1) * 568 - 2)     ; entry 0 of each is the sky above the skyline
        sta LLO
        sta LLO+16
        lda #>((ROADROW - 1) * 568 - 2)
        sta LHI
        sta LHI+16
        lda #$08                ; two black entries to go round once with
        sta LCOL+17
        sta LCOL+18
        lda #<(FRAMET - (ROADROW - 1) * 568 - 2)
        sta LLO+17
        lda #>(FRAMET - (ROADROW - 1) * 568 - 2)
        sta LHI+17
        lda #18
        sta nidx
        sta newtop
        lda #$40                ; timer 1 runs on and on
        sta $911b
        lda #<SYNC              ; (it starts when the high byte's written)
        sta $9114
        ldx #i_last_end - i_last - 1
-       lda i_last,x
        sta LAST,x
        dex
        bpl -
        ldx #39                 ; small tables to where this file's first bytes were
-       lda i_low,x
        sta LOW,x
        dex
        bpl -
        +new_game               ; stopped and over: that's how the title comes up
        inc over
        ldx #11                 ; the player's car waits in the first raster list
-       lda i_car,x
        sta LCOL+1,x
        lda i_car+12,x
        sta LLO+1,x
        lda i_car+24,x
        sta LHI+1,x
        dex
        bpl -
        lda #<(BM + CROWS * 160 - $600)
        sta t0
        lda #>(BM + CROWS * 160 - $600)
        sta t1
        ldx #6                  ; (with the page at BM, all of it)
        lda #0
        tay
!if CROWS * 160 > $700 | CROWS * 160 < $600 { !error "the clearing loop is for 10 rows" }
!ifdef PHASE { !fill PHASE, $ea }        ; (test builds: catch the beam at other moments)
        jmp LAST
i_hud   !scr "left hit speed  time"
i_bcd                           ; A = two digits in BCD, to column X; digit: just one
!pseudopc bcd {
        pha
        lsr
        lsr
        lsr
        lsr
        jsr digit
        pla
        and #$0f
        ora #$30                ; digit
        sta SCREEN+20,x
        inx
        lda #0
        rts
}
!if * - i_bcd != 20 { !error "bcd: the loop that copies it does 20 bytes" }
i_low
!pseudopc LOW {
!source "gen/low.a"             ; the stages' colours, times and speeds
next_seg
        inx
        cpx #NSEG
        bne +
        ldx #0
+       rts
dash    !byte $d5, $75, $5d, $57, $f5, $7d, $5f, $57
!if * > LOW + CHR0 * 8 { !error "too many stages for the space below the bitmap" }
}
i_signed                        ; a nibble, 0 to 15, to -8 to 7, and Y its high byte
!pseudopc signed {
        ldy #0
        and #$0f
        sec
        sbc #8
        bcs +
        dey
+       rts
}
i_signed_end
!if i_signed_end - i_signed > notes - signed { !error "signed is too long" }
i_masks !byte 0, $c0, $f0, $fc
!if sign1 != masks + 4 { !error "sign1 is copied with masks" }
!source "gen/signs.a"
i_ahead !byte 0, 4, 12, 20, 9
i_lanes !byte 0, 80, 176, 128, 16

; Clears the bitmap (and with it all of the above) and starts the timer. It runs in
; page zero, where the line of road will be.
LAST    = buf
i_last
!pseudopc LAST {
-       sta (t0),y              ; (A = 0, X = 6, Y = 0, t0: BM + $40)
        sta BM,y
        iny
        bne -
        inc t1
        dex
        bne -
        ldx #CARROW * 2         ; the player's car (Y = 0)
-       lda LCOL+1,y
        sta BM + CARCOL * CROWS * 8,x
        sta BM + CARCOL * CROWS * 8 + 1,x
        lda LLO+1,y
        sta BM + (CARCOL+1) * CROWS * 8,x
        sta BM + (CARCOL+1) * CROWS * 8 + 1,x
        lda LHI+1,y
        sta BM + (CARCOL+2) * CROWS * 8,x
        sta BM + (CARCOL+2) * CROWS * 8 + 1,x
        inx
        inx
        iny
        cpy #12
        bne -
        lda #SYNCLINE / 2
-       cmp $9004
        beq -
-       cmp $9004
        bne -
        lda #>SYNC
        sta $9115
        lda #<((ROADROW - 1) * 568 - 2)
        sta $9116
        lda #>((ROADROW - 1) * 568 - 2)
        sta $9117
        lda #$c0
        sta $911e
        jmp start
}
i_last_end
!if LAST + i_last_end - i_last > signed { !error "the last of init doesn't fit" }
SYNCLINE = 20
!ifndef SYNCADJ { SYNCADJ = 13 }  ; the middle: 4 to 22 are clean, wherever start-up catches the beam
SYNC = (TOPLINE - 1 - SYNCLINE) * 71 + 15 + SYNCADJ      ; so that the colours change off the left edge
!source "gen/init.a"
init_end
