; The BG scroll settings: how fast Layers 2, 3 and 4 follow the camera, six tables of a word for each of
; the 32 settings !RAM_YI_Level_LevelHeaderBGScrollSettingLo picks from. Index: setting*2.
; A rate is a signed 8.8 multiplier of the camera's distance: $0100 moves with it, $0080 at half its speed.
; $0000 leaves the layer's position as it is. A Y rate with its top bit set puts the layer's Y on the
; camera's. Settings $15 to $1F are filler.
; Included by Banks/Bank04.asm. Read by CODE_04FE43, which hands a setting's six rates to FXCODE_0993B3.
; docs/yi/bg23-rendering.md, section 5.1.

DATA_bg2_x_scroll_rates:
	dw $0040,$0080,$0100,$0080,$0080,$0080,$0080,$0080	; $00-$07
	dw $0040,$00C0,$0080,$00C0,$0000,$0080,$0000,$0000	; $08-$0F
	dw $0080,$0080,$0080,$0080,$0040,$0100,$0100,$0100	; $10-$17
	dw $0100,$0100,$0100,$0100,$0100,$0100,$0100,$0100	; $18-$1F

DATA_bg2_y_scroll_rates:
	dw $0040,$FFFF,$FFFF,$0040,$0040,$0040,$0040,$0040	; $00-$07
	dw $FFFF,$0060,$0040,$FFFF,$0000,$FFFF,$0000,$0000	; $08-$0F
	dw $0100,$0040,$0040,$0040,$0040,$0100,$0100,$0100	; $10-$17
	dw $0100,$0100,$0100,$0100,$0100,$0100,$0100,$0100	; $18-$1F

DATA_bg3_x_scroll_rates:
	dw $0020,$0040,$0100,$0100,$0000,$0040,$0133,$0080	; $00-$07
	dw $0040,$0040,$0020,$0000,$0040,$0000,$0040,$0000	; $08-$0F
	dw $0040,$0040,$0080,$00C0,$0000,$0100,$0100,$0100	; $10-$17
	dw $0100,$0100,$0100,$0100,$0100,$0100,$0100,$0100	; $18-$1F

DATA_bg3_y_scroll_rates:
	dw $0020,$FFFF,$FFFF,$FFFF,$0000,$0040,$0133,$0040	; $00-$07
	dw $FFFF,$0020,$0020,$0000,$0020,$0000,$0040,$0000	; $08-$0F
	dw $0100,$0020,$0040,$0060,$0000,$0100,$0100,$0100	; $10-$17
	dw $0100,$0100,$0100,$0100,$0100,$0100,$0100,$0100	; $18-$1F

DATA_bg4_x_scroll_rates:
	dw $0100,$0100,$0100,$0100,$0100,$0100,$0166,$0000	; $00-$07
	dw $0100,$0100,$0100,$0000,$0000,$0100,$0000,$0000	; $08-$0F
	dw $0020,$0060,$0100,$0100,$0000,$0100,$0100,$0100	; $10-$17
	dw $0100,$0100,$0100,$0100,$0100,$0100,$0100,$0100	; $18-$1F

DATA_bg4_y_scroll_rates:
	dw $0100,$0100,$0100,$0100,$0100,$0100,$0000,$0000	; $00-$07
	dw $0100,$0100,$0100,$0000,$0000,$0100,$0000,$0000	; $08-$0F
	dw $0100,$0020,$0100,$0100,$0000,$0100,$0100,$0100	; $10-$17
	dw $0100,$0100,$0100,$0100,$0100,$0100,$0100,$0100	; $18-$1F
