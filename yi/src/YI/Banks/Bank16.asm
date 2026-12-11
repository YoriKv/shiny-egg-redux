;#############################################################################################################
;# Bank16.asm -- LoROM bank $16. Pure level-data bank: one run of level files, listed in
;#               LevelPools/Bank16.asm, each named by the Ptrs: table in
;#               Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm. DATA_169D23 and
;#               DATA_16F097 there are the stock table's way to levels $7D and $CB.
;#
;# Cross-references:
;#   yi/src/YI/Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm
;#   yoshisisland-disassembly/disassembly/bank16.asm
;#############################################################################################################
macro YIBank16Macros(StartBank, EndBank)
%BANK_START(<StartBank>)

	%LEVEL_DATA_POOL(Bank16)

if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
	%InsertGarbageData($16FFF8, incbin, DATA_16FFF8_YI_U2.bin)	; V1.1: 8-byte payload here
else
	%FREE_BYTES($16FFF8, 8, $FF)				; V1.0: 8-byte $FF tail
	%LEVEL_DATA_POOL_END(Bank16)
endif
%BANK_END(<EndBank>)
endmacro
