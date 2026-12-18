; Where Yoshi stands on the title island, db x, y a world, Worlds 1-6. The island after
; a world is cleared reads that world's row. Included by Banks/Bank17.asm.

; World 1's position, which CODE_gm_load_title_screen loads as immediates in place of
; row 0.
!Define_YI_Title_World1YoshiX = $DA
!Define_YI_Title_World1YoshiY = $58

DATA_title_yoshi_positions:
	db !Define_YI_Title_World1YoshiX,!Define_YI_Title_World1YoshiY
	db $A1,$21
	db $C8,$BB
	db $20,$B9
	db $34,$40
	db $B9,$D4
