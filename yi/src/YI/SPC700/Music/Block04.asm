; Music block $04, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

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
	db $17,$FF,$E0,$B8,$01,$18
	db $18,$FF,$E0,$B8,$03,$00
	db $19,$FF,$EB,$B8,$01,$00
	db $1A,$FF,$E0,$B8,$03,$80
	db $1B,$FF,$E0,$B8,$03,$00
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_TblNoteGateVelocity)
	db $33,$66,$7F,$99,$B2,$CC,$E5,$FC
	db $19,$33,$4C,$66,$72,$7F,$8C,$99
	db $A5,$B2,$BF,$CC,$D8,$E5,$F2,$FC
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_LevelSongData)
DATA_04_song_01:	; Athletic
	dw DATA_04_song_01_pattern_00
DATA_04_song_01_loop:
	dw DATA_04_song_01_pattern_01
	dw DATA_04_song_01_pattern_02
	dw DATA_04_song_01_pattern_03
	dw DATA_04_song_01_pattern_04
	dw DATA_04_song_01_pattern_01
	dw DATA_04_song_01_pattern_02
	dw DATA_04_song_01_pattern_03
	dw DATA_04_song_01_pattern_04
	dw DATA_04_song_01_pattern_05
	dw DATA_04_song_01_pattern_06
	dw DATA_04_song_01_pattern_07
	dw DATA_04_song_01_pattern_08
	dw DATA_04_song_01_pattern_03
	dw DATA_04_song_01_pattern_04
	dw DATA_04_song_01_pattern_09
	dw DATA_04_song_01_pattern_0A
	%PhraseLoop($00FF, DATA_04_song_01_loop)
	%PhraseEnd()
DATA_04_song_01_pattern_09:
	%Pattern(DATA_04_song_01_pattern_09_voice_0, DATA_04_song_01_pattern_09_voice_1, $0000, $0000, DATA_04_song_01_pattern_09_voice_4, DATA_04_song_01_pattern_09_voice_5, DATA_04_song_01_pattern_09_voice_6, DATA_04_song_01_pattern_09_voice_7)
DATA_04_song_01_pattern_02:
	%Pattern(DATA_04_song_01_pattern_02_voice_0, DATA_04_song_01_pattern_02_voice_1, DATA_04_song_01_pattern_02_voice_2, DATA_04_song_01_pattern_02_voice_3, DATA_04_song_01_pattern_02_voice_4, DATA_04_song_01_pattern_02_voice_5, DATA_04_song_01_pattern_02_voice_6, DATA_04_song_01_pattern_02_voice_7)
DATA_04_song_01_pattern_0A:
	%Pattern(DATA_04_song_01_pattern_0A_voice_0, DATA_04_song_01_pattern_0A_voice_1, $0000, $0000, DATA_04_song_01_pattern_0A_voice_4, DATA_04_song_01_pattern_0A_voice_5, DATA_04_song_01_pattern_0A_voice_6, DATA_04_song_01_pattern_0A_voice_7)
DATA_04_song_01_pattern_01:
	%Pattern(DATA_04_song_01_pattern_01_voice_0, DATA_04_song_01_pattern_01_voice_1, DATA_04_song_01_pattern_01_voice_2, DATA_04_song_01_pattern_01_voice_3, DATA_04_song_01_pattern_01_voice_4, DATA_04_song_01_pattern_01_voice_5, DATA_04_song_01_pattern_01_voice_6, DATA_04_song_01_pattern_01_voice_7)
DATA_04_song_01_pattern_03:
	%Pattern(DATA_04_song_01_pattern_03_voice_0, DATA_04_song_01_pattern_03_voice_1, DATA_04_song_01_pattern_03_voice_2, DATA_04_song_01_pattern_03_voice_3, DATA_04_song_01_pattern_03_voice_4, DATA_04_song_01_pattern_03_voice_5, DATA_04_song_01_pattern_03_voice_6, DATA_04_song_01_pattern_03_voice_7)
DATA_04_song_01_pattern_04:
	%Pattern(DATA_04_song_01_pattern_04_voice_0, DATA_04_song_01_pattern_04_voice_1, DATA_04_song_01_pattern_04_voice_2, DATA_04_song_01_pattern_04_voice_3, DATA_04_song_01_pattern_04_voice_4, DATA_04_song_01_pattern_04_voice_5, DATA_04_song_01_pattern_04_voice_6, DATA_04_song_01_pattern_04_voice_7)
DATA_04_song_01_pattern_00:
	%Pattern(DATA_04_song_01_pattern_00_voice_0, DATA_04_song_01_pattern_00_voice_1, DATA_04_song_01_pattern_00_voice_2, DATA_04_song_01_pattern_00_voice_3, DATA_04_song_01_pattern_00_voice_4, DATA_04_song_01_pattern_00_voice_5, DATA_04_song_01_pattern_00_voice_6, DATA_04_song_01_pattern_00_voice_7)
DATA_04_song_01_pattern_05:
	%Pattern(DATA_04_song_01_pattern_05_voice_0, DATA_04_song_01_pattern_05_voice_1, $0000, DATA_04_song_01_pattern_05_voice_3, DATA_04_song_01_pattern_05_voice_4, DATA_04_song_01_pattern_05_voice_5, DATA_04_song_01_pattern_05_voice_6, DATA_04_song_01_pattern_05_voice_7)
DATA_04_song_01_pattern_06:
	%Pattern(DATA_04_song_01_pattern_06_voice_0, DATA_04_song_01_pattern_06_voice_1, $0000, DATA_04_song_01_pattern_06_voice_3, DATA_04_song_01_pattern_06_voice_4, DATA_04_song_01_pattern_06_voice_5, DATA_04_song_01_pattern_06_voice_6, DATA_04_song_01_pattern_06_voice_7)
DATA_04_song_01_pattern_07:
	%Pattern(DATA_04_song_01_pattern_07_voice_0, DATA_04_song_01_pattern_07_voice_1, DATA_04_song_01_pattern_07_voice_2, DATA_04_song_01_pattern_07_voice_3, DATA_04_song_01_pattern_07_voice_4, DATA_04_song_01_pattern_07_voice_5, DATA_04_song_01_pattern_07_voice_6, DATA_04_song_01_pattern_07_voice_7)
DATA_04_song_01_pattern_08:
	%Pattern(DATA_04_song_01_pattern_08_voice_0, DATA_04_song_01_pattern_08_voice_1, DATA_04_song_01_pattern_08_voice_2, DATA_04_song_01_pattern_08_voice_3, DATA_04_song_01_pattern_08_voice_4, DATA_04_song_01_pattern_08_voice_5, DATA_04_song_01_pattern_08_voice_6, DATA_04_song_01_pattern_08_voice_7)
DATA_04_song_01_pattern_09_voice_0:
	%SeqInstrument($13)
	%SeqPan($0D)
	%SeqVolume($D2)
	%SeqCall(DATA_04_song_01_sub_00, $01)
	%SeqCall(DATA_04_song_01_sub_01, $01)
	%SeqEnd()
DATA_04_song_01_pattern_09_voice_1:
	%SeqInstrument($13)
	%SeqPan($0A)
	%SeqVolume($FA)
	%SeqCall(DATA_04_song_01_sub_02, $01)
DATA_04_song_01_pattern_09_voice_4:
	%SeqInstrument($19)
	%SeqPan($06)
	%SeqVolume($C8)
	%SeqVibrato($0A, $14, $1E)
	%SeqCall(DATA_04_song_01_sub_03, $01)
DATA_04_song_01_pattern_09_voice_5:
	%SeqInstrument($11)
	%SeqPan($08)
	%SeqVolume($BE)
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_09_voice_6:
	%SeqInstrument($13)
	%SeqPan($0B)
	%SeqVolume($D2)
	%SeqCall(DATA_04_song_01_sub_05, $01)
	%SeqCall(DATA_04_song_01_sub_06, $01)
DATA_04_song_01_pattern_09_voice_7:
	%SeqInstrument($13)
	%SeqPan($0E)
	%SeqVolume($D2)
	%SeqCall(DATA_04_song_01_sub_07, $01)
	%SeqCall(DATA_04_song_01_sub_08, $01)
DATA_04_song_01_pattern_02_voice_0:
	db $16,$7B,$B9
	db $1A,$09,$B7
	db $16,$6A,$B9
	db $19,$0A,$B7
	db $01,$79,$B9
	db $4D,$4A,$C8
	db $13,$0A,$B7
	db $04,$C9
	db $16,$78,$BC
	db $19,$19,$B9
	db $17,$09,$B7
	db $16,$19,$B4
	db $01,$C9
	db $47,$4A,$B2
	db $18,$19,$B0
	%SeqEnd()
DATA_04_song_01_pattern_02_voice_1:
	%SeqCall(DATA_04_song_01_sub_09, $01)
DATA_04_song_01_pattern_02_voice_2:
	%SeqCall(DATA_04_song_01_sub_0A, $01)
	%SeqCall(DATA_04_song_01_sub_0B, $01)
DATA_04_song_01_pattern_02_voice_3:
	db $18,$79,$A6
	db $18,$29,$A6
	db $18,$79,$A6
	db $18,$29,$A6
	db $48,$69,$A6
	db $18,$29,$A6
	db $18,$79,$AD
	db $18,$29,$A8,$A6
	db $18,$39,$A4
	db $48,$69,$A2
	db $18,$29,$A1
DATA_04_song_01_pattern_02_voice_4:
	db $18,$5B,$AB
	db $18,$59,$A6
	db $10,$5B,$AB
	db $08,$57,$A6
	db $10,$59,$AB
	db $08,$57,$AE
	%SeqCall(DATA_04_song_01_sub_0C, $01)
DATA_04_song_01_pattern_02_voice_5:
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_02_voice_6:
	%SeqCall(DATA_04_song_01_sub_0D, $01)
	%SeqCall(DATA_04_song_01_sub_0E, $01)
DATA_04_song_01_pattern_02_voice_7:
	%SeqCall(DATA_04_song_01_sub_0F, $01)
	%SeqCall(DATA_04_song_01_sub_10, $01)
DATA_04_song_01_pattern_0A_voice_0:
	%SeqCall(DATA_04_song_01_sub_0A, $01)
	%SeqCall(DATA_04_song_01_sub_0B, $01)
	%SeqEnd()
DATA_04_song_01_pattern_0A_voice_1:
	%SeqCall(DATA_04_song_01_sub_09, $01)
DATA_04_song_01_pattern_0A_voice_4:
	db $10,$5B,$AB
	db $08,$57,$AA
	db $10,$59,$AB
	db $08,$57,$AD
	db $10,$5B,$AB
	db $08,$57,$A6
	db $10,$59,$AB
	db $08,$57,$AE
	%SeqCall(DATA_04_song_01_sub_0C, $01)
DATA_04_song_01_pattern_0A_voice_5:
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_0A_voice_6:
	%SeqCall(DATA_04_song_01_sub_0F, $01)
	%SeqCall(DATA_04_song_01_sub_10, $01)
DATA_04_song_01_pattern_0A_voice_7:
	%SeqCall(DATA_04_song_01_sub_0D, $01)
	%SeqCall(DATA_04_song_01_sub_0E, $01)
DATA_04_song_01_pattern_01_voice_0:
	%SeqInstrument($1B)
	%SeqPan($0C)
	%SeqVolume($D2)
	%SeqVibrato($12, $10, $3C)
	db $16,$7A,$AC
	db $1A,$19,$AD
	db $1A,$28,$B0
	db $16,$1A,$B2
	db $02,$C9
	db $18,$B5
	db $34,$6A,$B5
	db $12,$19,$B9
	db $03,$69,$B9
	db $17,$6A,$BA
	db $14,$09,$B9
	db $19,$B6
	db $17,$1A,$B2
	db $02,$77,$B0
	db $44,$69,$C8
	db $04,$79,$B8
	db $18,$19,$B9
	%SeqEnd()
DATA_04_song_01_pattern_01_voice_1:
	%SeqCall(DATA_04_song_01_sub_02, $01)
DATA_04_song_01_pattern_01_voice_2:
	%SeqInstrument($13)
	%SeqPan($0D)
	%SeqVolume($D2)
	%SeqCall(DATA_04_song_01_sub_00, $01)
	%SeqCall(DATA_04_song_01_sub_01, $01)
DATA_04_song_01_pattern_01_voice_3:
	%SeqInstrument($0A)
	%SeqPan($07)
	%SeqVolume($B4)
	%SeqVibrato($12, $12, $3C)
	%SeqCall(DATA_04_song_01_sub_11, $01)
	db $18,$77,$AA
	db $18,$09,$A6
	db $18,$17,$A4
	db $18,$39,$A1
	db $48,$79,$9E
	db $18,$27,$A8
DATA_04_song_01_pattern_01_voice_4:
	%SeqCall(DATA_04_song_01_sub_12, $01)
DATA_04_song_01_pattern_01_voice_5:
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_01_voice_6:
	%SeqCall(DATA_04_song_01_sub_05, $01)
	%SeqCall(DATA_04_song_01_sub_06, $01)
DATA_04_song_01_pattern_01_voice_7:
	%SeqCall(DATA_04_song_01_sub_07, $01)
	%SeqCall(DATA_04_song_01_sub_08, $01)
DATA_04_song_01_pattern_03_voice_0:
	db $17,$69,$AC
	db $18,$18,$AD
	db $1A,$79,$B0
	db $17,$19,$B2
	db $01,$C9
	db $17,$1A,$B5
	db $36,$6A,$B5
	db $12,$19,$B9
	db $04,$C9
	db $15,$7A,$BA
	db $17,$19,$B9
	db $1B,$09,$B6
	db $15,$2B,$BE
	db $01,$C9
	db $49,$5A,$B9
	db $16,$1B,$B9
	%SeqEnd()
DATA_04_song_01_pattern_03_voice_1:
	%SeqCall(DATA_04_song_01_sub_02, $01)
DATA_04_song_01_pattern_03_voice_2:
	%SeqCall(DATA_04_song_01_sub_00, $01)
	%SeqCall(DATA_04_song_01_sub_01, $01)
DATA_04_song_01_pattern_03_voice_3:
	%SeqCall(DATA_04_song_01_sub_11, $01)
	db $18,$77,$AA
	db $18,$09,$A6
	db $18,$17,$A4
	db $18,$39,$AD
	db $48,$79,$A6
	db $18,$27,$A8
DATA_04_song_01_pattern_03_voice_4:
	%SeqCall(DATA_04_song_01_sub_12, $01)
DATA_04_song_01_pattern_03_voice_5:
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_03_voice_6:
	%SeqCall(DATA_04_song_01_sub_05, $01)
	%SeqCall(DATA_04_song_01_sub_06, $01)
DATA_04_song_01_pattern_03_voice_7:
	%SeqCall(DATA_04_song_01_sub_07, $01)
	%SeqCall(DATA_04_song_01_sub_08, $01)
DATA_04_song_01_pattern_04_voice_0:
	db $02,$C9
	db $16,$7B,$B9
	db $18,$18,$B2
	db $18,$1A,$B9,$BC
	db $31,$6A,$B9
	db $19,$19,$B0
	db $16,$1A,$B9
	db $03,$C9
	db $5D,$7A,$B5
	db $30,$C8,$C9
	%SeqEnd()
DATA_04_song_01_pattern_04_voice_1:
	db $17,$29,$93
	db $18,$06,$96
	db $19,$19,$8E
	db $18,$06,$96
	%SeqCall(DATA_04_song_01_sub_13, $01)
	db $18,$17,$91
	db $19,$27,$98
	db $15,$49,$8C
	db $1A,$38,$98
DATA_04_song_01_pattern_04_voice_2:
	db $17,$08,$B2
	db $1A,$B2
	db $16,$07,$B2
	db $19,$08,$B2
	db $02,$C9
	db $06,$77,$B0
	db $12,$C9
	db $0D,$17,$B0
	db $21,$08,$B0
	db $0E,$76,$B0
	db $0A,$C9
	%SeqCall(DATA_04_song_01_sub_00, $01)
DATA_04_song_01_pattern_04_voice_3:
	db $02,$C9
	db $16,$7B,$A6
	db $18,$18,$A2
	db $18,$1A,$A6,$A8
	db $31,$6A,$A4
	db $19,$19,$9F
	db $16,$1A,$A2
	db $03,$C9
	db $5D,$7A,$A1
	db $30,$C8,$C9
DATA_04_song_01_pattern_04_voice_4:
	db $10,$5B,$AB
	db $08,$57,$AA
	db $10,$59,$AB
	db $08,$57,$AD
	db $10,$5B,$AB
	db $08,$57,$A6
	db $10,$59,$AB
	db $08,$57,$AE
	db $10,$5B,$A8
	db $08,$57,$A6
	db $10,$59,$A8
	db $08,$57,$A4
	db $10,$5B,$A8
	db $08,$57,$A4
	db $10,$59,$A8
	db $08,$57,$AB
	db $10,$5B,$A9
	db $08,$57,$A6
	db $10,$59,$A9
	db $08,$57,$AB
	db $10,$5B,$AC
	db $08,$57,$AD
	db $10,$59,$A9
	db $08,$57,$A4
	db $10,$5B,$A9
	db $08,$57,$A4
	db $10,$59,$A6
	db $18,$5B,$A9
	db $08,$57,$A4
	db $10,$5B,$A6
	db $08,$57,$A9
DATA_04_song_01_pattern_04_voice_5:
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_04_voice_6:
	db $17,$08,$AE
	db $18,$09,$AE
	db $17,$AE
	db $1A,$08,$AE
	db $02,$C9
	db $17,$07,$AE
	db $0E,$18,$AE
	db $17,$09,$AE
	db $0A,$19,$AE
	db $0E,$79,$AE
	db $0A,$C9
	%SeqCall(DATA_04_song_01_sub_05, $01)
DATA_04_song_01_pattern_04_voice_7:
	db $18,$07,$A9
	db $18,$06,$A9
	db $17,$A9
	db $19,$A9
	db $01,$C9
	db $18,$09,$A8
	db $19,$08,$A8
	db $18,$07,$A8
	db $16,$A8
	%SeqCall(DATA_04_song_01_sub_14, $02)
DATA_04_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($37)
	%SeqMasterVolume($FA)
	%SeqInstrument($0A)
	%SeqPan($07)
	%SeqVolume($B4)
	%SeqVibrato($12, $12, $3C)
	%SeqCall(DATA_04_song_01_sub_15, $02)
	db $10,$5D,$A6
	db $08,$47,$A4
	db $10,$49,$A6
	db $18,$2D,$AD
	db $08,$4B,$A9
	db $18,$3B,$A6
	db $18,$5B,$A4
	db $48,$C9
	%SeqEnd()
DATA_04_song_01_pattern_00_voice_1:
	%SeqInstrument($13)
	%SeqPan($0A)
	%SeqVolume($FA)
	db $16,$28,$91
	db $32,$C9
	db $18,$16,$91
	db $18,$17,$92
	db $30,$C9
	db $18,$38,$92
	db $18,$35,$93
	db $30,$C9
	db $18,$17,$93
	db $16,$28,$8C
	db $17,$17,$8C,$8E
	db $1C,$29,$90
DATA_04_song_01_pattern_00_voice_2:
	%SeqInstrument($1B)
	%SeqPan($0C)
	%SeqVolume($E6)
	db $16,$2A,$AD
	db $32,$C9
	db $18,$1A,$AD
	db $18,$1B,$AD
	db $30,$C9
	db $18,$3A,$AD
	db $18,$39,$AE
	db $30,$C9
	db $18,$1B,$AE,$B0
	db $48,$C9
DATA_04_song_01_pattern_00_voice_3:
	%SeqInstrument($13)
	%SeqPan($0D)
	%SeqVolume($D2)
	%SeqCall(DATA_04_song_01_sub_00, $01)
	%SeqCall(DATA_04_song_01_sub_01, $01)
DATA_04_song_01_pattern_00_voice_4:
	%SeqInstrument($19)
	%SeqPan($0A)
	%SeqVolume($E6)
	%SeqVibrato($0A, $14, $1E)
	%SeqCall(DATA_04_song_01_sub_16, $02)
	db $10,$5D,$B2
	db $08,$47,$B0
	db $10,$49,$B2
	db $18,$2D,$B9
	db $08,$4B,$B5
	db $18,$3B,$B2
	db $18,$5B,$B0
	db $48,$C9
DATA_04_song_01_pattern_00_voice_5:
	%SeqInstrument($11)
	%SeqPan($08)
	%SeqVolume($BE)
	db $18,$7D,$A6
	db $28,$C9
	db $08,$79,$A6
	db $18,$7D,$A6,$A6
	db $28,$C9
	db $08,$77,$A6
	db $10,$7D,$A6
	db $08,$77,$A6
	db $18,$7D,$A6
	db $28,$C9
	db $08,$77,$A6
	db $18,$7D,$A6
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_00_voice_6:
	%SeqInstrument($13)
	%SeqPan($0B)
	%SeqVolume($D2)
	%SeqCall(DATA_04_song_01_sub_05, $01)
	db $19,$07,$AE
	db $18,$AE,$AE
	db $17,$04,$AE
	db $17,$07,$AE
	db $0E,$16,$AE
	db $16,$07,$AE
	db $09,$18,$AE
	db $1C,$38,$AE
DATA_04_song_01_pattern_00_voice_7:
	%SeqInstrument($13)
	%SeqPan($0E)
	%SeqVolume($D2)
	db $18,$06,$A9
	db $19,$A9
	db $18,$A9
	db $17,$05,$A9
	db $18,$06,$AA
	db $0D,$AA
	db $18,$AA
	db $08,$14,$AA
	db $1B,$27,$AA
	db $18,$08,$AB
	db $19,$09,$AB
	db $17,$08,$AB
	db $18,$07,$AB
	db $17,$A8
	db $0E,$A8
	db $17,$08,$A8
	db $08,$17,$A8
	db $1C,$36,$A8
DATA_04_song_01_pattern_05_voice_0:
	%SeqMasterVolume($B4)
	%SeqMasterVolumeFade($78, $DC)
	%SeqCall(DATA_04_song_01_sub_01, $01)
	%SeqMasterVolumeFade($78, $B4)
	%SeqCall(DATA_04_song_01_sub_0A, $01)
	%SeqEnd()
DATA_04_song_01_pattern_05_voice_1:
	%SeqCall(DATA_04_song_01_sub_17, $01)
DATA_04_song_01_pattern_05_voice_3:
	%SeqInstrument($19)
	%SeqPan($0A)
	%SeqVolume($E6)
	%SeqCall(DATA_04_song_01_sub_18, $01)
	db $18,$38,$C8
	db $48,$C9
DATA_04_song_01_pattern_05_voice_4:
	%SeqPan($0E)
	%SeqVolume($AA)
	%SeqCall(DATA_04_song_01_sub_19, $01)
	db $18,$38,$C8
	db $42,$C9
DATA_04_song_01_pattern_05_voice_5:
	%SeqInstrument($11)
	%SeqPan($08)
	%SeqVolume($BE)
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_05_voice_6:
	%SeqCall(DATA_04_song_01_sub_06, $01)
	%SeqCall(DATA_04_song_01_sub_0F, $01)
DATA_04_song_01_pattern_05_voice_7:
	%SeqCall(DATA_04_song_01_sub_08, $01)
	%SeqCall(DATA_04_song_01_sub_0D, $01)
DATA_04_song_01_pattern_06_voice_0:
	%SeqMasterVolumeFade($78, $D2)
	%SeqCall(DATA_04_song_01_sub_0B, $01)
	%SeqMasterVolumeFade($78, $AA)
	%SeqCall(DATA_04_song_01_sub_00, $01)
	%SeqEnd()
DATA_04_song_01_pattern_06_voice_1:
	db $18,$28,$8C
	db $1B,$17,$98
	db $17,$19,$93
	db $16,$17,$98
	%SeqCall(DATA_04_song_01_sub_13, $01)
	db $18,$17,$91
	db $19,$29,$91
	db $15,$4A,$90
	db $1A,$3A,$8F
DATA_04_song_01_pattern_06_voice_3:
	db $0C,$4D,$B0
	db $18,$1B,$AE
	db $0C,$4D,$B0
	db $18,$17,$AE
	db $0C,$4D,$B0
	db $0C,$77,$AE
	%SeqCall(DATA_04_song_01_sub_1A, $01)
	db $18,$18,$C8
	db $48,$C9
DATA_04_song_01_pattern_06_voice_4:
	db $06,$C9
	db $0C,$4D,$B0
	db $18,$1B,$AE
	db $0C,$4D,$B0
	db $18,$17,$AE
	db $0C,$4D,$B0
	db $0C,$77,$AE
	%SeqCall(DATA_04_song_01_sub_1A, $01)
	db $18,$18,$C8
	db $42,$C9
DATA_04_song_01_pattern_06_voice_5:
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_06_voice_6:
	%SeqCall(DATA_04_song_01_sub_10, $01)
	%SeqCall(DATA_04_song_01_sub_05, $01)
DATA_04_song_01_pattern_06_voice_7:
	%SeqCall(DATA_04_song_01_sub_0E, $01)
	%SeqCall(DATA_04_song_01_sub_07, $01)
DATA_04_song_01_pattern_07_voice_0:
	%SeqMasterVolume($B4)
	%SeqMasterVolumeFade($78, $F0)
	%SeqCall(DATA_04_song_01_sub_01, $01)
	%SeqMasterVolumeFade($78, $B4)
	%SeqCall(DATA_04_song_01_sub_0A, $01)
	%SeqEnd()
DATA_04_song_01_pattern_07_voice_1:
	%SeqCall(DATA_04_song_01_sub_17, $01)
DATA_04_song_01_pattern_07_voice_2:
	%SeqInstrument($13)
	%SeqVolume($96)
	%SeqVibratoOff()
	db $18,$C9
	db $10,$59,$A6
	db $08,$57,$A5
	db $10,$5B,$A6
	db $08,$57,$AA
	db $10,$5D,$AD
	db $08,$57,$B0
	db $10,$5B,$B2
	db $08,$57,$B3
	db $10,$5B,$B0
	db $08,$57,$B2
	db $10,$5D,$B9
	db $08,$57,$B6
	db $10,$59,$B3
	db $08,$57,$B2
	db $10,$5B,$B0
	db $08,$57,$B2
	db $10,$59,$B0
	db $08,$5B,$AD
	db $10,$57,$AE
	db $08,$5B,$B0
	db $10,$59,$AD
	db $08,$5D,$AE
	db $18,$C8
	db $10,$59,$AD
	db $08,$57,$AE
	db $10,$59,$AB
	db $08,$57,$AD
	db $10,$59,$A9
	db $08,$57,$AB
DATA_04_song_01_pattern_07_voice_3:
	%SeqCall(DATA_04_song_01_sub_18, $01)
	db $18,$38,$C8
	db $48,$C9
DATA_04_song_01_pattern_07_voice_4:
	%SeqCall(DATA_04_song_01_sub_19, $01)
	db $18,$38,$C8
	db $42,$C9
DATA_04_song_01_pattern_07_voice_5:
	%SeqInstrument($11)
	%SeqPan($08)
	%SeqVolume($BE)
	%SeqCall(DATA_04_song_01_sub_04, $03)
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_07_voice_6:
	%SeqCall(DATA_04_song_01_sub_06, $01)
	%SeqCall(DATA_04_song_01_sub_0F, $01)
DATA_04_song_01_pattern_07_voice_7:
	%SeqCall(DATA_04_song_01_sub_08, $01)
	%SeqCall(DATA_04_song_01_sub_0D, $01)
DATA_04_song_01_pattern_08_voice_0:
	%SeqMasterVolume($FA)
	db $18,$09,$B0
	db $24,$38,$B0
	db $24,$08,$B0
	db $18,$AE
	db $24,$37,$AE
	db $24,$07,$AE
	db $18,$AD
	db $24,$37,$AD
	db $24,$05,$AD
	db $18,$07,$AB
	db $48,$17,$A4
	%SeqEnd()
DATA_04_song_01_pattern_08_voice_1:
	db $18,$28,$98
	db $24,$37,$98
	db $24,$19,$98
	db $18,$08,$96
	db $24,$37,$96
	db $24,$25,$96
	db $18,$28,$95
	db $24,$37,$95
	db $24,$18,$95
	db $18,$17,$93
	db $18,$29,$8C
	db $18,$2B,$8E
	db $18,$2D,$90
DATA_04_song_01_pattern_08_voice_2:
	%SeqInstrument($1B)
	%SeqPan($0C)
	%SeqVolume($D2)
	%SeqVibrato($12, $10, $3C)
	db $18,$39,$BC
	db $24,$38,$BC,$BC
	db $18,$BA
	db $24,$37,$BA,$BA
	db $18,$B9
	db $24,$B9
	db $24,$35,$B9
	db $18,$37,$B7
	db $48,$B0
DATA_04_song_01_pattern_08_voice_3:
	%SeqInstrument($0A)
	%SeqPan($07)
	%SeqVolume($B4)
	%SeqVibrato($12, $12, $3C)
	db $18,$39,$A8
	db $24,$38,$A8,$A8
	db $18,$A6
	db $24,$37,$A6,$A6
	db $18,$A4
	db $24,$A4
	db $24,$35,$A4
	db $18,$37,$A2
	db $48,$9C
DATA_04_song_01_pattern_08_voice_4:
	%SeqInstrument($0A)
	%SeqPan($0E)
	%SeqVolume($D2)
	%SeqVibrato($12, $12, $3C)
	db $18,$39,$B0
	db $24,$38,$B0,$B0
	db $18,$AE
	db $24,$37,$AE,$AE
	db $18,$AD
	db $24,$AD
	db $24,$35,$AD
	db $18,$37,$AB
	db $48,$A4
DATA_04_song_01_pattern_08_voice_5:
	db $18,$77,$A6
	db $08,$7B,$A6
	db $08,$75,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$77,$A6
	db $08,$79,$A6
	db $18,$7D,$A6
	db $18,$7B,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$C9
	db $08,$7B,$A6
	db $10,$A6
	db $08,$77,$A6
	db $18,$7D,$A6
	db $18,$79,$A6
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $10,$7B,$A6
	db $08,$7D,$A6
	db $10,$A6
	db $08,$79,$A6
DATA_04_song_01_pattern_08_voice_6:
	db $18,$39,$B7
	db $24,$38,$B7,$B7
	db $18,$B5
	db $24,$37,$B5,$B5
	db $18,$B4
	db $24,$B4
	db $24,$35,$B4
	db $18,$37,$B2
	db $48,$AE
DATA_04_song_01_pattern_08_voice_7:
	db $18,$09,$A8
	db $24,$08,$A8,$A8
	db $18,$A6
	db $24,$07,$A6,$A6
	db $18,$A4
	db $24,$A4
	db $24,$05,$A4
	db $18,$07,$A2
	db $48,$17,$9C
	%SeqEnd()
DATA_04_song_01_sub_00:
	db $05,$63,$B0
	db $13,$C9
	db $18,$05,$B0
	db $18,$06,$B0
	db $18,$07,$B0,$B0
	db $0D,$17,$B0
	db $18,$09,$B0
	db $08,$13,$B0
	db $1B,$3A,$B0
	%SeqEnd()
DATA_04_song_01_sub_01:
	db $1A,$0A,$B2
	db $18,$07,$B2
	db $18,$04,$B2
	db $16,$02,$B2
	db $17,$04,$B2
	db $0E,$03,$B2
	db $1F,$07,$B2
	db $1C,$3A,$B2
	%SeqEnd()
DATA_04_song_01_sub_02:
	db $16,$28,$91
	db $1A,$17,$98
	db $18,$18,$8C
	db $18,$16,$98
	db $18,$17,$91
	db $19,$27,$98
	db $15,$49,$8C
	db $1A,$38,$98
	db $18,$35,$8E
	db $19,$08,$98
	db $17,$16,$92
	db $18,$17,$98
	db $16,$28,$8E
	db $17,$17,$98,$92
	db $1C,$29,$98
	%SeqEnd()
DATA_04_song_01_sub_03:
	db $10,$5B,$A9
	db $08,$57,$A4
	db $10,$5B,$A9
	db $08,$57,$AB
	db $10,$5B,$AC
	db $08,$57,$AD
	db $10,$5B,$A9
	db $08,$57,$A4
	db $10,$5B,$A9
	db $08,$57,$A4
	db $10,$5B,$A9
	db $20,$AD
	db $10,$A9
	db $08,$57,$A4
	db $10,$5B,$AA
	db $08,$57,$A6
	db $10,$59,$AA
	db $08,$57,$AD
	db $18,$5B,$B0
	db $10,$AD
	db $08,$57,$AA
	db $10,$5B,$B2
	db $08,$57,$AD
	db $10,$59,$AA
	db $08,$57,$A6
	db $10,$5B,$AA
	db $08,$57,$AD
	db $10,$5B,$AA
	db $08,$57,$A6
	%SeqEnd()
DATA_04_song_01_sub_04:
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	db $18,$77,$A6
	db $10,$7D,$A6
	db $08,$79,$A6
	%SeqEnd()
DATA_04_song_01_sub_05:
	db $18,$06,$AD
	db $18,$05,$AD
	db $18,$06,$AD
	db $18,$05,$AD,$AD
	db $0D,$AD
	db $17,$08,$AD
	db $0A,$17,$AD
	db $1A,$36,$AD
	%SeqEnd()
DATA_04_song_01_sub_06:
	db $19,$07,$AD
	db $18,$AD,$AD
	db $17,$04,$AD
	db $17,$07,$AD
	db $0E,$16,$AD
	db $16,$07,$AD
	db $09,$18,$AD
	db $1C,$38,$AD
	%SeqEnd()
DATA_04_song_01_sub_07:
	db $18,$06,$A9
	db $19,$A9
	db $18,$A9
	db $17,$05,$A9
	db $18,$06,$A9
	db $0D,$A9
	db $18,$A9
	db $08,$14,$A9
	db $1B,$27,$A9
	%SeqEnd()
DATA_04_song_01_sub_08:
	db $18,$08,$AA
	db $19,$09,$AA
	db $17,$08,$AA
	db $18,$07,$AA
	db $17,$AA
	db $0E,$AA
	db $17,$08,$AA
	db $08,$17,$AA
	db $1C,$36,$AA
	%SeqEnd()
DATA_04_song_01_sub_09:
	db $17,$29,$93
	db $18,$06,$96
	db $19,$19,$8E
	db $18,$06,$96
	db $19,$18,$93
	db $16,$16,$96
	db $18,$28,$8E
	db $18,$17,$96
	db $01,$78,$8C
	db $18,$07,$C8
	db $1B,$17,$98
	db $17,$19,$93
	db $16,$17,$98
	db $03,$C9
	db $16,$08,$8C
	db $15,$27,$98
	db $16,$25,$93
	db $12,$77,$98
	db $0A,$C9
	%SeqEnd()
DATA_04_song_01_sub_0A:
	db $17,$08,$B2
	db $1A,$B2
	db $16,$07,$B2
	db $19,$08,$B2
	db $01,$C9
	db $18,$06,$B2
	db $0C,$17,$B2
	db $18,$09,$B2
	db $0A,$18,$B2
	db $19,$29,$B2
	%SeqEnd()
DATA_04_song_01_sub_0B:
	db $01,$C9
	db $18,$09,$B0
	db $19,$08,$B0,$B0
	db $15,$07,$B0
	db $02,$C9
	db $06,$77,$B0
	db $12,$C9
	db $0D,$17,$B0
	db $21,$08,$B0
	db $0E,$76,$B0
	db $0A,$C9
	%SeqEnd()
DATA_04_song_01_sub_0C:
	db $10,$5B,$AE
	db $08,$57,$B0
	db $10,$59,$AE
	db $08,$57,$AD
	db $10,$59,$AB
	db $08,$57,$A9
	db $10,$5B,$A8
	db $08,$57,$A6
	db $10,$5B,$A8
	db $08,$57,$A6
	db $10,$59,$A8
	db $08,$57,$A4
	db $10,$5B,$A8
	db $08,$57,$A4
	db $10,$59,$A8
	db $08,$57,$AB
	db $10,$5B,$AE
	db $08,$57,$B0
	db $10,$59,$AE
	db $08,$57,$AD
	db $10,$5B,$AB
	db $08,$57,$A9
	db $10,$59,$A8
	db $08,$57,$A6
	%SeqEnd()
DATA_04_song_01_sub_0D:
	db $18,$07,$A9
	db $18,$06,$A9
	db $17,$A9
	db $19,$A9
	db $19,$08,$A9
	db $0C,$16,$A9
	db $18,$07,$A9
	db $0A,$17,$A9
	db $19,$36,$A9
	%SeqEnd()
DATA_04_song_01_sub_0E:
	db $01,$C9
	db $18,$09,$A8
	db $19,$08,$A8
	db $18,$07,$A8
	db $16,$A8
	db $02,$C9
	db $18,$08,$A8
	db $0D,$17,$A8
	db $18,$08,$A8
	db $09,$16,$A8
	db $11,$77,$A8
	db $07,$C9
	%SeqEnd()
DATA_04_song_01_sub_0F:
	db $17,$08,$AE
	db $18,$09,$AE
	db $17,$AE
	db $1A,$08,$AE
	db $18,$AE
	db $0C,$28,$AE
	db $17,$08,$AE
	db $0B,$19,$AE
	db $1A,$49,$AE
	%SeqEnd()
DATA_04_song_01_sub_10:
	db $01,$C9
	db $18,$09,$AE
	db $18,$08,$AE
	db $19,$AE
	db $16,$AE
	db $02,$C9
	db $17,$07,$AE
	db $0E,$18,$AE
	db $17,$09,$AE
	db $0A,$19,$AE
	db $0E,$79,$AE
	db $0A,$C9
	%SeqEnd()
DATA_04_song_01_sub_11:
	db $18,$79,$9C
	db $18,$27,$9D
	db $18,$37,$A1
	db $18,$39,$A1
	db $18,$2A,$A4
	db $30,$67,$A4
	db $18,$17,$A8
	%SeqEnd()
DATA_04_song_01_sub_12:
	%SeqInstrument($19)
	%SeqPan($05)
	%SeqVolume($BE)
	%SeqVibrato($0A, $14, $1E)
	db $10,$5B,$A9
	db $08,$57,$A4
	db $10,$5B,$A9
	db $08,$57,$AB
	db $10,$5B,$AC
	db $08,$57,$AD
	db $10,$5B,$A9
	db $08,$57,$A4
	db $10,$5B,$A9
	db $08,$57,$A4
	db $10,$5B,$A9
	db $20,$AD
	db $10,$A9
	db $08,$57,$A4
	db $10,$5B,$AA
	db $08,$57,$A6
	db $10,$59,$AA
	db $08,$57,$AD
	db $18,$5B,$B0
	db $10,$AD
	db $08,$57,$AA
	db $10,$5B,$B2
	db $08,$57,$AD
	db $10,$59,$AA
	db $08,$57,$A6
	db $10,$5B,$AA
	db $08,$57,$AD
	db $10,$5B,$AA
	db $08,$57,$A6
	%SeqEnd()
DATA_04_song_01_sub_13:
	db $03,$C9
	db $16,$08,$8C
	db $15,$27,$98
	db $16,$25,$93
	db $12,$77,$98
	db $0A,$C9
	db $16,$28,$91
	db $1A,$17,$98
	db $18,$18,$8C
	db $18,$16,$98
	%SeqEnd()
DATA_04_song_01_sub_14:
	db $18,$06,$A9
	db $19,$A9
	db $18,$A9
	db $17,$05,$A9
	%SeqEnd()
DATA_04_song_01_sub_15:
	db $10,$5D,$A6
	db $08,$57,$A4
	db $10,$3B,$A1
	db $18,$2D,$A6
	db $08,$3B,$A4
	db $18,$37,$A1
	%SeqEnd()
DATA_04_song_01_sub_16:
	db $10,$5D,$B2
	db $08,$57,$B0
	db $10,$3B,$AD
	db $18,$2D,$B2
	db $08,$3B,$B0
	db $18,$37,$AD
	%SeqEnd()
DATA_04_song_01_sub_17:
	db $18,$35,$8E
	db $19,$08,$98
	db $17,$16,$92
	db $18,$17,$98
	db $16,$28,$8E
	db $17,$17,$98,$92
	db $1C,$29,$98
	db $17,$93
	db $18,$06,$96
	db $19,$19,$8E
	db $18,$06,$96
	db $19,$18,$93
	db $16,$19,$91
	db $18,$2A,$90
	db $19,$1A,$8E
	%SeqEnd()
DATA_04_song_01_sub_18:
	db $0C,$4D,$B2
	db $18,$17,$B0
	db $0C,$4D,$B2
	db $18,$17,$B0
	db $0C,$4D,$B2
	db $0C,$7B,$B0
	db $0C,$1D,$C8
	db $0C,$4D,$B2
	db $18,$17,$B0
	db $18,$5D,$B2
	db $18,$17,$AD
	db $0C,$4D,$B0
	db $18,$1B,$AE
	db $0C,$4D,$B0
	db $18,$17,$AE
	db $0C,$5D,$B0
	db $0C,$77,$AE
	%SeqEnd()
DATA_04_song_01_sub_19:
	db $06,$C9
	db $0C,$4D,$B2
	db $18,$17,$B0
	db $0C,$4D,$B2
	db $18,$17,$B0
	db $0C,$4D,$B2
	db $0C,$7B,$B0
	db $0C,$1D,$C8
	db $0C,$4D,$B2
	db $18,$17,$B0
	db $18,$5D,$B2
	db $18,$17,$AD
	db $0C,$4D,$B0
	db $18,$1B,$AE
	db $0C,$4D,$B0
	db $18,$17,$AE
	db $0C,$5D,$B0
	db $0C,$77,$AE
	%SeqEnd()
DATA_04_song_01_sub_1A:
	db $0C,$1D,$C8
	db $0C,$4D,$B0
	db $18,$1D,$AE
	db $18,$4D,$B0
	db $18,$1D,$AE
	db $0C,$4D,$AE
	db $18,$17,$AD
	db $0C,$4D,$AE
	db $18,$17,$AD
	db $0C,$4D,$AE
	db $0C,$77,$AD
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_04_song_01
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
