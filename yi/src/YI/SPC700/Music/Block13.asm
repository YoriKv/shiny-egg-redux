; Music block $13, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

%SPCDataBlockStart(!ARAM_SPC_TblInstruments)
	db $00,$FF,$E0,$B8,$02,$D6
	db $01,$FF,$E0,$B8,$03,$D4
	db $02,$FF,$E0,$B8,$07,$A8
	db $03,$FF,$F6,$B8,$03,$FF
	db $04,$FF,$EC,$B8,$0A,$02
	db $05,$FF,$E0,$B8,$03,$C8
	db $06,$FF,$E0,$B8,$03,$00
	db $07,$FF,$E0,$B8,$05,$40
	db $08,$FF,$E0,$B8,$0A,$12
	db $09,$FF,$E0,$B8,$0A,$4D
	db $0A,$FF,$E0,$B8,$03,$74
	db $0B,$FF,$EB,$B8,$01,$ED
	db $0C,$FF,$E0,$B8,$03,$D0
	db $0D,$FF,$F0,$B8,$02,$08
	db $0E,$8F,$19,$B8,$03,$00
	db $0F,$8F,$E0,$B8,$07,$A8
	db $10,$8D,$E0,$B8,$03,$00
	db $11,$8F,$F1,$B8,$07,$A8
	db $12,$8B,$E0,$B8,$03,$00
	db $13,$FE,$F3,$B8,$04,$FF
	db $14,$FF,$E0,$B8,$02,$7A
	db $15,$FF,$E0,$B8,$05,$5A
	db $16,$FF,$E0,$B8,$02,$3F
	db $17,$FD,$E0,$B8,$07,$A8
	db $18,$FF,$E0,$B8,$07,$A8
	db $19,$FF,$E0,$B8,$03,$B8
	db $1A,$FF,$E0,$B8,$03,$C8
	db $1B,$FF,$E2,$B8,$03,$00
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_TblNoteGateVelocity)
	db $33,$66,$7F,$99,$B2,$CC,$E5,$FC
	db $19,$33,$4C,$66,$72,$7F,$8C,$99
	db $A5,$B2,$BF,$CC,$D8,$E5,$F2,$FC
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_LevelSongData)
DATA_13_song_01:	; Flower Garden
	dw DATA_13_song_01_pattern_00
DATA_13_song_01_loop:
	dw DATA_13_song_01_pattern_01
	dw DATA_13_song_01_pattern_02
	dw DATA_13_song_01_pattern_03
	dw DATA_13_song_01_pattern_04
	dw DATA_13_song_01_pattern_02
	dw DATA_13_song_01_pattern_03
	dw DATA_13_song_01_pattern_04
	dw DATA_13_song_01_pattern_05
	dw DATA_13_song_01_pattern_06
	dw DATA_13_song_01_pattern_07
	%PhraseLoop($00FF, DATA_13_song_01_loop)
	%PhraseEnd()
DATA_13_song_01_pattern_02:
	%Pattern(DATA_13_song_01_pattern_02_voice_0, DATA_13_song_01_pattern_02_voice_1, DATA_13_song_01_pattern_02_voice_2, DATA_13_song_01_pattern_02_voice_3, DATA_13_song_01_pattern_02_voice_4, DATA_13_song_01_pattern_02_voice_5, $0000, DATA_13_song_01_pattern_02_voice_7)
DATA_13_song_01_pattern_01:
	%Pattern(DATA_13_song_01_pattern_01_voice_0, DATA_13_song_01_pattern_01_voice_1, DATA_13_song_01_pattern_01_voice_2, DATA_13_song_01_pattern_01_voice_3, DATA_13_song_01_pattern_01_voice_4, DATA_13_song_01_pattern_01_voice_5, $0000, $0000)
DATA_13_song_01_pattern_00:
	%Pattern(DATA_13_song_01_pattern_00_voice_0, DATA_13_song_01_pattern_00_voice_1, DATA_13_song_01_pattern_00_voice_2, $0000, DATA_13_song_01_pattern_00_voice_4, $0000, $0000, $0000)
DATA_13_song_01_pattern_03:
	%Pattern(DATA_13_song_01_pattern_03_voice_0, DATA_13_song_01_pattern_03_voice_1, DATA_13_song_01_pattern_03_voice_2, DATA_13_song_01_pattern_03_voice_3, DATA_13_song_01_pattern_03_voice_4, DATA_13_song_01_pattern_03_voice_5, $0000, DATA_13_song_01_pattern_03_voice_7)
DATA_13_song_01_pattern_04:
	%Pattern(DATA_13_song_01_pattern_04_voice_0, DATA_13_song_01_pattern_04_voice_1, DATA_13_song_01_pattern_04_voice_2, DATA_13_song_01_pattern_04_voice_3, DATA_13_song_01_pattern_04_voice_4, DATA_13_song_01_pattern_04_voice_5, $0000, DATA_13_song_01_pattern_04_voice_7)
DATA_13_song_01_pattern_05:
	%Pattern(DATA_13_song_01_pattern_05_voice_0, DATA_13_song_01_pattern_05_voice_1, DATA_13_song_01_pattern_05_voice_2, DATA_13_song_01_pattern_05_voice_3, DATA_13_song_01_pattern_05_voice_4, DATA_13_song_01_pattern_05_voice_5, $0000, $0000)
DATA_13_song_01_pattern_06:
	%Pattern(DATA_13_song_01_pattern_06_voice_0, DATA_13_song_01_pattern_06_voice_1, DATA_13_song_01_pattern_06_voice_2, DATA_13_song_01_pattern_06_voice_3, DATA_13_song_01_pattern_06_voice_4, DATA_13_song_01_pattern_06_voice_5, $0000, $0000)
DATA_13_song_01_pattern_07:
	%Pattern(DATA_13_song_01_pattern_07_voice_0, DATA_13_song_01_pattern_07_voice_1, DATA_13_song_01_pattern_07_voice_2, DATA_13_song_01_pattern_07_voice_3, DATA_13_song_01_pattern_07_voice_4, DATA_13_song_01_pattern_07_voice_5, $0000, $0000)
DATA_13_song_01_pattern_02_voice_0:
	db $06,$7A,$B7,$C8
	%SeqPitchSlide($00, $08, $B6)
	db $54,$C8
	%SeqPitchSlide($00, $08, $B7)
	db $0C,$1A,$C8
	db $0B,$7A,$B5
	db $0D,$28,$B4
	db $0C,$2A,$B5
	db $0B,$76,$B3
	%SeqPitchSlide($00, $08, $B4)
	db $0B,$18,$B0
	db $0E,$AD
	db $0C,$7A,$AB
	%SeqCall(DATA_13_song_01_sub_00, $01)
	db $60,$C8
	%SeqEnd()
DATA_13_song_01_pattern_02_voice_1:
	%SeqCall(DATA_13_song_01_sub_01, $01)
	%SeqCall(DATA_13_song_01_sub_02, $01)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $06,$23,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $05,$15,$98
	db $07,$1B,$98
	%SeqInstrument($11)
	db $05,$12,$9A
	%SeqInstrument($18)
	db $0C,$03,$98
	%SeqInstrument($11)
	db $06,$1F,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $06,$12,$9A
DATA_13_song_01_pattern_02_voice_2:
	db $18,$3A,$8C
	db $13,$8C
	db $05,$79,$8C
	db $0A,$19,$95
	db $02,$55,$95
	db $18,$09,$95
	db $0C,$29,$95
	%SeqCall(DATA_13_song_01_sub_03, $02)
DATA_13_song_01_pattern_02_voice_3:
	%SeqCall(DATA_13_song_01_sub_04, $01)
	db $18,$3A,$A8
	db $13,$AB
	db $04,$79,$AB
	db $0E,$19,$A8
	db $23,$09,$A4
DATA_13_song_01_pattern_02_voice_4:
	db $0C,$09,$A4
	db $06,$19,$A4
	db $06,$14,$A4
	db $0D,$09,$A4
	db $06,$19,$A4
	db $05,$14,$A4
	db $0C,$08,$A4
	%SeqInstrument($1A)
	db $0C,$6A,$A4
	%SeqInstrument($19)
	db $0C,$08,$A4
	db $06,$09,$A4
	db $06,$15,$A4
	%SeqCall(DATA_13_song_01_sub_05, $02)
DATA_13_song_01_pattern_02_voice_5:
	%SeqCall(DATA_13_song_01_sub_06, $01)
	db $18,$3A,$A4
	db $13,$A8
	db $04,$79,$A8
	db $0E,$19,$A4
	db $23,$09,$A1
DATA_13_song_01_pattern_02_voice_7:
	%SeqInstrument($1B)
	%SeqPan($0E)
	%SeqVolume($78)
	%SeqVibrato($24, $1A, $1A)
	db $05,$C9
	db $06,$7A,$B7,$C8
	%SeqPitchSlide($00, $08, $B6)
	db $54,$C8
	%SeqPitchSlide($00, $08, $B7)
	db $0C,$1A,$C8
	db $0B,$7A,$B5
	db $0D,$28,$B4
	db $0C,$2A,$B5
	db $0B,$76,$B4
	db $0B,$18,$B0
	db $0E,$AD
	db $0C,$7A,$AB
	%SeqCall(DATA_13_song_01_sub_00, $01)
	db $5B,$C8
DATA_13_song_01_pattern_01_voice_0:
	%SeqInstrument($1B)
	%SeqPan($07)
	%SeqVolume($C8)
	%SeqVibrato($24, $1C, $18)
	db $60,$C9,$C9,$C9
	db $57,$C9
	db $03,$75,$B4
	db $03,$77,$B5
	db $03,$79,$B6
	%SeqEnd()
DATA_13_song_01_pattern_01_voice_1:
	%SeqCall(DATA_13_song_01_sub_01, $01)
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $12,$02,$9A
	db $06,$1F,$9A
	db $0C,$02,$9A
	db $06,$32,$9A
	db $06,$12,$9A,$9A
	%SeqInstrument($18)
	db $0C,$0B,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0B,$02,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$18,$98
	%SeqInstrument($11)
	db $0C,$01,$9A
	%SeqInstrument($18)
	db $06,$18,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $05,$12,$9A
	%SeqInstrument($18)
	db $07,$15,$98
	%SeqInstrument($11)
	db $05,$12,$9A
	%SeqInstrument($18)
	db $07,$19,$98
	%SeqInstrument($11)
	db $0B,$02,$9A
	%SeqInstrument($18)
	db $05,$18,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $05,$11,$9A
	%SeqInstrument($18)
	db $06,$19,$98
	%SeqInstrument($11)
	db $06,$12,$9A
	%SeqInstrument($18)
	db $01,$79,$98
	db $05,$18,$C8
	%SeqInstrument($11)
	db $06,$1F,$9A
	%SeqInstrument($18)
	db $0D,$73,$98
	%SeqInstrument($11)
	db $07,$5F,$9A
	db $05,$11,$9A
	%SeqInstrument($18)
	db $07,$12,$98
	%SeqInstrument($11)
	db $06,$22,$9A
	db $07,$1F,$9A
	db $04,$22,$9A
	db $07,$1A,$9A
	db $05,$23,$9A
	db $06,$15,$9A
	db $05,$1B,$9A
	db $07,$1C,$9A
	db $06,$13,$9A
DATA_13_song_01_pattern_01_voice_2:
	%SeqInstrument($04)
	%SeqPan($09)
	%SeqVolume($C8)
	db $18,$3A,$8C
	db $13,$8C
	db $05,$79,$8C
	db $0A,$19,$95
	db $02,$55,$95
	db $18,$09,$95
	db $0C,$29,$95
	%SeqCall(DATA_13_song_01_sub_03, $01)
	db $01,$C9
	db $17,$3A,$91
	db $14,$3B,$91
	db $04,$79,$91
	db $0A,$29,$93
	db $02,$55,$93
	db $18,$0B,$93
	db $0C,$4A,$93
DATA_13_song_01_pattern_01_voice_3:
	%SeqInstrument($03)
	%SeqPan($0D)
	%SeqVolume($DC)
	%SeqCall(DATA_13_song_01_sub_04, $01)
DATA_13_song_01_pattern_01_voice_4:
	%SeqInstrument($19)
	%SeqPan($02)
	%SeqVolume($FA)
	db $0C,$09,$A4
	db $06,$19,$A4
	db $06,$14,$A4
	db $0D,$09,$A4
	db $06,$19,$A4
	db $05,$14,$A4
	db $0C,$08,$A4
	%SeqInstrument($1A)
	db $0C,$6A,$A4
	%SeqInstrument($19)
	db $0C,$08,$A4
	db $06,$09,$A4
	db $06,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0C,$69,$A4
	%SeqInstrument($19)
	db $0C,$09,$A4
	db $06,$1A,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0D,$6A,$A4
	%SeqInstrument($19)
	db $0C,$0A,$A4
	db $07,$19,$A4
	db $05,$15,$A4
	db $0C,$08,$A4
	db $06,$18,$A4
	db $06,$15,$A4
	db $0D,$08,$A4
	db $06,$18,$A4
	db $05,$16,$A4
	db $0C,$09,$A4
	db $06,$1A,$A4
	db $05,$15,$A4
	db $0D,$09,$A4
	db $06,$19,$A4
	db $05,$16,$A4
	db $01,$79,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0C,$69,$A4
	%SeqInstrument($19)
	db $0C,$09,$A4
	db $06,$1A,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0D,$6A,$A4
	%SeqInstrument($19)
	db $0C,$0A,$A4
	db $07,$19,$A4
	db $05,$15,$A4
DATA_13_song_01_pattern_01_voice_5:
	%SeqInstrument($03)
	%SeqPan($0F)
	%SeqVolume($DC)
	%SeqCall(DATA_13_song_01_sub_06, $01)
DATA_13_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($C8)
	db $60,$C9
	%SeqEnd()
DATA_13_song_01_pattern_00_voice_1:
	%SeqInstrument($11)
	%SeqPan($0A)
	%SeqVolume($FA)
	db $3B,$C9
	db $0D,$0F,$9A
	db $06,$1D,$9A
	db $05,$19,$9A
	%SeqInstrument($18)
	db $0D,$03,$98
DATA_13_song_01_pattern_00_voice_2:
	%SeqInstrument($04)
	%SeqPan($09)
	%SeqVolume($C8)
	db $0C,$5F,$98
	db $0C,$0B,$95
	db $0C,$0D,$94
	db $12,$7F,$93
	db $06,$5D,$93
	db $0C,$0A,$93
	db $06,$0D,$93
	db $05,$9F
	db $0D,$2D,$93
DATA_13_song_01_pattern_00_voice_4:
	%SeqInstrument($19)
	%SeqPan($02)
	%SeqVolume($FA)
	db $0C,$0A,$A4
	db $06,$19,$A4
	db $06,$15,$A4
	db $0C,$0B,$A4
	%SeqInstrument($1A)
	db $19,$7F,$A4
	%SeqInstrument($19)
	db $0B,$07,$A4
	%SeqInstrument($1A)
	db $0C,$5D,$A4
	%SeqInstrument($19)
	db $0C,$27,$A4
DATA_13_song_01_pattern_03_voice_0:
	db $0A,$C9
	db $0C,$79,$B9
	db $0C,$19,$BA
	%SeqPitchSlide($00, $06, $BB)
	db $0D,$18,$B9
	db $0C,$79,$B7
	db $0D,$18,$B5
	db $0C,$19,$B4
	db $0C,$08,$B2
	db $17,$1A,$B3
	%SeqPitchSlide($00, $08, $B4)
	db $0D,$59,$B0
	db $3C,$7A,$AB
	db $22,$3A,$C8
	db $0C,$6A,$B0
	db $0D,$68,$AF
	db $0C,$19,$B0
	db $0D,$B2
	db $0C,$7A,$B3
	%SeqPitchSlide($00, $06, $B4)
	db $18,$5B,$C8
	db $18,$1B,$B7
	db $18,$78,$B0
	db $18,$07,$B4
	%SeqEnd()
DATA_13_song_01_pattern_03_voice_1:
	%SeqCall(DATA_13_song_01_sub_02, $01)
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $06,$23,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $05,$15,$98
	db $07,$1B,$98
	%SeqInstrument($11)
	db $05,$12,$9A
	%SeqInstrument($18)
	db $0C,$03,$98
	%SeqInstrument($11)
	db $06,$1F,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $06,$12,$9A
DATA_13_song_01_pattern_03_voice_2:
	%SeqCall(DATA_13_song_01_sub_03, $01)
	db $01,$C9
	db $17,$3A,$91
	db $14,$3B,$91
	db $04,$79,$91
	db $0A,$29,$93
	db $02,$55,$93
	db $18,$0B,$93
	db $0C,$4A,$93
	db $18,$3A,$90
	db $13,$90
	db $05,$79,$90
	db $0A,$19,$8F
	db $02,$55,$8F
	db $18,$09,$8F
	db $0C,$29,$8F
DATA_13_song_01_pattern_03_voice_3:
	%SeqCall(DATA_13_song_01_sub_07, $01)
	db $18,$3A,$AB
	db $13,$AB
	db $04,$79,$AB
	db $0E,$19,$AB
	db $23,$09,$AB
DATA_13_song_01_pattern_03_voice_4:
	%SeqCall(DATA_13_song_01_sub_05, $02)
DATA_13_song_01_pattern_03_voice_5:
	%SeqCall(DATA_13_song_01_sub_08, $01)
	db $18,$3A,$A6
	db $13,$A6
	db $04,$79,$A6
	db $0E,$19,$A5
	db $23,$09,$A5
DATA_13_song_01_pattern_03_voice_7:
	db $0F,$09,$C8
	db $0C,$79,$B9
	db $0C,$19,$BB
	db $0D,$18,$B9
	db $0C,$79,$B7
	db $0D,$18,$B5
	db $0C,$19,$B4
	db $0C,$08,$B2
	db $17,$1A,$B4
	db $0D,$59,$B0
	db $3C,$7A,$AB
	db $22,$3A,$C8
	db $0C,$6A,$B0
	db $0D,$68,$AF
	db $0C,$19,$B0
	db $0D,$B2
	db $0C,$7A,$B4
	db $18,$C8
	db $18,$1B,$B7
	db $18,$78,$B0
	db $13,$07,$B4
DATA_13_song_01_pattern_04_voice_0:
	db $0D,$7A,$B4
	%SeqPitchSlide($00, $06, $B5)
	db $0C,$18,$B4
	db $0C,$1A,$B5
	db $17,$79,$B2
	db $0C,$38,$B0
	db $0D,$29,$AF
	db $0B,$7A,$AF
	%SeqPitchSlide($00, $06, $B0)
	db $60,$C8
	db $02,$C8
	db $5E,$C9
	%SeqEnd()
DATA_13_song_01_pattern_04_voice_1:
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $12,$02,$9A
	db $06,$1F,$9A
	db $0C,$02,$9A
	db $06,$32,$9A
	db $06,$12,$9A,$9A
	%SeqInstrument($18)
	db $0C,$0B,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0B,$02,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $06,$23,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $05,$15,$98
	db $07,$1B,$98
	%SeqInstrument($11)
	db $05,$12,$9A
	%SeqInstrument($18)
	db $0C,$03,$98
	%SeqInstrument($11)
	db $06,$1F,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $06,$12,$9A
	db $05,$C8
	%SeqInstrument($11)
	db $06,$1F,$9A
	%SeqInstrument($18)
	db $0D,$73,$98
	%SeqInstrument($11)
	db $07,$5F,$9A
	db $05,$11,$9A
	%SeqInstrument($18)
	db $07,$12,$98
	%SeqInstrument($11)
	db $06,$22,$9A
	db $07,$1F,$9A
	db $04,$22,$9A
	db $07,$1A,$9A
	db $05,$23,$9A
	db $06,$15,$9A
	db $05,$1B,$9A
	db $07,$1C,$9A
	db $06,$13,$9A
DATA_13_song_01_pattern_04_voice_2:
	db $01,$C9
	db $17,$3A,$8E
	db $14,$3B,$8E
	db $04,$79,$8E
	db $0A,$29,$93
	db $02,$55,$93
	db $18,$0B,$93
	db $0C,$4A,$93
	db $18,$3A,$90
	db $13,$90
	db $05,$79,$90
	db $0A,$19,$8F
	db $02,$55,$8F
	db $18,$09,$8F
	db $0C,$29,$8F
	db $01,$C9
	db $17,$3A,$8E
	db $14,$3B,$8E
	db $04,$79,$8E
	db $0A,$29,$8D
	db $02,$55,$8D
	db $18,$0B,$8D
	db $0C,$4A,$8D
DATA_13_song_01_pattern_04_voice_3:
	db $01,$C9
	db $17,$2A,$AB
	db $14,$3B,$AB
	db $04,$79,$AB
	db $0C,$2B,$AB
	db $24,$0D,$AB
	db $18,$3A,$AB
	db $13,$AB
	db $04,$79,$AB
	db $0E,$19,$B0
	db $23,$09,$AB
	db $01,$C9
	db $17,$2A,$B0
	db $14,$3B,$B0
	db $04,$79,$B0
	db $0C,$29,$B4
	db $24,$0B,$B2
DATA_13_song_01_pattern_04_voice_4:
	%SeqCall(DATA_13_song_01_sub_09, $01)
DATA_13_song_01_pattern_04_voice_5:
	db $01,$C9
	db $17,$2A,$A4
	db $14,$3B,$A4
	db $04,$79,$A4
	db $0C,$29,$A3
	db $24,$0B,$A3
	db $18,$3A,$A8
	db $13,$A8
	db $04,$79,$A8
	db $0E,$19,$AB
	db $23,$09,$A5
	db $01,$C9
	db $17,$2A,$A9
	db $14,$3B,$A9
	db $04,$79,$AD
	db $0C,$29,$AF
	db $24,$0B,$AF
DATA_13_song_01_pattern_04_voice_7:
	db $12,$78,$B5
	db $0C,$18,$B4
	db $0C,$1A,$B5
	db $17,$79,$B2
	db $0C,$38,$B0
	db $0D,$29,$AF
	db $0B,$7A,$B0
	db $60,$C8
	db $02,$C8
	db $59,$C9
DATA_13_song_01_pattern_05_voice_0:
	%SeqInstrument($0A)
	%SeqPan($09)
	%SeqVolume($C8)
	%SeqVibratoOff()
	%SeqCall(DATA_13_song_01_sub_0A, $01)
	%SeqEnd()
DATA_13_song_01_pattern_05_voice_1:
	%SeqCall(DATA_13_song_01_sub_01, $01)
	%SeqCall(DATA_13_song_01_sub_0B, $01)
DATA_13_song_01_pattern_05_voice_2:
	db $0C,$6C,$8A
	db $0C,$1C,$8A,$C9
	db $0C,$07,$8A,$C9
	db $18,$1B,$8A
	db $0C,$5B,$8A,$C9
	db $0C,$2C,$89,$C9
	db $36,$7B,$89
	db $06,$39,$88
	db $0C,$6C,$88
	db $0C,$1C,$88,$C9
	db $0C,$05,$88,$C9
	db $18,$1B,$88
	db $0C,$5B,$87,$C9
	db $0C,$2C,$87,$C9
	db $18,$7C,$87
	db $06,$77,$98
	db $06,$37,$9A
	db $18,$7C,$9F
DATA_13_song_01_pattern_05_voice_3:
	%SeqInstrument($0A)
	%SeqPan($07)
	%SeqVolume($C8)
	%SeqCall(DATA_13_song_01_sub_0C, $01)
	db $C9
	db $0C,$2C,$B0,$C9
	db $3C,$6B,$B0
DATA_13_song_01_pattern_05_voice_4:
	%SeqCall(DATA_13_song_01_sub_0D, $01)
DATA_13_song_01_pattern_05_voice_5:
	%SeqInstrument($0A)
	%SeqPan($0B)
	%SeqVolume($C8)
	%SeqCall(DATA_13_song_01_sub_0E, $02)
DATA_13_song_01_pattern_06_voice_0:
	%SeqCall(DATA_13_song_01_sub_0A, $01)
	%SeqEnd()
DATA_13_song_01_pattern_06_voice_1:
	%SeqCall(DATA_13_song_01_sub_01, $01)
	%SeqCall(DATA_13_song_01_sub_0B, $01)
DATA_13_song_01_pattern_06_voice_2:
	%SeqCall(DATA_13_song_01_sub_0F, $01)
	db $C9
	db $0C,$2C,$87,$C9
	db $18,$7C,$87
	db $06,$93
	db $06,$2C,$9F
	db $06,$7C,$94
	db $06,$2C,$A0
	db $06,$7C,$95
	db $06,$2C,$A1
DATA_13_song_01_pattern_06_voice_3:
	%SeqCall(DATA_13_song_01_sub_0C, $01)
	db $C9
	db $0C,$2C,$B0,$C9
	db $3C,$6B,$B0
DATA_13_song_01_pattern_06_voice_4:
	%SeqCall(DATA_13_song_01_sub_0D, $01)
DATA_13_song_01_pattern_06_voice_5:
	%SeqCall(DATA_13_song_01_sub_0E, $02)
DATA_13_song_01_pattern_07_voice_0:
	%SeqCall(DATA_13_song_01_sub_0A, $01)
	%SeqEnd()
DATA_13_song_01_pattern_07_voice_1:
	%SeqCall(DATA_13_song_01_sub_01, $01)
	%SeqCall(DATA_13_song_01_sub_0B, $01)
DATA_13_song_01_pattern_07_voice_2:
	%SeqCall(DATA_13_song_01_sub_0F, $01)
	db $C9
	db $0C,$2C,$87,$C9
	db $18,$7C,$87
	db $06,$87
	db $06,$2C,$93
	db $06,$7C,$88
	db $06,$2C,$94
	db $06,$7C,$89
	db $06,$2C,$95
DATA_13_song_01_pattern_07_voice_3:
	%SeqCall(DATA_13_song_01_sub_0C, $01)
	db $C9
	db $0C,$2C,$B0,$C9
	db $18,$6B,$B0
	db $24,$AF
DATA_13_song_01_pattern_07_voice_4:
	%SeqCall(DATA_13_song_01_sub_0D, $01)
DATA_13_song_01_pattern_07_voice_5:
	%SeqCall(DATA_13_song_01_sub_0E, $02)
	%SeqEnd()
DATA_13_song_01_sub_00:
	db $60,$C8
	db $26,$09,$C8
	db $0B,$49,$B0
	db $0A,$6A,$AF
	db $0B,$18,$B2
	db $0D,$1A,$B9
	db $0D,$7A,$B7
	%SeqEnd()
DATA_13_song_01_sub_01:
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $06,$23,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $05,$15,$98
	db $07,$1B,$98
	%SeqInstrument($11)
	db $05,$12,$9A
	%SeqInstrument($18)
	db $0C,$03,$98
	%SeqInstrument($11)
	db $06,$1F,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $06,$12,$9A
	%SeqEnd()
DATA_13_song_01_sub_02:
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $12,$02,$9A
	db $06,$1F,$9A
	db $0C,$02,$9A
	db $06,$32,$9A
	db $06,$12,$9A,$9A
	%SeqInstrument($18)
	db $0C,$0B,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0B,$02,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $06,$23,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $05,$15,$98
	db $07,$1B,$98
	%SeqInstrument($11)
	db $05,$12,$9A
	%SeqInstrument($18)
	db $0C,$03,$98
	%SeqInstrument($11)
	db $06,$1F,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $12,$02,$9A
	db $06,$1F,$9A
	db $0C,$02,$9A
	db $06,$32,$9A
	db $06,$12,$9A,$9A
	%SeqInstrument($18)
	db $0C,$0B,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $0B,$02,$9A
	db $06,$12,$9A
	%SeqEnd()
DATA_13_song_01_sub_03:
	db $01,$C9
	db $17,$3A,$91
	db $14,$3B,$91
	db $04,$79,$91
	db $0A,$29,$93
	db $02,$55,$93
	db $18,$0B,$93
	db $0C,$4A,$93
	db $18,$3A,$8C
	db $13,$8C
	db $05,$79,$8C
	db $0A,$19,$95
	db $02,$55,$95
	db $18,$09,$95
	db $0C,$29,$95
	%SeqEnd()
DATA_13_song_01_sub_04:
	db $18,$3A,$A8
	db $13,$AB
	db $04,$79,$AB
	db $0E,$19,$A8
	db $23,$09,$A4
	db $01,$C9
	db $17,$2A,$A1
	db $14,$3B,$A4
	db $04,$79,$A1
	db $0C,$2B,$A6
	db $24,$0D,$A8
	db $18,$3A,$A8
	db $13,$AB
	db $04,$79,$AB
	db $0E,$19,$A8
	db $23,$09,$A4
	db $01,$C9
	db $17,$2A,$A1
	db $14,$3B,$A4
	db $04,$79,$A1
	db $0C,$29,$A8
	db $24,$0B,$A6
	%SeqEnd()
DATA_13_song_01_sub_05:
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0C,$69,$A4
	%SeqInstrument($19)
	db $0C,$09,$A4
	db $06,$1A,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0D,$6A,$A4
	%SeqInstrument($19)
	db $0C,$0A,$A4
	db $07,$19,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	db $06,$19,$A4
	db $06,$14,$A4
	db $0D,$09,$A4
	db $06,$19,$A4
	db $05,$14,$A4
	db $0C,$08,$A4
	%SeqInstrument($1A)
	db $0C,$6A,$A4
	%SeqInstrument($19)
	db $0C,$08,$A4
	db $06,$09,$A4
	db $06,$15,$A4
	%SeqEnd()
DATA_13_song_01_sub_06:
	db $18,$3A,$A4
	db $13,$A8
	db $04,$79,$A8
	db $0E,$19,$A4
	db $23,$09,$A1
	db $01,$C9
	db $17,$2A,$9D
	db $14,$3B,$A1
	db $04,$79,$9D
	db $0C,$29,$A3
	db $24,$0B,$A4
	db $18,$3A,$A4
	db $13,$A8
	db $04,$79,$A8
	db $0E,$19,$A4
	db $23,$09,$A1
	db $01,$C9
	db $17,$2A,$9D
	db $14,$3B,$A1
	db $04,$79,$9D
	db $0C,$29,$A4
	db $24,$0B,$A3
	%SeqEnd()
DATA_13_song_01_sub_07:
	db $01,$C9
	db $17,$2A,$A1
	db $14,$3B,$A4
	db $04,$79,$A1
	db $0C,$2B,$A6
	db $24,$0D,$A8
	db $18,$3A,$A8
	db $13,$AB
	db $04,$79,$AB
	db $0E,$19,$A8
	db $23,$09,$A4
	db $01,$C9
	db $17,$2A,$A1
	db $14,$3B,$A4
	db $04,$79,$A1
	db $0C,$29,$A8
	db $24,$0B,$A6
	%SeqEnd()
DATA_13_song_01_sub_08:
	db $01,$C9
	db $17,$2A,$9D
	db $14,$3B,$A1
	db $04,$79,$9D
	db $0C,$29,$A3
	db $24,$0B,$A4
	db $18,$3A,$A4
	db $13,$A8
	db $04,$79,$A8
	db $0E,$19,$A4
	db $23,$09,$A1
	db $01,$C9
	db $17,$2A,$9D
	db $14,$3B,$A1
	db $04,$79,$9D
	db $0C,$29,$A4
	db $24,$0B,$A3
	%SeqEnd()
DATA_13_song_01_sub_09:
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0C,$69,$A4
	%SeqInstrument($19)
	db $0C,$09,$A4
	db $06,$1A,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0D,$6A,$A4
	%SeqInstrument($19)
	db $0C,$0A,$A4
	db $07,$19,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	db $06,$19,$A4
	db $06,$14,$A4
	db $0D,$09,$A4
	db $06,$19,$A4
	db $05,$14,$A4
	db $0C,$08,$A4
	%SeqInstrument($1A)
	db $0C,$6A,$A4
	%SeqInstrument($19)
	db $0C,$08,$A4
	db $06,$09,$A4
	db $06,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0C,$69,$A4
	%SeqInstrument($19)
	db $0C,$09,$A4
	db $06,$1A,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0D,$6A,$A4
	%SeqInstrument($19)
	db $0C,$0A,$A4
	db $07,$19,$A4
	db $05,$15,$A4
	%SeqEnd()
DATA_13_song_01_sub_0A:
	db $0C,$6C,$AE
	db $0C,$1C,$AE
	db $24,$C9
	db $18,$1B,$AE
	db $0C,$5B,$AE,$C9
	db $0C,$2C,$AD,$C9
	db $3C,$6B,$AD
	db $0C,$6C,$AC
	db $0C,$1C,$AC
	db $24,$C9
	db $18,$1B,$AC
	db $0C,$5B,$AB,$C9
	db $0C,$2C,$AB,$C9
	db $3C,$6C,$AB
	%SeqEnd()
DATA_13_song_01_sub_0B:
	%SeqInstrument($18)
	db $06,$1A,$98
	%SeqInstrument($11)
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $06,$29,$98
	%SeqInstrument($11)
	db $07,$1F,$9A
	db $05,$32,$9A
	%SeqInstrument($18)
	db $07,$0A,$98
	%SeqInstrument($11)
	db $04,$22,$9A
	db $0C,$0F,$9A
	db $0D,$9A
	db $06,$1F,$9A
	db $05,$1B,$9A
	%SeqInstrument($18)
	db $0D,$03,$98
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $0C,$02,$9A
	%SeqInstrument($18)
	db $06,$23,$98
	%SeqInstrument($11)
	db $07,$1F,$9C
	db $0C,$02,$9C
	%SeqInstrument($18)
	db $05,$15,$98
	db $07,$1B,$98
	%SeqInstrument($11)
	db $05,$12,$9A
	%SeqInstrument($18)
	db $0C,$03,$98
	%SeqInstrument($11)
	db $06,$1F,$9A
	db $06,$12,$9A
	%SeqInstrument($18)
	db $06,$1B,$98
	%SeqInstrument($11)
	db $06,$12,$9A
	db $05,$C8
	%SeqInstrument($11)
	db $06,$1F,$9A
	%SeqInstrument($18)
	db $0D,$73,$98
	%SeqInstrument($11)
	db $07,$5F,$9A
	db $05,$11,$9A
	%SeqInstrument($18)
	db $07,$12,$98
	%SeqInstrument($11)
	db $06,$22,$9A
	db $07,$1F,$9A
	db $04,$22,$9A
	db $07,$1A,$9A
	db $05,$23,$9A
	db $06,$15,$9A
	db $05,$1B,$9A
	db $07,$1C,$9A
	db $06,$13,$9A
	%SeqEnd()
DATA_13_song_01_sub_0C:
	db $0C,$6C,$B0
	db $0C,$1D,$B0
	db $24,$C9
	db $18,$1B,$B0
	db $0C,$5B,$B0,$C9
	db $0C,$2C,$B0,$C9
	db $3C,$6B,$B0
	db $0C,$6C,$B0
	db $0C,$1D,$B0
	db $24,$C9
	db $18,$1B,$B0
	db $0C,$5B,$B0
	%SeqEnd()
DATA_13_song_01_sub_0D:
	%SeqInstrument($19)
	db $0C,$09,$A4
	db $06,$19,$A4
	db $06,$14,$A4
	db $0D,$09,$A4
	db $06,$19,$A4
	db $05,$14,$A4
	db $0C,$08,$A4
	%SeqInstrument($1A)
	db $0C,$6A,$A4
	%SeqInstrument($19)
	db $0C,$08,$A4
	db $06,$09,$A4
	db $06,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0C,$69,$A4
	%SeqInstrument($19)
	db $0C,$09,$A4
	db $06,$1A,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0D,$6A,$A4
	%SeqInstrument($19)
	db $0C,$0A,$A4
	db $07,$19,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	db $06,$19,$A4
	db $06,$14,$A4
	db $0D,$09,$A4
	db $06,$19,$A4
	db $05,$14,$A4
	db $0C,$08,$A4
	%SeqInstrument($1A)
	db $0C,$6A,$A4
	%SeqInstrument($19)
	db $0C,$08,$A4
	db $06,$09,$A4
	db $06,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0C,$69,$A4
	%SeqInstrument($19)
	db $0C,$09,$A4
	db $06,$1A,$A4
	db $05,$15,$A4
	db $0C,$09,$A4
	%SeqInstrument($1A)
	db $0D,$6A,$A4
	%SeqInstrument($19)
	db $0C,$0A,$A4
	db $07,$19,$A4
	db $05,$15,$A4
	%SeqEnd()
DATA_13_song_01_sub_0E:
	db $0C,$6C,$A9
	db $0C,$1C,$A9
	db $24,$C9
	db $18,$1B,$A9
	db $0C,$5B,$A9,$C9
	db $0C,$2C,$A9,$C9
	db $3C,$6B,$A9
	%SeqEnd()
DATA_13_song_01_sub_0F:
	db $0C,$6C,$8A
	db $0C,$3D,$8A
	db $0C,$19,$A2
	db $0C,$1B,$8A
	db $0C,$19,$A2
	db $0C,$3B,$8A
	db $06,$1B,$8A
	db $06,$5B,$A2
	db $0C,$8A,$C9
	db $0C,$2C,$89
	db $0C,$19,$A1
	db $30,$7B,$89
	db $0C,$39,$9F
	%SeqPitchSlide($06, $01, $A1)
	db $0C,$6C,$88
	db $0C,$1D,$88
	db $0C,$19,$A0
	db $0C,$1B,$88
	db $0C,$19,$A0
	db $0C,$1B,$88
	db $06,$88
	db $06,$5B,$A0
	db $0C,$88
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_13_song_01
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
