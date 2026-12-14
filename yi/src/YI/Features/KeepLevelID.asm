;#############################################################################################################
;# KeepLevelID.asm -- the level-data ID of the level being loaded, kept in RAM.
;#
;# The game keeps no level-data ID once a load has its pointers, so Advanced level settings' lookup and the
;# level patches' dispatch (Features/PatchHooks.asm) read the one this keeps. Assembled by
;# %YI_InsertFeatureCode() (Features_YI.asm), first in the default patch freespace, when either is on; the
;# hook in CODE_load_level_data_pointers is planted under the same condition.
;#############################################################################################################

%patchcode()

;---------------------------------------------------------------------------
; CODE_KeepLevelID -- keeps the level-data ID. JSLed from
; CODE_load_level_data_pointers in place of its first two instructions,
; AND.w #$00FF : ASL, which it runs. Reached by a load from the map, a screen
; exit, a retry and a middle-ring restart; not by a bandit minigame's exit
; nor by the intro's storybook (game mode $38).
;
; INPUTS:   A (16-bit) = the level-data ID in its low byte.
; OUTPUTS:  A = the ID times two, the flags as that ASL leaves them;
;           !RAM_YI_Level_KeptLevelID = the ID, high byte zero.
;---------------------------------------------------------------------------
CODE_KeepLevelID:
	AND.w #$00FF
	STA.l !RAM_YI_Level_KeptLevelID
	ASL
	RTL

%endpatchcode()
