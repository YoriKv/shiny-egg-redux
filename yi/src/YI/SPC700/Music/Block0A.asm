; Music block $0A, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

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
DATA_0A_song_09:	; Kamek
	dw DATA_0A_song_09_pattern_00
DATA_0A_song_09_loop:
	dw DATA_0A_song_09_pattern_01
	%PhraseLoop($00FF, DATA_0A_song_09_loop)
	%PhraseEnd()
DATA_0A_song_09_pattern_01:
	%Pattern(DATA_0A_song_09_pattern_01_voice_0, DATA_0A_song_09_pattern_01_voice_1, DATA_0A_song_09_pattern_01_voice_2, DATA_0A_song_09_pattern_01_voice_3, DATA_0A_song_09_pattern_01_voice_4, $0000, $0000, $0000)
DATA_0A_song_09_pattern_00:
	%Pattern(DATA_0A_song_09_pattern_00_voice_0, DATA_0A_song_09_pattern_00_voice_1, DATA_0A_song_09_pattern_00_voice_2, DATA_0A_song_09_pattern_00_voice_3, DATA_0A_song_09_pattern_00_voice_4, $0000, $0000, $0000)
DATA_0A_song_09_pattern_01_voice_0:
	%SeqTempo($17)
	%SeqMasterVolume($F0)
	%SeqInstrument($02)
	%SeqPan($0C)
	%SeqVolume($F0)
	db $0B,$1A,$A1
	db $0D,$02,$AF
	db $0B,$0A,$AF
	db $0C,$0F,$AF
	db $0C,$79,$9A
	db $0C,$78,$9A
	db $0C,$77,$97
	db $0C,$0D,$A1
	db $01,$7D,$A1
	db $0B,$01,$C8
	db $0C,$AF
	db $0C,$09,$AF
	db $0C,$0E,$AF
	db $0C,$7A,$9A,$9A
	db $0C,$77,$97
	db $0D,$0D,$A1
	db $0B,$1B,$A1
	db $0D,$00,$A1
	db $0C,$0B,$AF
	db $0B,$0F,$AF
	db $0C,$78,$9A
	db $0C,$79,$9A
	db $0D,$77,$97
	db $0C,$0F,$A1
	db $06,$18,$A1
	db $06,$1C,$A1
	db $0B,$6F,$A1
	db $0C,$04,$AF
	db $0C,$0F,$AF
	db $0B,$78,$9A
	db $0D,$9A
	db $0C,$77,$97
	db $02,$7D,$A1
	db $0B,$C9
	%SeqEnd()
DATA_0A_song_09_pattern_01_voice_1:
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqVolume($C8)
	db $24,$49,$8C
	db $0B,$1A,$90
	db $0D,$0A,$93
	db $0C,$93
	db $18,$6A,$90
	db $24,$5A,$91
	db $0C,$0A,$95,$98
	db $0C,$09,$98
	db $17,$49,$95
	db $01,$79,$8C
	db $24,$6A,$C8
	db $0B,$1A,$90
	db $0C,$0A,$93,$93
	db $19,$6A,$90
	db $23,$4A,$91
	db $0C,$19,$95
	db $0C,$0A,$98,$98
	db $0C,$7A,$95
	db $06,$37,$95
	db $07,$39,$98
DATA_0A_song_09_pattern_01_voice_2:
	%SeqInstrument($13)
	%SeqPan($07)
	%SeqVolume($F0)
	db $18,$C9
	db $0C,$1A,$B0,$AB
	db $0C,$19,$AE,$AE
	db $18,$5B,$AB,$C9
	db $0C,$1B,$B5
	db $0C,$1A,$B0
	db $0C,$09,$B3
	db $0C,$08,$B3
	db $18,$6B,$B5,$C9
	db $0C,$1A,$B0
	db $0C,$09,$AB
	db $0C,$08,$AE,$AE
	db $18,$5B,$AB,$C9
	db $0C,$1A,$B5
	db $0C,$0A,$B0,$B3
	db $0C,$09,$B3
	db $15,$7C,$B5
	db $03,$C9
DATA_0A_song_09_pattern_01_voice_3:
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($E6)
	db $18,$C9
	db $0C,$0A,$AB
	db $0C,$19,$A8
	db $0C,$09,$AB
	db $0C,$1A,$A8
	db $18,$6A,$A8,$C9
	db $0C,$07,$B0
	db $0C,$08,$AD
	db $0C,$02,$AE
	db $0C,$19,$AE
	db $18,$6A,$B0,$C9
	db $0C,$0A,$AB
	db $0C,$08,$A8
	db $0C,$0A,$A8
	db $0C,$1A,$A8
	db $18,$69,$A8,$C9
	db $0C,$08,$B0
	db $0C,$0A,$AD
	db $0C,$09,$AE,$AE
	db $15,$7A,$B0
	db $03,$C9
DATA_0A_song_09_pattern_01_voice_4:
	%SeqInstrument($13)
	%SeqPan($09)
	%SeqVolume($E6)
	db $18,$C9
	db $0C,$19,$A8
	db $0C,$1A,$A4,$A8,$A4
	db $18,$6A,$A4,$C9
	db $0C,$17,$AD
	db $0C,$0A,$A9
	db $0C,$09,$AB
	db $0C,$08,$AB
	db $18,$6A,$AD,$C9
	db $0C,$18,$A8
	db $0C,$08,$A4
	db $0C,$09,$A4
	db $0C,$08,$A4
	db $18,$6A,$A4,$C9
	db $0C,$16,$AD
	db $0C,$09,$A9
	db $0C,$0A,$AB
	db $0C,$09,$AB
	db $14,$7A,$AD
	db $04,$C9
DATA_0A_song_09_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqTempo($17)
	%SeqMasterVolume($F0)
	%SeqEchoOn($FF, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($50, $14, $14)
	%SeqInstrument($02)
	%SeqPan($0C)
	%SeqVolume($F0)
	db $60,$C9,$C9
	db $10,$C9
	%SeqEnd()
DATA_0A_song_09_pattern_00_voice_1:
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqVolume($C8)
	db $30,$C9
	db $0C,$C9
	db $0C,$0A,$9F,$9F
	db $0C,$09,$9F
	db $0C,$49,$9F
	%SeqPitchSlide($06, $04, $93)
	db $93,$93,$93
	db $30,$79,$93
	db $10,$C9
DATA_0A_song_09_pattern_00_voice_2:
	%SeqInstrument($13)
	%SeqPan($07)
	%SeqVolume($F0)
	db $0C,$C9
	db $0C,$1A,$B7,$B7
	db $0C,$19,$B7
	db $30,$B7
	db $0C,$C9
	db $0C,$1B,$AB
	db $0C,$1A,$AB
	db $0C,$09,$AB
	db $1E,$78,$AB
	db $06,$C8,$B7,$B2,$AD
	db $0A,$A8
DATA_0A_song_09_pattern_00_voice_3:
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($F0)
	db $0C,$C9
	db $0C,$1A,$AF,$AF
	db $0C,$19,$AF
	db $30,$AF
	db $0C,$C9
	db $0C,$1B,$A3
	db $0C,$1A,$A3
	db $0C,$09,$A3
	db $1E,$78,$A3
	db $08,$C8
	db $06,$B5,$B0,$AB
	db $08,$A6
DATA_0A_song_09_pattern_00_voice_4:
	%SeqInstrument($13)
	%SeqPan($09)
	%SeqVolume($F0)
	db $0C,$C9
	db $0C,$1A,$AB,$AB
	db $0C,$19,$AB
	db $30,$AB
	db $0C,$C9
	db $0C,$1B,$9F
	db $0C,$1A,$9F
	db $0C,$09,$9F
	db $1E,$78,$9F
	db $0A,$C8
	db $06,$B4,$AF,$A9,$A4
	%SeqEnd()
DATA_0A_song_0A:	; Mid-Boss
	dw DATA_0A_song_0A_pattern_00
DATA_0A_song_0A_loop:
	dw DATA_0A_song_0A_pattern_01
	dw DATA_0A_song_0A_pattern_02
	dw DATA_0A_song_0A_pattern_03
	dw DATA_0A_song_0A_pattern_02
	dw DATA_0A_song_0A_pattern_03
	dw DATA_0A_song_0A_pattern_04
	dw DATA_0A_song_0A_pattern_05
	dw DATA_0A_song_0A_pattern_02
	dw DATA_0A_song_0A_pattern_03
	%PhraseLoop($00FF, DATA_0A_song_0A_loop)
	%PhraseEnd()
DATA_0A_song_0A_pattern_02:
	%Pattern(DATA_0A_song_0A_pattern_02_voice_0, DATA_0A_song_0A_pattern_02_voice_1, DATA_0A_song_0A_pattern_02_voice_2, DATA_0A_song_0A_pattern_02_voice_3, DATA_0A_song_0A_pattern_02_voice_4, DATA_0A_song_0A_pattern_02_voice_5, DATA_0A_song_0A_pattern_02_voice_6, DATA_0A_song_0A_pattern_02_voice_7)
DATA_0A_song_0A_pattern_01:
	%Pattern(DATA_0A_song_0A_pattern_01_voice_0, DATA_0A_song_0A_pattern_01_voice_1, DATA_0A_song_0A_pattern_01_voice_2, DATA_0A_song_0A_pattern_01_voice_3, DATA_0A_song_0A_pattern_01_voice_4, DATA_0A_song_0A_pattern_01_voice_5, $0000, $0000)
DATA_0A_song_0A_pattern_03:
	%Pattern(DATA_0A_song_0A_pattern_03_voice_0, DATA_0A_song_0A_pattern_03_voice_1, DATA_0A_song_0A_pattern_03_voice_2, DATA_0A_song_0A_pattern_03_voice_3, DATA_0A_song_0A_pattern_03_voice_4, DATA_0A_song_0A_pattern_03_voice_5, DATA_0A_song_0A_pattern_03_voice_6, DATA_0A_song_0A_pattern_03_voice_7)
DATA_0A_song_0A_pattern_00:
	%Pattern(DATA_0A_song_0A_pattern_00_voice_0, DATA_0A_song_0A_pattern_00_voice_1, DATA_0A_song_0A_pattern_00_voice_2, DATA_0A_song_0A_pattern_00_voice_3, DATA_0A_song_0A_pattern_00_voice_4, DATA_0A_song_0A_pattern_00_voice_5, $0000, $0000)
DATA_0A_song_0A_pattern_04:
	%Pattern(DATA_0A_song_0A_pattern_04_voice_0, DATA_0A_song_0A_pattern_04_voice_1, DATA_0A_song_0A_pattern_04_voice_2, DATA_0A_song_0A_pattern_04_voice_3, DATA_0A_song_0A_pattern_04_voice_4, DATA_0A_song_0A_pattern_04_voice_5, DATA_0A_song_0A_pattern_04_voice_6, $0000)
DATA_0A_song_0A_pattern_05:
	%Pattern(DATA_0A_song_0A_pattern_05_voice_0, DATA_0A_song_0A_pattern_05_voice_1, DATA_0A_song_0A_pattern_05_voice_2, DATA_0A_song_0A_pattern_05_voice_3, DATA_0A_song_0A_pattern_05_voice_4, DATA_0A_song_0A_pattern_05_voice_5, DATA_0A_song_0A_pattern_05_voice_6, $0000)
DATA_0A_song_0A_pattern_02_voice_0:
	%SeqCall(DATA_0A_song_0A_sub_00, $01)
	%SeqEnd()
DATA_0A_song_0A_pattern_02_voice_1:
	%SeqInstrument($06)
	%SeqPan($07)
	%SeqVolume($B4)
	%SeqVibratoOff()
	%SeqCall(DATA_0A_song_0A_sub_01, $01)
	db $C9
	db $0C,$6D,$AB
	db $0C,$1B,$AB
	db $0C,$6F,$AD
	db $0C,$1B,$AB
	db $0C,$5D,$A8
	db $0B,$3B,$A4
	db $01,$7B,$A5
	db $02,$6D,$C8
	db $22,$A6
	db $0C,$6B,$A1
	db $04,$C9
	db $06,$69,$A1
	db $02,$C9
	db $06,$A1
	db $02,$C9
	db $06,$A1
	db $02,$C9
	db $06,$A1
	db $0A,$C9
DATA_0A_song_0A_pattern_02_voice_2:
	%SeqCall(DATA_0A_song_0A_sub_02, $02)
DATA_0A_song_0A_pattern_02_voice_3:
	%SeqInstrument($13)
	%SeqPan($09)
	%SeqVolume($F0)
	%SeqVibratoOff()
	%SeqCall(DATA_0A_song_0A_sub_03, $02)
DATA_0A_song_0A_pattern_02_voice_4:
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($F0)
	%SeqVibratoOff()
	%SeqCall(DATA_0A_song_0A_sub_04, $02)
DATA_0A_song_0A_pattern_02_voice_5:
	%SeqCall(DATA_0A_song_0A_sub_05, $02)
DATA_0A_song_0A_pattern_02_voice_6:
	%SeqInstrument($06)
	%SeqPan($0B)
	%SeqVolume($C8)
	%SeqCall(DATA_0A_song_0A_sub_06, $01)
	db $14,$C9
	db $04,$6D,$A7
	db $0C,$6B,$A8
	db $0C,$2D,$A8
	db $0C,$6D,$A8
	db $24,$C9,$A1
	db $0C,$6B,$9D
	db $06,$9D
	db $02,$C9
	db $06,$9D
	db $02,$C9
	db $06,$9D
	db $02,$C9
	db $06,$9D
	db $02,$C9
	db $06,$9D
	db $0A,$C9
DATA_0A_song_0A_pattern_02_voice_7:
	%SeqInstrument($06)
	%SeqPan($0C)
	%SeqVolume($DC)
	%SeqCall(DATA_0A_song_0A_sub_07, $01)
	db $C9
	db $0C,$6D,$AB
	db $0C,$1B,$AB
	db $0C,$6F,$AD
	db $0C,$1B,$AB
	db $0C,$5D,$A8
	db $0B,$3B,$A4
	db $01,$7B,$A5
	db $02,$6D,$C8
	db $22,$A6
	db $0C,$6B,$A1
	db $04,$C9
	db $06,$69,$A1
	db $02,$C9
	db $06,$A1
	db $02,$C9
	db $06,$A1
	db $02,$C9
	db $06,$A1
	db $0E,$C9
DATA_0A_song_0A_pattern_01_voice_0:
	%SeqMasterVolume($C8)
	%SeqInstrument($02)
	%SeqPan($0E)
	%SeqVolume($FA)
	%SeqCall(DATA_0A_song_0A_sub_00, $01)
	%SeqEnd()
DATA_0A_song_0A_pattern_01_voice_1:
	%SeqInstrument($13)
	%SeqPan($07)
	%SeqVolume($F0)
	%SeqCall(DATA_0A_song_0A_sub_08, $02)
DATA_0A_song_0A_pattern_01_voice_2:
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqVolume($DC)
	%SeqCall(DATA_0A_song_0A_sub_02, $02)
DATA_0A_song_0A_pattern_01_voice_3:
	%SeqInstrument($13)
	%SeqPan($09)
	%SeqVolume($F0)
	%SeqCall(DATA_0A_song_0A_sub_03, $02)
DATA_0A_song_0A_pattern_01_voice_4:
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($F0)
	%SeqCall(DATA_0A_song_0A_sub_04, $02)
DATA_0A_song_0A_pattern_01_voice_5:
	%SeqInstrument($18)
	%SeqPan($04)
	%SeqVolume($96)
	%SeqCall(DATA_0A_song_0A_sub_05, $02)
DATA_0A_song_0A_pattern_03_voice_0:
	%SeqCall(DATA_0A_song_0A_sub_00, $01)
	%SeqEnd()
DATA_0A_song_0A_pattern_03_voice_1:
	%SeqCall(DATA_0A_song_0A_sub_01, $01)
	db $C9
	db $0C,$6D,$A8
	db $0C,$1B,$A8
	db $0C,$6F,$A6
	db $0C,$1B,$A4
	db $0C,$5D,$A3
	db $0C,$3B,$A4
	db $30,$68,$C8
	db $2C,$C9
DATA_0A_song_0A_pattern_03_voice_2:
	%SeqCall(DATA_0A_song_0A_sub_02, $01)
	db $0C,$3A,$8C,$8C
	db $0C,$5A,$8F
	db $0C,$39,$90
	db $0C,$3A,$91,$91
	db $0C,$5A,$94
	db $0C,$2A,$95
	db $0C,$3A,$8C,$8C
	db $0C,$5A,$8F
	db $0C,$39,$90
	db $0C,$3A,$93,$93
	db $0C,$5A,$8F
	db $0C,$2A,$90
DATA_0A_song_0A_pattern_03_voice_3:
	%SeqCall(DATA_0A_song_0A_sub_03, $01)
	db $0C,$C9
	db $06,$3B,$A4,$A4
	db $0C,$A4
	db $0C,$2A,$9F
	db $0C,$29,$A1
	db $24,$4B,$A4
	db $0C,$C9
	db $06,$3B,$A4,$A4
	db $0C,$A4
	db $0C,$2A,$9F
	db $0C,$29,$A2
	db $24,$4B,$A4
DATA_0A_song_0A_pattern_03_voice_4:
	%SeqCall(DATA_0A_song_0A_sub_04, $01)
	db $0C,$C9
	db $06,$1A,$9C,$9C
	db $0C,$9C,$9C,$9D
	db $24,$9D
	db $0C,$C9
	db $06,$9C,$9C
	db $0C,$9C,$9C,$9C
	db $24,$4A,$9C
DATA_0A_song_0A_pattern_03_voice_5:
	%SeqCall(DATA_0A_song_0A_sub_05, $02)
DATA_0A_song_0A_pattern_03_voice_6:
	%SeqCall(DATA_0A_song_0A_sub_06, $01)
	db $18,$C9
	db $0C,$6D,$A4
	db $0C,$6B,$A4
	db $0C,$2D,$A3
	db $0C,$6D,$A1,$9D,$9C
	db $24,$C8
	db $02,$79,$A3,$A1,$9F,$9D,$9C,$9A,$98
	db $2E,$C9
DATA_0A_song_0A_pattern_03_voice_7:
	%SeqCall(DATA_0A_song_0A_sub_07, $01)
	db $C9
	db $0C,$6D,$A8
	db $0C,$1B,$A8
	db $0C,$6F,$A6
	db $0C,$1B,$A4
	db $0C,$5D,$A3
	db $0C,$3B,$A4
	db $30,$68,$C8,$C9
DATA_0A_song_0A_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($1F)
	%SeqMasterVolume($C8)
	%SeqInstrument($06)
	%SeqPan($0A)
	%SeqVolume($F0)
	db $20,$7D,$AF
	db $1E,$AE
	db $1C,$AD
	db $18,$AC
	db $14,$AB
	db $10,$AA
	db $24,$A9
	db $60,$C8
	db $30,$38,$C8
	%SeqEnd()
DATA_0A_song_0A_pattern_00_voice_1:
	%SeqInstrument($02)
	%SeqPan($0E)
	%SeqVolume($FA)
	db $5A,$C9
	db $60,$C9
	db $06,$5E,$A1
	db $06,$23,$AF
	db $06,$7A,$97
	db $06,$3D,$A1
	db $06,$07,$AF
	db $06,$7F,$97
	db $06,$23,$A1
	db $06,$3A,$AF
	db $06,$7F,$97
	db $06,$3D,$A1
	db $06,$3A,$AF
	db $06,$77,$97,$AF,$AF
	db $0C,$C9
	db $30,$C9
DATA_0A_song_0A_pattern_00_voice_2:
	%SeqInstrument($06)
	%SeqPan($08)
	%SeqVolume($B4)
	db $04,$C9
	db $20,$7D,$AF
	db $1E,$AE
	db $1C,$AD
	db $18,$AC
	db $14,$AB
	db $10,$AA
	db $24,$A9
	db $60,$C8
	db $2A,$38,$C8
	db $02,$C9
DATA_0A_song_0A_pattern_00_voice_3:
	%SeqInstrument($06)
	%SeqPan($06)
	%SeqVolume($F0)
	db $20,$7D,$9E
	db $1E,$9D
	db $1C,$9C
	db $18,$9B
	db $14,$9A
	db $10,$99
	db $24,$98
	db $60,$C8
	db $30,$38,$C8
DATA_0A_song_0A_pattern_00_voice_4:
	%SeqInstrument($06)
	%SeqPan($0C)
	%SeqVolume($F0)
	db $20,$7D,$A9
	db $1E,$A8
	db $1C,$A7
	db $18,$A6
	db $14,$A5
	db $10,$A4
	db $24,$A3
	db $60,$C8
	db $30,$38,$C8
DATA_0A_song_0A_pattern_00_voice_5:
	%SeqInstrument($06)
	%SeqPan($08)
	%SeqVolume($F0)
	db $20,$7D,$A4
	db $1E,$A3
	db $1C,$A2
	db $18,$A1
	db $14,$A0
	db $10,$9F
	db $24,$9E
	db $60,$C8
	db $30,$38,$C8
DATA_0A_song_0A_pattern_04_voice_0:
	%SeqCall(DATA_0A_song_0A_sub_00, $01)
	%SeqEnd()
DATA_0A_song_0A_pattern_04_voice_1:
	%SeqInstrument($0A)
	%SeqPan($0C)
	%SeqVolume($F0)
	%SeqFineTune($03)
	%SeqVibrato($16, $1E, $20)
	%SeqCall(DATA_0A_song_0A_sub_09, $01)
	db $27,$C9
	db $04,$79,$A8
	db $06,$7C,$A6
	db $0C,$1C,$A4
	db $0D,$1B,$A3
	db $0B,$A4
	db $0B,$1C,$A6
	db $01,$C9
	db $23,$A8
	db $3C,$6D,$A1
DATA_0A_song_0A_pattern_04_voice_2:
	db $0C,$4A,$95
	db $0C,$39,$95
	db $0C,$4A,$95
	db $0C,$39,$95
	db $0C,$4A,$95
	db $0C,$39,$95
	db $0C,$4A,$95
	db $0C,$39,$95
	db $0C,$4A,$94
	db $0C,$39,$94
	db $0C,$4A,$94
	db $0C,$39,$94
	db $0C,$4A,$94
	db $0C,$39,$94
	db $06,$4A,$94
	db $06,$3A,$A0
	db $0C,$39,$94
	db $0C,$4A,$93
	db $0C,$39,$93
	db $0C,$4A,$93
	db $0C,$39,$93
	db $0C,$4A,$93
	db $0C,$39,$93
	db $0C,$4A,$93
	db $0C,$39,$93
	db $0C,$4A,$92
	db $0C,$39,$92
	db $0C,$4A,$92
	db $0C,$39,$92
	db $0C,$4A,$92
	db $0C,$39,$92
	db $06,$4A,$92
	db $06,$39,$9E
	db $0C,$3A,$92
DATA_0A_song_0A_pattern_04_voice_3:
	%SeqInstrument($0A)
	%SeqPan($08)
	%SeqVolume($F0)
	%SeqVibrato($14, $1C, $1E)
	db $23,$C9
	db $04,$7C,$B0
	db $06,$7B,$AF
	db $0C,$1C,$AD,$AF
	db $0D,$B0
	db $0C,$1B,$B2
	db $02,$7D,$B4
	%SeqCall(DATA_0A_song_0A_sub_0A, $01)
	db $01,$C9
	db $23,$B4
	db $3C,$6D,$AD
DATA_0A_song_0A_pattern_04_voice_4:
	%SeqInstrument($0A)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqFineTune($01)
	%SeqVibrato($14, $18, $1A)
	%SeqCall(DATA_0A_song_0A_sub_0B, $01)
	db $5F,$C9
	db $01,$7A,$AD
	db $23,$0A,$C8
	db $3D,$5A,$A8
DATA_0A_song_0A_pattern_04_voice_5:
	%SeqCall(DATA_0A_song_0A_sub_05, $02)
DATA_0A_song_0A_pattern_04_voice_6:
	%SeqInstrument($0A)
	%SeqPan($0D)
	%SeqVolume($B4)
	%SeqVibrato($16, $1C, $1E)
	db $27,$C9
	db $04,$7C,$B0
	db $06,$7B,$AF
	db $0C,$1C,$AD,$AF
	db $0D,$B0
	db $0C,$1B,$B2
	db $02,$7D,$B4
	%SeqCall(DATA_0A_song_0A_sub_0A, $01)
	db $01,$C9
	db $23,$B4
	db $36,$6D,$AD
	db $02,$C9
DATA_0A_song_0A_pattern_05_voice_0:
	db $05,$32,$A1
	db $0C,$3F,$A1
	db $06,$23,$AF
	db $0C,$0F,$AF
	db $0C,$7B,$97
	db $0C,$3F,$A1
	db $0D,$3A,$A1
	db $0B,$0F,$AF
	db $06,$33,$AF
	db $05,$3A,$A1
	db $02,$74,$AF
	%SeqCall(DATA_0A_song_0A_sub_0C, $01)
	db $05,$1E,$C8
	db $06,$3E,$A1
	db $06,$23,$AF
	db $06,$26,$AF
	db $0C,$0F,$AF
	db $06,$7A,$97,$AF,$AF
	db $06,$3D,$A1
	db $06,$3A,$A1
	db $07,$01,$AF
	db $06,$1F,$AF
	db $05,$AF
	db $06,$22,$AF
	db $07,$3A,$A1
	%SeqEnd()
DATA_0A_song_0A_pattern_05_voice_1:
	%SeqCall(DATA_0A_song_0A_sub_09, $01)
	db $18,$B0
	db $0C,$5D,$AD
	db $18,$5B,$A8
	db $0C,$6F,$A4
	db $0C,$6B,$A3
	db $0C,$5B,$A1,$A3,$A1,$A0
	db $3C,$6D,$9F
DATA_0A_song_0A_pattern_05_voice_2:
	db $0C,$4A,$95
	db $0C,$39,$95
	db $0C,$4A,$95
	db $0C,$39,$95
	db $0C,$4A,$95
	db $0C,$39,$95
	db $0C,$4A,$95
	db $0C,$39,$95
	db $0C,$4A,$94
	db $0C,$39,$94
	db $0C,$4A,$94
	db $0C,$39,$94
	db $0C,$4A,$94
	db $0C,$39,$94
	db $06,$4A,$94
	db $06,$49,$A0
	db $0C,$39,$94
	db $0C,$4A,$93
	db $0C,$39,$93
	db $0C,$4A,$93
	db $0C,$39,$93
	db $0C,$4A,$91
	db $0C,$39,$91
	db $0C,$4A,$91
	db $0C,$39,$91
	db $0C,$5A,$93
	db $0C,$49,$95
	db $0C,$5A,$96
	db $3C,$49,$97
DATA_0A_song_0A_pattern_05_voice_3:
	db $23,$C9
	db $04,$7C,$B0
	db $06,$7B,$AF
	db $0C,$1C,$AD,$AF
	db $0D,$B0
	db $0C,$1B,$B2
	db $02,$7D,$B4
	%SeqCall(DATA_0A_song_0A_sub_0D, $01)
	db $AF,$AD,$AC
	db $3C,$6D,$AB
DATA_0A_song_0A_pattern_05_voice_4:
	%SeqCall(DATA_0A_song_0A_sub_0B, $01)
	db $18,$6F,$B4
	db $0C,$5D,$B4
	db $18,$5B,$B0
	db $0C,$6F,$AD
	db $0C,$6B,$A9
	db $0C,$5B,$A9,$A8,$A9,$AA
	db $3C,$6D,$AB
DATA_0A_song_0A_pattern_05_voice_5:
	%SeqCall(DATA_0A_song_0A_sub_05, $02)
DATA_0A_song_0A_pattern_05_voice_6:
	db $27,$C9
	db $04,$7C,$B0
	db $06,$7B,$AF
	db $0C,$1C,$AD,$AF
	db $0D,$B0
	db $0C,$1B,$B2
	db $02,$7D,$B4
	%SeqCall(DATA_0A_song_0A_sub_0D, $01)
	db $AF,$AD,$AC
	db $38,$6D,$AB
	%SeqEnd()
DATA_0A_song_0A_sub_00:
	db $05,$32,$A1
	db $0C,$3F,$A1
	db $06,$23,$AF
	db $0C,$0F,$AF
	db $0C,$7B,$97
	db $0C,$3F,$A1
	db $0D,$3A,$A1
	db $0B,$0F,$AF
	db $06,$33,$AF
	db $05,$3A,$A1
	db $02,$74,$AF
	db $05,$1E,$C8
	db $06,$3E,$A1
	db $06,$23,$AF
	db $06,$26,$AF
	db $0C,$0F,$AF
	db $0C,$7A,$97
	db $0C,$3D,$A1
	db $06,$3A,$A1
	db $07,$01,$AF
	db $0B,$1F,$AF
	db $06,$22,$AF
	db $07,$3A,$A1
	db $05,$32,$A1
	db $0C,$3F,$A1
	db $06,$23,$AF
	db $0C,$0F,$AF
	db $0C,$7B,$97
	db $0C,$3F,$A1
	db $0D,$3A,$A1
	db $0B,$0F,$AF
	db $06,$33,$AF
	db $05,$3A,$A1
	db $02,$74,$AF
	db $05,$1E,$C8
	db $06,$3E,$A1
	db $06,$23,$AF
	db $06,$26,$AF
	db $0C,$0F,$AF
	db $0C,$7A,$97
	db $0C,$3D,$A1
	db $06,$3A,$A1
	db $07,$01,$AF
	db $0B,$1F,$AF
	db $06,$22,$AF
	db $07,$3A,$A1
	%SeqEnd()
DATA_0A_song_0A_sub_01:
	db $1C,$C9
	db $0C,$6D,$AB
	db $0C,$1B,$AB
	db $0C,$6F,$AD
	db $0C,$1B,$AB
	db $0C,$5B,$A8
	db $0A,$3B,$A4
	db $02,$7B,$A5
	db $02,$6D,$C8
	db $0A,$A6
	db $0C,$1B,$A4
	db $0C,$5D,$A4
	db $0C,$1B,$A1
	db $0C,$3D,$A4
	db $0C,$5F,$A7
	db $18,$C9
	%SeqEnd()
DATA_0A_song_0A_sub_02:
	db $0C,$3A,$8C,$8C
	db $0C,$5A,$8F
	db $0C,$39,$90
	db $0C,$3A,$93,$93
	db $0C,$5A,$8F
	db $0C,$2A,$90
	db $0C,$3A,$91,$91
	db $0C,$5A,$94
	db $0C,$3A,$95,$98,$98
	db $0C,$5A,$94
	db $0C,$2A,$95
	%SeqEnd()
DATA_0A_song_0A_sub_03:
	db $0C,$C9
	db $06,$3B,$A4,$A4
	db $0C,$A4
	db $0C,$2A,$9F
	db $0C,$29,$A2
	db $24,$4B,$A4
	db $0C,$C9
	db $06,$3B,$A9,$A9
	db $0C,$A9
	db $0C,$2A,$A4
	db $0C,$29,$A7
	db $1F,$7A,$A9
	db $05,$C9
	%SeqEnd()
DATA_0A_song_0A_sub_04:
	db $0C,$C9
	db $06,$1A,$9C,$9C
	db $0C,$9C,$9C,$9C
	db $24,$4A,$9C
	db $0C,$C9
	db $06,$1A,$A1,$A1
	db $0C,$A1,$A1
	db $0C,$19,$A1
	db $20,$79,$A1
	db $04,$C9
	%SeqEnd()
DATA_0A_song_0A_sub_05:
	db $06,$3F,$A7
	db $06,$34,$A7,$A7
	db $06,$17,$A7
	db $06,$2F,$A7
	db $06,$14,$A7,$A7
	db $06,$2A,$A7
	db $06,$2E,$A7
	db $06,$13,$A7
	db $06,$15,$A7
	db $06,$2C,$A7
	db $06,$2F,$A7
	db $06,$13,$A7
	db $06,$15,$A7
	db $06,$1D,$A7
	db $06,$1C,$A7
	db $06,$14,$A7
	db $06,$15,$A7
	db $06,$3A,$A7
	db $06,$1F,$A7
	db $06,$15,$A7,$A7
	db $06,$1B,$A7
	db $06,$2E,$A7
	db $06,$15,$A7
	db $06,$14,$A7
	db $06,$2A,$A7
	db $06,$1F,$A7
	db $06,$14,$A7
	db $06,$15,$A7
	db $06,$7C,$A7
	%SeqEnd()
DATA_0A_song_0A_sub_06:
	db $14,$C9
	db $04,$6D,$A7
	db $0C,$6B,$A8
	db $0C,$1D,$A8
	db $0C,$6D,$A8
	db $24,$C9
	db $0C,$A1
	db $24,$C9
	db $0C,$3D,$A1
	db $0C,$5D,$A1
	db $02,$77,$AB,$A9,$A8,$A6,$A4
	db $0E,$C9
	%SeqEnd()
DATA_0A_song_0A_sub_07:
	db $18,$C9
	db $0C,$6D,$AB
	db $0C,$1B,$AB
	db $0C,$6F,$AD
	db $0C,$1B,$AB
	db $0C,$5B,$A8
	db $0A,$3B,$A4
	db $02,$7B,$A5
	db $02,$6D,$C8
	db $0A,$A6
	db $0C,$1B,$A4
	db $0C,$5D,$A4
	db $0C,$1B,$A1
	db $0C,$3D,$A4
	db $0C,$5F,$A7
	db $18,$C9
	%SeqEnd()
DATA_0A_song_0A_sub_08:
	db $0C,$C9
	db $06,$1A,$9F,$9F
	db $0C,$9F
	db $0C,$19,$9F
	db $0C,$1A,$9F
	db $24,$4B,$9F
	db $0C,$C9
	db $06,$19,$A4,$A4
	db $0C,$A4
	db $0C,$17,$A1
	db $0C,$1A,$A4
	db $20,$7A,$A4
	db $04,$C9
	%SeqEnd()
DATA_0A_song_0A_sub_09:
	db $23,$C9
	db $04,$7C,$A4
	db $06,$7B,$A3
	db $0C,$1C,$A1,$A3
	db $0D,$A4
	db $0C,$1B,$A6
	db $02,$7D,$A8
	db $20,$0F,$C8
	db $40,$6F,$A4
	%SeqEnd()
DATA_0A_song_0A_sub_0A:
	db $20,$0F,$C8
	db $40,$6F,$B0
	db $27,$C9
	db $04,$79,$B4
	db $06,$7C,$B2
	db $0C,$1C,$B0
	db $0D,$1B,$AF
	db $0B,$B0
	db $0B,$1C,$B2
	%SeqEnd()
DATA_0A_song_0A_sub_0B:
	db $5E,$C9
	db $02,$7B,$B0
	db $21,$0B,$C8
	db $3F,$4B,$AD
	%SeqEnd()
DATA_0A_song_0A_sub_0C:
	db $05,$1E,$C8
	db $06,$3E,$A1
	db $06,$23,$AF
	db $06,$26,$AF
	db $0C,$0F,$AF
	db $0C,$7A,$97
	db $0C,$3D,$A1
	db $06,$3A,$A1
	db $07,$01,$AF
	db $0B,$1F,$AF
	db $06,$22,$AF
	db $07,$3A,$A1
	db $05,$32,$A1
	db $0C,$3F,$A1
	db $06,$23,$AF
	db $0C,$0F,$AF
	db $0C,$7B,$97
	db $0C,$3F,$A1
	db $0D,$3A,$A1
	db $0B,$0F,$AF
	db $06,$33,$AF
	db $05,$3A,$A1
	db $02,$74,$AF
	%SeqEnd()
DATA_0A_song_0A_sub_0D:
	db $20,$0F,$C8
	db $40,$6F,$B9
	db $18,$BC
	db $0C,$5D,$B9
	db $18,$5B,$B4
	db $0C,$6F,$B0
	db $0C,$6B,$AF
	db $0C,$5B,$AD
	%SeqEnd()
DATA_0A_song_01:	; In Front of the Boss' Room
	dw DATA_0A_song_01_pattern_00
	dw DATA_0A_song_01_pattern_01
	dw DATA_0A_song_01_pattern_02
	%PhraseLoop($00FF, DATA_0A_song_01)
	%PhraseEnd()
DATA_0A_song_01_pattern_00:
	%Pattern(DATA_0A_song_01_pattern_00_voice_0, DATA_0A_song_01_pattern_00_voice_1, DATA_0A_song_01_pattern_00_voice_2, DATA_0A_song_01_pattern_00_voice_3, DATA_0A_song_01_pattern_00_voice_4, $0000, $0000, DATA_0A_song_01_pattern_00_voice_7)
DATA_0A_song_01_pattern_01:
	%Pattern(DATA_0A_song_01_pattern_01_voice_0, DATA_0A_song_01_pattern_01_voice_1, DATA_0A_song_01_pattern_01_voice_2, DATA_0A_song_01_pattern_01_voice_3, DATA_0A_song_01_pattern_01_voice_4, $0000, $0000, DATA_0A_song_01_pattern_01_voice_7)
DATA_0A_song_01_pattern_02:
	%Pattern(DATA_0A_song_01_pattern_02_voice_0, DATA_0A_song_01_pattern_02_voice_1, DATA_0A_song_01_pattern_02_voice_2, DATA_0A_song_01_pattern_02_voice_3, DATA_0A_song_01_pattern_02_voice_4, $0000, $0000, DATA_0A_song_01_pattern_02_voice_7)
DATA_0A_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqTempo($19)
	%SeqMasterVolume($F0)
	%SeqEchoOn($FF, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($3C, $28, $28)
	%SeqInstrument($12)
	%SeqVolume($C8)
	%SeqPan($0E)
	%SeqVibrato($17, $1C, $18)
	%SeqCall(DATA_0A_song_01_sub_00, $01)
	db $8C,$8C
	%SeqEnd()
DATA_0A_song_01_pattern_00_voice_1:
	%SeqInstrument($12)
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $E6)
	%SeqPan($06)
	%SeqVibrato($16, $12, $1C)
	db $60,$7F,$A4,$A7
	%SeqVolumeFade($B4, $A0)
	db $A6,$A5
DATA_0A_song_01_pattern_00_voice_2:
	%SeqInstrument($11)
	%SeqVolume($F0)
	%SeqPan($14)
	%SeqCall(DATA_0A_song_01_sub_01, $04)
DATA_0A_song_01_pattern_00_voice_3:
	%SeqInstrument($11)
	%SeqVolume($F0)
	%SeqPan($00)
	db $0C,$C9
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $18,$70,$8C
	%SeqCall(DATA_0A_song_01_sub_02, $02)
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $0C,$70,$8C
DATA_0A_song_01_pattern_00_voice_4:
	%SeqInstrument($12)
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $E6)
	%SeqPan($0A)
	%SeqVibrato($16, $10, $17)
	db $60,$7F,$9B,$9F
	%SeqVolumeFade($B4, $A0)
	db $9E,$9D
DATA_0A_song_01_pattern_00_voice_7:
	%SeqInstrument($12)
	%SeqVolume($64)
	%SeqVolumeFade($B4, $8C)
	%SeqPan($10)
	%SeqVibrato($16, $16, $14)
	db $06,$C9
	db $60,$7F,$A4,$A7
	%SeqVolumeFade($B4, $64)
	db $A6
	db $5A,$A5
DATA_0A_song_01_pattern_01_voice_0:
	%SeqCall(DATA_0A_song_01_sub_00, $01)
	db $8C,$8C
	%SeqEnd()
DATA_0A_song_01_pattern_01_voice_1:
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $E6)
	db $60,$7F,$A4,$A7
	%SeqVolumeFade($B4, $A0)
	db $A6,$A9
DATA_0A_song_01_pattern_01_voice_2:
	%SeqCall(DATA_0A_song_01_sub_01, $04)
DATA_0A_song_01_pattern_01_voice_3:
	db $0C,$C9
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $18,$70,$8C
	%SeqCall(DATA_0A_song_01_sub_02, $02)
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $0C,$70,$8C
DATA_0A_song_01_pattern_01_voice_4:
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $E6)
	db $60,$7F,$9B,$9F
	%SeqVolumeFade($B4, $A0)
	db $9E,$A3
DATA_0A_song_01_pattern_01_voice_7:
	%SeqVolume($64)
	%SeqVolumeFade($B4, $8C)
	db $06,$C9
	db $60,$7F,$A4,$A7
	%SeqVolumeFade($B4, $64)
	db $A6
	db $5A,$A9
DATA_0A_song_01_pattern_02_voice_0:
	%SeqCall(DATA_0A_song_01_sub_00, $01)
	db $8C,$8C
	%SeqEnd()
DATA_0A_song_01_pattern_02_voice_1:
	%SeqVolumeFade($C8, $E6)
	db $60,$7F,$A7,$AB,$AA,$AD
DATA_0A_song_01_pattern_02_voice_2:
	%SeqCall(DATA_0A_song_01_sub_01, $04)
DATA_0A_song_01_pattern_02_voice_3:
	db $0C,$C9
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $18,$70,$8C
	%SeqCall(DATA_0A_song_01_sub_02, $02)
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $0C,$70,$8C
DATA_0A_song_01_pattern_02_voice_4:
	%SeqVolumeFade($C8, $E6)
	db $60,$7F,$9F,$A3,$A2,$A4
DATA_0A_song_01_pattern_02_voice_7:
	%SeqVolumeFade($C8, $8C)
	db $06,$C9
	db $60,$7F,$A7,$AB,$AA
	db $5A,$AD
	%SeqEnd()
DATA_0A_song_01_sub_00:
	db $60,$7F,$8C,$8C
	%SeqEnd()
DATA_0A_song_01_sub_01:
	db $18,$7F,$8C
	db $18,$77,$8C
	db $18,$73,$8C
	db $18,$71,$8C
	%SeqEnd()
DATA_0A_song_01_sub_02:
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $18,$70,$8C
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_0A_song_01
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($09-1))
	dw DATA_0A_song_09
	dw DATA_0A_song_0A
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
