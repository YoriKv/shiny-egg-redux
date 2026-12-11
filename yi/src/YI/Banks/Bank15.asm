;#############################################################################################################
;# Bank15.asm -- LoROM bank $15. Pure level-data bank: two runs of level files, listed in
;#               LevelPools/Bank15_A.asm and Bank15_B.asm, each named by the Ptrs: table in
;#               Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm, with the mini-battles'
;#               arena stream DATA_15FCEB between them, where its code names it.
;#
;# DATA_15FCEA is the 1-byte fill that closes the first run, which the pointer table's two
;# empty slots, $DA and $DB, name as their object stream. No exit or map entrance leads to
;# either slot.
;#
;# Cross-references:
;#   yi/src/YI/Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm
;#   yoshisisland-disassembly/disassembly/bank15.asm
;#   docs/yi/level-loader.md S3                                    -- pointer-table semantics.
;#############################################################################################################
macro YIBank15Macros(StartBank, EndBank)
%BANK_START(<StartBank>)

	%LEVEL_DATA_POOL(Bank15_A)

DATA_15FCEA:							; 1 free byte, which the pointer table's empty slots $DA and $DB name
	%FREE_BYTES($15FCEA, 1, $FF)
	%LEVEL_DATA_POOL_END(Bank15_A)

DATA_15FCEB:							; object stream of the seed-spitting mini-battles' arena, with no header: both
								; inits (CODE_init_mini_battle_watermelon_spit, _2p) point the level-data ptr here
								; and call CODE_load_level_object_stream. No level's pointer names it.
	incbin "LevelData/DATA_15FCEB.bin"

	%LEVEL_DATA_POOL(Bank15_B)

DATA_15FFD5:
if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
	%InsertGarbageData($15FFD5, incbin, DATA_15FFD5_YI_U2.bin)	; V1.1: extra payload here
else
	%FREE_BYTES($15FFD5, 43, $FF)				; V1.0: 43-byte $FF tail
	%LEVEL_DATA_POOL_END(Bank15_B)
endif

%BANK_END(<EndBank>)
endmacro
