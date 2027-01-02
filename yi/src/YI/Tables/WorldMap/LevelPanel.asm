; The world map's level panel, BG1 tilemap words that CODE_17D8CD to
; CODE_17DA65 lay over the map: the tabs of the worlds, the panel under them
; and the frames on it. The level pictures, the level numbers and the dashes
; are drawn over it by code.
;
; The tabs, the panel's top rows and the Score and controls box are written as
; they are. Every other table is ORed with the current world's palette
; (DATA_17C9EA). A row is 32 words, from column 0, unless its label says less.
; The editor rewrites the words; of the ORed ones it keeps the palette bits.
; Included by Banks/Bank17.asm.

DATA_map_panel_world_tabs:
	dw $2D86,$2D8F,$2D80,$6D86,$3186,$318F,$3181,$7186
	dw $3586,$358F,$3582,$7586,$2186,$218F,$2183,$6186
	dw $2586,$258F,$2584,$6586,$2986,$298F,$2985,$6986

DATA_map_panel_top_world_1:
	dw $39BF,$39BF,$AD99,$2D8F,$2D8E,$2D8E,$2D8E,$2D8E
	dw $2D8F,$2D8F,$2D8F,$2D8F,$2D8F,$2D8F,$2D8F,$2DE2
	dw $2DE3,$2DE3,$2DE3,$6DE2,$2D8F,$2D8F,$2D8F,$2D8F
	dw $2D8F,$2D8F,$2D8F,$2D8F,$2D8F,$ED99,$39BF,$39BF

DATA_map_panel_middle_row:
	dw $39BF,$39BF,$2198,$218E,$218E,$218E,$218E,$218E
	dw $218E,$218E,$218E,$218E,$218E,$218E,$218E,$218E
	dw $218E,$218E,$218E,$218E,$218E,$218E,$218E,$218E
	dw $218E,$218E,$218E,$218E,$218E,$6198,$39BF,$39BF

DATA_map_panel_bottom_row:
	dw $39BF,$39BF,$21A1,$21AF,$21AF,$21AF,$21AF,$21AF
	dw $21AF,$21AF,$21AF,$21AF,$21AF,$21AF,$21AF,$21AF
	dw $21AF,$21AF,$21AF,$21AF,$21AF,$21AF,$21AF,$21AF
	dw $21AF,$21AF,$21AF,$21AF,$21AF,$61A1,$39BF,$39BF

DATA_map_panel_top_world_2:
	dw $39BF,$39BF,$B199,$318F,$318F,$318F,$318F,$318F
	dw $318E,$318E,$318E,$318E,$318F,$318F,$318F,$31E2
	dw $31E3,$31E3,$31E3,$71E2,$318F,$318F,$318F,$318F
	dw $318F,$318F,$318F,$318F,$318F,$F199,$39BF,$39BF

DATA_map_panel_top_world_3:
	dw $39BF,$39BF,$B599,$358F,$358F,$358F,$358F,$358F
	dw $358F,$358F,$358F,$358F,$358E,$358E,$358E,$35E4
	dw $35E3,$35E3,$35E3,$75E2,$358F,$358F,$358F,$358F
	dw $358F,$358F,$358F,$358F,$358F,$F599,$39BF,$39BF

DATA_map_panel_top_world_4:
	dw $39BF,$39BF,$A199,$218F,$218F,$218F,$218F,$218F
	dw $218F,$218F,$218F,$218F,$218F,$218F,$218F,$21E2
	dw $21E5,$21E5,$21E5,$61E4,$218F,$218F,$218F,$218F
	dw $218F,$218F,$218F,$218F,$218F,$E199,$39BF,$39BF

DATA_map_panel_top_world_5:
	dw $39BF,$39BF,$A599,$258F,$258F,$258F,$258F,$258F
	dw $258F,$258F,$258F,$258F,$258F,$258F,$258F,$25E2
	dw $25E3,$25E3,$25E3,$65E2,$258E,$258E,$258E,$258E
	dw $258F,$258F,$258F,$258F,$258F,$E599,$39BF,$39BF

DATA_map_panel_top_world_6:
	dw $39BF,$39BF,$A999,$298F,$298F,$298F,$298F,$298F
	dw $298F,$298F,$298F,$298F,$298F,$298F,$298F,$29E2
	dw $29E3,$29E3,$29E3,$69E2,$298F,$298F,$298F,$298F
	dw $298E,$298E,$298E,$298E,$298F,$E999,$39BF,$39BF

DATA_map_panel_score_box_top:
	dw $399F,$398F,$398F,$398F,$398F,$398F,$398F,$398F
	dw $799F

DATA_map_panel_score_box_middle:
	dw $3998,$398E,$398E,$398E,$398E,$398E,$398E,$398E
	dw $7998

DATA_map_panel_score_box_bottom:
	dw $B99F,$B98F,$B98F,$B98F,$B98F,$B98F,$B98F,$B98F
	dw $F99F

DATA_map_panel_small_box_top:
	dw $2187,$21F0,$6187

DATA_map_panel_small_box_middle:
	dw $21F1,$21F2,$21F3

DATA_map_panel_small_box_bottom:
	dw $A187,$21F4,$E187

DATA_map_panel_fort_top:
	dw $21E8,$21E9,$21EA,$61E9,$61E8

DATA_map_panel_castle_top:
	dw $21EB,$21EC,$21ED,$61EC,$61EB

DATA_map_panel_fort_top_world_3:
	dw $21EB,$21E9,$21EA,$61E9,$61E8

DATA_map_panel_fort_top_world_4:
	dw $21E8,$21FA,$21FB,$61FA,$61EB

DATA_map_panel_fort_and_castle_row_1:
	dw $21EF,$21F5,$21F5,$21F5,$61EF

DATA_map_panel_fort_row_2:
	dw $61F8,$21F7,$21F7,$21F7,$21F8

DATA_map_panel_castle_row_2:
	dw $61F8,$21F7,$21F7,$21F7,$61EF

DATA_map_panel_fort_and_castle_row_3:
	dw $21EF,$21F7,$21F6,$21F7,$61EF

DATA_map_panel_fort_bottom:
	dw $21EE,$21E0,$21E6,$21E3,$61EE

DATA_map_panel_castle_bottom:
	dw $21EE,$21E0,$21E6,$21E7,$61EE

;-------------------------------------------------------------------------
; CODE_gm22_input_gate_level_select -- overworld input gate / CODE_level_select trampoline.
; Called from CODE_gm22_inner_dispatcher's idle path (state $1118 == 0).
;
; Two early-exits before falling into CODE_level_select:
;   - $093D & $20 = SELECT held ($093D is Controller1 Data2, byetUDLR): jump to
;     CODE_gm22_check_mini_battle_code, where the Select-held X,X,Y,B,A unlock sequence
;     (DATA_mini_battle_unlock_sequence) is matched. So holding Select suppresses
;     the normal cursor/level-select poll.
;   - A/B held over the two signpost tiles ($1112 == $0A/$0B; CODE_gm20_prepare_overworld
;     writes $0B/$0C into every world's map-tile bytes 10/11, so they are always
;     selectable): set $1118 to the extended state ($18 = show-scores cinematic,
;     $28 = extended-scene start) then JMP CODE_17E17F.
; Otherwise: fall through to CODE_level_select.
