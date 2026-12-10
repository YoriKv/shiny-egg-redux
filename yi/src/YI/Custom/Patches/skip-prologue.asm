; @name Skip Prologue
; @description On a new save, skips the "Once upon a time..." stork prologue and goes where the prologue
; @description would have ended: Welcome to Yoshi's Island, or the world map with Skip Welcome Level.
; @author Shiny Egg
; @category Skips and Speedups
;
; CODE_179932, the new-game branch, sends a save with no progress to game mode $37, the prologue's fade.
; This replaces that store with a call doing what the prologue's ending, CODE_04E1A8, does when the stork
; lands. The game mode and level are read from that ending's own operands, so a patch that changes where
; the prologue ends changes where this goes too.

org CODE_179932+$21
	JSR.w SkipPrologue_GoToPrologueEnd
	NOP #2								; the rest of the replaced store

%patchcode_in($17)
SkipPrologue_GoToPrologueEnd:
	REP.b #$20
	LDA.l CODE_04E1A8+$06						; the ending's game mode
	STA.w !RAM_YI_Global_CurrentGameMode
	LDA.l CODE_04E1A8+$0C						; the ending's level
	STA.w !RAM_YI_Level_CurrentLevelFromMapLo
	SEP.b #$20
	RTS
%endpatchcode()
