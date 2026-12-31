; The two tabs of the world map's controls screen, 9 BG1 tilemap words each,
; which CODE_17E85D writes to row 2 from columns 4 and 13. The rest of the
; screen is laid by the code. The editor rewrites the words.
; Included by Banks/Bank17.asm.

DATA_map_controls_tab_1:
	dw $2D86,$2D65,$2D66,$2D67,$2D68,$2D75,$2D76,$2D77
	dw $6D86

DATA_map_controls_tab_2:
	dw $3186,$3165,$317F,$3158,$3178,$3125,$3126,$3127
	dw $7186
