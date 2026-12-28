; VicDrive - unexpanded VIC-20, PAL. ACME 0.97.
; build.bat: tools/build_data.py, then acme, then tools/pack.py.
;
; Memory while racing:
;   $0000  variables; $80-$bf one line of road, 256 fat pixels wide (the screen shows 80 of them)
;   $0100  the code that copies that line to the screen (made by init), an edge table, the stack
;   $0200  screen, 20 x 15; $0340 raster lists; $03a0 depth and edge tables
;   $1000  small tables, where the first 5 characters would be (LOW)
;   $1028  the road's 200 characters: a bitmap, 160 x 80, in columns
;   $1668  the skyline's 10
;   $16b8  data and code, to $1fff, with the NMI handler at $180e
;   $9400  colour RAM the screen doesn't use: the track, a nibble at a time, the
;          messages and the tune
; init is loaded where the bitmap goes, and is gone once there's a road.
;
; The picture: grass, sky and mountain base are all the background colour, changed as the
; beam goes down by a timer (VIA1 T1) whose periods add up to exactly a frame, so it never
; drifts. The KERNAL's NMI entry jumps through $0318, which is in the screen: the two road
; characters there are numbers 14 and 24, so the handler has to be at $180e. It is.
;
; The road is drawn from the bottom up in rows 2 lines high, 25 times a second, into one
; bitmap. Each row is made complete, cars and all, in zero page and then copied, so nothing
; flickers.

!cpu 6502
!ifndef DEBUG { DEBUG = 0 }
!ifndef START { START = 0 }     ; test builds: the piece of road to start on
!ifndef STOPAT { STOPAT = 1 }
!source "gen/consts.a"
!source "gen/texts.a"

SCREEN  = $0200
COLOUR  = $9600
ROADROW = 5                     ; its first row on screen
CROWS   = 10                    ; character rows
ROWS    = CROWS * 4             ; rows as they are drawn, 2 lines each
HEIGHT  = (ROADROW + CROWS) * 8
CHR0    = 5                     ; the bitmap's first character
BM      = $1000 + CHR0 * 8
MTCHR   = CHR0 + CROWS * 20 ; the skyline's
MT      = $1000 + MTCHR * 8
TOPLINE = 108                   ; the screen's first raster line
V5_ROM  = $80                   ; $9005: screen at $0200 (with bit 7 of $9002), characters in ROM
V5_RAM  = $8c                   ; characters at $1000
ROWT    = 142                   ; cycles in a row
FRAMET  = 312 * 71

SEG_LEN = $9400                 ; the track, in nibbles: length / 4
SEG_CUR = SEG_LEN + 64          ; curve, signed
SEG_HIL = SEG_CUR + 64          ; hill, signed: how fast the slope changes
SEG_FLG = SEG_HIL + 64          ; 1 on the first piece of a stage
ORD     = SEG_FLG + 64          ; the tune: 4 voices x 32 bars of pattern numbers
TXT     = ORD + 128             ; the messages: 64 low nibbles, then 64 high. Bit 3 there ends one
PAT     = COLOUR + 320          ; the patterns, 16 steps each

J_RIGHT = $84
J_BRAKE = $10
J_LEFT  = $22
J_FIRE  = $41

FX_CRASH = 0
FX_PASS = 1
FX_CHECK = 2
FX_READY = 3

; objects: 1-3 traffic (nearest first), 4 a road sign, 0 isn't used.
; The player's car isn't one: it is drawn once, by init, and COPY steps round it.
CARROW  = ROWS - 14             ; its top row
CARCOL  = 8                     ; and first column on screen, of 3
XMID    = 88 + CARCOL * 4 + 6   ; middle of the car, and of a straight road, in buf's pixels
NOBJ = 5
SIGN = 4

bcd     = SCREEN + 300          ; in what's left of the screen's memory, from init
digit   = bcd + 11

; ---------- zero page ----------
n       = $02                   ; depth: 32 at the bottom of the screen, 1 at the horizon
yl      = $03                   ; row it would be on, 8.8
yh      = $04
dyl     = $05                   ; rows up for each step of depth: 1, and the hills
dyh     = $06
segend  = $07                   ; where the piece ends, counting from the start of the player's
cy      = $08                   ; next row to draw, going up
cl      = $09                   ; column of the left kerb in buf, and of the right
cr      = $0a
cd      = $0b                   ; the white line's
tl      = $0c                   ; cycles since the last colour change
th      = $0d
lastc   = $0e
nact    = $0f
par     = $10                   ; bit 7: which stripe
xl      = $11                   ; the road's middle, 8.8, 128 = middle of the screen
xh      = $12
dxl     = $13
dxh     = $14
cul     = $15                   ; this piece of road's curve and hill, 8.8
cuh     = $16
hil     = $17
hih     = $18
segi    = $19
sy      = $1a
nc      = $1b
w       = $1c
ptn     = $1d
li      = $1e
lsel    = $25
newtop  = $1f                   ; top entry of the list to show next
nidx    = $20                   ; NMI: next entry
na      = $21
nx      = $22
n5      = $23
fcnt    = $24                   ; NMI: frames
slot    = $26
cnt     = $27
sps     = $28
tb      = $29                   ; 4
t0      = $2d
t1      = $2e
t2      = $2f
dirty   = $30                   ; top row with anything on it
newd    = $31
gcol    = $32                   ; 2: the grass
skyc    = $34
mtnc    = $35
seed    = $36
mtmr    = $37                   ; the tune: frames to the next step, step, bar, top voice + 1
mstep   = $38
mbar    = $39
mhi     = $3a
stage   = $3b
cspd    = $3c
timer   = $3d                   ; BCD
over    = $3e                   ; 0 racing, 1 out of time, $ff about to start
ZCLR    = $3f                   ; from here to ZEND, 0 when a game starts
posl    = ZCLR                  ; place in this piece of road
posh    = $40
cur     = $41
curlen  = $42
pcv     = $43                   ; its curve, -7 to 7
spdl    = $44
spdh    = $45
hs      = $46                   ; half of it: distance a frame
pxl     = $47                   ; player, right of the middle of the road, 8.8
pxh     = $48
joy     = $49
jnew    = $4a
crasht  = $4b
crashes = $52                   ; so far
msgt    = $4d
mins    = $4e                   ; since the start; BCD
secs    = $4f
hund    = $50
skid    = $51
sfxt    = $53
ZEND    = $54
leans   = $01                   ; which way the car is drawn leaning, and which way it should be
steer   = $7f
mlo     = $00
masks   = $77                   ; 4: from init
sign1   = $7b                   ; 4: how far into each stage its first sign is: from init
sfxr    = $54
sfxv    = $55
sfxs    = $56
frame   = $57
shown   = $58                   ; NMI: the list it's showing
fx      = $59
ozl     = $5a                   ; objects 0-4: how far ahead (0 isn't used)
ozh     = $5f
ol2     = $64                   ; 2 x (64 + right of the middle of the road)
otg     = $69                   ; traffic: where it's heading
on      = $6e                   ; 5: depth it's drawn at
onear   = $73 - 1               ; objects 1-4: rows its wheels are below the bottom of the screen
buf     = $80                   ; 64
srow    = $c0 - 1               ; objects 1-4: rows still to draw
soff    = $c4 - 1
scol    = $c8 - 1
sph     = $cc - 1
swid    = $d0 - 1
signed  = $d4                   ; a routine, 12 bytes at most: from init
notes   = $e0                   ; 16; and 4 x 4 for the effects: from init
!if DEBUG {                     ; (test builds have more memory)
dbg_i   = $2f00
dbg_cnt = $2f01
dbg_f   = $2ff2                 ; 2
dbg_joy = $2ff4
dbg_late = $2ff5                ; frames that took more than 1/25 s
dbg_maxl = $2ff6                ; most cycles
dbg_maxh = $2ff7
dbg_maxf = $2ff8                ; 2: in which
}

COPY    = $0100                 ; 161 bytes
TABB    = $01a1                 ; 16
szoff   = $01b1                 ; 18
szwh    = $01c3                 ; 18; above it, 43 bytes of stack. It can need 39: 4 to get to
                                ; putline, 8 for each car or sign on the row, and 3 for the NMI
LCOL    = $0340                 ; raster lists, 2 of 16. Read from the top down to entry 0,
LLO     = $0360                 ; which is how long the first lasts
LHI     = $0380
ZLO     = $03a0 - 1             ; distance at depth n (1-32), 8192 / n
ZHI     = $03c0 - 1
TABA    = $03e0                 ; 16
r_init  = $03f0                 ; what n to nact start at: from init
sfx_t   = notes + 16
LOW     = $1000                 ; 40: small tables, from init

PACK_GAP = 30
* = $1001 + PACK_GAP
!macro new_game {
        ldx #ZEND - ZCLR - 1
        lda #0
-       sta ZCLR,x
        dex
        bpl -
!ifdef STAGE { lda #STAGE }     ; (test builds)
        tax
        jsr set_stage
!if START {
        lda #START
        sta cur
}
        lda #STARTTIME
        sta timer
        jsr load_seg
}
!source "init.asm"
!if * > BM + CROWS * 160 { !error "init is ", * - BM - CROWS * 160, " bytes too long" }

* = MT
!source "gen/skyline.a"
!source "gen/data.a"
; ---------- whatever fits below the NMI handler ----------
; ---------- the numbers ----------
!zone hud
hud     lda timer
        ldx #1
        jsr bcd
        sta t0                  ; (A = 0)
        sta t1
        lda spdh                ; speed, in decimal
        sta t2
        ldy #8
        sed
-       asl t2
        lda t0
        adc t0
        sta t0
        rol t1
        dey
        bne -
        cld
        ldx #9
        lda t1
        jsr digit
        lda t0
        jsr bcd
        inx
        lda mins
        jsr digit
        inx
        lda secs
        jsr bcd
        inx
        lda hund
        jsr bcd
        lda crashes
        ldx #6
        jmp digit

!zone early
; X = a message, from texts.a
endgame inc over
message ldy #45
print                           ; to screen position Y
-       lda TXT+64,x
        asl
        asl
        asl
        asl
        sta t0
        lda TXT,x
        and #$0f
        ora t0
        and #$3f
        sta SCREEN,y
        inx
        iny
        bit t0
        bpl -
        lda #60
        sta msgt
        rts

load_seg                        ; the player's piece of road
        ldx cur
        jsr seg_len
        sta curlen
        lda SEG_CUR,x
        jsr signed
        sta pcv
        rts
; X = stage. It comes back as where its time is, from th_ga
set_stage
        stx stage
        lda sign1,x             ; from here the signs come out even: the last is where the stage ends
        sta ozh+SIGN
        lda th_spd,x
        sta cspd
        ldy #0                  ; gcol, gcol+1, skyc, mtnc
-       lda th_ga,x
        sta gcol,y
        inx                     ; (each table is NSTAGE long, and on follows the next)
!for i, 2, NSTAGE { inx }
        iny
        cpy #4
        bne -
        lsr
        lsr
        lsr
        lsr
        ldy #19
-       sta COLOUR + (ROADROW - 1) * 20,y
        dey
        bpl -
        rts
slow    stx t0                  ; lose X
        lda spdh
        sec
        sbc t0
        bcs +
        lda #0
+       sta spdh
        rts

NMIAT   = CHR0 + (14 - ROADROW) + 256 * (CHR0 + (14 - ROADROW) + CROWS)
!if * > NMIAT { !error "too much before the NMI handler" }
!fill NMIAT - *, 0

; ---------- raster colours ----------
nmi     sta na                  ; (the KERNAL has done a SEI, harmless)
        stx nx
        ldx nidx
        lda LCOL,x
        sta $900f
        lda n5
        sta $9005
        lda #V5_RAM
        sta n5
        lda LLO-1,x             ; the timer has already started on this entry: this is for the next
        sta $9116
        lda LHI-1,x
        sta $9117
        bit $9114               ; (reading it lets the next NMI through)
        dex
        txa
        and #$0f
        bne +
        inc fcnt
        lda #V5_ROM
        sta n5
        ldx newtop
        stx shown
+       stx nidx
        lda na
        ldx nx
        rti

!zone late
; Y times (to the left if negative), A / 256 of a pixel
push    sta t0
        tya
        beq +++
        bmi .pleft
-       lda pxl                 ; (C is only 1/256: never mind it)
        adc t0
        sta pxl
        bcc +
        inc pxh
+       dey
        bne -
+++     rts
.pleft  lda pxl
        sbc t0
        sta pxl
        bcs +
        dec pxh
+       iny
        bne .pleft
        rts
rnd     lda seed
        asl
        bcc +
        eor #$1d
+       sta seed
        rts
seg_len lda SEG_LEN,x
        asl
        asl
        and #$3c
        rts
wipe    ldx #34                 ; the messages' lines
        lda #$20
-       sta SCREEN + 45,x
        dex
        bpl -
        rts

sfx     tay                     ; A = effect. Keeps X
        lda #0
        sta $900c
        lda sfx_t,y
        sta sfxr
        lda sfx_t+4,y
        sta sfxv
        lda sfx_t+8,y
        sta sfxs
        lda sfx_t+12,y
        sta sfxt
        rts
offroad lda pxh                 ; C set if a wheel is on the grass
        clc
        adc #35
        cmp #71
        rts
; ---------- main loop ----------
!zone main
!if DEBUG {
start   dec mlo
        jmp .fire
} else {
start                           ; from init
}
.loop
!if DEBUG { jsr dbg_time }
-       lda fcnt                ; two frames, and the new list on show: the next will be
        cmp #2                  ; written over the other
        bcc -
        lda shown
        cmp newtop
        bne -
        lda #0
        sta fcnt
!if DEBUG { jsr dbg_count }
        inc frame
        jsr read_joy
        lda mlo                 ; 0 for the title
        bne .race
        jsr rnd
        jsr music
        lda jnew
        and #J_FIRE
        beq .loop
.fire   inc mlo                 ; the race has two voices for the tune, or none
        lda #1 + GAMEVOICES
        sta mhi
        +new_game
        jsr wipe
        stx over                ; (X = $ff)
        ldx #M_READY
        jsr message
        lda #FX_READY
        jsr sfx
.race   jsr drive
        jsr traffic
        jsr sound
        jsr hud
        jsr render
        lda over
        beq .go
        bmi .go
        lda spdh                ; stopped, and it's over: the title
        bne .go
        sta mlo                 ; all the voices
        sta sfxt
        lda #4
        sta mhi
        ldx #M_TITLE            ; its name, under how it went
        ldy #61
        jsr print
.go     jmp .loop

; ---------- the player ----------
!zone drive
.wait   rts
drive   lda msgt
        beq .nomsg
        dec msgt
        bne .nomsg
        lda over
        beq .wipe
        bpl .nomsg              ; (game over stays up)
        inc over                ; off we go
        lda #FX_READY
        jsr sfx
.wipe   jsr wipe
.nomsg  lda over
        bmi .wait

        bne .noclock
        sed                     ; the race's clock: 25 frames of 4/100 s
        clc
        lda hund
        adc #4
        sta hund
        bcc .notick
        lda secs                ; (C: one more)
        adc #0
        cmp #$60
        bcc +
        inc mins
        lda #0
+       sta secs
        sec                     ; and what's left
        lda timer
        sbc #1
        sta timer
        bne .notick
        ldx #M_OVER
        jsr endgame
.notick cld
.noclock
; speed: X, what's lost, unless it's gaining
        ldx #8
        lda crasht
        beq +
        dec crasht
        bpl .slow
+       ldx #1
        lda over
        bne .slow
        lda joy
        and #J_BRAKE
        beq +
        ldx #BRAKE
        bne .slow
+       lda joy
        and #J_FIRE
        beq .slow
        lda #TOPSPEED           ; the faster, the less it gains
        sec
        sbc spdh
        bcc .slow
        ldx #ACCEL
-       tay
        clc
        adc spdl
        sta spdl
        bcc +
        inc spdh
+       tya
        dex
        bne -
        beq .steer
.slow   jsr slow

.steer  ldy #0                  ; across: STEER pixels a frame, less when crawling
        lda joy
        and #J_LEFT
        beq +
        ldy #<-STEER
+       lda joy
        and #J_RIGHT
        beq +
        ldy #STEER
+       sty steer
        bit skid                ; (which does nothing while the tyres are sliding)
        bmi ++
        lda spdh
        cmp #31
        bcc +
        lda #31
+       asl
        asl
        asl
        jsr push
++      lda pxh
        sta t1
        lda #0                  ; bends push outwards, by curve x speed
        sec
        sbc pcv
        tay
        lda spdh
        lsr
        sta hs
        lda spdh
        jsr push
        lda pxh                 ; 3 pixels in a frame and the tyres slide
        sec
        sbc t1
        sta t1
        clc
        adc #2
        cmp #5
        ror skid

        lda pxh                 ; no further than the verge
        bmi +
        cmp #60
        bcc ++
        lda #60
        bne .setx
+       cmp #<-60
        bcs ++
        lda #<-60
.setx   sta pxh
++      jsr offroad
        bcc +
        lda spdh
        cmp #OFFSPEED
        bcc +
        ldx #OFFSLOW
        jsr slow

+       lda t1                  ; the skyline turns as the bend pushes
        beq .along
; a pixel round. (Adding 8 in ones keeps C, which goes from byte to byte.)
        ldy #7
        bit pcv
        bmi .right
.left   tya
        ora #72
        tax
        lda MT,y
        asl
-       rol MT,x
        dex
        dex
        dex
        dex
        dex
        dex
        dex
        dex
        bpl -
        dey
        bpl .left
        bmi .along
.right  tya
        ora #$b0
        tax
        lda MT+72,y
        lsr
-       ror MT+80-256,x
        inx
        inx
        inx
        inx
        inx
        inx
        inx
        inx
        bmi -
        dey
        bpl .right

.along  lda posl
        clc
        adc hs
        sta posl
        bcc .r
        inc posh
        lda posh
        cmp curlen
        bcc .r
        lda #0
        sta posh
        ldx cur
        jsr next_seg
        stx cur
        jsr load_seg
        lda SEG_FLG,x
        lsr
        bcc .r
        lda over
        bne .r
        lda #FX_CHECK           ; a new stage
        jsr sfx
        ldx stage
        inx
        cpx #NSTAGE
        bne +
        ldx #M_END              ; no: that was the last
        jmp endgame
+       jsr set_stage
        lda th_ga,x             ; (th_time)
        sed
        clc
        adc timer
        bcc +
        lda #$99
+       sta timer
        cld
        ldx #M_CHECK
        jmp message
.r      rts

; ---------- traffic, and the road signs ----------
!zone traffic
traffic ldx #SIGN
.each   sec
        lda ozl,x
        sbc hs
        sta ozl,x
        bcs +
        dec ozh,x
+       cpx #SIGN
        beq +
        lda ozh,x               ; (far enough ahead it waits, so it never gets away)
        cmp #48
        bcs +
        clc
        lda ozl,x
        adc cspd
        sta ozl,x
        bcc +
        inc ozh,x
+       lda ozh,x
        bmi .passed
        bne .ahead
        sec                     ; beside the player: off the bottom of the screen
        sbc ozl,x
        cmp #$68
        bcs .passed
        lsr
        lsr
        lsr
        ldy #32
        bne .set
.passed jsr rnd                 ; (A = seed)
        cpx #SIGN
        bne .car
        lda ol2+SIGN            ; the next sign, on the other side
        eor #$e0
        sta ol2+SIGN
        lda #SIGNGAP            ; (ozh was 0, and ozl stays: they're exactly this far apart)
        sta ozh+SIGN
        bne .new
.car    lda #FX_PASS            ; overtaken (it is always car 1): the others move up
        ldx #0
        jsr sfx
-       lda ozl+2,x             ; (each table is 5 long, and on follows them)
        sta ozl+1,x
        lda ozl+3,x
        sta ozl+2,x
        txa                     ; (C is clear)
        adc #5
        tax
        cpx #25
        bne -
        lda seed
        and #15
        adc #12
        adc ozh+2
        sta ozh+3
        ldx #1
        stx on+3
        bne .ahead              ; (the new car 1 has already moved this frame)
.new    lda #1
        sta on,x

.ahead  lda on,x                ; the depth it's at: look from a bit nearer than it was
        clc
        adc #8
        cmp #33
        bcc +
        lda #32
+       tay
.down   lda ZLO,y
        cmp ozl,x
        lda ZHI,y
        sbc ozh,x
        bcs .far
        dey
        bne .down
        iny
.far    lda #0
.set    sta onear,x
        sty on,x

        cpy #28                 ; hit it?
        bcc .miss
        lda ol2,x
        lsr
        sec
        sbc pxh
        sec
        sbc #64 - 11
        cmp #22
        bcs .miss
        inc ozh,x               ; knock it on ahead
        lda crasht              ; (still the same crash?)
        bne +
        inc crashes
        lda crashes
        cmp #MAXCRASH
        bcc +
        lda #1                  ; that's it: the clock runs out
        sta timer
+       lda #40
        sta crasht
        lda #FX_CRASH
        jsr sfx
.miss   dex
        beq .weave
        jmp .each

.weave  lda frame               ; each car in turn drifts about
        and #3
        beq .r
        tax
        lda ol2,x
        cmp otg,x
        beq .want
        bcs +
        adc #9
+       sbc #4                  ; (4 either way)
        sta ol2,x
.r      rts
.want   jsr rnd
        and #$7c
        clc
        adc #64
        sta otg,x
        rts

!zone joy
!if DEBUG = 0 {
; The joystick and the keyboard at once, as VicApe3k does it: keyboard columns 0-6 are held
; low, so each bit of $9121 is a row of keys (low = pressed): SPACE is on 0, Z on 1, X on 2
; and J on 4. Shifted up one, the joystick's bits land on 4 to 6.
read_joy
        lda $911f
        asl
        ora #$87
        and $9121
        bit $9120
        bmi +
        and #$7f
+       eor #$ff
        tay
        eor joy
        sty joy
        and joy
        sta jnew
        rts
}
!if DEBUG {
read_joy
        lda dbg_cnt
        bne +
        ldy dbg_i
        lda dbg_script,y
        beq .hold
        sta dbg_cnt
        lda dbg_script+1,y
        sta dbg_joy
        cmp #$80                ; the auto-driver, till the end
        beq .auto
        iny
        iny
        sty dbg_i
+       dec dbg_cnt
.hold   lda dbg_joy
        cmp #$80
        bne ++
.auto   lda #J_FIRE             ; flat out, steering for the middle
        ldy pxh
        bmi +
        cpy #6
        bcc ++
        lda #J_FIRE | J_LEFT
        bne ++
+       cpy #<-6
        bcs ++
        lda #J_FIRE | J_RIGHT
++
        tay
        eor joy
        sty joy
        and joy
        sta jnew
        rts

dbg_count
        lda #$ff                ; VIA2's timer 1 counts the frame's cycles
        sta $9124
        sta $9125
        inc dbg_f
        bne +
        inc dbg_f+1
+       lda dbg_f
dbg_cmp_lo
        cmp #<STOPAT
        bne +
        lda dbg_f+1
dbg_cmp_hi
        cmp #>STOPAT
        bne +
dbg_stop
        nop
+       rts
dbg_time
        lda $9125
        eor #$ff
        tay
        lda $9124
        eor #$ff
        ldx dbg_f+1             ; (the first few frames don't count)
        bne +
        ldx dbg_f
        cpx #4
        bcc .r
+       tax
        cpy dbg_maxh
        bcc +
        sty dbg_maxh
        stx dbg_maxl
        lda dbg_f
        sta dbg_maxf
        lda dbg_f+1
        sta dbg_maxf+1
+       lda fcnt
        cmp #2
        bcc .r
        inc dbg_late
.r      rts
dbg_script                      ; test_run.py puts the script here
        !fill 256, 0
}

; ---------- sound ----------
!zone sound
sound   jsr music
        lda spdh                ; the engine: up through the gears
-       cmp #GEARTOP
        bcc +
        sbc #GEARDROP
        bcs -
+       adc #ENGBASE
        ldy over                ; (it idles, till the race is over)
        dey
        bne +
        ldy spdh
        bne +
        lda #0
+       sta $900a
        jsr offroad             ; tyres
        lda #0
        ldy spdh
        beq +
        bcc ++
        lda #OFFNOISE
        bne +
++      bit skid
        bpl +
        lda #SKIDNOISE
+       sta $900d
        lda sfxt
        beq .r
        dec sfxt
        ldy sfxr
        lda sfxv
        sta $900a,y
        clc
        adc sfxs
        sta sfxv
        lda sfxt
        bne .r
        sta $900a,y
.r      rts

; The tune: voices mlo to mhi - 1. A step is a nibble: 0 carries on, 1 stops, 2-15 are notes.
music   dec mtmr
        bpl .r
        lda #TEMPO - 1
        sta mtmr
        ldx mhi
.voice  dex
        cpx mlo
        bmi .step
        txa
        asl
        asl
        asl
        asl
        asl
        ora mbar
        tay
        lda ORD,y
        asl
        asl
        asl
        asl
        ora mstep
        tay
        lda PAT,y
        and #$0f
        beq .voice
        tay
        lda notes,y
        cpx sfxr                ; (unless an effect has the voice)
        bne +
        ldy sfxt
        bne .voice
+       sta $900a,x
        bne .voice              ; (always: no note is 0)
.step   ldx mstep
        inx
        txa
        and #$0f
        sta mstep
        bne .r
        ldx mbar
        inx
        cpx #NBAR
        bne +
        ldx #0
+       stx mbar
        rts

; ---------- drawing ----------
!zone render
render  ldx #5
        lda #0
-       sta srow,x
        dex
        bpl -
        ldx #63                 ; buf as all road: the kerbs put the grass in
        lda #$55
-       sta buf,x
        dex
        bpl -
        ldx #13
-       lda r_init,x
        sta n,x
        dex
        bpl -
        lda lsel                ; the raster list that isn't on show
        eor #16
        sta lsel
        sta li
        inc li

                                ; the road starts to one side and heads for the middle
                                ; (C may be off by 1/256 of a pixel in x += dx, but not here: with
                                ; the car right in the middle it'd be a whole one)
        lda #0
        sec
        sbc pxl
        sta xl
        lda #XMID
        sbc pxh
        sta xh
        lda pxl
        sta dxl
        lda pxh
        ldx #5
-       cmp #$80
        ror
        ror dxl
        dex
        bne -
        sta dxh
        ldx cur
        jsr .piece

.depth  ldx n                   ; (C, or not, is 1/256 of a step: no matter)
        lda posl
        adc ZLO,x
        sta par
        lda posh
        adc ZHI,x
.where  cmp segend
        bcc .here
        pha
        ldx segi
        jsr next_seg
        jsr .piece
        pla
        jmp .where
.here   lda dxl                 ; bend (C is clear)
        adc cul
        sta dxl
        lda dxh
        adc cuh
        sta dxh
        lda xl
        adc dxl
        sta xl
        lda xh
        adc dxh
        sta xh
        clc                     ; and rise or fall
        lda dyl
        adc hil
        sta dyl
        lda dyh
        adc hih
        sta dyh
        sec
        lda yl
        sbc dyl
        sta yl
        lda yh
        sbc dyh
        sta yh
        beq +
        bpl ++
+       lda #1
++      sta sy

                                ; anything standing here?
        ldy #NOBJ-1
        lda n
-       cmp on,y
        bne +
        jsr place
        lda n
+       dey
        bne -

.road   lda cy
        cmp sy
        bcc .behind             ; behind a crest
        ldx #0                  ; stripes, till they'd be too fine
        lda n
        cmp #9
        bcc +
        bit par
        bpl +
        inx
+       stx t2
        lda gcol,x
        cmp lastc
        beq +
        jsr .band
+       ldx n
        dex
        txa
        and #$10
        lsr
        lsr
        ldx t2
        beq +
        ora #8
+       sta ptn                 ; which edges: + 4 if wide, + 8 for white
        lda n
        lsr
        lsr
        clc
        adc n
        sta w                   ; half the road's width: 40 pixels at the bottom
        jsr .edges

.rows   jsr putline             ; (sets C)
        lda tl
        adc #ROWT - 1
        sta tl
        bcc +
        inc th
+       dec cy
        lda cy
        cmp sy
        bcs .rows
.behind dec n
        lda n
        cmp #4                  ; the horizon, near enough: the road is 10 pixels wide there
        bcc +
        jmp .depth
+

; the rest of the raster list: mountains down to the horizon, then the fixed part
        lda #0                  ; nothing but grass above the road
        ldx cl
-       sta buf,x
        inx
        cpx cr
        bcc -
        sta buf,x
        lda mtnc
        jsr .band
        ldx cy
        clc
-       lda tl
        adc #ROWT
        sta tl
        bcc +
        inc th
        clc
+       dex
        bpl -
        lda skyc
        jsr .band
        ldx #<(8 * 71 - 2)      ; (A is still skyc)
        stx tl
        ldx #>(8 * 71 - 2)
        stx th
        jsr .band
        ldx li                  ; (the top one's time is entry 0's: init sets it)
        sta LCOL,x
        stx newtop

        ldx cy                  ; above the road: cars' roofs, and what was there last time
        inx
        stx newd
.sky    lda cy
        bmi .end
        ldx nact
        beq +
        sta newd
        bne ++
+       cmp dirty
        bcc .end
++      jsr putline
        dec cy
        bpl .sky
.end    lda newd
        sta dirty
; ---------- the car, turning ----------
; Its picture is 14 pixels wide, and 12 show. A turn slides it a pixel, so a column of the
; car's side comes in and the other edge goes. The columns out of sight are in side: with
; the 3 bytes on screen it goes round in a ring, and so comes back the same way.
.CAR      = BM + CARCOL * CROWS * 8 + CARROW * 2
        lda steer
        cmp leans
        beq .done
        ldx leans
        beq .new
        txa                     ; straighten up first
        eor #$ff
        ldx #0
        !byte $24               ; (skips the tax)
.new    tax
        stx leans
        ldx #12 * 2 - 1
        asl                     ; turning left, the back goes right
        bcc .left
.right  ldy #2                  ; 2 bits
-       lda side,x
        lsr
        ror .CAR,x
        ror .CAR+CROWS*8,x
        ror .CAR+CROWS*16,x
        ror side,x
        dey
        bne -
        dex
        bpl .right
        rts
.left   ldy #2
-       lda .CAR,x
        asl
        rol side,x
        rol .CAR+CROWS*16,x
        rol .CAR+CROWS*8,x
        rol .CAR,x
        dey
        bne -
        dex
        bpl .left
.done   rts

; end of a band of colour: list it, and start one of colour A
.band   pha
        lda lastc
        beq +
        ldx li
        sta LCOL,x
        lda tl
        sta LLO,x
        lda th
        sta LHI,x
        inc li
        lda #$fe                ; -2: a timer set to t runs for t + 2
        sta tl
        lda #$ff
        sta th
+       pla
        sta lastc
        rts

; take piece X's curve and hill
.piece  stx segi
        jsr seg_len
        clc
        adc segend
        sta segend
        lda SEG_CUR,x
        jsr signed
        asl
        asl
        sta cul
        sty cuh
        lda SEG_HIL,x
        jsr signed
        sta hil
        sty hih
        rts

; Kerbs and white line. buf still has the row below's, a column or so away: move them and
; make good what's between.
.edges  lda #0
        sta fx
        lda #$55
        ldx cd                  ; rub out the white line first
        sta buf,x
        lda xh
        sec
        sbc w
        ldx cl
        jsr .edge
        stx cl
        lda ptn                 ; the right kerb is the left's table inside out
        eor #8
        sta ptn
        and #4                  ; which starts 1 or 3 in from the edge: -1 or -3
        lsr
        eor #$ff
        clc
        adc xh
        clc
        adc w
        ldx #$55
        stx fx
        ldx cr
        jsr .edge
        stx cr
        ldy ptn                 ; the white line, every other stripe
        cpy #8                  ; (ptn is the right kerb's now)
        bcs .nodash
        lda n                   ; none in the narrowest part
        cmp #9
        bcc .nodash
        lda xh
        lsr
        lsr
        tax
        lda xh
        and #3
        cpy #4
        bcc +
        ora #4
+       tay
        lda dash,y
        sta buf,x
        bne +                   ; (always)
.nodash ldx cl                  ; nothing to rub out: the kerb sees to this one anyway
+       stx cd
        rts
.edge   tay                     ; one from pixel A; X = the column of the one below
        lsr
        lsr
        sta nc
        cpx nc
        beq .same
        lda fx
        bcs .back
-       sta buf,x
        inx
        cpx nc
        bne -
        beq .same
.back   eor #$55
-       sta buf+1,x
        dex
        cpx nc
        bne -
.same                           ; pixel Y, column X
        tya
        and #3
        ora ptn
        tay
        lda TABA,y
        eor fx
        sta buf,x
        lda TABB,y
        eor fx
        sta buf+1,x
        rts

; ---------- one row ----------
; buf, with the cars that are on it, to the screen; and buf back as it was
!zone putline
putline tsx
        stx sps
        lda nact
        beq .copy
        ldy #NOBJ-1
.obj    ldx srow,y
        bne .draw
.next   dey
        bne .obj
.copy   lda cy
        ldy #$a5                ; COPY does the player's columns last, or not at all:
        cmp #CARROW             ; lda or rts
        bcc +
        cmp #CARROW + 12
        bcs +
        ldy #$60
+       sty COPY + 17 * 8
        asl
        tax
        jsr COPY
        tsx
        cpx sps
        beq .r
-       pla
        tay
        pla
        sta buf,y
        tsx
        cpx sps
        bne -
.r      rts

; Pictures are solid blocks: only the first and last bytes, when it isn't on a byte, are
; shared with the road.
.draw   dex
        stx srow,y
        bne +
        dec nact
+       sty slot
        ldx soff,y
        lda spr,x
        sta tb
        lda spr+1,x
        sta tb+1
        lda spr+2,x
        sta tb+2
        txa
        clc
        adc swid,y
        sta soff,y
        ldx sph,y
        lda masks,x
        sta t0
        txa
        beq +
-       lsr tb                  ; along by 1-3 pixels
        ror tb+1
        ror tb+2
        ror tb+3
        lsr tb
        ror tb+1
        ror tb+2
        ror tb+3
        dex
        bne -
+       ldx scol,y
        lda buf,x
        and t0
        ora tb
        sta tb
        txa
        clc
        adc swid,y
        tax
        lda swid,y
        tay
        lda buf,x               ; the last byte: t0's pixels from the picture
        eor tb,y
        and t0
        eor buf,x
        sta tb,y
-       lda buf,x
        pha
        txa
        pha
        lda tb,y
        sta buf,x
        dex
        dey
        bpl -
        ldy slot
        jmp .next

; ---------- object Y is at this depth: get it ready to draw ----------
!zone place
place   lda sy                  ; rows hidden, by a crest or off the bottom
        sec
        sbc cy
        bcs +
        lda #0
+       clc
        adc onear,y
        sta cnt
        lda n
        lsr
        lsr
        cpy #SIGN
        bne +
        adc #9 - 1              ; (C is set)
+       tax
        lda szwh,x
        lsr
        lsr
        lsr
        lsr
        sta swid,y
        lda szwh,x
        and #$0f
        sec
        sbc cnt
        beq .r
        bcc .r
        sta srow,y
        inc nact
        lda szoff,x
        ldx cnt
        beq +
-       clc
        adc swid,y
        dex
        bne -
+       sta soff,y
        lda ol2,y               ; across: x + side x n / 32
        sta t0
        lda n
        sta t1
        lda #0
        ldx #6
-       lsr t1
        bcc +
        clc
        adc t0
+       ror
        dex
        bne -
        clc
        adc xh
        sec
        sbc n
        sbc n
        sbc swid,y
        sbc swid,y
        pha
        and #3
        sta sph,y
        pla
        lsr
        lsr
        sta scol,y
.r      rts

!source "gen/side.a"            ; the columns of the player's car that are out of sight
game_end
!if nmi != NMIAT { !error "the NMI handler isn't where the screen says" }
!if DEBUG = 0 & * > $2000 { !error "the game is ", * - $2000, " bytes too long" }
!if DEBUG = 0 { !warn "free: ", $2000 - *, " bytes for the game, ", BM + CROWS * 160 - init_end, " for the title" }
