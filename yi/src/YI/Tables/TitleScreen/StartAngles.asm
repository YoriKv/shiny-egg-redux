; The angle the title island starts at, a word a world, Worlds 1-6; rows are read as
; YoshiPositions.asm's.
; Included by Banks/Bank17.asm.

; World 1's angle, which CODE_gm_load_title_screen loads as an immediate in place of
; row 0.
!Define_YI_Title_World1StartAngle = $0070

DATA_title_start_angles:
	dw !Define_YI_Title_World1StartAngle
	dw $004D
	dw $001C
	dw $00EF
	dw $009C
	dw $002A
