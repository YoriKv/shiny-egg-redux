; Music block $10, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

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
DATA_10_song_01:	; Overworld
	dw DATA_10_song_01_pattern_00
DATA_10_song_01_loop:
	dw DATA_10_song_01_pattern_01
	dw DATA_10_song_01_pattern_01
	dw DATA_10_song_01_pattern_02
	dw DATA_10_song_01_pattern_03
	dw DATA_10_song_01_pattern_04
	dw DATA_10_song_01_pattern_05
	%PhraseLoop($00FF, DATA_10_song_01_loop)
	%PhraseEnd()
DATA_10_song_01_pattern_02:
	%Pattern(DATA_10_song_01_pattern_02_voice_0, DATA_10_song_01_pattern_02_voice_1, DATA_10_song_01_pattern_02_voice_2, DATA_10_song_01_pattern_02_voice_3, $0000, DATA_10_song_01_pattern_02_voice_5, $0000, DATA_10_song_01_pattern_02_voice_7)
DATA_10_song_01_pattern_01:
	%Pattern(DATA_10_song_01_pattern_01_voice_0, DATA_10_song_01_pattern_01_voice_1, DATA_10_song_01_pattern_01_voice_2, DATA_10_song_01_pattern_01_voice_3, $0000, DATA_10_song_01_pattern_01_voice_5, $0000, DATA_10_song_01_pattern_01_voice_7)
DATA_10_song_01_pattern_04:
	%Pattern(DATA_10_song_01_pattern_04_voice_0, DATA_10_song_01_pattern_04_voice_1, DATA_10_song_01_pattern_04_voice_2, DATA_10_song_01_pattern_04_voice_3, $0000, DATA_10_song_01_pattern_04_voice_5, $0000, DATA_10_song_01_pattern_04_voice_7)
DATA_10_song_01_pattern_03:
	%Pattern(DATA_10_song_01_pattern_03_voice_0, DATA_10_song_01_pattern_03_voice_1, DATA_10_song_01_pattern_03_voice_2, DATA_10_song_01_pattern_03_voice_3, $0000, DATA_10_song_01_pattern_03_voice_5, $0000, DATA_10_song_01_pattern_03_voice_7)
DATA_10_song_01_pattern_05:
	%Pattern(DATA_10_song_01_pattern_05_voice_0, DATA_10_song_01_pattern_05_voice_1, DATA_10_song_01_pattern_05_voice_2, DATA_10_song_01_pattern_05_voice_3, $0000, DATA_10_song_01_pattern_05_voice_5, $0000, DATA_10_song_01_pattern_05_voice_7)
DATA_10_song_01_pattern_00:
	%Pattern(DATA_10_song_01_pattern_00_voice_0, $0000, $0000, $0000, $0000, $0000, $0000, $0000)
DATA_10_song_01_pattern_02_voice_0:
	%SeqCall(DATA_10_song_01_sub_00, $01)
	db $0D,$C8
	db $0C,$98
	db $0C,$4B,$98
	db $2F,$4F,$98
	db $0C,$C9
	%SeqEnd()
DATA_10_song_01_pattern_02_voice_1:
	%SeqCall(DATA_10_song_01_sub_01, $01)
DATA_10_song_01_pattern_02_voice_2:
	%SeqPan($07)
	%SeqVolume($F0)
	%SeqInstrument($02)
	%SeqCall(DATA_10_song_01_sub_02, $04)
DATA_10_song_01_pattern_02_voice_3:
	%SeqCall(DATA_10_song_01_sub_03, $01)
DATA_10_song_01_pattern_02_voice_5:
	%SeqPan($08)
	%SeqVolume($A0)
	%SeqInstrument($10)
	%SeqCall(DATA_10_song_01_sub_04, $01)
DATA_10_song_01_pattern_02_voice_7:
	%SeqPan($12)
	%SeqVolume($C8)
	%SeqInstrument($18)
	%SeqCall(DATA_10_song_01_sub_05, $04)
DATA_10_song_01_pattern_01_voice_0:
	%SeqVolume($C8)
	%SeqInstrument($1B)
	%SeqPan($0A)
	db $0C,$4D,$A8
	db $0C,$4B,$A8,$A8
	db $0C,$5F,$A8,$A4,$C9
	db $0C,$5B,$A8
	db $0C,$4B,$A1
	db $24,$C9
	db $0C,$A1,$A4,$A6
	db $18,$C9
	db $0C,$4D,$A8
	db $0C,$4B,$A8,$A8
	db $0C,$5F,$A8,$A4,$C9
	db $0C,$4B,$A8,$A1
	db $24,$C9
	db $0C,$A8,$A4,$A6,$A6,$C9
	%SeqEnd()
DATA_10_song_01_pattern_01_voice_1:
	%SeqVolume($FA)
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqCall(DATA_10_song_01_sub_06, $02)
DATA_10_song_01_pattern_01_voice_2:
	%SeqPan($07)
	%SeqVolume($F0)
	%SeqInstrument($02)
	%SeqCall(DATA_10_song_01_sub_02, $04)
DATA_10_song_01_pattern_01_voice_3:
	%SeqVolume($78)
	%SeqInstrument($06)
	%SeqPan($05)
	db $18,$C9
	db $18,$4D,$AD,$AB,$C9,$A9
	db $0C,$C9
	db $18,$A8
	db $24,$C9
	db $18,$C9,$A9,$A8,$C9,$A6
	db $0C,$C9
	db $18,$A4
	db $24,$C9
DATA_10_song_01_pattern_01_voice_5:
	%SeqVolume($C8)
	%SeqInstrument($06)
	%SeqPan($0C)
	db $0D,$2D,$9F
	db $0B,$2B,$9F
	db $0D,$9F
	db $0B,$3F,$9F
	db $0D,$9C
	db $0B,$C9
	db $0D,$2B,$9F
	db $0B,$98
	db $25,$C9
	db $0B,$98
	db $0D,$9C
	db $0B,$9D
	db $18,$C9
	db $0D,$2D,$9F
	db $0B,$2B,$9F
	db $0D,$9F
	db $0B,$3F,$9F
	db $0D,$9C
	db $0B,$C9
	db $0D,$2B,$9F
	db $0B,$98
	db $25,$C9
	db $0B,$9F
	db $0D,$9C
	db $0B,$9D
	db $0D,$9D
	db $0B,$C9
DATA_10_song_01_pattern_01_voice_7:
	%SeqPan($12)
	%SeqVolume($C8)
	%SeqInstrument($18)
	%SeqCall(DATA_10_song_01_sub_05, $04)
DATA_10_song_01_pattern_04_voice_0:
	%SeqCall(DATA_10_song_01_sub_07, $01)
	db $0D,$C8
	db $18,$4F,$A8
	db $0C,$4B,$A6
	db $0C,$4F,$A4,$A4
	db $0B,$C9
	%SeqInstrument($1B)
	%SeqVolume($E6)
	db $0C,$A1
	%SeqEnd()
DATA_10_song_01_pattern_04_voice_1:
	%SeqCall(DATA_10_song_01_sub_08, $02)
DATA_10_song_01_pattern_04_voice_2:
	%SeqPan($07)
	%SeqVolume($F0)
	%SeqInstrument($02)
	%SeqCall(DATA_10_song_01_sub_02, $04)
DATA_10_song_01_pattern_04_voice_3:
	%SeqCall(DATA_10_song_01_sub_03, $01)
DATA_10_song_01_pattern_04_voice_5:
	%SeqCall(DATA_10_song_01_sub_09, $01)
	db $0D,$C8
	db $18,$4F,$9F
	db $0C,$4B,$9D
	db $0C,$4F,$9C,$9C
	db $0B,$C9
	%SeqInstrument($1B)
	%SeqVolume($E6)
	db $0C,$9D
DATA_10_song_01_pattern_04_voice_7:
	%SeqPan($12)
	%SeqVolume($C8)
	%SeqInstrument($18)
	%SeqCall(DATA_10_song_01_sub_05, $04)
DATA_10_song_01_pattern_03_voice_0:
	%SeqCall(DATA_10_song_01_sub_00, $01)
	db $0D,$C8
	db $0C,$98
	db $0C,$4B,$98
	db $2F,$4F,$98
	db $0C,$3F,$A1
	%SeqEnd()
DATA_10_song_01_pattern_03_voice_1:
	%SeqCall(DATA_10_song_01_sub_01, $01)
DATA_10_song_01_pattern_03_voice_2:
	%SeqPan($07)
	%SeqVolume($F0)
	%SeqInstrument($02)
	%SeqCall(DATA_10_song_01_sub_02, $04)
DATA_10_song_01_pattern_03_voice_3:
	%SeqCall(DATA_10_song_01_sub_03, $01)
DATA_10_song_01_pattern_03_voice_5:
	%SeqCall(DATA_10_song_01_sub_04, $01)
DATA_10_song_01_pattern_03_voice_7:
	%SeqPan($12)
	%SeqVolume($C8)
	%SeqInstrument($18)
	%SeqCall(DATA_10_song_01_sub_05, $04)
DATA_10_song_01_pattern_05_voice_0:
	%SeqCall(DATA_10_song_01_sub_07, $01)
	db $0D,$C8
	db $18,$4F,$A8
	db $0C,$4B,$A6
	db $0C,$4F,$A4,$A4
	db $0B,$C9
	%SeqInstrument($1B)
	%SeqVolume($E6)
	db $0C,$C9
	%SeqEnd()
DATA_10_song_01_pattern_05_voice_1:
	%SeqCall(DATA_10_song_01_sub_08, $02)
DATA_10_song_01_pattern_05_voice_2:
	%SeqPan($07)
	%SeqVolume($F0)
	%SeqInstrument($02)
	%SeqCall(DATA_10_song_01_sub_02, $04)
DATA_10_song_01_pattern_05_voice_3:
	%SeqCall(DATA_10_song_01_sub_03, $01)
DATA_10_song_01_pattern_05_voice_5:
	%SeqCall(DATA_10_song_01_sub_09, $01)
	db $0D,$C8
	db $18,$4F,$9F
	db $0C,$4B,$9D
	db $0C,$4F,$9C,$9C
	db $0B,$C9
	%SeqInstrument($1B)
	%SeqVolume($E6)
	db $0C,$C9
DATA_10_song_01_pattern_05_voice_7:
	%SeqPan($12)
	%SeqVolume($C8)
	%SeqInstrument($18)
	%SeqCall(DATA_10_song_01_sub_05, $04)
DATA_10_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqMasterVolume($C8)
	%SeqTempo($23)
	%SeqEchoOn($F9, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($18, $0A, $0A)
	%SeqEnd()
	; no song reaches these
	db $00
DATA_10_song_01_sub_00:
	%SeqVolume($E6)
	%SeqInstrument($1B)
	%SeqPan($0A)
	db $0D,$3D,$9F
	db $0C,$3B,$9F,$9F
	db $17,$4F,$A4
	db $0D,$A1
	db $0C,$3B,$9F
	db $0B,$4F,$9C
	db $0C,$C8
	db $0D,$2F,$9F
	db $0C,$9F
	db $23,$4F,$9F
	db $0C,$C9
	db $0C,$3F,$A1
	db $19,$4B,$9F
	db $0C,$3F,$A1
	db $17,$4B,$9F
	db $19,$2B,$98
	db $0B,$4F,$9C
	%SeqEnd()
DATA_10_song_01_sub_01:
	db $19,$4D,$8C
	db $0C,$1B,$8C
	db $18,$3D,$90
	db $19,$C9
	db $0A,$2B,$90
	db $19,$4D,$91
	db $0C,$1B,$91
	db $19,$3D,$93
	db $1D,$C9
	db $05,$35,$93
	db $19,$4D,$91
	db $0C,$19,$91
	db $19,$3D,$90
	db $18,$C9
	db $0A,$2B,$90
	db $19,$4D,$8E
	db $0C,$1B,$8E
	db $1E,$3D,$8C
	db $18,$C9
	db $05,$69,$8C
	%SeqEnd()
DATA_10_song_01_sub_02:
	db $0D,$2D,$97
	db $0C,$27,$94
	db $17,$7F,$94
	db $0D,$2D,$97
	db $0C,$27,$94
	db $17,$7F,$94
	%SeqEnd()
DATA_10_song_01_sub_03:
	%SeqVolume($A0)
	%SeqInstrument($07)
	%SeqPan($0C)
	db $18,$C9
	db $18,$7F,$A0,$A0,$C9,$A0
	db $0C,$C9
	db $18,$A0
	db $0C,$C9
	db $18,$A0,$C9,$A0,$A0,$C9,$A0
	db $0C,$C9
	db $18,$A0
	db $0C,$C9
	db $18,$A0
	%SeqEnd()
DATA_10_song_01_sub_04:
	db $06,$C9
	db $0D,$7F,$AB
	db $0C,$7B,$AB,$AB
	db $17,$7F,$AF
	%SeqPitchSlide($00, $06, $B0)
	db $0D,$AD
	db $0C,$7B,$AB
	db $0B,$7F,$A8
	db $0C,$C8
	db $0D,$AB
	db $0C,$AB
	db $23,$AB
	db $0C,$C9,$AD
	db $19,$7B,$AB
	db $0C,$7F,$AD
	db $17,$7B,$AB
	db $19,$A4
	db $0B,$7F,$A7
	%SeqPitchSlide($00, $06, $A8)
	db $0D,$C8
	db $0C,$A4
	db $0C,$7B,$A4
	db $2F,$7F,$A4
	db $06,$C9
	%SeqEnd()
DATA_10_song_01_sub_05:
	db $0D,$7F,$A7
	db $0C,$77,$A7
	db $0B,$39,$A7
	db $0C,$3B,$A7
	db $0D,$7F,$A7
	db $0C,$77,$A7
	db $0B,$39,$A7
	db $0C,$3B,$A7
	%SeqEnd()
DATA_10_song_01_sub_06:
	db $19,$3D,$8C
	db $0C,$1B,$8C
	db $19,$3D,$90
	db $18,$C9
	db $0A,$2B,$90
	db $19,$3D,$91
	db $0C,$1B,$91
	db $18,$3D,$93
	db $1E,$C9
	db $05,$35,$93
	%SeqEnd()
DATA_10_song_01_sub_07:
	%SeqVolume($E6)
	%SeqInstrument($1B)
	%SeqPan($0A)
	db $19,$4B,$9F
	db $0C,$3F,$A1
	db $17,$4B,$9F
	db $19,$A1
	%SeqInstrument($06)
	%SeqVolume($C8)
	db $0B,$A4
	db $0D,$C8
	db $18,$4F,$A6
	db $0C,$4B,$A4
	db $0C,$4F,$A6,$A8
	db $0B,$C9
	%SeqInstrument($1B)
	%SeqVolume($E6)
	db $0C,$A1
	db $19,$4B,$9F
	db $0C,$3F,$A1
	db $17,$4B,$9F
	db $19,$A1
	%SeqInstrument($06)
	%SeqVolume($C8)
	db $0B,$A4
	%SeqEnd()
DATA_10_song_01_sub_08:
	db $19,$4D,$91
	db $0C,$19,$91
	db $19,$3D,$90
	db $18,$C9
	db $0A,$2B,$90
	db $19,$4D,$8E
	db $0C,$1B,$8E
	db $1E,$3D,$8C
	db $18,$C9
	db $05,$69,$8C
	%SeqEnd()
DATA_10_song_01_sub_09:
	%SeqVolume($E6)
	%SeqInstrument($1B)
	%SeqPan($0A)
	db $19,$4B,$9C
	db $0C,$3F,$9D
	db $17,$4B,$9C
	db $19,$9D
	%SeqInstrument($06)
	%SeqVolume($C8)
	db $0B,$9C
	db $0D,$C8
	db $18,$4F,$9D
	db $0C,$4B,$9C
	db $0C,$4F,$9D,$9F
	db $0B,$C9
	%SeqInstrument($1B)
	%SeqVolume($E6)
	db $0C,$9D
	db $19,$4B,$9C
	db $0C,$3F,$9D
	db $17,$4B,$9C
	db $19,$9D
	%SeqInstrument($06)
	%SeqVolume($C8)
	db $0B,$9C
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_10_song_01
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
