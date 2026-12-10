;#############################################################################################################
;# AdvancedLevelSettings_Records.asm -- Advanced level settings' list of entries, the last block of its
;# freespace region.
;#
;# Assembled by %YI_InsertFeatureData() (Features_YI.asm) after a build's patches, with patches on or off, so
;# nothing follows the list in its region: the editor rewrites a built ROM's list in place, so its start
;# never moves and it may grow up to YI_AdvancedLevelSettings_RecordsRoomEnd. The entries come from
;# AdvancedLevelSettings/Records.asm on the include path: the source's own (Features/Defaults/), which holds
;# none, or the one a build writes into its output directory (yi_tools/advanced_level_settings.py). The
;# region is then closed: a block opened in it after this fails (%patchcode_in).
;#############################################################################################################

%patchdata()

;---------------------------------------------------------------------------
; YI_AdvancedLevelSettings_Records -- an entry a setting a level has, ended by
; $FF (docs/yi/advanced-level-settings.md). A level with no entry has none of
; the settings. Read with long addressing and a 16-bit index, so the list may
; pass 256 bytes; it stays in its code's bank, which
; CODE_AdvancedLevelSettings_LoadGraphics reads it through as DBR. Its room
; runs to YI_AdvancedLevelSettings_RecordsRoomEnd, one past the region's last
; byte; what the list leaves of it is the region's $FF fill.
;---------------------------------------------------------------------------
YI_AdvancedLevelSettings_Records:
	incsrc "AdvancedLevelSettings/Records.asm"
	assert not(defined("AdvancedLevelSettings_SettingStart")), "AdvancedLevelSettings/Records.asm ends inside a setting: no %LEVEL_SETTING_END()."
	db $FF
	assert bank(pc()-1) == bank(CODE_AdvancedLevelSettings_LoadGraphics), "Advanced level settings' list leaves its code's bank."
	!AdvancedLevelSettings_RegionBank #= !PatchBlockBank
	!AdvancedLevelSettings_RoomEnd #= !{PatchFreespace_!{PatchBlockBank}_End}

%endpatchdata()

YI_AdvancedLevelSettings_RecordsRoomEnd = !AdvancedLevelSettings_RoomEnd
!{PatchFreespace_!{AdvancedLevelSettings_RegionBank}_Closed} = 1
