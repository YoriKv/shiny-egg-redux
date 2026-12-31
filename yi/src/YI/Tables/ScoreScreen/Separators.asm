; The two lines the stage clear score screen draws between its rows, 24 BG3
; tilemap words each. CODE_01B606 copies both into the tilemap at VRAM $3400:
; DATA_score_screen_sep_tiles at row 7, DATA_points_separator_tiles at row 18,
; both from column 4. CODE_01CFA3 copies the second into the pause screen's at
; row 16. The editor rewrites the words.
; Included by Banks/Bank01.asm.

DATA_score_screen_sep_tiles:
	dw $0145,$0146,$8145,$C146,$4145,$4146,$0145,$0146
	dw $8145,$8146,$4145,$0146,$0145,$8146,$0145,$0146
	dw $0145,$0146,$8145,$C146,$0145,$0146,$8145,$0146

DATA_points_separator_tiles:
	dw $0145,$0146,$8145,$8146,$0145,$0146,$0145,$0146
	dw $8145,$8146,$0145,$8146,$0145,$8146,$8145,$0146
	dw $4145,$0146,$8145,$0146,$0145,$8146,$0145,$0146
