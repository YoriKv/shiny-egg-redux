;#############################################################################################################
;# AdditionalLevelIDs.asm -- the level-data IDs Additional level IDs adds: !AdditionalLevelIDs_First to $FF.
;#
;# The cartridge's CODE_apply_screen_exit_destination sends every destination of $DE and up to the bandit
;# minigames, though only $DE up to the first added ID are minigames. With Additional level IDs on, its test
;# is this routine's, so a destination past the minigames loads a level, from its row of the pointer table,
;# which then has 256 rows (DATATABLE_YI_LevelDataPtrsAndEntranceData.asm). Assembled by
;# %YI_InsertFeatureCode() (Features_YI.asm) into the default patch freespace when Additional level IDs is
;# on; the hook in CODE_apply_screen_exit_destination is planted under the same condition.
;#############################################################################################################

%patchcode()

;---------------------------------------------------------------------------
; CODE_AdditionalLevelIDs_ExitDestination -- whether a screen exit's
; destination is a level or a bandit minigame. JSLed from
; CODE_apply_screen_exit_destination in place of its CMP.w #$00DE : BCC :
; SBC.w #$00DE, whose branch to CODE_set_player_entrance_from_exit it
; keeps, on the carry this returns.
;
; INPUTS:   A (16-bit) = the destination level-data ID, high byte zero.
; OUTPUTS:  Carry clear: a level, A unchanged.
;           Carry set: a minigame, A = the destination less $DE.
;---------------------------------------------------------------------------
CODE_AdditionalLevelIDs_ExitDestination:
	CMP.w #$00DE
	BCC.b .Return					; a level of the cartridge's, carry clear
	CMP.w #!AdditionalLevelIDs_First
	BCS.b .Added
	SBC.w #$00DE-1					; carry clear from the compare: A-$DE
	SEC
	RTL

.Added:
	CLC						; an added level
.Return:
	RTL

%endpatchcode()
