; The banners a mini-battle shows over its field as it ends, two rows of BG3's
; tilemap at VRAM $3400 in the mini-battle's BG3 characters. CODE_119305 copies
; one, chosen through DATA_mini_battle_banner_offsets, into the tilemap DMA
; queue (!RAM_YI_Global_TilemapDMAQueueBuffer) a word at a time up to and
; including its $FFFF, which then ends the queue.
;
; A banner is records, then dw $FFFF. A record is a VRAM word address, the
; control word CODE_process_tilemap_dma_queue reads (bit 15 a column, bit 14
; a fill, bit 13 a read from VRAM, bits 0-12 the bytes less one), and here,
; every record being a row written out, its tile words. A tile word of $FFFF
; would end the copy. The editor rewrites the tile words and keeps the rest.
; Included by Banks/Bank11.asm.

DATA_mini_battle_result_banners:
DATA_mini_battle_banner_you_win:
	dw $35AC,$0011
	dw $2520,$2521,$2522,$217F,$2523,$2524,$E532,$257F,$A530
	dw $35CC,$0011
	dw $2530,$A521,$A521,$217F,$2533,$2534,$2532,$257F,$2529
	dw $FFFF

DATA_mini_battle_banner_player_1_wins:
	dw $35A9,$001D
	dw $2527,$2525,$2521,$2520,$2526,$2527,$217F,$254E,$217F,$2523,$2524,$E532,$E531,$217F,$A530
	dw $35C9,$001D
	dw $2539,$2535,$2536,$2530,$2535,$2537,$217F,$255E,$217F,$2533,$2534,$2532,$2531,$217F,$2529
	dw $FFFF

DATA_mini_battle_banner_player_2_wins:
	dw $35AA,$001D
	dw $2D27,$2D25,$2D21,$2D20,$2D26,$2D27,$217F,$2D4F,$217F,$2D23,$2D24,$ED32,$ED31,$217F,$AD30
	dw $35CA,$001D
	dw $2D39,$2D35,$2D36,$2D30,$2D35,$2D37,$217F,$2D5F,$217F,$2D33,$2D34,$2D32,$2D31,$217F,$2D29
	dw $FFFF

DATA_mini_battle_banner_you_lose:
	dw $35AC,$0013
	dw $2D20,$2D21,$2D22,$217F,$2D25,$2D21,$ED31,$2D26,$217F,$AD30
	dw $35CC,$0013
	dw $2D30,$AD21,$AD21,$217F,$2D35,$AD21,$2D31,$2D35,$217F,$2D29
	dw $FFFF
