; Yoshi's top running speed, in 1/256 pixel a frame: past it a held direction no longer speeds him up and he
; coasts back to it. Halved while !EXRAM_YI_Player_MouthStateLo is not 0 and while he flutters (CODE_0BE236).
; Rows: a block a ground type (!EXRAM_YI_Player_GroundTypeLo); in it the sixteen slopes, the high nibble of
; !EXRAM_YI_Player_GroundAngleLo ($00 flat, up to $40 rising to the right, down to $C0 falling to the right);
; for each slope two words, running right, then left. Index: type*64 + slope*4 + 2 when left.
; Included by SuperFX/Banks/Bank0A.asm. Read by Yoshi (CODE_0BE236, CODE_0BE28F), Super Baby Mario
; (CODE_0B9E58, CODE_0B9EAA) and Car (CODE_0BC4CB, CODE_0BC4FA).

DATA_yoshi_max_speed_table:
; Ground type 0 normal
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
; Ground type 1 water
	dw $0180,$FE80,$0180,$FE80,$0180,$FE80,$0180,$FE80
	dw $0180,$FE80,$0180,$FE80,$0180,$FE80,$0180,$FE80
	dw $0180,$FE80,$0180,$FE80,$0180,$FE80,$0180,$FE80
	dw $0180,$FE80,$0180,$FE80,$0180,$FE80,$0180,$FE80
; Ground type 2 soap
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
; Ground type 3 ice
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
	dw $0300,$FD00,$0300,$FD00,$0300,$FD00,$0300,$FD00
; Ground type 4 snow
	dw $0290,$FD70,$0290,$FD70,$0290,$FD70,$0290,$FD70
	dw $0290,$FD70,$0290,$FD70,$0290,$FD70,$0290,$FD70
	dw $0290,$FD70,$0290,$FD70,$0290,$FD70,$0290,$FD70
	dw $0290,$FD70,$0290,$FD70,$0290,$FD70,$0290,$FD70
; Ground type 5 mud
	dw $0100,$FF00,$0100,$FF00,$0080,$FD00,$0100,$FF00
	dw $0100,$FF00,$0100,$FF00,$0100,$FF00,$0100,$FF00
	dw $0100,$FF00,$0100,$FF00,$0100,$FF00,$0100,$FF00
	dw $0100,$FF00,$0100,$FF00,$0300,$FF80,$0100,$FF00
