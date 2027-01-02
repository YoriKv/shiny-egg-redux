; @name Skip Welcome Level
; @description The opening story leads to the world map, at 1-1, instead of Welcome to Yoshi's
; @description Island. With Skip Prologue, a new save starts on the world map.
; @author Shiny Egg
; @category Skips and Speedups
;
; CODE_04E1A8, the prologue's ending, sets game mode $0B, the fade into a level load, with level $0B,
; Welcome to Yoshi's Island. This rewrites its two operands to game mode $1F, the fade to the world map a
; returning save takes, and level $00, 1-1.

org CODE_04E1A8+$05
	LDA.w #!Define_YI_GameMode1F
	STA.w !RAM_YI_Global_CurrentGameMode
	LDA.w #!Define_YI_LevelID_MakeEggsThrowEggs
	STA.w !RAM_YI_Level_CurrentLevelFromMapLo
