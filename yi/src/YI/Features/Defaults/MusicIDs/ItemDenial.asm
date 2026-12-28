;#############################################################################################################
;# MusicIDs/ItemDenial.asm -- each music ID's entry in DATA_item_denial_table: $00 the pause menu's items are
;# unlocked, $01 locked, $FF left as they are when the music loads.
;#
;# Features_YI.asm includes this from the include path: a build of a project that changes any writes its own into
;# its output directory (yi_tools/item_locks.py); Features/Defaults/ holds this one, the cartridge's. The table
;# (Banks/Bank00.asm) reads $00-$0F's; the added music IDs', $14-$3F, are read by a custom-audio build's copy
;# (CustomAudio/Songs.asm).
;#############################################################################################################

!ItemDenial00 = $00
!ItemDenial01 = $00
!ItemDenial02 = $00
!ItemDenial03 = $01
!ItemDenial04 = $00
!ItemDenial05 = $01
!ItemDenial06 = $00
!ItemDenial07 = $01
!ItemDenial08 = $01
!ItemDenial09 = $01
!ItemDenial0A = $00
!ItemDenial0B = $00
!ItemDenial0C = $01
!ItemDenial0D = $00
!ItemDenial0E = $00
!ItemDenial0F = $00
!ItemDenial14 = $00
!ItemDenial15 = $00
!ItemDenial16 = $00
!ItemDenial17 = $00
!ItemDenial18 = $00
!ItemDenial19 = $00
!ItemDenial1A = $00
!ItemDenial1B = $00
!ItemDenial1C = $00
!ItemDenial1D = $00
!ItemDenial1E = $00
!ItemDenial1F = $00
!ItemDenial20 = $00
!ItemDenial21 = $00
!ItemDenial22 = $00
!ItemDenial23 = $00
!ItemDenial24 = $00
!ItemDenial25 = $00
!ItemDenial26 = $00
!ItemDenial27 = $00
!ItemDenial28 = $00
!ItemDenial29 = $00
!ItemDenial2A = $00
!ItemDenial2B = $00
!ItemDenial2C = $00
!ItemDenial2D = $00
!ItemDenial2E = $00
!ItemDenial2F = $00
!ItemDenial30 = $00
!ItemDenial31 = $00
!ItemDenial32 = $00
!ItemDenial33 = $00
!ItemDenial34 = $00
!ItemDenial35 = $00
!ItemDenial36 = $00
!ItemDenial37 = $00
!ItemDenial38 = $00
!ItemDenial39 = $00
!ItemDenial3A = $00
!ItemDenial3B = $00
!ItemDenial3C = $00
!ItemDenial3D = $00
!ItemDenial3E = $00
!ItemDenial3F = $00
