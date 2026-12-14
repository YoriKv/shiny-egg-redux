;#############################################################################################################
;# PatchHooks/Hooks.asm -- which entry points of level and game-mode patches the game calls: none.
;#
;# Features_YI.asm includes this from the include path. A build given a patch whose header says @level or
;# @gamemode writes its own into its output directory (yi_tools/patch_hooks.py), which the include path
;# searches first; Features/Defaults/, this one's folder, is searched last. A switch a kind's entry point,
;# on where some patch declares it, and a macro of the calls Features/PatchHooks.asm makes there:
;#
;#	!PatchHooks_LevelInit = !TRUE
;#	macro PatchHooks_LevelInitCalls(Key)
;#		%PATCH_HOOK(<Key>, Patch_my_patch_init, $1F, $20)
;#	endmacro
;#############################################################################################################

!PatchHooks_LevelInit = !FALSE
!PatchHooks_LevelMain = !FALSE
!PatchHooks_GameModeInit = !FALSE
!PatchHooks_GameModeMain = !FALSE
!PatchHooks_GameModeEnd = !FALSE

macro PatchHooks_LevelInitCalls(Key)
endmacro

macro PatchHooks_LevelMainCalls(Key)
endmacro

macro PatchHooks_GameModeInitCalls(Key)
endmacro

macro PatchHooks_GameModeMainCalls(Key)
endmacro

macro PatchHooks_GameModeEndCalls(Key)
endmacro
