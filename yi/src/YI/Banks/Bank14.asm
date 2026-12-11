;#############################################################################################################
;# Bank14.asm -- LoROM bank $14 (cart bank $14). Pure level-data bank: one run of level files,
;#               listed in LevelPools/Bank14.asm, each named by the level pointer table (Ptrs:)
;#               in Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm.
;#
;# No 65816 code in this bank; nothing to JSR/JMP to. The level engine LDA.l's into these
;# bytes via the pointer table only.
;#
;# Cross-references:
;#   yi/src/YI/Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm -- Ptrs: consumer.
;#   LevelPools/Bank14.asm                                     -- the run's files and its room.
;#   docs/yi/level-loader.md S3                                    -- pointer-table semantics
;#       (222 entries x 6 bytes = `dl object_ptr, sprite_ptr`; indexed by runtime level-ID byte;
;#       lives at $17:F7C3 on V1.0 or $0F:E822 on V1.1).
;#   yoshisisland-disassembly/disassembly/bank14.asm           -- Raidenthequick names the
;#       blobs by "level-XX-obj/spr.bin"; our DATA_14XXXX -> level-NN mapping is implicit
;#       in the asm-as-truth source: trace the address through Ptrs: to find the level ID.
;#############################################################################################################
macro YIBank14Macros(StartBank, EndBank)
%BANK_START(<StartBank>)

	%LEVEL_DATA_POOL(Bank14)

if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
	%InsertGarbageData($14FFA5, incbin, DATA_14FFA5_YI_U2.bin)	; V1.1: extra payload here
else
	%FREE_BYTES($14FFA5, 91, $FF)				; V1.0: 91-byte $FF tail
	%LEVEL_DATA_POOL_END(Bank14)
endif
%BANK_END(<EndBank>)
endmacro
