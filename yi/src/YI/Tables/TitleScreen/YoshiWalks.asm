; Yoshi's walk on the island after a world is cleared, a list a world, Worlds 1-6. He
; starts where the world's row of YoshiPositions.asm stands him and walks to each point in
; turn (CODE_178DFE); after the last, the world's castle explodes. A point is db flags, x,
; y, height: x, y and height as an object record's (Objects.asm), bit 7 of flags set on a
; list's last point and the other bits unread. The offsets are the labels', so a list may
; change length: the patch freespace after the lists gives way to them. Included by
; Banks/Bank13.asm.

DATA_title_yoshi_walk_offsets:
	dw DATA_title_yoshi_walk_world1-DATA_title_yoshi_walks
	dw DATA_title_yoshi_walk_world2-DATA_title_yoshi_walks
	dw DATA_title_yoshi_walk_world3-DATA_title_yoshi_walks
	dw DATA_title_yoshi_walk_world4-DATA_title_yoshi_walks
	dw DATA_title_yoshi_walk_world5-DATA_title_yoshi_walks
	dw DATA_title_yoshi_walk_world6-DATA_title_yoshi_walks

DATA_13FDA5:
DATA_title_yoshi_walks:
DATA_title_yoshi_walk_world1:
	db $00,$D6,$60,$00
	db $00,$BB,$54,$00
	db $00,$A2,$31,$00
	db $00,$C1,$15,$00
	db $80,$A1,$21,$00
DATA_title_yoshi_walk_world2:
	db $00,$9E,$21,$00
	db $00,$A9,$DF,$00
	db $00,$BD,$AF,$00
	db $00,$D7,$CE,$00
	db $80,$C8,$BB,$00
DATA_title_yoshi_walk_world3:
	db $00,$DB,$B4,$00
	db $00,$E9,$A6,$00
	db $00,$0F,$A4,$00
	db $00,$20,$B9,$00
	db $00,$18,$EF,$00
	db $80,$20,$B9,$00
DATA_title_yoshi_walk_world4:
	db $00,$61,$00,$00
	db $00,$61,$1C,$00
	db $00,$41,$38,$00
	db $00,$24,$30,$00
	db $80,$34,$40,$00
DATA_title_yoshi_walk_world5:
	db $00,$21,$65,$00
	db $00,$E8,$5B,$00
	db $00,$E6,$1C,$00
	db $00,$C9,$19,$10
	db $00,$C4,$0A,$20
	db $00,$D6,$02,$30
	db $00,$D7,$14,$33
	db $00,$D0,$0C,$34
	db $00,$D2,$FF,$37
	db $00,$D3,$F1,$3B
	db $00,$D6,$E3,$43
	db $00,$E0,$E9,$45
	db $00,$EA,$EF,$4C
	db $00,$F7,$F5,$53
	db $00,$F7,$01,$55
	db $00,$F8,$0F,$5B
	db $80,$FB,$2A,$5C
DATA_title_yoshi_walk_world6:
	db $00,$E0,$D6,$00
	db $00,$FA,$A7,$00
	db $00,$2B,$C0,$00
	db $00,$50,$F3,$00
	db $00,$53,$2C,$00
	db $00,$21,$26,$00
	db $80,$04,$15,$00
