
%SPCDataBlockStart(!ARAM_SPC_TblSampleDir+4*!ARAM_SPC_BowserDirEntry)
	dw $FFFF	:	dw $FFFF
	dw $FFFF	:	dw $FFFF
	dw DATA_A483	:	dw DATA_A483+$07BC
	dw DATA_AC3F	:	dw DATA_AC3F+$0693
	dw DATA_AC3F	:	dw DATA_AC3F+$0693
	dw DATA_B2D2	:	dw DATA_B2D2+$0E2B
	dw DATA_C0FD	:	dw DATA_C0FD+$044A
	dw DATA_C0FD	:	dw DATA_C0FD+$044A
%SPCDataBlockEnd()

; In the cartridge's layout the pack overwrites the global pack from $A480, where Global/14 starts at
; $A483, and the three pad bytes go over the last three of Global/13 (GlobalSampleBank's DATA_A2E5);
; custom-audio's layout puts it elsewhere (docs/yi/audio-layout.md).
%SPCDataBlockStart(!ARAM_SPC_BowserSamples)
	%FREE_BYTES(!ARAM_SPC_BowserSamples, 3, $FF)

DATA_A483:
	incbin "Samples/Bowser/00.brr"

DATA_AC3F:
	incbin "Samples/Bowser/01.brr"

DATA_B2D2:
	incbin "Samples/Bowser/02.brr"

DATA_C0FD:
	incbin "Samples/Bowser/03.brr"
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
