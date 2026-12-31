; What a frame adds to Yoshi's X speed on the way to DATA_yoshi_coast_speed_table's, in 1/256 pixel a frame.
; Halved while fuzzied, times four while ducking (CODE_0BE2E9, CODE_0BE2FE).
; Rows: a block a ground type (!EXRAM_YI_Player_GroundTypeLo); in it the sixteen slopes, the high nibble of
; !EXRAM_YI_Player_GroundAngleLo ($00 flat, up to $40 rising to the right, down to $C0 falling to the right);
; for each slope two words: at the coast speed or above it, then below it. Index: type*64 + slope*4 + 2 when
; below. Included by SuperFX/Banks/Bank0A.asm. Read by Yoshi and the skis (CODE_0BE2E9), Super Baby Mario
; (CODE_0B9EFB) and Car (CODE_0BC545).

DATA_yoshi_friction_table:
; Ground type 0 normal
	dw $FFE0,$0020,$FFE0,$0020,$FFE0,$0020,$FFE0,$0020
	dw $FFE0,$0020,$FFE0,$0020,$FFE0,$0020,$FFE0,$0020
	dw $FFE0,$0020,$FFE0,$0020,$FFE0,$0020,$FFE0,$0020
	dw $FFE0,$0020,$FFE0,$0020,$FFE0,$0020,$FFE0,$0020
; Ground type 1 water
	dw $FFFD,$0003,$FFFD,$0003,$FFFD,$0003,$FFFD,$0003
	dw $FFFD,$0003,$FFFD,$0003,$FFFD,$0003,$FFFD,$0003
	dw $FFFD,$0003,$FFFD,$0003,$FFFD,$0003,$FFFD,$0003
	dw $FFFD,$0003,$FFFD,$0003,$FFFD,$0003,$FFFD,$0003
; Ground type 2 soap
	dw $FFFF,$0001,$FFFF,$0001,$FFFF,$0001,$FFFF,$0001
	dw $FFFF,$0001,$FFFF,$0001,$FFFF,$0001,$FFFF,$0001
	dw $FFFF,$0001,$FFFF,$0001,$FFFF,$0001,$FFFF,$0001
	dw $FFFF,$0001,$FFFF,$0001,$FFFF,$0001,$FFFF,$0001
; Ground type 3 ice
	dw $FFFC,$0004,$FFFC,$0004,$FFFC,$0004,$FFFC,$0004
	dw $FFFC,$0004,$FFFC,$0004,$FFFC,$0004,$FFFC,$0004
	dw $FFFC,$0004,$FFFC,$0004,$FFFC,$0004,$FFFC,$0004
	dw $FFFC,$0004,$FFFC,$0004,$FFFC,$0004,$FFFC,$0004
; Ground type 4 snow
	dw $FFD0,$0030,$FFD0,$0030,$FFD0,$0030,$FFD0,$0030
	dw $FFD0,$0030,$FFD0,$0030,$FFD0,$0030,$FFD0,$0030
	dw $FFD0,$0030,$FFD0,$0030,$FFD0,$0030,$FFD0,$0030
	dw $FFD0,$0030,$FFD0,$0030,$FFD0,$0030,$FFD0,$0030
; Ground type 5 mud
	dw $FFF8,$0008,$FFF8,$0008,$FFD0,$0008,$FFF8,$0008
	dw $FFF8,$0008,$FFF8,$0008,$FFF8,$0008,$FFF8,$0008
	dw $FFF8,$0008,$FFF8,$0008,$FFF8,$0008,$FFF8,$0008
	dw $FFF8,$0008,$FFF8,$0008,$FFF8,$0030,$FFF8,$0008
; Ground type 6 skis
	dw $FFFC,$0004,$FFFC,$0004,$FFF8,$0008,$FFF8,$0008
	dw $FFE0,$0020,$FFE0,$0020,$FFE0,$0020,$FFE0,$0020
	dw $FFE0,$0020,$FFE0,$0020,$FFE0,$0020,$FFE0,$0020
	dw $FFF8,$0008,$FFF8,$0008,$FFF8,$0008,$FFFC,$0004
