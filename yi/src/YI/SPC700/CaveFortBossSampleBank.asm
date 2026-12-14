
%SPCDataBlockStart(!ARAM_SPC_TblSampleDir+4*!ARAM_SPC_LevelDirEntry)
	dw DATA_B960	:	dw DATA_B960+$0345
	dw DATA_BCA5	:	dw DATA_BCA5+$0240
	dw DATA_BEE5	:	dw DATA_BEE5+$041D
	dw DATA_BEE5	:	dw DATA_BEE5+$041D
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_LevelSamples)
DATA_B960:
	incbin "Samples/CaveFortBoss/00.brr"

DATA_BCA5:
	incbin "Samples/CaveFortBoss/01.brr"

DATA_BEE5:
	incbin "Samples/CaveFortBoss/02.brr"
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
