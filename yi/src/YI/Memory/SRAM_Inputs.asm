;#############################################################################################################
;# SRAM_Inputs.asm -- Controller/input mirrors + sound-effect mirror ($000070-$000082).
;#
;# Cartridge-RAM copies of the joypad bytes (used during gamemode $0F), plus the SuperFX/CPU
;# handshake bytes for the music-engine ($2141 mirror) and the SuperFX-returned SFX queue ID.
;# The egg throwing setting at $82: Patient ($00) or Hasty ($02).
;#############################################################################################################

;-- Controller data (gamemode $0F):
;     Joy1 byte 1: AXLR----  (A, X, L, R buttons)
;     Joy1 byte 2: byetUDLR  (B, Y, select, start, up, down, left, right)
;     Press = first-frame edge of each byte.
!EXRAM_YI_Global_Joy1_Lo #= $000070|!SRAMBankBaseAddress
!EXRAM_YI_Global_Joy1_Hi #= $000071|!SRAMBankBaseAddress
!EXRAM_YI_Global_Joy1_PressLo #= $000072|!SRAMBankBaseAddress
!EXRAM_YI_Global_Joy1_PressHi #= $000073|!SRAMBankBaseAddress

;-- SPC/SFX mirrors used by GSU player-control routine + sound queue:
!EXRAM_YI_Global_SPC2141MirrorLo #= $000076|!SRAMBankBaseAddress
!EXRAM_YI_Global_SPC2141MirrorHi = !EXRAM_YI_Global_SPC2141MirrorLo+$01
!EXRAM_YI_Global_SuperFXSoundIDLo #= $00007A|!SRAMBankBaseAddress
!EXRAM_YI_Global_SuperFXSoundIDHi = !EXRAM_YI_Global_SuperFXSoundIDLo+$01
;-- The level's BG1 tileset, copied in by CODE_player_state_00_normal for the GSU's player control, whose
;-- tag 1 (snow, CODE_0BDD71) acts only in tileset 4.
!EXRAM_YI_Player_LevelBG1TilesetLo #= $00007C|!SRAMBankBaseAddress
!EXRAM_YI_Player_LevelBG1TilesetHi = !EXRAM_YI_Player_LevelBG1TilesetLo+$01

;-- How Yoshi throws an egg: $0000 Patient, a press of A shows the aiming cursor and another throws; $0002
;-- Hasty, A held shows it and its release throws (CODE_0BE3A7). Written by a save file's load
;-- (CODE_load_save_file), the world map's controls panel (CODE_17EDDF) and a message box (CODE_09B9CE).
!EXRAM_YI_Global_EggThrowSetting #= $000082|!SRAMBankBaseAddress
