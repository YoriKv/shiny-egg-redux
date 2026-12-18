;#############################################################################################################
;# AdvancedTitleScreenSettings.asm -- the title screen's settings past the cartridge's: each world's version,
;# and two extra tile slots.
;#
;# The title shows the night island where !RAM_YI_Level_FinalWorldUnlockedFlagLo is set, which the stock load
;# sets for World 6 alone. With Advanced title screen settings on, CODE_load_title_screen_gfx sets it from
;# DATA_title_versions first, after the load's own world test, so the load's five two-way tests read the
;# world's row. After the title's scene program it loads the LZ2 file each slot of DATA_title_graphics names
;# to BG1 and BG2's characters $100-$17F and $180-$1FF, which nothing else of the title or the file menu
;# writes (docs/yi/title-screen.md). The code and the tables are assembled by %YI_InsertFeatureCode()
;# (Features_YI.asm) in the default patch freespace; the slots' scene programs in bank $00's.
;#############################################################################################################

%patchcode()

;---------------------------------------------------------------------------
; CODE_AdvancedTitle_SetVersion -- the final-world flag from the world's row of
; DATA_title_versions. JSLed from CODE_load_title_screen_gfx in place of its
; LDA.b #$68 : STA.b $10, which it runs. The row is CurrentWorld / 2, one
; less while bit 7 of !RAM_YI_TitleScreen_Reason is set: a world's end, after the boss clear or
; the final cinema has moved CurrentWorld on a world.
;
; INPUTS:   8-bit A; !RAM_YI_Level_CurrentWorldLo; !RAM_YI_TitleScreen_Reason; DBR $00.
; OUTPUTS:  !RAM_YI_Level_FinalWorldUnlockedFlagLo; DP $10 = $68; 8-bit X.
;---------------------------------------------------------------------------
CODE_AdvancedTitle_SetVersion:
	SEP.b #$10
	LDA.w !RAM_YI_Level_CurrentWorldLo
	LSR
	BIT.w !RAM_YI_TitleScreen_Reason
	BPL.b CODE_AdvancedTitle_SetVersion_Row
	DEC
CODE_AdvancedTitle_SetVersion_Row:
	TAX
	LDA.l DATA_title_versions,x
	STA.w !RAM_YI_Level_FinalWorldUnlockedFlagLo
	LDA.b #$68
	STA.b $10
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedTitle_LoadGraphics -- the title's scene program, then each extra
; tile slot. JMLed from CODE_load_title_screen_gfx in place of its
; LDY.w #$004F : JMP.w CODE_load_compressed_gfx_files. Runs program $4F
; through CODE_load_compressed_gfx_files_l; then for each slot of
; DATA_title_graphics that is not $00 puts its file in the direct-page slot
; its program names (slot 1 $11, slot 2 $12) and runs that program the same
; way: the game's own loader, so an added LZ2 number and an MSU-1 file row take
; the path a level's do. The load reads neither byte afterward (the stars write
; $10 and $12 before reading them), and the program reads only $10.
;
; INPUTS:   8-bit A, 16-bit X and Y; DBR $00 and the caller's DBR on the
;           stack, pushed by CODE_load_title_screen_gfx; direct page $0000.
; OUTPUTS:  VRAM as program $4F leaves it, and words $2800-$2BFF and
;           $2C00-$2FFF the slots' files; DP $11/$12 the slots' files where set.
;           8-bit A, X and Y; the caller's DBR pulled; RTL to
;           CODE_load_title_screen_gfx's caller, as CODE_load_compressed_gfx_files
;           returns. Every path pulls the one byte it was entered over.
;---------------------------------------------------------------------------
CODE_AdvancedTitle_LoadGraphics:
	LDY.w #$004F
	JSL.l CODE_load_compressed_gfx_files_l
	LDA.l DATA_title_graphics
	BEQ.b CODE_AdvancedTitle_LoadGraphics_Second
	STA.b $11
	REP.b #$10
	LDY.w #DATA_AdvancedTitle_SlotPrograms-DATA_scene_gfx_layout
	JSL.l CODE_load_compressed_gfx_files_l
CODE_AdvancedTitle_LoadGraphics_Second:
	LDA.l DATA_title_graphics+$01
	BEQ.b CODE_AdvancedTitle_LoadGraphics_Done
	STA.b $12
	REP.b #$10
	LDY.w #DATA_AdvancedTitle_SlotPrograms+$04-DATA_scene_gfx_layout
	JSL.l CODE_load_compressed_gfx_files_l
CODE_AdvancedTitle_LoadGraphics_Done:
	PLB
	RTL

	incsrc "../Tables/TitleScreen/Versions.asm"
	incsrc "../Tables/TitleScreen/Graphics.asm"

%endpatchcode()

; The slots' scene programs, in the format of DATA_scene_gfx_layout, which CODE_load_compressed_gfx_files
; reads with a 16-bit Y from that label under data bank $00: so here, in bank $00 after it. Each is one LZ2
; entry naming a direct-page slot, then the end.
%patchcode_in($00)
DATA_AdvancedTitle_SlotPrograms:
	db $F1 : dw $2800 : db $FF					; slot 1: DP $11 to characters $100-$17F
	db $F2 : dw $2C00 : db $FF					; slot 2: DP $12 to characters $180-$1FF
	assert DATA_AdvancedTitle_SlotPrograms > DATA_scene_gfx_layout && pc()-1-DATA_scene_gfx_layout < $10000, "The title's slot programs are out of DATA_scene_gfx_layout's reach."
%endpatchcode()
