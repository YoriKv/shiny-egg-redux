; A byte a slot: the LZ2 graphics file each extra tile slot of the title loads, $00 for none.
; Slot 1 is BG1 and BG2's characters $100-$17F (VRAM word $2800), slot 2 $180-$1FF ($2C00).
; A file is 2,048 raw bytes, 128 2bpp characters; LZ2 $00 is 4,096, never a slot's file,
; so $00 is free to mean none. None in the original game. Read with Advanced title screen
; settings on, by CODE_AdvancedTitle_LoadGraphics. Included by
; Features/AdvancedTitleScreenSettings.asm.

DATA_title_graphics:
	db $00
	db $00
