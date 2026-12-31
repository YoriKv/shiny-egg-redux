; The mini-battles menu the world map's level panel becomes with the code held
; on Select, USA V1.0, BG1 tilemap words that CODE_17EF54 lays: its
; tab, the panel's top row, the seven names under the pictures (the four of
; the upper row, then the three of the lower), the line that joins the
; two-player ones and the MAP box. The panel's other rows are LevelPanel.asm's
; and the pictures are drawn over by code. The editor rewrites the words of the
; USA V1.0 file.
; Included by Banks/Bank17.asm.

DATA_mini_battle_menu_tab:
	dw $2D86,$2D8F,$2DDB,$2DDC,$2DDD,$2DDE,$2DCB,$2DCC
	dw $2DCA,$2D8F,$6D86

DATA_mini_battle_menu_top:
	dw $2DBF,$2DBF,$AD99,$2D8F,$2D8E,$2D8E,$2D8E,$2D8E
	dw $2D8E,$2D8E,$2D8E,$2D8E,$2D8E,$2D8E,$2D8E,$2D8F
	dw $2D8F,$2D8F,$2D8F,$2D8F,$2D8F,$2D8F,$2D8F,$2D8F
	dw $0D8F,$2D8F,$2D8F,$2D8F,$2D8F,$ED99,$2DBF,$2DBF

DATA_mini_battle_menu_name_1:
	dw $2DC0,$2DC1,$2DC2,$2DC3,$2DC4

DATA_mini_battle_menu_name_2:
	dw $2DC0,$2DC1,$2DC2,$2DC8,$2DC9

DATA_mini_battle_menu_name_3:
	dw $2DC5,$2DC6,$2DC7,$2DD5,$2D8C

DATA_mini_battle_menu_name_4:
	dw $2DD0,$2DD1,$2DD2,$2DD3,$2DD4

DATA_mini_battle_menu_name_5:
	dw $2D8E,$2DD6,$2DD7,$2DD8,$2DD9

DATA_mini_battle_menu_name_6:
	dw $2DC0,$2DC1,$2DC2,$2DC3,$2DC4

DATA_mini_battle_menu_name_7:
	dw $2DD0,$2DD1,$2DD2,$2DD3,$2DD4

DATA_mini_battle_menu_two_player_line:
	dw $2DFC,$2DFD,$2DFD,$2DFD,$2DFD,$2DDF,$2DCD,$2DCE
	dw $2DCF,$6DDF,$2DFD,$2DFD,$2DFD,$2DFD,$6DFC

DATA_mini_battle_menu_map_box_top:
	dw $399F,$398F,$398F,$398F,$799F

DATA_mini_battle_menu_map_box_middle:
	dw $3998,$398E,$398E,$398E,$7998

DATA_mini_battle_menu_map_box_bottom:
	dw $B99F,$B98F,$B98F,$B98F,$F99F
