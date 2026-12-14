;#############################################################################################################
;# PatchHooks.asm -- where the game calls level and game-mode patches (docs/yi/patches.md#level-and-game-mode-patches).
;#
;# A patch whose header says @level or @gamemode is called by the game at its init: and main: labels, and a
;# game-mode patch at its end: too.
;# The build derives PatchHooks/Hooks.asm from the patches it is given (yi_tools/patch_hooks.py): a switch for
;# each kind's entry point that some patch declares, and the calls each routine below makes, in apply order.
;# The source's own, in Features/Defaults/, has every switch off. A switch plants its hook in the bank that
;# owns the site, so with every switch off nothing here is assembled and the cartridge is the stock one.
;#
;# Assembled by %YI_InsertFeatureCode() (Features_YI.asm) into the default patch freespace, before the
;# patches. Each routine saves what its site needs, then calls each declared entry point whose target is the
;# level kept in !RAM_YI_Level_KeptLevelID or the game mode, by JSL with A, X and Y 8-bit, the data bank
;# the entry point's own and D = $0000; an entry point returns by RTL, keeping D and the stack.
;#############################################################################################################

; The most targets a %PATCH_HOOK chain branches to its call over (below).
!PatchHooks_ShortChain = 32

; Pushes every register and the flags, then sets A, X and Y 8-bit and D = $0000.
macro PATCH_HOOKS_SAVE()
	PHP
	REP.b #$30
	PHA
	PHX
	PHY
	PHB
	PHD
	LDA.w #$0000
	TCD
	SEP.b #$30
endmacro

; Pulls what %PATCH_HOOKS_SAVE() pushed.
macro PATCH_HOOKS_RESTORE()
	REP.b #$30
	PLD
	PLB
	PLY
	PLX
	PLA
	PLP
endmacro

; Calls <Entry> when the byte at <Key> is one of the targets after it. The derived fragment writes one a
; patch and entry point, in apply order. A compare chain over the declared targets alone: a project names few
; of the 222 levels and 69 modes, so a per-target table would cost more than it saves. Each target is
; CMP / BEQ ?Call, four bytes, while every BEQ reaches ?Call: the first one's branch spans the chain after it
; and the JMP.w ?Skip, 4*n-1 bytes over n targets, at most 127 up to !PatchHooks_ShortChain targets. A longer
; chain is CMP / BNE + / JMP.w ?Call, seven bytes a target.
macro PATCH_HOOK(Key, Entry, ...)
	LDA.l <Key>
	!PatchHookTarget #= 0
	while !PatchHookTarget < sizeof(...)
		CMP.b #<...[!PatchHookTarget]>
		if sizeof(...) <= !PatchHooks_ShortChain
			BEQ ?Call
		else
			BNE +
			JMP.w ?Call
		+
		endif
		!PatchHookTarget #= !PatchHookTarget+1
	endwhile
	JMP.w ?Skip
?Call:
	LDA.b #<Entry>>>16
	PHA
	PLB
	JSL.l <Entry>
	SEP.b #$30
?Skip:
endmacro

%patchcode()

if !PatchHooks_LevelInit == !TRUE
;---------------------------------------------------------------------------
; CODE_PatchHooks_LevelInit -- the level patches' init:, once at the end of
; each load of the level: JSLed from CODE_01B243, the common tail of game
; mode $0C's loads, in place of its JSL.l CODE_01B25E, which it calls first.
; Every register is kept.
;---------------------------------------------------------------------------
CODE_PatchHooks_LevelInit:
	JSL.l CODE_01B25E
	%PATCH_HOOKS_SAVE()
	%PatchHooks_LevelInitCalls(!RAM_YI_Level_KeptLevelID)
	%PATCH_HOOKS_RESTORE()
	RTL
endif

if !PatchHooks_LevelMain == !TRUE
;---------------------------------------------------------------------------
; CODE_PatchHooks_LevelMain -- the level patches' main:, each pass of the
; in-level pipeline: JSLed from CODE_main_gamemode_0F in place of its first
; instruction, JSL.l CODE_init_oam_buffer, which it calls first, so it runs
; with the OAM buffer cleared and before the player and the sprites act.
; Every register is kept.
;---------------------------------------------------------------------------
CODE_PatchHooks_LevelMain:
	JSL.l CODE_init_oam_buffer
	%PATCH_HOOKS_SAVE()
	%PatchHooks_LevelMainCalls(!RAM_YI_Level_KeptLevelID)
	%PATCH_HOOKS_RESTORE()
	RTL
endif

if !PatchHooks_GameMode == !TRUE
;---------------------------------------------------------------------------
; CODE_PatchHooks_GameMode -- the game-mode patches: JSLed from CODE_008130,
; the game loop's tick, in place of its JSL.l CODE_run_current_gamemode. On
; the first dispatch of a mode, the one whose mode differs from the last
; recorded, its init:; then its main:, both before the game's own handler;
; then the handler, and after it the end: of the mode it was dispatched as,
; which the handler may have changed. Every register is kept around init:
; and main:; the handler's return is end:'s.
;---------------------------------------------------------------------------
CODE_PatchHooks_GameMode:
	if !PatchHooks_GameModeInit == !TRUE || !PatchHooks_GameModeMain == !TRUE
		%PATCH_HOOKS_SAVE()
		if !PatchHooks_GameModeInit == !TRUE
			LDA.l !RAM_YI_Global_CurrentGameMode
			EOR.b #$FF
			CMP.l !RAM_YI_Global_PatchHooksLastGameMode
			BNE +
			JMP.w .Main
		+
			STA.l !RAM_YI_Global_PatchHooksLastGameMode
			%PatchHooks_GameModeInitCalls(!RAM_YI_Global_CurrentGameMode)
.Main:
		endif
		%PatchHooks_GameModeMainCalls(!RAM_YI_Global_CurrentGameMode)
		%PATCH_HOOKS_RESTORE()
	endif
	if !PatchHooks_GameModeEnd == !TRUE
		LDA.l !RAM_YI_Global_CurrentGameMode		; A is 8-bit here: CODE_008130's SEP.b #$20
		STA.l !RAM_YI_Global_PatchHooksDispatchedGameMode
		JSL.l CODE_run_current_gamemode
		%PATCH_HOOKS_SAVE()
		%PatchHooks_GameModeEndCalls(!RAM_YI_Global_PatchHooksDispatchedGameMode)
		%PATCH_HOOKS_RESTORE()
		RTL
	else
		JML.l CODE_run_current_gamemode
	endif
endif

%endpatchcode()
