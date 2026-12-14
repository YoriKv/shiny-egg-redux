; Music block $0D, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

%SPCDataBlockStart(!ARAM_SPC_TblInstruments)
	db $00,$FF,$E0,$B8,$02,$D6
	db $01,$FF,$E0,$B8,$03,$CC
	db $02,$FF,$E0,$B8,$07,$A8
	db $03,$FF,$F6,$B8,$03,$FF
	db $04,$FF,$EC,$B8,$0A,$02
	db $05,$FF,$E0,$B8,$03,$C8
	db $06,$FF,$E0,$B8,$03,$00
	db $07,$FF,$E0,$B8,$05,$40
	db $08,$FF,$E0,$B8,$0A,$12
	db $09,$FF,$E0,$B8,$01,$D4
	db $0A,$FF,$E0,$B8,$03,$74
	db $0B,$FF,$EB,$B8,$01,$ED
	db $0C,$FF,$E0,$B8,$03,$D0
	db $0D,$FF,$E0,$B8,$01,$E0
	db $0E,$8F,$19,$B8,$03,$00
	db $0F,$8F,$E0,$B8,$07,$A8
	db $10,$8D,$E0,$B8,$03,$00
	db $11,$8F,$F1,$B8,$07,$A8
	db $12,$8B,$E0,$B8,$03,$00
	db $13,$FE,$F3,$B8,$04,$FF
	db $14,$FF,$E0,$B8,$02,$7A
	db $15,$FF,$E0,$B8,$05,$5A
	db $16,$FF,$E0,$B8,$02,$3F
	db $17,$FA,$F1,$B8,$07,$A8
	db $18,$FF,$E0,$B8,$07,$A8
	db $19,$FF,$E0,$B8,$07,$A8
	db $1A,$FD,$E0,$B8,$07,$03
	db $1B,$FF,$E0,$B8,$07,$03
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_TblNoteGateVelocity)
	db $33,$66,$7F,$99,$B2,$CC,$E5,$FC
	db $19,$33,$4C,$66,$72,$7F,$8C,$99
	db $A5,$B2,$BF,$CC,$D8,$E5,$F2,$FC
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_LevelSongData)
DATA_0D_song_01:	; Underground
	dw DATA_0D_song_01_pattern_00
DATA_0D_song_01_loop:
	dw DATA_0D_song_01_pattern_01
	dw DATA_0D_song_01_pattern_01
	dw DATA_0D_song_01_pattern_02
	dw DATA_0D_song_01_pattern_02
	dw DATA_0D_song_01_pattern_03
	dw DATA_0D_song_01_pattern_01
	dw DATA_0D_song_01_pattern_04
	dw DATA_0D_song_01_pattern_05
	dw DATA_0D_song_01_pattern_06
	%PhraseLoop($00FF, DATA_0D_song_01_loop)
	%PhraseEnd()
DATA_0D_song_01_pattern_01:
	%Pattern(DATA_0D_song_01_pattern_01_voice_0, DATA_0D_song_01_pattern_01_voice_1, DATA_0D_song_01_pattern_01_voice_2, DATA_0D_song_01_pattern_01_voice_3, DATA_0D_song_01_pattern_01_voice_4, DATA_0D_song_01_pattern_01_voice_5, DATA_0D_song_01_pattern_01_voice_6, DATA_0D_song_01_pattern_01_voice_7)
DATA_0D_song_01_pattern_02:
	%Pattern(DATA_0D_song_01_pattern_02_voice_0, DATA_0D_song_01_pattern_02_voice_1, DATA_0D_song_01_pattern_02_voice_2, DATA_0D_song_01_pattern_02_voice_3, DATA_0D_song_01_pattern_02_voice_4, DATA_0D_song_01_pattern_02_voice_5, DATA_0D_song_01_pattern_02_voice_6, DATA_0D_song_01_pattern_02_voice_7)
DATA_0D_song_01_pattern_03:
	%Pattern(DATA_0D_song_01_pattern_03_voice_0, DATA_0D_song_01_pattern_03_voice_1, DATA_0D_song_01_pattern_03_voice_2, DATA_0D_song_01_pattern_03_voice_3, DATA_0D_song_01_pattern_03_voice_4, DATA_0D_song_01_pattern_03_voice_5, DATA_0D_song_01_pattern_03_voice_6, DATA_0D_song_01_pattern_03_voice_7)
DATA_0D_song_01_pattern_00:
	%Pattern(DATA_0D_song_01_pattern_00_voice_0, DATA_0D_song_01_pattern_00_voice_1, DATA_0D_song_01_pattern_00_voice_2, DATA_0D_song_01_pattern_00_voice_3, DATA_0D_song_01_pattern_00_voice_4, DATA_0D_song_01_pattern_00_voice_5, DATA_0D_song_01_pattern_00_voice_6, DATA_0D_song_01_pattern_00_voice_7)
DATA_0D_song_01_pattern_04:
	%Pattern(DATA_0D_song_01_pattern_04_voice_0, DATA_0D_song_01_pattern_04_voice_1, DATA_0D_song_01_pattern_04_voice_2, DATA_0D_song_01_pattern_04_voice_3, DATA_0D_song_01_pattern_04_voice_4, DATA_0D_song_01_pattern_04_voice_5, DATA_0D_song_01_pattern_04_voice_6, DATA_0D_song_01_pattern_04_voice_7)
DATA_0D_song_01_pattern_05:
	%Pattern(DATA_0D_song_01_pattern_05_voice_0, DATA_0D_song_01_pattern_05_voice_1, DATA_0D_song_01_pattern_05_voice_2, DATA_0D_song_01_pattern_05_voice_3, DATA_0D_song_01_pattern_05_voice_4, DATA_0D_song_01_pattern_05_voice_5, DATA_0D_song_01_pattern_05_voice_6, DATA_0D_song_01_pattern_05_voice_7)
DATA_0D_song_01_pattern_06:
	%Pattern(DATA_0D_song_01_pattern_06_voice_0, DATA_0D_song_01_pattern_06_voice_1, DATA_0D_song_01_pattern_06_voice_2, DATA_0D_song_01_pattern_06_voice_3, DATA_0D_song_01_pattern_06_voice_4, DATA_0D_song_01_pattern_06_voice_5, DATA_0D_song_01_pattern_06_voice_6, DATA_0D_song_01_pattern_06_voice_7)
DATA_0D_song_01_pattern_01_voice_0:
	%SeqMasterVolume($C8)
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqCall(DATA_0D_song_01_sub_00, $01)
	%SeqEnd()
DATA_0D_song_01_pattern_01_voice_1:
	%SeqInstrument($0E)
	%SeqPan($0F)
	%SeqVolume($B4)
	%SeqCall(DATA_0D_song_01_sub_01, $01)
	db $C9
DATA_0D_song_01_pattern_01_voice_2:
	%SeqInstrument($02)
	%SeqPan($04)
	%SeqVolume($C8)
	%SeqCall(DATA_0D_song_01_sub_02, $01)
DATA_0D_song_01_pattern_01_voice_3:
	%SeqInstrument($0A)
	%SeqPan($08)
	%SeqVolume($C8)
	db $0D,$5A,$A1
	db $23,$09,$A6
	db $12,$1A,$A1
	db $13,$1B,$A6
	db $0B,$7A,$A4
	db $47,$37,$C8
	db $0B,$A1
	db $04,$78,$A4
	db $0A,$C9
DATA_0D_song_01_pattern_01_voice_4:
	%SeqInstrument($0A)
	%SeqPan($0C)
	%SeqVolume($C8)
	%SeqCall(DATA_0D_song_01_sub_03, $01)
DATA_0D_song_01_pattern_01_voice_5:
	%SeqInstrument($11)
	%SeqPan($10)
	%SeqVolume($DC)
	%SeqCall(DATA_0D_song_01_sub_04, $01)
DATA_0D_song_01_pattern_01_voice_6:
	%SeqInstrument($18)
	%SeqPan($02)
	%SeqVolume($C8)
	%SeqCall(DATA_0D_song_01_sub_05, $02)
DATA_0D_song_01_pattern_01_voice_7:
	%SeqInstrument($0E)
	%SeqPan($05)
	%SeqVolume($B4)
	%SeqCall(DATA_0D_song_01_sub_06, $01)
DATA_0D_song_01_pattern_02_voice_0:
	%SeqCall(DATA_0D_song_01_sub_00, $01)
	%SeqEnd()
DATA_0D_song_01_pattern_02_voice_1:
	%SeqCall(DATA_0D_song_01_sub_01, $01)
	db $C9
DATA_0D_song_01_pattern_02_voice_2:
	%SeqCall(DATA_0D_song_01_sub_02, $01)
DATA_0D_song_01_pattern_02_voice_3:
	db $12,$5A,$A9
	db $12,$59,$A1
	db $0C,$3A,$A8
	db $30,$5B,$A6
	db $12,$5A,$A8
	db $12,$59,$9F
	db $0C,$3A,$A8
	db $2A,$5B,$A6
	db $06,$A4
DATA_0D_song_01_pattern_02_voice_4:
	%SeqCall(DATA_0D_song_01_sub_03, $01)
DATA_0D_song_01_pattern_02_voice_5:
	%SeqCall(DATA_0D_song_01_sub_04, $01)
DATA_0D_song_01_pattern_02_voice_6:
	%SeqCall(DATA_0D_song_01_sub_05, $02)
DATA_0D_song_01_pattern_02_voice_7:
	%SeqCall(DATA_0D_song_01_sub_06, $01)
DATA_0D_song_01_pattern_03_voice_0:
	%SeqCall(DATA_0D_song_01_sub_00, $01)
	%SeqEnd()
DATA_0D_song_01_pattern_03_voice_1:
	%SeqCall(DATA_0D_song_01_sub_01, $01)
	db $C9
DATA_0D_song_01_pattern_03_voice_2:
	%SeqCall(DATA_0D_song_01_sub_02, $01)
DATA_0D_song_01_pattern_03_voice_3:
	db $60,$5A,$A6,$C9
DATA_0D_song_01_pattern_03_voice_4:
	%SeqCall(DATA_0D_song_01_sub_03, $01)
DATA_0D_song_01_pattern_03_voice_5:
	%SeqCall(DATA_0D_song_01_sub_04, $01)
DATA_0D_song_01_pattern_03_voice_6:
	%SeqCall(DATA_0D_song_01_sub_05, $02)
DATA_0D_song_01_pattern_03_voice_7:
	%SeqCall(DATA_0D_song_01_sub_06, $01)
DATA_0D_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqTempo($14)
	%SeqMasterVolume($C8)
	%SeqEchoOn($FF, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($28, $46, $46)
	%SeqInstrument($0E)
	%SeqPan($0D)
	%SeqVolume($C8)
	db $24,$C9
	db $03,$7D,$C3
	db $03,$7B,$C1
	db $03,$79,$C0
	db $03,$77,$BE
	db $03,$75,$C1
	db $03,$77,$C0
	db $03,$75,$BE
	db $03,$73,$BC
	db $04,$79,$C0
	db $04,$77,$BE
	db $04,$75,$BC
	db $04,$73,$BB
	db $04,$72,$BE
	db $04,$71,$BC
	db $05,$BB,$B9
	db $02,$BE
	%SeqEnd()
DATA_0D_song_01_pattern_00_voice_1:
	%SeqInstrument($0E)
	%SeqPan($02)
	%SeqVolume($C8)
	db $25,$C9
	db $03,$77,$C0
	db $03,$75,$BE
	db $03,$73,$BC
	db $03,$79,$C0
	db $03,$77,$BE
	db $03,$75,$BC
	db $03,$73,$BB
	db $04,$72,$BE
	db $04,$71,$BC,$BB,$B9,$BE
	db $05,$BC,$BB,$B9
	db $03,$BB
DATA_0D_song_01_pattern_00_voice_2:
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqVolume($C8)
	db $30,$2D,$8E
	db $0C,$5D,$8E
	db $18,$7D,$8C
	db $0C,$59,$9A
	%SeqPitchSlide($02, $08, $8E)
DATA_0D_song_01_pattern_00_voice_3:
	%SeqInstrument($0A)
	%SeqPan($08)
	%SeqVolume($C8)
	db $0C,$C9
	db $0C,$09,$AD
	db $06,$1A,$A9
	db $06,$1B,$A6
	db $0C,$7A,$A1
	db $0C,$37,$A9
	db $24,$78,$A8
DATA_0D_song_01_pattern_00_voice_4:
	%SeqInstrument($02)
	%SeqPan($04)
	%SeqVolume($C8)
	db $06,$C9,$C9,$C9,$C9
	db $0C,$7D,$A1
	db $0C,$1A,$B0
	%SeqPan($0E)
	db $0C,$7D,$A1
	db $18,$97
	db $0C,$A1
DATA_0D_song_01_pattern_00_voice_5:
	%SeqInstrument($0A)
	%SeqPan($0C)
	%SeqVolume($C8)
	db $0C,$C9
	db $0C,$09,$A9
	db $06,$1A,$A6
	db $06,$1B,$A1
	db $0C,$7A,$9D
	db $0C,$37,$9A
	db $24,$78,$A4
DATA_0D_song_01_pattern_00_voice_6:
	%SeqInstrument($11)
	%SeqPan($10)
	%SeqVolume($C8)
	db $18,$C9
	db $18,$7F,$8B
	db $0C,$7B,$91
	db $24,$8B
DATA_0D_song_01_pattern_00_voice_7:
	%SeqInstrument($0E)
	%SeqPan($0A)
	%SeqVolume($C8)
	db $26,$C9
	db $03,$7D,$C7
	db $03,$7B,$C5
	db $03,$79,$C3
	db $03,$77,$C1
	db $03,$7B,$C7
	db $03,$79,$C5
	db $03,$77,$C3
	db $03,$75,$C1
	db $03,$79,$C7
	db $03,$77,$C5
	db $03,$75,$C3
	db $03,$73,$C1
	db $03,$72,$C7
	db $03,$75,$C5
	db $03,$73,$C3
	db $03,$72,$C1
	db $03,$71,$C7,$C7
	db $04,$C7
DATA_0D_song_01_pattern_04_voice_0:
	db $30,$2D,$8A
	db $12,$4F,$8A
	db $13,$1B,$8A
	db $0B,$7D,$89
	db $47,$3F,$C8
	db $19,$7F,$89
	%SeqEnd()
DATA_0D_song_01_pattern_04_voice_1:
	%SeqInstrument($07)
	%SeqVolume($C8)
	%SeqPan($12)
	%SeqCall(DATA_0D_song_01_sub_07, $02)
DATA_0D_song_01_pattern_04_voice_2:
	%SeqInstrument($02)
	%SeqPan($04)
	%SeqVolume($C8)
	%SeqCall(DATA_0D_song_01_sub_02, $01)
DATA_0D_song_01_pattern_04_voice_3:
	db $0D,$5A,$A2
	db $23,$09,$A6
	db $12,$1A,$A2
	db $13,$1B,$A6
	db $0B,$7A,$A8
	db $54,$38,$C8
	%SeqInstrument($10)
	%SeqPan($08)
	db $06,$7B,$B4,$B5
DATA_0D_song_01_pattern_04_voice_4:
	%SeqCall(DATA_0D_song_01_sub_03, $01)
DATA_0D_song_01_pattern_04_voice_5:
	%SeqCall(DATA_0D_song_01_sub_04, $01)
DATA_0D_song_01_pattern_04_voice_6:
	%SeqCall(DATA_0D_song_01_sub_05, $02)
DATA_0D_song_01_pattern_04_voice_7:
	%SeqInstrument($10)
	%SeqPan($0D)
	%SeqVolume($A0)
	db $60,$C9
	db $58,$C9
	db $06,$7B,$B4
	db $02,$B5
DATA_0D_song_01_pattern_05_voice_0:
	db $30,$2D,$8E
	db $12,$4F,$8E
	db $13,$1B,$8E
	db $0B,$7D,$8E
	db $47,$5D,$90
	db $19,$7F,$90
	%SeqEnd()
DATA_0D_song_01_pattern_05_voice_1:
	%SeqCall(DATA_0D_song_01_sub_07, $02)
DATA_0D_song_01_pattern_05_voice_2:
	%SeqPan($04)
	%SeqCall(DATA_0D_song_01_sub_02, $01)
DATA_0D_song_01_pattern_05_voice_3:
	db $30,$5A,$B2
	db $12,$59,$B2
	db $12,$5A,$B4
	db $0C,$5B,$B5
	db $54,$6B,$B7
	db $06,$7B,$A8,$B5
DATA_0D_song_01_pattern_05_voice_4:
	%SeqInstrument($10)
	%SeqPan($0C)
	%SeqVolume($C8)
	db $30,$5A,$AD
	db $12,$59,$AD
	db $12,$3A,$AD
	db $0C,$7A,$AE
	db $54,$6B,$AF
	db $0C,$37,$AF
DATA_0D_song_01_pattern_05_voice_5:
	%SeqCall(DATA_0D_song_01_sub_04, $01)
DATA_0D_song_01_pattern_05_voice_6:
	%SeqCall(DATA_0D_song_01_sub_05, $02)
DATA_0D_song_01_pattern_05_voice_7:
	db $04,$C9
	db $30,$5A,$B2
	db $12,$59,$B2
	db $12,$5A,$B4
	db $0C,$5B,$B5
	db $54,$6B,$B7
	db $06,$7B,$A8
	db $02,$B5
DATA_0D_song_01_pattern_06_voice_0:
	db $30,$2D,$91
	db $12,$4F,$91
	db $13,$1B,$91
	db $0B,$7D,$91
	db $30,$93
	db $24,$7F,$95
	db $0C,$37,$A1
	%SeqPitchSlide($06, $08, $95)
	%SeqEnd()
DATA_0D_song_01_pattern_06_voice_1:
	%SeqCall(DATA_0D_song_01_sub_07, $02)
DATA_0D_song_01_pattern_06_voice_2:
	%SeqPan($04)
	%SeqCall(DATA_0D_song_01_sub_02, $01)
DATA_0D_song_01_pattern_06_voice_3:
	db $30,$5A,$B2
	db $12,$59,$B2
	db $12,$5A,$B4
	db $0C,$5B,$B5
	db $48,$6B,$B7
	db $0C,$7B,$B5,$B4
DATA_0D_song_01_pattern_06_voice_4:
	db $30,$5A,$AD
	db $12,$09,$AD
	db $12,$1A,$AD
	db $0C,$1B,$AE
	db $48,$6B,$AF
	db $0C,$AD,$AB
DATA_0D_song_01_pattern_06_voice_5:
	%SeqCall(DATA_0D_song_01_sub_04, $01)
DATA_0D_song_01_pattern_06_voice_6:
	%SeqCall(DATA_0D_song_01_sub_05, $02)
DATA_0D_song_01_pattern_06_voice_7:
	db $04,$C9
	db $30,$5A,$B2
	db $12,$59,$B2
	db $12,$5A,$B4
	db $0C,$5B,$B5
	db $48,$6B,$B7
	db $0C,$7B,$B5
	db $08,$B4
	%SeqEnd()
DATA_0D_song_01_sub_00:
	db $30,$2D,$8E
	db $12,$4F,$8E
	db $13,$1B,$8E
	db $0B,$7D,$8C
	db $47,$3F,$C8
	db $19,$7F,$8C
	%SeqEnd()
DATA_0D_song_01_sub_01:
	db $06,$7D,$B4
	db $06,$7B,$B7
	db $06,$79,$B9
	db $06,$77,$BE
	db $06,$7B,$B4
	db $06,$79,$B7
	db $06,$77,$B9
	db $06,$75,$BE
	db $06,$79,$B4
	db $06,$77,$B7
	db $06,$75,$B9
	db $06,$73,$BE
	db $06,$77,$B4
	db $06,$75,$B7
	db $06,$73,$B9
	db $06,$72,$BE
	db $06,$75,$B4
	db $06,$73,$B7
	db $06,$72,$B9,$BE
	db $06,$73,$B4
	db $06,$72,$B7,$B9,$BE
	db $06,$73,$B4
	db $06,$72,$B7,$B9,$BE
	db $06,$73,$B4
	db $06,$72,$B7,$B9
	db $03,$BE
	%SeqEnd()
DATA_0D_song_01_sub_02:
	db $06,$18,$B0
	db $06,$0A,$B0
	db $06,$29,$B0
	db $06,$45,$B0
	db $0C,$7D,$A1
	db $0C,$1A,$B0
	%SeqPan($0E)
	db $0C,$7D,$A1,$97
	db $18,$A1
	%SeqPan($04)
	db $06,$18,$B0
	db $06,$0A,$B0
	db $06,$29,$B0
	db $06,$45,$B0
	db $0C,$7D,$A1
	db $0C,$1A,$B0
	%SeqPan($0E)
	db $0C,$7D,$A1,$97
	db $18,$A1
	%SeqEnd()
DATA_0D_song_01_sub_03:
	db $0D,$5A,$9D
	db $23,$09,$9D
	db $12,$1A,$9D
	db $13,$1B,$9D
	db $0B,$7A,$9C
	db $47,$37,$C8
	db $0B,$9C
	db $04,$78,$9C
	db $0A,$C9
	%SeqEnd()
DATA_0D_song_01_sub_04:
	db $18,$C9
	db $18,$7F,$8B
	db $0C,$7B,$91,$91
	db $18,$7F,$8B,$C8,$8B
	db $0C,$7B,$91,$91
	db $18,$7F,$8B
	%SeqEnd()
DATA_0D_song_01_sub_05:
	db $0C,$7D,$A7
	db $0C,$79,$A7
	db $0C,$7B,$A7
	db $0C,$79,$A7
	db $0C,$7D,$A7
	db $0C,$79,$A7
	db $0C,$7B,$A7
	db $0C,$79,$A7
	%SeqEnd()
DATA_0D_song_01_sub_06:
	db $04,$C9
	db $06,$7D,$B4
	db $06,$7B,$B7
	db $06,$79,$B9
	db $06,$77,$BE
	db $06,$7B,$B4
	db $06,$79,$B7
	db $06,$77,$B9
	db $06,$75,$BE
	db $06,$79,$B4
	db $06,$77,$B7
	db $06,$75,$B9
	db $06,$73,$BE
	db $06,$77,$B4
	db $06,$75,$B7
	db $06,$73,$B9
	db $06,$72,$BE
	db $06,$75,$B4
	db $06,$73,$B7
	db $06,$72,$B9,$BE
	db $06,$73,$B4
	db $06,$72,$B7,$B9,$BE
	db $06,$73,$B4
	db $06,$72,$B7,$B9,$BE
	db $06,$73,$B4
	db $06,$72,$B7,$B9
	db $02,$BE
	%SeqEnd()
DATA_0D_song_01_sub_07:
	db $18,$79,$AB,$AB
	db $0C,$7B,$AB
	db $0C,$7F,$AB,$AB,$C9
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_0D_song_01
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
