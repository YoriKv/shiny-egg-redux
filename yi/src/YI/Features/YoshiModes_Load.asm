;#############################################################################################################
;# YoshiModes_Load.asm -- the 65816 side of Advanced level Yoshi settings: the Yoshi modes, a level's setting
;# that names one, and the code that puts it where the SuperFX reads it (docs/yi/yoshi-movement.md#yoshi-modes).
;#
;# Assembled by %YI_InsertFeatureCode() (Features_YI.asm) after AdvancedLevelSettings.asm, whose list and
;# lookup it uses. Mode $00 is the default, the numbers of Tables/Yoshi/ModeValues.asm. The added ones come
;# from YoshiModes/Modes.asm on the include path: the source's own (Features/Defaults/), which holds none, or
;# an editor project's, both written by yi_tools/yoshi_modes.py.
;#############################################################################################################

	incsrc "Tables/Yoshi/ModeValues.asm"

assert !YI_AddedRAM_Bank70Size > 0, "Advanced level Yoshi settings needs 64 KB of cartridge RAM: the Yoshi mode is in what that adds (Memory/SRAM_Added.asm)."

; A mode's header, the next number up from $00: its words in !EXRAM_YI_YoshiMode_JumpSpeed's order.
!YoshiModes_Count = 0
macro YOSHI_MODE(Number, JumpSpeed, JumpXSpeedLimit, FallSpeedLimit, WaterEntryLimit, FlutterEndSpeed, ExtendedFlutterEndSpeed, GravityHeld, GravityReleased, FlutterStartSpeed, FlutterLift, ReflutterDelay, WaterJumpSpeed, WaterRiseLimit, PoundFallSpeed)
	assert <Number> == !YoshiModes_Count, "%YOSHI_MODE(<Number>, ...): the modes are in order, each number once."
YI_YoshiModes_Mode!YoshiModes_Count:
	dw <JumpSpeed>, <JumpXSpeedLimit>, <FallSpeedLimit>, <WaterEntryLimit>
	dw <FlutterEndSpeed>, <ExtendedFlutterEndSpeed>
	dw <GravityHeld>, <GravityReleased>, <FlutterStartSpeed>, <FlutterLift>, <ReflutterDelay>
	dw <WaterJumpSpeed>, <WaterRiseLimit>, <PoundFallSpeed>
	!YoshiModes_Count #= !YoshiModes_Count+1
endmacro

; <Level>'s Yoshi mode, an entry of Advanced level settings' list: the number of an added mode, one
; YoshiModes/Modes.asm declares. A level without one has the default, $00.
!AdvancedLevelSettings_Tag_YoshiMode = $08
macro LEVEL_YOSHI_MODE(Level, Mode)
	assert <Mode> >= $01 && <Mode> < !YoshiModes_Count, "%LEVEL_YOSHI_MODE(<Level>, <Mode>): YoshiModes/Modes.asm declares no such mode."
	%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_YoshiMode)
	db <Mode>
	%LEVEL_SETTING_END()
endmacro

%patchcode()

;---------------------------------------------------------------------------
; CODE_YoshiModes_EnterLevel -- the level's Yoshi mode on a screen
; exit or a middle-ring restart. JSLed from the level load (CODE_01B12D) in
; place of JSL.l CODE_copy_division_lookup_to_sram, which it ends in. A load
; from the map keeps the default, which CODE_YoshiModes_LoadDefault loaded
; earlier in the same load: the level intro's jump runs on Yoshi's gravity
; and lands on the entrance's cell with the cartridge's alone.
; CODE_AdvancedLevelSettings_MapArrivalKeep loads the level's when the
; player gets control.
;
; INPUTS:   any M and X, DBR as the level load has it.
; OUTPUTS:  M and X 8-bit, as CODE_copy_division_lookup_to_sram leaves them.
; MODIFIES: A, X, Y; with the setting !EXRAM_YI_YoshiMode_*.
;---------------------------------------------------------------------------
CODE_YoshiModes_EnterLevel:
	REP.b #$20
	LDA.w !RAM_YI_Level_EntranceTypeLo
	BEQ.b .FromMap
	JSR.w CODE_YoshiModes_LoadLevel
.FromMap:
	JML.l CODE_copy_division_lookup_to_sram

;---------------------------------------------------------------------------
; CODE_YoshiModes_LoadDefault -- mode $00. JMLed to from the end of
; CODE_clear_basic_states in place of its last
; JSL.l CODE_dma_init_gen_purpose, which it runs. Every scene that runs the
; player's physics clears the basic states as it loads: a level or a
; mini-battle. Only a level has a mode of its own after it.
;
; INPUTS:   M 16-bit, X 8-bit, the DMA's arguments.
; OUTPUTS:  M and X 8-bit.
; MODIFIES: A, X, Y; !EXRAM_YI_YoshiMode_*.
;---------------------------------------------------------------------------
CODE_YoshiModes_LoadDefault:
	JSL.l CODE_dma_init_gen_purpose
	LDA.w #$0000
	JSR.w CODE_YoshiModes_Load
	RTL

;---------------------------------------------------------------------------
; CODE_YoshiModes_LoadLevel -- the mode the level's setting names; without
; one, nothing. Goes on into CODE_YoshiModes_Load.
;
; INPUTS:   M 16-bit, any X.
; OUTPUTS:  M and X of either width.
; MODIFIES: A, X, Y.
;---------------------------------------------------------------------------
CODE_YoshiModes_LoadLevel:
	LDA.w #!AdvancedLevelSettings_Tag_YoshiMode
	JSL.l CODE_AdvancedLevelSettings_Find
	BCS.b .Own
	RTS

.Own:
	LDA.l YI_AdvancedLevelSettings_Records,x
	AND.w #$00FF
;---------------------------------------------------------------------------
; CODE_YoshiModes_Load -- copies a mode's header to !EXRAM_YI_YoshiMode_*.
;
; INPUTS:   M 16-bit, A = the mode's number.
; OUTPUTS:  M and X 8-bit.
; MODIFIES: A, X, Y.
;---------------------------------------------------------------------------
CODE_YoshiModes_Load:
	REP.b #$10
	ASL
	TAX
	LDA.l YI_YoshiModes,x
	TAX						; X = the mode's header
	PHB
	LDY.w #!EXRAM_YI_YoshiMode_JumpSpeed
	LDA.w #!EXRAM_YI_YoshiMode_PoundFallSpeed+2-!EXRAM_YI_YoshiMode_JumpSpeed-1
	MVN !EXRAM_YI_YoshiMode_JumpSpeed>>16,YI_YoshiModes>>16
	PLB
	SEP.b #$30
	RTS

;---------------------------------------------------------------------------
; YI_YoshiModes -- the address of each mode's header, by number.
;---------------------------------------------------------------------------
%YOSHI_MODE($00, !Define_YI_Yoshi_JumpSpeed, !Define_YI_Yoshi_JumpXSpeedLimit, !Define_YI_Yoshi_FallSpeedLimit, !Define_YI_Yoshi_WaterEntryLimit, !Define_YI_Yoshi_FlutterEndSpeed, !Define_YI_Yoshi_ExtendedFlutterEndSpeed, !Define_YI_Yoshi_GravityHeld, !Define_YI_Yoshi_GravityReleased, !Define_YI_Yoshi_FlutterStartSpeed, !Define_YI_Yoshi_FlutterLift, !Define_YI_Yoshi_ReflutterDelay, !Define_YI_Yoshi_WaterJumpSpeed, !Define_YI_Yoshi_WaterRiseLimit, !Define_YI_Yoshi_PoundFallSpeed)
	incsrc "YoshiModes/Modes.asm"
YI_YoshiModes:
	!YoshiModes_Number = 0
	while !YoshiModes_Number < !YoshiModes_Count
		dw YI_YoshiModes_Mode!YoshiModes_Number
		!YoshiModes_Number #= !YoshiModes_Number+1
	endwhile

%endpatchcode()
