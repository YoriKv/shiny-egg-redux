;#############################################################################################################
;# Bank50.asm -- SNES bank $50 (HiROM-mirrored full 64 KB SPC700 bank, original cart bank $20).
;#               This is the home of the SPC700 driver binary itself (YI_SPCEngine), plus the
;#               tail of the bank-crossing sample blob that started in Bank4F.
;#
;# Contents at a glance:
;#   $500000  (unlabeled)   -- the rest of music block $28 (Music/Block28.bin, $34E..EOF), from Bank4F.
;#   $500342  YI_SPCEngine  -- assembled SPC700_Engine_YI.bin; the audio CPU's program image.
;#                              Uploaded to the SPC700 at boot by the main-CPU SPC bootstrap.
;#   $50B3FA+ -- V1.1 garbage data (only when !ROM_YI_U2); freespace otherwise.
;#
;# Cross-references:
;#   yi/src/YI/Banks/Bank4F.asm   -- DATA_4FFCB2 begins there.
;#   yi/src/YI/SPC700/SPC700_Engine_YI.asm -- the SPC code, assembled to the SPC700_Engine_YI.bin incbinned below.
;#   yi/src/YI/SPC700/SPC700_Macros_YI.asm -- the upload pipeline that copies YI_SPCEngine into ARAM.
;#       Upload model (v1.2-style stream): each block emits `dw size; dw dest; payload`
;#       chained per block, terminated by `dw 0; dw jump_target`. The whole assembled stream
;#       becomes a `.bin` that the SNES main ROM uploads to the SPC700 at boot.
;#############################################################################################################
macro YIBank50Macros(StartBank, EndBank)
%BANK_START(<StartBank>)
%EnableSuperFXHiROMMirroring(<StartBank>)

!LevelTail_Bank50_Room = 19462					; the free bytes at the end of the bank, which Expandable levels places level data in

	incbin "SPC700/Music/Block28.bin":$34E..filesize("SPC700/Music/Block28.bin")	; second half of bank-crossing bin, matches split offset above.

YI_SPCEngine:							; SPC700 driver image -- uploaded to ARAM at boot.
;$500342
if !Define_YI_Feature_CustomAudio == !TRUE
	; Two streams: the engine's, to its first zero size and the engine's start after it, then the title's
	; (SPC700_Engine_YI.asm). The title's is left out where a project's Title set takes its place
	; (!CustomAudio_StockTitle, CustomAudio/Songs.asm).
	!SPCEngineBin = "SPC700/SPC700_Engine_YI.bin"
	!SPCEngineEnd #= 0
	while readfile2("!SPCEngineBin", !SPCEngineEnd) != 0
		!SPCEngineEnd #= !SPCEngineEnd+4+readfile2("!SPCEngineBin", !SPCEngineEnd)
	endwhile
	!SPCEngineEnd #= !SPCEngineEnd+4
	incbin "!SPCEngineBin":0..!SPCEngineEnd
	if !CustomAudio_StockTitle == !TRUE
YI_SPCTitle:								; the title's song, its pointers, instrument table, directory and samples
		incbin "!SPCEngineBin":!SPCEngineEnd..filesize("!SPCEngineBin")
	endif
else
	incbin "SPC700/SPC700_Engine_YI.bin"
endif
	%CustomAudioSongs()						; a custom-audio build's songs and the tables that send them; none in the cartridge (Features/Defaults/CustomAudio/Songs.asm)

if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
	%InsertGarbageData($50B3FA, incbin, DATA_50B3FA_YI_U2.bin)	; V1.1: holds extra padding
else
	%LEVEL_DATA_TAIL(Bank50)
	%FREE_BYTES($50B3FA, !LevelTail_Bank50_Room, $FF)	; V1.0: ~19 KB of free space at end of bank
endif
%BANK_END(<EndBank>)
endmacro
