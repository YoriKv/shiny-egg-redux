; The wooden frame around the score screen's board on BG1, tilemap DMA queue
; table entry $0F (DATA_tilemap_dma_queue_pointers), which CODE_01B95B selects.
; The records are those of Board.asm: a corner is one tile word written out, a
; side a fill. The editor rewrites the tile words and keeps the rest.
; Included by Banks/Bank01.asm.

DATA_score_screen_board_frame:
	dw $6862,$0001,$1A02
	dw $6863,$4033,$1A03
	dw $687D,$0001,$1A04
	dw $6882,$C025,$1A05
	dw $6883,$0001,$1A00
	dw $6884,$4031,$1A01
	dw $689D,$C025,$1A15
	dw $68A3,$C023,$1A10
	dw $6AE2,$0001,$1A12
	dw $6AE3,$4033,$1A13
	dw $6AFD,$0001,$1A14
	dw $FFFF
