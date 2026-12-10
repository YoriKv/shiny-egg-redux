;#############################################################################################################
;# Asar_Patches_YI.asm -- the framework's hook for a build's own patches.
;#
;# !Define_Global_ApplyAsarPatches is off by default (the ROM maps' YI_GlobalAssemblySettings, guarded so a
;# --define on asar's command line wins). yi_tools/patches.py switches it on for a build given patches, and
;# writes PatchList_YI.asm, one incsrc per patch in order, into the build's output directory, which the
;# include path reaches, with SuperFXLabels_YI.asm beside it: the SuperFX program's labels and patch freespace,
;# read from that pass's symbol file (yi_tools/superfx_exports.py). EndofROM runs YI_InsertIntegratedPatches
;# at the end of the main pass, where every label of the game and of its features' code is defined; only
;# the data a feature places last in its region (YI_InsertFeatureData) assembles after it, and nothing is
;# applied to the built ROM. Patch freespace is SNES_Macros_YI.asm's; docs/yi/patches.md has
;# what a patch may say.
;#############################################################################################################

if !Define_Global_ApplyAsarPatches == !TRUE
macro YI_InsertIntegratedPatches()
	incsrc "SuperFXLabels_YI.asm"
	incsrc "PatchList_YI.asm"
	%PATCH_FREESPACE_CLOSED()
endmacro
endif
