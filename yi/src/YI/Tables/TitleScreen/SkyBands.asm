; HDMA channel 1's indirect table for BG1's scroll on the title: lines, then the address
; of an X, Y scroll pair: the sky from Layer 3, the horizon clouds' bands, the Mode 7
; island from Layer 1. The load copies it to $7E5D18. Included by Banks/Bank17.asm.

DATA_title_sky_scroll_bands:
	db $5F : dw !RAM_YI_Global_Layer3XPosLo
	db $01 : dw !RAM_YI_TitleScreen_CloudBandScrolls
	db $01 : dw !RAM_YI_TitleScreen_CloudBandScrolls+$04
	db $01 : dw !RAM_YI_TitleScreen_CloudBandScrolls+$08
	db $02 : dw !RAM_YI_TitleScreen_CloudBandScrolls+$0C
	db $03 : dw !RAM_YI_TitleScreen_CloudBandScrolls+$10
	db $04 : dw !RAM_YI_TitleScreen_CloudBandScrolls+$14
	db $05 : dw !RAM_YI_TitleScreen_CloudBandScrolls+$18
	db $06 : dw !RAM_YI_TitleScreen_CloudBandScrolls+$1C
	db $01 : dw !RAM_YI_Global_Layer1XPosLo
	db $00
