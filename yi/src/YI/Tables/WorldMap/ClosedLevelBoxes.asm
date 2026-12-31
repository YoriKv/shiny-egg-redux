; The two empty 3 by 3 boxes the world map's level panel draws in place of a
; picture, BG1 tilemap words, a row each. CODE_17C962 draws a box over every
; level of the world by DATA_17DCEF: the castle's over the fourth and the
; eighth, the level's over the others. CODE_17C9A8 ORs the world's palette
; (DATA_17C9EA) into each word. The editor rewrites the words and keeps their
; palette bits, which are 0.
; Included by Banks/Bank17.asm.

DATA_map_closed_level_box_top:
	dw $2187,$218F,$6187

DATA_map_closed_level_box_middle:
	dw $2198,$218E,$6198

DATA_map_closed_level_box_bottom:
	dw $A187,$A18F,$E187

DATA_map_closed_castle_box_top:
	dw $21F5,$21F5,$21F5

DATA_map_closed_castle_box_middle:
	dw $21F7,$21F7,$21F7

DATA_map_closed_castle_box_bottom:
	dw $21F7,$21F6,$21F7
