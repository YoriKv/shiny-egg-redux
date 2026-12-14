;#############################################################################################################
;# Bank4E.asm -- SNES bank $4E (HiROM-mirrored full 64 KB SPC700 sample/music data bank,
;#               original cart bank $1E). NOT executable on the 65816 -- all contents are raw
;#               sample/music payload that the SPC700 driver (uploaded from Bank50:YI_SPCEngine)
;#               streams up to ARAM at run time.
;#
;# Contents at a glance:
;#   $4E0000  DATA_4E0000  -- AthleticSampleBank             (full athletic-track instruments)
;#   $4E169C  DATA_4E169C  -- music block $04 (SPC700/Music/Block04.asm)
;#   $4E23BF  DATA_4E23BF  -- music block $07 (SPC700/Music/Block07.asm)
;#   $4E2C39  DATA_4E2C39  -- music block $0A (SPC700/Music/Block0A.asm)
;#   $4E38D2  DATA_4E38D2  -- music block $0D (SPC700/Music/Block0D.asm)
;#   $4E3E90  DATA_4E3E90  -- EndingSampleBank               (credits/ending instruments)
;#   $4EBBEC  DATA_4EBBEC  -- music block $3A (SPC700/Music/Block3A.asm)
;#   $4ED0FE  DATA_4ED0FE  -- music block $10 (SPC700/Music/Block10.asm)
;#   $4ED5D0  DATA_4ED5D0  -- music block $13 (SPC700/Music/Block13.asm)
;#   $4EE279  DATA_4EE279  -- CaveFortBossSampleBank         (underground/boss instruments)
;#   $4EEC85  DATA_4EEC85  -- BonusCastleBossGrasslandSampleBank (mixed bank used by several tracks)
;#   $4EFEC1  DATA_4EFEC1  -- first $13F bytes of BowserSampleBank.bin (bank-crossing into $4F)
;#
;# Cross-references:
;#   yi/src/YI/SPC700/                     -- the sound passes' sources: the engine, 7 sample banks
;#       (per-instrument BRR samples grouped by music context) and the music blocks under Music/,
;#       each assembled to a .bin of its own by the SPC700 build phase.
;#   yi/src/YI/SPC700/SPC700_Macros_YI.asm -- defines the upload pipeline (v1.2-style stream:
;#       `dw size; dw dest; payload` per block, terminator `dw 0; dw jump_target`).
;#   yi/src/YI/Banks/Bank4F.asm            -- continues BowserSampleBank from offset $13F.
;#############################################################################################################
macro YIBank4EMacros(StartBank, EndBank)
%BANK_START(<StartBank>)
%EnableSuperFXHiROMMirroring(<StartBank>)

DATA_4E0000:							; AthleticSampleBank -- per-instrument BRR samples
	incbin "SPC700/AthleticSampleBank.bin"

DATA_4E169C:
	incbin "SPC700/Music/Block04.bin"

DATA_4E23BF:
	incbin "SPC700/Music/Block07.bin"

DATA_4E2C39:
	incbin "SPC700/Music/Block0A.bin"

DATA_4E38D2:
	incbin "SPC700/Music/Block0D.bin"

DATA_4E3E90:							; EndingSampleBank
	incbin "SPC700/EndingSampleBank.bin"

DATA_4EBBEC:
	incbin "SPC700/Music/Block3A.bin"

DATA_4ED0FE:
	incbin "SPC700/Music/Block10.bin"

DATA_4ED5D0:
	incbin "SPC700/Music/Block13.bin"

DATA_4EE279:							; CaveFortBossSampleBank
	incbin "SPC700/CaveFortBossSampleBank.bin"

DATA_4EEC85:							; BonusCastleBossGrasslandSampleBank
	incbin "SPC700/BonusCastleBossGrasslandSampleBank.bin"

DATA_4EFEC1:							; BowserSampleBank split: low half lives at end of $4E,
							; high half continues at start of $4F. The literal $13F is
							; (filesize - bytes_remaining_in_bank).
	incbin "SPC700/BowserSampleBank.bin":0..$13F	; bank-cross split: $10000-$FEC1 (low word of DATA_4EFEC1). asar 1.91 disallows label arithmetic in incbin ranges.
.End:

%BANK_END(<EndBank>)
endmacro
