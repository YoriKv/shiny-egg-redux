;#############################################################################################################
;# AdvancedLevelSettings/Records.asm -- the entries of Advanced level settings' list, none.
;#
;# Features/AdvancedLevelSettings_Records.asm includes this from the include path, between
;# YI_AdvancedLevelSettings_Records and the $FF that ends the list. A build given settings writes its own
;# into its output directory (yi_tools/advanced_level_settings.py), which the include path searches first;
;# Features/Defaults/, this one's folder, is searched last. An entry, with the macros of
;# Features/AdvancedLevelSettings.asm:
;#
;#	%LEVEL_GRAPHICS($1F, $FF, $FF, $FF, $2A, $FF, $FF, $FF, $FF, $FF, $FF, $FF, $FF, $FF)
;#############################################################################################################
