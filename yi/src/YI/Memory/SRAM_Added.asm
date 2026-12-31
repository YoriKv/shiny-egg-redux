;#############################################################################################################
;# SRAM_Added.asm -- The cartridge RAM a build adds past the original 32 KB (docs/yi/superfx.md#added-ram).
;#
;# !Define_YI_CartridgeRAM is the build's size in KB: 32 (the original), 64 or 128. RomMap/ROM_Map_YI_U1.asm
;# sets the header by it. On a cartridge without an area its addresses are mirrors of the first 32 KB, so code
;# that uses one belongs to a feature declaring the size it needs (Feature.cartridge_ram, yi_tools/features.py).
;#
;# Nothing clears either area: the boot clear stops at the save files. At power-on they hold what the battery
;# kept, or anything.
;#############################################################################################################

;-------------------------------------------------------------------------
; The rest of bank $70, with 64 KB or more: the first byte and the last. Free between the Yoshi mode's
; words, at its start, and !EXRAM_YI_Added_StrayWord, which the game itself writes.
;-------------------------------------------------------------------------
!EXRAM_YI_Added_Bank70 #= $008000|!SRAMBankBaseAddress
!EXRAM_YI_Added_Bank70_Last #= $00FFFF|!SRAMBankBaseAddress

; The word CODE_09F611 adds to, through a pointer of $FFFF, in the giant Baby Bowser fight and the ending. With
; 32 KB it is $70:7FFE, in !EXRAM_YI_Global_UnusedSaveScratch.
!EXRAM_YI_Added_StrayWord #= $00FFFE|!SRAMBankBaseAddress

;-------------------------------------------------------------------------
; The level's Yoshi mode, a word each, with Advanced level Yoshi settings on: CODE_YoshiModes_Load copies a
; mode's header here, %YOSHI_MODE()'s order, and Yoshi's physics reads it (SuperFX/Banks/Bank0B.asm).
;-------------------------------------------------------------------------
!EXRAM_YI_YoshiMode_JumpSpeed #= !EXRAM_YI_Added_Bank70+$00
!EXRAM_YI_YoshiMode_JumpXSpeedLimit #= !EXRAM_YI_Added_Bank70+$02
!EXRAM_YI_YoshiMode_FallSpeedLimit #= !EXRAM_YI_Added_Bank70+$04
!EXRAM_YI_YoshiMode_WaterEntryLimit #= !EXRAM_YI_Added_Bank70+$06
!EXRAM_YI_YoshiMode_FlutterEndSpeed #= !EXRAM_YI_Added_Bank70+$08
!EXRAM_YI_YoshiMode_ExtendedFlutterEndSpeed #= !EXRAM_YI_Added_Bank70+$0A
!EXRAM_YI_YoshiMode_GravityHeld #= !EXRAM_YI_Added_Bank70+$0C
!EXRAM_YI_YoshiMode_GravityReleased #= !EXRAM_YI_Added_Bank70+$0E
!EXRAM_YI_YoshiMode_FlutterStartSpeed #= !EXRAM_YI_Added_Bank70+$10
!EXRAM_YI_YoshiMode_FlutterLift #= !EXRAM_YI_Added_Bank70+$12
!EXRAM_YI_YoshiMode_ReflutterDelay #= !EXRAM_YI_Added_Bank70+$14
!EXRAM_YI_YoshiMode_WaterJumpSpeed #= !EXRAM_YI_Added_Bank70+$16
!EXRAM_YI_YoshiMode_WaterRiseLimit #= !EXRAM_YI_Added_Bank70+$18
!EXRAM_YI_YoshiMode_PoundFallSpeed #= !EXRAM_YI_Added_Bank70+$1A

;-------------------------------------------------------------------------
; Bank $71, with 128 KB: the first byte and the last. The game never touches it. The SuperFX reaches it with
; RAMB = 1, and must put RAMB back to 0.
;-------------------------------------------------------------------------
!EXRAM_YI_Added_Bank71 #= $010000|!SRAMBankBaseAddress
!EXRAM_YI_Added_Bank71_Last #= $01FFFF|!SRAMBankBaseAddress

;-------------------------------------------------------------------------
; Each area's size in bytes, 0 in a build without it.
;-------------------------------------------------------------------------
!YI_AddedRAM_Bank70Size = 0
!YI_AddedRAM_Bank71Size = 0
if !Define_YI_CartridgeRAM >= 64
	!YI_AddedRAM_Bank70Size #= !EXRAM_YI_Added_Bank70_Last+1-!EXRAM_YI_Added_Bank70
endif
if !Define_YI_CartridgeRAM >= 128
	!YI_AddedRAM_Bank71Size #= !EXRAM_YI_Added_Bank71_Last+1-!EXRAM_YI_Added_Bank71
endif
