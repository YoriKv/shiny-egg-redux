; The stage clear score screen's board on BG1, tilemap DMA queue table entry
; $0C (DATA_tilemap_dma_queue_pointers), which CODE_01B606 selects.
;
; Every record is a fill: a VRAM word address, the control word
; CODE_process_tilemap_dma_queue reads (bit 15 a column, bit 14 a fill, bits
; 0-12 the bytes less one) and the one tile word it repeats. A later record
; writes over an earlier one: the columns lie over the board's rows. dw $FFFF
; ends the queue, so no tile word may be $FFFF. The editor rewrites the tile
; words and keeps the rest.
; Included by Banks/Bank01.asm.

DATA_score_screen_board:
	dw $6800,$40BF,$18EE
	dw $68A0,$447F,$1A11
	dw $6860,$C029,$18EE
	dw $6861,$C029,$18EE
	dw $687E,$C029,$18EE
	dw $687F,$C029,$18EE
	dw $6B00,$413F,$18EE
	dw $FFFF
