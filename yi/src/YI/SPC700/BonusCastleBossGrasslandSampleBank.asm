
%SPCDataBlockStart(!ARAM_SPC_TblSampleDir+4*!ARAM_SPC_LevelDirEntry)
	dw DATA_B960	:	dw DATA_B960+$0693
	dw DATA_BFF3	:	dw DATA_BFF3+$02FD
	dw DATA_C2F0	:	dw DATA_C2F0+$0585
	dw DATA_C875	:	dw DATA_C875+$02EB
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_LevelSamples)
DATA_B960:
	incbin "Samples/BonusCastleBossGrassland/00.brr"

DATA_BFF3:
	incbin "Samples/BonusCastleBossGrassland/01.brr"

DATA_C2F0:
	incbin "Samples/BonusCastleBossGrassland/02.brr"

DATA_C875:
	incbin "Samples/BonusCastleBossGrassland/03.brr"
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
