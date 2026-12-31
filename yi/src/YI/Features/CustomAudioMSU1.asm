;#############################################################################################################
;# CustomAudioMSU1.asm -- the songs' upload streams from the MSU-1 data file: CODE_SPC700Upload takes a
;# stream's bytes from the ROM or, after one seek, from the file.
;#
;# Assembled by %YI_InsertFeatureCode() (Features_YI.asm) into the default patch freespace, after MSU1.asm's
;# readers, when !Define_YI_Feature_CustomAudio and !Define_YI_Feature_MSU1 are both on; the four hooks in
;# CODE_SPC700Upload are planted under the same condition, a JSL and NOPs over the stock instructions, so
;# nothing in bank $00 moves. A song's entry in the copied stream pointers (CustomAudio/Songs.asm, written by
;# yi_tools/audio_songs.py) is a file row, !CustomAudio_FileRow over its stream's offset in the file; a stock
;# entry is a ROM address (docs/yi/audio-songs.md).
;#
;# The uploader reads every stream byte through LDA [$00],y, $00-$02 the stream's long pointer and Y its index,
;# so bit 23 of the pointer, bit 7 of $02, says where the current stream is: no other state. The file is a
;# stream, so a file row's bytes come from the data port in order, Y counting along as the ROM form does,
;# and the seek is at a stream's first byte, the only read with Y = 0. The upload runs with interrupts
;# masked and the NMI off (CODE_upload_music_data), so nothing reads the file between the seek and the last
;# byte.
;#############################################################################################################

; Bit 23 of a stream pointer: set, a file row, its low 23 bits an offset into the MSU-1 data file; clear, a
; ROM address (yi_tools.msu.FILE_ROW).
!CustomAudio_FileRow = $800000

%patchcode()

;---------------------------------------------------------------------------
; CODE_CustomAudio_StreamData -- a chunk's data bytes, sent to the SPC700 a
; byte a handshake: CODE_SPC700Upload's own loop, each byte from .Byte, the
; ROM's for a ROM row and the data port's for a file row. JSLed from
; CODE_SPC700Upload in place of that loop (CODE_008433-CODE_00844F), which
; returns to the wait after it.
;
; INPUTS:   M 8-bit, X 16-bit = the chunk's bytes, at least 1; Y = the
;           index of its first byte; $00-$02 = the stream's pointer; the
;           APU handshake as the chunk's header left it.
; OUTPUTS:  A = the last byte's counter, as the stock loop leaves it; Y
;           past the chunk; X = 0.
; MODIFIES: A, X, Y; the APU ports.
;---------------------------------------------------------------------------
CODE_CustomAudio_StreamData:
	JSR.w .Byte
	XBA
	LDA.b #$00					; the first byte's counter is 0
	BRA.b .Send

.Next:
	XBA
	JSR.w .Byte
	XBA
.Wait:
	CMP.w !REGISTER_APUPort0
	BNE.b .Wait
	INC
.Send:
	REP.b #$20
	STA.w !REGISTER_APUPort0			; the counter to port 0, the byte to port 1
	SEP.b #$20
	DEX
	BNE.b .Next
	RTL

; The stream's byte at Y in A's low byte, Y past it: LDA [$00],y for a ROM
; row, the data port's next byte for a file row. A's high byte is kept.
.Byte:
	BIT.b $02
	BMI.b .FromFile					; bit 23: the data file
	LDA.b [$00],y
	INY
	RTS

.FromFile:
	LDA.w !REGISTER_MSU1_Read_DataReadPort
	INY
	RTS

;---------------------------------------------------------------------------
; CODE_CustomAudio_StreamSize -- a chunk's size word: JSLed from
; CODE_SPC700Upload in place of its REP #$20 : LDA [$00],y, which it runs
; for a ROM row. For the first stream's first chunk Y is 0, and a file row
; seeks there first.
;
; INPUTS:   M 8-bit, X and Y 16-bit; $00-$02 = the stream's pointer.
; OUTPUTS:  M 16-bit; A = the word, with N and Z set by it.
; MODIFIES: A, X.
;---------------------------------------------------------------------------
CODE_CustomAudio_StreamSize:
	REP.b #$20
	JSR.w CODE_CustomAudio_StreamWord
	RTL

;---------------------------------------------------------------------------
; CODE_CustomAudio_StreamNext -- the next stream's first size word, once
; its pointer is in $00-$02: JSLed from CODE_SPC700Upload in place of its
; LDY #$0000 : LDA [$00],y, which it runs for a ROM row. A file row seeks.
;
; INPUTS:   M 16-bit, X and Y 16-bit; $00-$02 = the stream's pointer.
; OUTPUTS:  Y = 0; A = the word.
; MODIFIES: A, X, Y.
;---------------------------------------------------------------------------
CODE_CustomAudio_StreamNext:
	LDY.w #$0000
	JSR.w CODE_CustomAudio_StreamWord
	RTL

;---------------------------------------------------------------------------
; CODE_CustomAudio_StreamAddress -- a chunk's audio RAM address, or after
; the last stream's end the address the engine starts at: JSLed from
; CODE_SPC700Upload in place of its LDA [$00],y : INY : INY.
;
; INPUTS:   M 16-bit, X and Y 16-bit; $00-$02 = the stream's pointer.
; OUTPUTS:  A = the word; Y past it.
; MODIFIES: A, Y.
;---------------------------------------------------------------------------
CODE_CustomAudio_StreamAddress:
	JSR.w CODE_CustomAudio_StreamWord
	INY
	INY
	RTL

;---------------------------------------------------------------------------
; CODE_CustomAudio_StreamWord -- the stream's word at Y: LDA [$00],y for a
; ROM row; for a file row the data port's next two bytes, after a seek to
; the stream's start when Y is 0.
;
; INPUTS:   M, X and Y 16-bit; $00-$02 = the stream's pointer.
; OUTPUTS:  A = the word, with N and Z set by it.
; MODIFIES: A; X on a seek, which the uploader sets next.
;---------------------------------------------------------------------------
CODE_CustomAudio_StreamWord:
	BIT.b $01
	BMI.b .File					; bit 23: the data file
	LDA.b [$00],y
	RTS

.File:
	CPY.w #$0000
	BNE.b .Read
	LDA.b $02
	AND.w #(!CustomAudio_FileRow>>16)-1
	TAX
	LDA.b $00
	JSL.l CODE_MSU1_Seek
.Read:
	SEP.b #$20
	LDA.w !REGISTER_MSU1_Read_DataReadPort
	XBA
	LDA.w !REGISTER_MSU1_Read_DataReadPort
	XBA
	REP.b #$20
	AND.w #$FFFF					; N and Z by the word, as the LDA it stands for
	RTS

%endpatchcode()
