;#############################################################################################################
;# Bank51.asm -- SNES bank $51 (HiROM-mirrored full 64 KB, original cart bank $21).
;#               Mixed bank: per-level object/sprite data plus the game's message-box and
;#               level-name text. Layout differs between V1.0 and V1.1; this is one of the banks
;#               that the V1.1 dump rearranged.
;#
;# Contents at a glance:
;#   V1.1 (!ROM_YI_U2) layout:
;#       $510000  GSU code blob (next %InsertNextPreCompiledCodeBlock)
;#       inline   DATA_level_04_{obj,spr} -- level $04, which V1.1 hoisted up from
;#                                           bank $10 into the HiROM mirror.
;#       inline   DATA_level_{32,69,95}_{obj,spr} -- the six level blobs V1.0 also has here.
;#       $51567B  garbage padding from V1.1 cart. Its %InsertGarbageData asserts
;#                pc() <= $51567B, so it is the level run's size gate.
;#
;#   V1.0 layout:
;#       $510000  DATA_510000 .. $51106A -- six standard level-data blobs.
;#       $5110DB  message-box text: DATA_message_box_text_ptrs then every DATA_msg_* string,
;#                the 72-entry DATA_level_name_string_ptrs, and the level-name strings, ending
;#                at DATA_level_name_garbage_sentinel ($51:532F, 25 bytes). Emitted here via
;#                %InsertNextPreCompiledCodeBlock -- that macro streams the next chunk of
;#                SuperFXCode_YI.bin, which is a contiguous dump, not a code-only blob; the
;#                readable disassembly of this text region is yi/src/YI/SuperFX/Banks/Bank51.asm.
;#       $515348+ ~44 KB freespace tail.
;#
;# Level-data blob naming: each DATA_XXxxxx is referenced from the level pointer table emitted
;# in Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm (see Ptrs: list); pairs of
;# adjacent labels are the object-stream + sprite-stream for one level slot.
;#
;# Cross-references:
;#   yi/src/YI/Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm -- consumers.
;#   docs/yi/level-loader.md S3 -- level pointer table cart-version differences (V1.0 $17:F7C3 vs V1.1 $0F:E822).
;#############################################################################################################
macro YIBank51Macros(StartBank, EndBank)
%BANK_START(<StartBank>)
%EnableSuperFXHiROMMirroring(<StartBank>)

!LevelTail_Bank51_Room = 44216					; the free bytes at the end of the bank, which Expandable levels places level data in

if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
	%InsertNextPreCompiledCodeBlock($510000, YI_SuperFXCode, "SuperFX/SuperFXCode_YI.bin")

DATA_level_04_obj:							; V1.1 only -- level-data blob relocated into HiROM
	incbin "LevelData/DATA_level_04_obj.bin"

DATA_level_04_spr:							; V1.1 only -- level-data blob relocated into HiROM
	incbin "LevelData/DATA_level_04_spr.bin"

DATA_level_32_obj:
	incbin "LevelData/DATA_level_32_obj.bin"

DATA_level_69_obj:
	incbin "LevelData/DATA_level_69_obj.bin"

DATA_level_95_obj:
	incbin "LevelData/DATA_level_95_obj.bin"

DATA_level_32_spr:
	incbin "LevelData/DATA_level_32_spr.bin"

DATA_level_69_spr:
	incbin "LevelData/DATA_level_69_spr.bin"

DATA_level_95_spr:
	incbin "LevelData/DATA_level_95_spr.bin"

	%InsertGarbageData($51567B, incbin, DATA_51567B_YI_U2.bin)	; V1.1 padding to bank-end alignment
else
	%LEVEL_DATA_POOL(Bank51)
	; The run has no free bytes after it: the text block below is pinned at $5110DB.
	%FREE_BYTES($5110DB, 0, $FF)
	%LEVEL_DATA_POOL_END(Bank51)
	%InsertNextPreCompiledCodeBlock($5110DB, YI_SuperFXCode, "SuperFX/SuperFXCode_YI.bin")	; V1.0: message-box + level-name text after the level data
	%LEVEL_DATA_TAIL(Bank51)
	%MOVED_TEXT(Tail_Bank51)
	%FREE_BYTES($515348, !LevelTail_Bank51_Room, $FF)
endif
%BANK_END(<EndBank>)
endmacro
