; The X speed Yoshi settles at with no direction held, in 1/256 pixel a frame: 0 stops, another value slides,
; positive to the right.
; Rows: a block a ground type (!EXRAM_YI_Player_GroundTypeLo); in it the sixteen slopes, the high nibble of
; !EXRAM_YI_Player_GroundAngleLo ($00 flat, up to $40 rising to the right, down to $C0 falling to the right);
; a word each. Index: type*32 + slope*2. Ground type 6 is the skis', which nothing but coasting drives.
; Included by SuperFX/Banks/Bank0A.asm. Read by Yoshi and the skis (CODE_0BE2C4), Super Baby Mario
; (CODE_0B9ED6) and Car (CODE_0BC520).

DATA_yoshi_coast_speed_table:
; Ground type 0 normal
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
; Ground type 1 water
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
; Ground type 2 soap
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
; Ground type 3 ice
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
; Ground type 4 snow
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0000,$0000
; Ground type 5 mud
	dw $0000,$0000,$FF00,$0000,$0000,$0000,$0000,$0000
	dw $0000,$0000,$0000,$0000,$0000,$0000,$0100,$0000
; Ground type 6 skis
	dw $0380,$0340,$0300,$0300,$0480,$0480,$0480,$0480
	dw $0480,$0480,$0480,$0480,$0480,$0480,$0480,$0400
