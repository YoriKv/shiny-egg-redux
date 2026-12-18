; A word a world, Worlds 1-6: the byte offset, in the object records, of the world's
; castle. Once the world is cleared the load hides that record and the world's slot
; waves a flag; World 6's offset is into ObjectsFinal.asm. Included by Banks/Bank10.asm.

DATA_title_cleared_castle_offsets:
	dw $01CC
	dw $01D0
	dw $0070
	dw $0074
	dw $0168
	dw $0070
