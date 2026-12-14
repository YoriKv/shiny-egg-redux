; Music block $1F, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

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
DATA_1F_song_09:	; Kamek
	dw DATA_1F_song_09_pattern_00
DATA_1F_song_09_loop:
	dw DATA_1F_song_09_pattern_01
	%PhraseLoop($00FF, DATA_1F_song_09_loop)
	%PhraseEnd()
DATA_1F_song_09_pattern_01:
	%Pattern(DATA_1F_song_09_pattern_01_voice_0, DATA_1F_song_09_pattern_01_voice_1, DATA_1F_song_09_pattern_01_voice_2, DATA_1F_song_09_pattern_01_voice_3, DATA_1F_song_09_pattern_01_voice_4, $0000, $0000, $0000)
DATA_1F_song_09_pattern_00:
	%Pattern(DATA_1F_song_09_pattern_00_voice_0, DATA_1F_song_09_pattern_00_voice_1, DATA_1F_song_09_pattern_00_voice_2, DATA_1F_song_09_pattern_00_voice_3, DATA_1F_song_09_pattern_00_voice_4, $0000, $0000, $0000)
DATA_1F_song_09_pattern_01_voice_0:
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
DATA_1F_song_09_pattern_01_voice_1:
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
DATA_1F_song_09_pattern_01_voice_2:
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
DATA_1F_song_09_pattern_01_voice_3:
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
DATA_1F_song_09_pattern_01_voice_4:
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
DATA_1F_song_09_pattern_00_voice_0:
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
DATA_1F_song_09_pattern_00_voice_1:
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
DATA_1F_song_09_pattern_00_voice_2:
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
DATA_1F_song_09_pattern_00_voice_3:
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
DATA_1F_song_09_pattern_00_voice_4:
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
DATA_1F_song_0A:	; Big Boss
	dw DATA_1F_song_0A_pattern_00
	dw DATA_1F_song_0A_pattern_01
	dw DATA_1F_song_0A_pattern_02
	dw DATA_1F_song_0A_pattern_03
	dw DATA_1F_song_0A_pattern_04
	dw DATA_1F_song_0A_pattern_05
DATA_1F_song_0A_loop:
	dw DATA_1F_song_0A_pattern_06
	dw DATA_1F_song_0A_pattern_07
	dw DATA_1F_song_0A_pattern_08
	dw DATA_1F_song_0A_pattern_09
	dw DATA_1F_song_0A_pattern_0A
	dw DATA_1F_song_0A_pattern_0B
	%PhraseLoop($00FF, DATA_1F_song_0A_loop)
	%PhraseEnd()
DATA_1F_song_0A_pattern_00:
	%Pattern(DATA_1F_song_0A_pattern_00_voice_0, DATA_1F_song_0A_pattern_00_voice_1, DATA_1F_song_0A_pattern_00_voice_2, DATA_1F_song_0A_pattern_00_voice_3, DATA_1F_song_0A_pattern_00_voice_4, DATA_1F_song_0A_pattern_00_voice_5, $0000, $0000)
DATA_1F_song_0A_pattern_01:
	%Pattern(DATA_1F_song_0A_pattern_01_voice_0, $0000, DATA_1F_song_0A_pattern_01_voice_2, $0000, DATA_1F_song_0A_pattern_01_voice_4, DATA_1F_song_0A_pattern_01_voice_5, $0000, $0000)
DATA_1F_song_0A_pattern_02:
	%Pattern(DATA_1F_song_0A_pattern_02_voice_0, DATA_1F_song_0A_pattern_02_voice_1, DATA_1F_song_0A_pattern_02_voice_2, DATA_1F_song_0A_pattern_02_voice_3, DATA_1F_song_0A_pattern_02_voice_4, DATA_1F_song_0A_pattern_02_voice_5, $0000, $0000)
DATA_1F_song_0A_pattern_04:
	%Pattern(DATA_1F_song_0A_pattern_04_voice_0, $0000, DATA_1F_song_0A_pattern_04_voice_2, DATA_1F_song_0A_pattern_04_voice_3, DATA_1F_song_0A_pattern_04_voice_4, DATA_1F_song_0A_pattern_04_voice_5, $0000, $0000)
DATA_1F_song_0A_pattern_03:
	%Pattern(DATA_1F_song_0A_pattern_03_voice_0, DATA_1F_song_0A_pattern_03_voice_1, DATA_1F_song_0A_pattern_03_voice_2, DATA_1F_song_0A_pattern_03_voice_3, DATA_1F_song_0A_pattern_03_voice_4, DATA_1F_song_0A_pattern_03_voice_5, $0000, $0000)
DATA_1F_song_0A_pattern_05:
	%Pattern(DATA_1F_song_0A_pattern_05_voice_0, DATA_1F_song_0A_pattern_05_voice_1, DATA_1F_song_0A_pattern_05_voice_2, DATA_1F_song_0A_pattern_05_voice_3, DATA_1F_song_0A_pattern_05_voice_4, DATA_1F_song_0A_pattern_05_voice_5, DATA_1F_song_0A_pattern_05_voice_6, $0000)
DATA_1F_song_0A_pattern_06:
	%Pattern(DATA_1F_song_0A_pattern_06_voice_0, DATA_1F_song_0A_pattern_06_voice_1, DATA_1F_song_0A_pattern_06_voice_2, DATA_1F_song_0A_pattern_06_voice_3, DATA_1F_song_0A_pattern_06_voice_4, DATA_1F_song_0A_pattern_06_voice_5, DATA_1F_song_0A_pattern_06_voice_6, $0000)
DATA_1F_song_0A_pattern_07:
	%Pattern(DATA_1F_song_0A_pattern_07_voice_0, DATA_1F_song_0A_pattern_07_voice_1, DATA_1F_song_0A_pattern_07_voice_2, DATA_1F_song_0A_pattern_07_voice_3, DATA_1F_song_0A_pattern_07_voice_4, DATA_1F_song_0A_pattern_07_voice_5, DATA_1F_song_0A_pattern_07_voice_6, $0000)
DATA_1F_song_0A_pattern_08:
	%Pattern(DATA_1F_song_0A_pattern_08_voice_0, DATA_1F_song_0A_pattern_08_voice_1, DATA_1F_song_0A_pattern_08_voice_2, DATA_1F_song_0A_pattern_08_voice_3, DATA_1F_song_0A_pattern_08_voice_4, DATA_1F_song_0A_pattern_08_voice_5, DATA_1F_song_0A_pattern_08_voice_6, $0000)
DATA_1F_song_0A_pattern_09:
	%Pattern(DATA_1F_song_0A_pattern_09_voice_0, DATA_1F_song_0A_pattern_09_voice_1, DATA_1F_song_0A_pattern_09_voice_2, DATA_1F_song_0A_pattern_09_voice_3, DATA_1F_song_0A_pattern_09_voice_4, DATA_1F_song_0A_pattern_09_voice_5, DATA_1F_song_0A_pattern_09_voice_6, $0000)
DATA_1F_song_0A_pattern_0A:
	%Pattern(DATA_1F_song_0A_pattern_0A_voice_0, DATA_1F_song_0A_pattern_0A_voice_1, DATA_1F_song_0A_pattern_0A_voice_2, DATA_1F_song_0A_pattern_0A_voice_3, DATA_1F_song_0A_pattern_0A_voice_4, DATA_1F_song_0A_pattern_0A_voice_5, DATA_1F_song_0A_pattern_0A_voice_6, $0000)
DATA_1F_song_0A_pattern_0B:
	%Pattern(DATA_1F_song_0A_pattern_0B_voice_0, DATA_1F_song_0A_pattern_0B_voice_1, DATA_1F_song_0A_pattern_0B_voice_2, DATA_1F_song_0A_pattern_0B_voice_3, DATA_1F_song_0A_pattern_0B_voice_4, DATA_1F_song_0A_pattern_0B_voice_5, DATA_1F_song_0A_pattern_0B_voice_6, $0000)
DATA_1F_song_0A_pattern_00_voice_0:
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
DATA_1F_song_0A_pattern_00_voice_1:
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
DATA_1F_song_0A_pattern_00_voice_2:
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
DATA_1F_song_0A_pattern_00_voice_3:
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
DATA_1F_song_0A_pattern_00_voice_4:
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
DATA_1F_song_0A_pattern_00_voice_5:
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
DATA_1F_song_0A_pattern_01_voice_0:
	%SeqTempo($1D)
	%SeqInstrument($13)
	%SeqVolume($DC)
	%SeqPan($0C)
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqEnd()
DATA_1F_song_0A_pattern_01_voice_2:
	%SeqVolume($FA)
	%SeqPan($0A)
	db $60,$C9
	%SeqInstrument($18)
	db $31,$7F,$98
	%SeqInstrument($11)
	db $01,$9A
	db $28,$9A
	%SeqInstrument($18)
	db $06,$98
DATA_1F_song_0A_pattern_01_voice_4:
	%SeqVolume($DC)
	%SeqPan($04)
	db $48,$C9
	%SeqInstrument($1A)
	db $18,$7F,$A4
	%SeqInstrument($19)
	db $18,$7D,$A4
	db $18,$7F,$A4
	%SeqInstrument($1A)
	db $18,$7D,$A4
	%SeqInstrument($19)
	db $18,$7F,$A4
DATA_1F_song_0A_pattern_01_voice_5:
	%SeqInstrument($13)
	%SeqVolume($DC)
	%SeqPan($08)
	%SeqCall(DATA_1F_song_0A_sub_01, $01)
DATA_1F_song_0A_pattern_02_voice_0:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
	%SeqEnd()
DATA_1F_song_0A_pattern_02_voice_1:
	%SeqInstrument($06)
	%SeqVolume($D2)
	%SeqPan($0D)
	db $24,$C9
	db $3C,$7D,$87
	db $5A,$C8
	db $06,$86
	db $60,$8A
	db $4E,$C8
	db $12,$89
DATA_1F_song_0A_pattern_02_voice_2:
	%SeqVolume($FA)
	%SeqPan($0A)
	%SeqCall(DATA_1F_song_0A_sub_03, $01)
	db $31,$98
	%SeqInstrument($11)
	db $01,$9A
	db $2E,$9A
DATA_1F_song_0A_pattern_02_voice_3:
	%SeqInstrument($04)
	%SeqVolume($FA)
	%SeqPan($07)
	db $24,$C9
	db $3C,$7D,$93
	db $5A,$C8
	db $06,$92
	db $60,$96
	db $4E,$C8
	db $12,$95
DATA_1F_song_0A_pattern_02_voice_4:
	%SeqVolume($DC)
	%SeqPan($04)
	%SeqCall(DATA_1F_song_0A_sub_04, $04)
DATA_1F_song_0A_pattern_02_voice_5:
	%SeqCall(DATA_1F_song_0A_sub_01, $01)
	%SeqCall(DATA_1F_song_0A_sub_05, $02)
DATA_1F_song_0A_pattern_04_voice_0:
	%SeqTempo($1D)
	%SeqInstrument($13)
	%SeqVolume($DC)
	%SeqPan($0C)
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqEnd()
DATA_1F_song_0A_pattern_04_voice_2:
	%SeqInstrument($18)
	%SeqVolume($FA)
	%SeqPan($0A)
	%SeqCall(DATA_1F_song_0A_sub_06, $01)
DATA_1F_song_0A_pattern_04_voice_3:
	%SeqInstrument($04)
	%SeqVolume($FA)
	%SeqPan($09)
	%SeqCall(DATA_1F_song_0A_sub_07, $02)
DATA_1F_song_0A_pattern_04_voice_4:
	%SeqInstrument($19)
	%SeqVolume($DC)
	%SeqPan($04)
	%SeqCall(DATA_1F_song_0A_sub_08, $02)
DATA_1F_song_0A_pattern_04_voice_5:
	%SeqInstrument($13)
	%SeqVolume($DC)
	%SeqPan($08)
	%SeqCall(DATA_1F_song_0A_sub_01, $01)
DATA_1F_song_0A_pattern_03_voice_0:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
	%SeqEnd()
DATA_1F_song_0A_pattern_03_voice_1:
	db $60,$7D,$8E
	db $3C,$8F
	db $24,$8A
	db $60,$C8
	db $48,$89
	db $18,$88
DATA_1F_song_0A_pattern_03_voice_2:
	%SeqVolume($FA)
	%SeqCall(DATA_1F_song_0A_sub_03, $01)
	db $0C,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $11,$9A
	%SeqInstrument($18)
	db $06,$98
	%SeqInstrument($11)
	db $01,$9A
	db $05,$9A
	db $01,$9A
	db $05,$9A
	%SeqInstrument($18)
	db $0C,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $05,$9A
	db $01,$9A
	db $05,$9A
DATA_1F_song_0A_pattern_03_voice_3:
	db $60,$7D,$8E
	db $3C,$8F
	db $24,$8A
	db $60,$C8
	db $48,$89
	db $18,$88
DATA_1F_song_0A_pattern_03_voice_4:
	%SeqCall(DATA_1F_song_0A_sub_09, $04)
DATA_1F_song_0A_pattern_03_voice_5:
	%SeqCall(DATA_1F_song_0A_sub_01, $01)
	%SeqCall(DATA_1F_song_0A_sub_05, $02)
DATA_1F_song_0A_pattern_05_voice_0:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
	%SeqEnd()
DATA_1F_song_0A_pattern_05_voice_1:
	%SeqInstrument($06)
	%SeqPan($0D)
	%SeqVolume($DC)
	%SeqVibrato($28, $1E, $46)
	db $60,$C9
	db $02,$63,$9F
	db $02,$65,$A0
	db $02,$66,$A1
	db $02,$67,$A2
	db $02,$68,$A3
	db $02,$69,$A4
	db $02,$6A,$A6
	db $02,$6B,$A8
	db $02,$6C,$A9
	db $02,$6D,$AB,$AD,$AF,$B0,$B2,$B4,$B5
	db $40,$7D,$B7
	db $24,$C8
	db $06,$B6,$B5
	db $0C,$B2
	db $06,$B1,$B0
	db $0C,$AE
	db $06,$AB,$AA,$A9,$A6,$A5,$A4,$A2
	db $0C,$9F
	db $06,$9F,$9F,$9F
	db $0C,$9F
	db $06,$9F
	db $0C,$9F
	db $06,$9F
DATA_1F_song_0A_pattern_05_voice_2:
	%SeqVolume($FA)
	%SeqPan($0A)
	%SeqCall(DATA_1F_song_0A_sub_06, $01)
	%SeqCall(DATA_1F_song_0A_sub_0A, $02)
DATA_1F_song_0A_pattern_05_voice_3:
	%SeqInstrument($04)
	%SeqVolume($FA)
	%SeqPan($09)
	%SeqCall(DATA_1F_song_0A_sub_07, $04)
DATA_1F_song_0A_pattern_05_voice_4:
	%SeqInstrument($19)
	%SeqVolume($DC)
	%SeqPan($04)
	%SeqCall(DATA_1F_song_0A_sub_08, $04)
DATA_1F_song_0A_pattern_05_voice_5:
	%SeqInstrument($13)
	%SeqVolume($DC)
	%SeqPan($08)
	%SeqCall(DATA_1F_song_0A_sub_01, $01)
	%SeqCall(DATA_1F_song_0A_sub_05, $02)
DATA_1F_song_0A_pattern_05_voice_6:
	%SeqInstrument($06)
	%SeqVolume($DC)
	%SeqPan($09)
	%SeqVibrato($28, $23, $41)
	db $60,$C9
	db $02,$63,$9B
	db $02,$65,$9C
	db $02,$66,$9D
	db $02,$67,$9E
	db $02,$68,$9F
	db $02,$69,$A0
	db $02,$6A,$A2
	db $02,$6B,$A4
	db $02,$6C,$A5
	db $02,$6D,$A7,$A9,$AB,$AC,$AE,$B0,$B1
	db $40,$7D,$B2
	db $24,$C8
	db $06,$B1,$B0
	db $0C,$AD
	db $06,$AC,$AB
	db $0C,$A9
	db $06,$A6,$A5,$A4,$A1,$A0,$9F,$9D
	db $0C,$9A
	db $06,$9A,$9A,$9A
	db $0C,$9A
	db $06,$9A
	db $0C,$9A
	db $06,$9A
DATA_1F_song_0A_pattern_06_voice_0:
	db $06,$6D,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B1
	db $B0,$B3
	%SeqCall(DATA_1F_song_0A_sub_0B, $03)
	%SeqEnd()
DATA_1F_song_0A_pattern_06_voice_1:
	db $06,$7D,$9F,$9F
	db $0C,$9F,$9F
	db $06,$9F,$9F,$9F,$A2
	db $0C,$9E,$9F
	db $06,$9A,$9F,$C8,$9A
	db $0C,$9F
	db $06,$9A,$9F,$9A,$9F,$A2
	db $0C,$9E,$9F
	db $06,$9F,$A2,$9E,$C8,$9F,$9F,$A2,$9F,$A2,$9F,$A2,$9F,$A4,$9F,$A5
	db $9F,$A6,$9F,$A5,$9F,$A4,$9F,$A2,$9F,$9F
	db $0C,$AB
	db $06,$9F,$9F
	db $0C,$AB
	db $06,$A9,$AB,$AE,$B0
DATA_1F_song_0A_pattern_06_voice_2:
	%SeqCall(DATA_1F_song_0A_sub_0C, $01)
	%SeqCall(DATA_1F_song_0A_sub_0A, $02)
DATA_1F_song_0A_pattern_06_voice_3:
	%SeqCall(DATA_1F_song_0A_sub_0D, $04)
DATA_1F_song_0A_pattern_06_voice_4:
	%SeqInstrument($19)
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	%SeqCall(DATA_1F_song_0A_sub_08, $03)
DATA_1F_song_0A_pattern_06_voice_5:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
DATA_1F_song_0A_pattern_06_voice_6:
	db $06,$7D,$9A,$9A
	db $0C,$9A,$9A
	db $06,$9A,$9A,$9A,$9D
	db $0C,$99,$9A
	db $06,$95,$9A,$C8,$95
	db $0C,$9A
	db $06,$95,$9A,$95,$9A,$9D
	db $0C,$99,$9A
	db $06,$9A,$9D,$99,$C8,$9A,$9A,$9D,$9A,$9D,$9A,$9D,$9A,$9F,$9A,$A0
	db $9A,$A1,$9A,$A0,$9A,$9F,$9A,$9D,$9A,$9A
	db $0C,$A6
	db $06,$9A,$9A
	db $0C,$A6
	db $06,$A4,$A6,$A9,$AB
DATA_1F_song_0A_pattern_07_voice_0:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
	%SeqEnd()
DATA_1F_song_0A_pattern_07_voice_1:
	db $06,$7D,$AE,$B0,$B1,$B2,$B0,$B1,$B2,$B5
	db $18,$B7
	db $02,$B5,$B4,$B2,$B0,$AF,$B9
	db $0C,$B7,$C8
	db $02,$B5,$B4,$B2,$B0,$AF
	db $4A,$BA
	db $12,$B9,$B8,$B7
	db $0C,$B6,$B5
	db $06,$B4,$B3,$B2
	db $18,$C8
	db $24,$B3,$AE
DATA_1F_song_0A_pattern_07_voice_2:
	%SeqCall(DATA_1F_song_0A_sub_0C, $01)
	%SeqCall(DATA_1F_song_0A_sub_0A, $02)
DATA_1F_song_0A_pattern_07_voice_3:
	%SeqCall(DATA_1F_song_0A_sub_07, $04)
DATA_1F_song_0A_pattern_07_voice_4:
	%SeqInstrument($19)
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	%SeqCall(DATA_1F_song_0A_sub_08, $03)
DATA_1F_song_0A_pattern_07_voice_5:
	%SeqCall(DATA_1F_song_0A_sub_01, $01)
	%SeqCall(DATA_1F_song_0A_sub_05, $02)
DATA_1F_song_0A_pattern_07_voice_6:
	db $06,$7D,$A9,$AB,$AC,$AD,$AB,$AC,$AD,$B0
	db $18,$B2
	db $02,$B1,$B0,$AE,$AC,$AB,$B5
	db $0C,$B2,$C8
	db $02,$B1,$B0,$AE,$AC,$AB
	db $4A,$B5
	db $12,$B4,$B3,$B2
	db $0C,$B1,$B0
	db $06,$AF,$AE,$AD
	db $18,$C8
	db $24,$AE,$A9
DATA_1F_song_0A_pattern_08_voice_0:
	db $06,$6D,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B1
	db $B0,$B3
	%SeqCall(DATA_1F_song_0A_sub_0B, $03)
	%SeqEnd()
DATA_1F_song_0A_pattern_08_voice_1:
	db $24,$7D,$B2
	db $06,$AD,$9F,$9F,$AE,$9F,$9F,$AE,$9F,$AE,$9F,$9F,$AE,$9F,$AE
	db $0C,$AE
	db $06,$AE
	db $04,$AC,$AB,$AC,$AB,$AC,$AB,$AC,$AB,$AE,$AD,$AE,$AD,$AE
	db $02,$AD,$C8
	db $04,$AE,$AD,$AC,$AB,$AC,$AB,$AC,$AB,$AC,$AB,$AE,$AD,$AE,$AD,$AE
	db $AD,$AE,$AD,$B0,$AF,$B0,$AF,$B0
	db $02,$AF,$C8
	db $04,$B0,$AF,$B2,$B1,$B2,$B1,$B2,$B1,$B2,$B1,$B0,$AF,$B0,$AF,$B0
	db $AF,$B0,$AF,$B2,$B1,$B2,$B1,$B2
	db $02,$B1
DATA_1F_song_0A_pattern_08_voice_2:
	%SeqCall(DATA_1F_song_0A_sub_0C, $01)
	%SeqCall(DATA_1F_song_0A_sub_0A, $02)
DATA_1F_song_0A_pattern_08_voice_3:
	%SeqCall(DATA_1F_song_0A_sub_0D, $04)
DATA_1F_song_0A_pattern_08_voice_4:
	%SeqInstrument($19)
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	%SeqCall(DATA_1F_song_0A_sub_08, $03)
DATA_1F_song_0A_pattern_08_voice_5:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
DATA_1F_song_0A_pattern_08_voice_6:
	db $24,$7D,$AD
	db $06,$A8,$9A,$9A,$A9,$9A,$9A,$A9,$9A,$A9,$9A,$9A,$A9,$9A,$A9
	db $0C,$A9
	db $06,$A9
	db $04,$A7,$A6,$A7,$A6,$A7,$A6,$A7,$A6,$A9,$A8,$A9,$A8,$A9
	db $02,$A8,$C8
	db $04,$A9,$A8,$A7,$A6,$A7,$A6,$A7,$A6,$A7,$A6,$A9,$A8,$A9,$A8,$A9
	db $A8,$A9,$A8,$AB,$AA,$AB,$AA,$AB
	db $02,$AA,$C8
	db $04,$AB,$AA,$AD,$AC,$AD,$AC,$AD,$AC,$AD,$AC,$AB,$AA,$AB,$AA,$AB
	db $AA,$AB,$AA,$AD,$AC,$AD,$AC,$AD
	db $02,$AC
DATA_1F_song_0A_pattern_09_voice_0:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
	%SeqEnd()
DATA_1F_song_0A_pattern_09_voice_1:
	db $60,$7D,$B5
	%SeqVibrato($00, $1E, $46)
	db $B7,$BA,$BE
DATA_1F_song_0A_pattern_09_voice_2:
	%SeqCall(DATA_1F_song_0A_sub_0C, $01)
	%SeqCall(DATA_1F_song_0A_sub_0A, $02)
DATA_1F_song_0A_pattern_09_voice_3:
	%SeqCall(DATA_1F_song_0A_sub_07, $04)
DATA_1F_song_0A_pattern_09_voice_4:
	%SeqInstrument($19)
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	%SeqCall(DATA_1F_song_0A_sub_08, $03)
DATA_1F_song_0A_pattern_09_voice_5:
	%SeqCall(DATA_1F_song_0A_sub_01, $01)
	%SeqCall(DATA_1F_song_0A_sub_05, $02)
DATA_1F_song_0A_pattern_09_voice_6:
	db $60,$7D,$B0
	%SeqVibrato($00, $23, $41)
	db $B2,$B5,$B9
DATA_1F_song_0A_pattern_0A_voice_0:
	db $06,$6D,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B1
	db $B0,$B3
	%SeqCall(DATA_1F_song_0A_sub_0B, $03)
	%SeqEnd()
DATA_1F_song_0A_pattern_0A_voice_1:
	db $06,$7D,$BD,$BC,$BA,$BC,$BA,$B7,$B6,$B5,$B2,$B1,$B0,$AE,$AB,$AE
	db $AB,$A9,$AB,$AE,$B2,$B5,$B1,$B0,$AE,$AB,$A9,$A6,$A9,$AB,$A9,$AB
	db $AE,$AB,$AE,$B0,$AE,$B0,$B2,$B5,$B6
	db $36,$B7
	db $60,$BA
DATA_1F_song_0A_pattern_0A_voice_2:
	%SeqCall(DATA_1F_song_0A_sub_0C, $01)
	%SeqCall(DATA_1F_song_0A_sub_0A, $02)
DATA_1F_song_0A_pattern_0A_voice_3:
	%SeqCall(DATA_1F_song_0A_sub_0D, $04)
DATA_1F_song_0A_pattern_0A_voice_4:
	%SeqInstrument($19)
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	%SeqCall(DATA_1F_song_0A_sub_08, $03)
DATA_1F_song_0A_pattern_0A_voice_5:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
DATA_1F_song_0A_pattern_0A_voice_6:
	db $12,$C9
	db $06,$7D,$BD,$BC,$BA,$BC,$BA,$B7,$B6,$B5,$B2,$B1,$B0,$AE,$AB,$AE
	db $AB,$A9,$AB,$AE,$B2,$B5,$B1,$B0,$AE,$AB,$A9,$A6,$A9,$AB,$A9,$AB
	db $AE,$AB,$AE,$B0,$AE,$B0,$B2,$B5,$B6
	db $24,$B7
	db $60,$B5
DATA_1F_song_0A_pattern_0B_voice_0:
	%SeqCall(DATA_1F_song_0A_sub_00, $01)
	%SeqCall(DATA_1F_song_0A_sub_02, $02)
	%SeqEnd()
DATA_1F_song_0A_pattern_0B_voice_1:
	db $30,$7D,$B7
	%SeqVibrato($00, $19, $3C)
	db $18,$C8
	%SeqVibrato($00, $0F, $32)
	db $C8
	%SeqVibratoOff()
	db $32,$C8
	db $02,$B5,$B4,$B2,$B0,$AF,$AD,$AB,$A9,$A8,$A6
	db $02,$7B,$A4
	db $02,$7A,$A3
	db $02,$79,$A1
	db $02,$78,$9F
	db $02,$77,$9D
	db $02,$76,$9C
	db $02,$75,$9A
	db $02,$74,$98
	db $02,$73,$97
	db $02,$7F,$98,$9A,$9C
	db $02,$7D,$9D,$9F,$A1,$A3,$A4,$A6,$A8,$A9,$AB,$AD
	db $03,$AF,$B0
	db $04,$B2
	db $04,$7B,$B4
	db $04,$79,$B5
	%SeqVibrato($28, $1E, $46)
	db $06,$7D,$B6,$B5
	db $0C,$B2
	db $06,$B1,$B0
	db $0C,$AE
	db $06,$AB,$AA,$A9,$A6,$A5,$A4,$A2
	db $0C,$9F
	db $06,$9F,$9F,$9F
	db $0C,$9F
	db $06,$9F
	db $0C,$9F
	db $06,$9F
DATA_1F_song_0A_pattern_0B_voice_2:
	%SeqCall(DATA_1F_song_0A_sub_0C, $01)
	%SeqCall(DATA_1F_song_0A_sub_0A, $02)
DATA_1F_song_0A_pattern_0B_voice_3:
	%SeqCall(DATA_1F_song_0A_sub_07, $04)
DATA_1F_song_0A_pattern_0B_voice_4:
	%SeqInstrument($19)
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	%SeqCall(DATA_1F_song_0A_sub_08, $03)
DATA_1F_song_0A_pattern_0B_voice_5:
	%SeqCall(DATA_1F_song_0A_sub_01, $01)
	%SeqCall(DATA_1F_song_0A_sub_05, $02)
DATA_1F_song_0A_pattern_0B_voice_6:
	db $30,$7D,$B0
	%SeqVibrato($00, $19, $37)
	db $18,$C8
	%SeqVibrato($00, $0F, $2D)
	db $C8
	%SeqVibratoOff()
	db $32,$C8
	db $02,$B1,$B0,$AE,$AC,$AB,$A9,$A7,$A5,$A4,$A2
	db $02,$7B,$A0
	db $02,$7A,$9F
	db $02,$79,$9D
	db $02,$78,$9B
	db $02,$77,$99
	db $02,$76,$98
	db $02,$75,$96
	db $02,$74,$94
	db $02,$73,$93
	db $02,$7F,$94,$96,$97
	db $02,$7D,$99,$9B,$9D,$9F,$A0,$A2,$A4,$A5,$A7,$A9
	db $03,$AB,$AC
	db $04,$AD
	db $04,$7B,$AE
	db $04,$79,$AF
	%SeqVibrato($28, $23, $41)
	db $06,$7D,$B1,$B0
	db $0C,$AD
	db $06,$AC,$AB
	db $0C,$A9
	db $06,$A6,$A5,$A4,$A1,$A0,$9F,$9D
	db $0C,$9A
	db $06,$9A,$9A,$9A
	db $0C,$9A
	db $06,$9A
	db $0C,$9A
	db $06,$9A
	%SeqEnd()
DATA_1F_song_0A_sub_00:
	db $06,$6D,$AB,$AB,$AC,$AB,$AB,$AC,$AB,$AB,$AC,$AB,$AB,$AC,$AB,$AC
	db $AB,$AE,$AB,$AB,$AC,$AB,$AB,$AC,$AB,$AB,$AC,$AB,$AB,$AC,$AB,$AC
	db $AB,$AE
	%SeqEnd()
DATA_1F_song_0A_sub_01:
	db $06,$6D,$A6,$A6,$A7,$A6,$A6,$A7,$A6,$A6,$A7,$A6,$A6,$A7,$A6,$A7
	db $A6,$A9,$A6,$A6,$A7,$A6,$A6,$A7,$A6,$A6,$A7,$A6,$A6,$A7,$A6,$A7
	db $A6,$A9
	%SeqEnd()
DATA_1F_song_0A_sub_02:
	db $AB,$AB,$AC,$AB,$AB,$AC,$AB,$AB,$AC,$AB,$AB,$AC,$AB,$AC,$AB,$AE
	%SeqEnd()
DATA_1F_song_0A_sub_03:
	%SeqInstrument($18)
	db $31,$7F,$98
	%SeqInstrument($11)
	db $01,$9A
	db $28,$9A
	%SeqInstrument($18)
	db $06,$98
	db $31,$98
	%SeqInstrument($11)
	db $01,$9A
	db $2E,$9A
	%SeqInstrument($18)
	db $31,$98
	%SeqInstrument($11)
	db $01,$9A
	db $28,$9A
	%SeqInstrument($18)
	db $06,$98
	%SeqEnd()
DATA_1F_song_0A_sub_04:
	%SeqInstrument($19)
	db $18,$7D,$A4
	db $18,$7F,$A4
	%SeqInstrument($1A)
	db $18,$7D,$A4
	%SeqInstrument($19)
	db $18,$7F,$A4
	%SeqEnd()
DATA_1F_song_0A_sub_05:
	db $A6,$A6,$A7,$A6,$A6,$A7,$A6,$A6,$A7,$A6,$A6,$A7,$A6,$A7,$A6,$A9
	%SeqEnd()
DATA_1F_song_0A_sub_06:
	%SeqInstrument($18)
	db $0C,$7F,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $05,$9A
	%SeqInstrument($18)
	db $0C,$98
	db $06,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $05,$9A
	%SeqInstrument($18)
	db $0C,$98
	db $06,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqEnd()
DATA_1F_song_0A_sub_07:
	db $0C,$6F,$87
	db $06,$6D,$87
	db $0C,$87
	db $06,$6F,$87
	db $06,$6D,$87,$87
	db $0C,$6F,$87
	db $06,$6D,$87,$87
	db $06,$6F,$87
	db $06,$6D,$8A
	db $0C,$86
	%SeqEnd()
DATA_1F_song_0A_sub_08:
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7D,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	db $06,$7F,$A4
	db $06,$79,$A4
	db $06,$7B,$A4
	db $06,$79,$A4
	%SeqEnd()
DATA_1F_song_0A_sub_09:
	%SeqInstrument($19)
	db $0C,$7D,$A4
	db $0C,$79,$A4
	db $0C,$7B,$A4
	db $0C,$79,$A4
	%SeqInstrument($1A)
	db $0C,$7F,$A4
	%SeqInstrument($19)
	db $0C,$79,$A4
	db $0C,$7B,$A4
	db $0C,$7F,$A4
	%SeqEnd()
DATA_1F_song_0A_sub_0A:
	%SeqInstrument($18)
	db $0C,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $05,$9A
	%SeqInstrument($18)
	db $0C,$98
	db $06,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqEnd()
DATA_1F_song_0A_sub_0B:
	db $B0,$B0,$B1,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B0,$B1,$B0,$B1,$B0,$B3
	%SeqEnd()
DATA_1F_song_0A_sub_0C:
	%SeqVolume($DC)
	%SeqInstrument($18)
	db $0C,$7F,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $05,$9A
	%SeqInstrument($18)
	db $0C,$98
	db $06,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $06,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $05,$9A
	%SeqInstrument($18)
	db $0C,$98
	db $06,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqEnd()
DATA_1F_song_0A_sub_0D:
	db $0C,$6F,$8C
	db $06,$6D,$8C
	db $0C,$8C
	db $06,$6F,$8C
	db $06,$6D,$8C,$8C
	db $0C,$6F,$8C
	db $06,$6D,$8C,$8C
	db $06,$6F,$8C
	db $06,$6D,$8F
	db $0C,$8B
	%SeqEnd()
DATA_1F_song_01:	; In Front of the Boss' Room
	dw DATA_1F_song_01_pattern_00
	dw DATA_1F_song_01_pattern_01
	dw DATA_1F_song_01_pattern_02
	%PhraseLoop($00FF, DATA_1F_song_01)
	%PhraseEnd()
DATA_1F_song_01_pattern_00:
	%Pattern(DATA_1F_song_01_pattern_00_voice_0, DATA_1F_song_01_pattern_00_voice_1, DATA_1F_song_01_pattern_00_voice_2, DATA_1F_song_01_pattern_00_voice_3, DATA_1F_song_01_pattern_00_voice_4, $0000, $0000, DATA_1F_song_01_pattern_00_voice_7)
DATA_1F_song_01_pattern_01:
	%Pattern(DATA_1F_song_01_pattern_01_voice_0, DATA_1F_song_01_pattern_01_voice_1, DATA_1F_song_01_pattern_01_voice_2, DATA_1F_song_01_pattern_01_voice_3, DATA_1F_song_01_pattern_01_voice_4, $0000, $0000, DATA_1F_song_01_pattern_01_voice_7)
DATA_1F_song_01_pattern_02:
	%Pattern(DATA_1F_song_01_pattern_02_voice_0, DATA_1F_song_01_pattern_02_voice_1, DATA_1F_song_01_pattern_02_voice_2, DATA_1F_song_01_pattern_02_voice_3, DATA_1F_song_01_pattern_02_voice_4, $0000, $0000, DATA_1F_song_01_pattern_02_voice_7)
DATA_1F_song_01_pattern_00_voice_0:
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
	%SeqCall(DATA_1F_song_01_sub_00, $01)
	db $8C,$8C
	%SeqEnd()
DATA_1F_song_01_pattern_00_voice_1:
	%SeqInstrument($12)
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $E6)
	%SeqPan($06)
	%SeqVibrato($16, $12, $1C)
	db $60,$7F,$A4,$A7
	%SeqVolumeFade($B4, $A0)
	db $A6,$A5
DATA_1F_song_01_pattern_00_voice_2:
	%SeqInstrument($11)
	%SeqVolume($F0)
	%SeqPan($14)
	%SeqCall(DATA_1F_song_01_sub_01, $04)
DATA_1F_song_01_pattern_00_voice_3:
	%SeqInstrument($11)
	%SeqVolume($F0)
	%SeqPan($00)
	db $0C,$C9
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $18,$70,$8C
	%SeqCall(DATA_1F_song_01_sub_02, $02)
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $0C,$70,$8C
DATA_1F_song_01_pattern_00_voice_4:
	%SeqInstrument($12)
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $E6)
	%SeqPan($0A)
	%SeqVibrato($16, $10, $17)
	db $60,$7F,$9B,$9F
	%SeqVolumeFade($B4, $A0)
	db $9E,$9D
DATA_1F_song_01_pattern_00_voice_7:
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
DATA_1F_song_01_pattern_01_voice_0:
	%SeqCall(DATA_1F_song_01_sub_00, $01)
	db $8C,$8C
	%SeqEnd()
DATA_1F_song_01_pattern_01_voice_1:
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $E6)
	db $60,$7F,$A4,$A7
	%SeqVolumeFade($B4, $A0)
	db $A6,$A9
DATA_1F_song_01_pattern_01_voice_2:
	%SeqCall(DATA_1F_song_01_sub_01, $04)
DATA_1F_song_01_pattern_01_voice_3:
	db $0C,$C9
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $18,$70,$8C
	%SeqCall(DATA_1F_song_01_sub_02, $02)
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $0C,$70,$8C
DATA_1F_song_01_pattern_01_voice_4:
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $E6)
	db $60,$7F,$9B,$9F
	%SeqVolumeFade($B4, $A0)
	db $9E,$A3
DATA_1F_song_01_pattern_01_voice_7:
	%SeqVolume($64)
	%SeqVolumeFade($B4, $8C)
	db $06,$C9
	db $60,$7F,$A4,$A7
	%SeqVolumeFade($B4, $64)
	db $A6
	db $5A,$A9
DATA_1F_song_01_pattern_02_voice_0:
	%SeqCall(DATA_1F_song_01_sub_00, $01)
	db $8C,$8C
	%SeqEnd()
DATA_1F_song_01_pattern_02_voice_1:
	%SeqVolumeFade($C8, $E6)
	db $60,$7F,$A7,$AB,$AA,$AD
DATA_1F_song_01_pattern_02_voice_2:
	%SeqCall(DATA_1F_song_01_sub_01, $04)
DATA_1F_song_01_pattern_02_voice_3:
	db $0C,$C9
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $18,$70,$8C
	%SeqCall(DATA_1F_song_01_sub_02, $02)
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $0C,$70,$8C
DATA_1F_song_01_pattern_02_voice_4:
	%SeqVolumeFade($C8, $E6)
	db $60,$7F,$9F,$A3,$A2,$A4
DATA_1F_song_01_pattern_02_voice_7:
	%SeqVolumeFade($C8, $8C)
	db $06,$C9
	db $60,$7F,$A7,$AB,$AA
	db $5A,$AD
	%SeqEnd()
DATA_1F_song_01_sub_00:
	db $60,$7F,$8C,$8C
	%SeqEnd()
DATA_1F_song_01_sub_01:
	db $18,$7F,$8C
	db $18,$77,$8C
	db $18,$73,$8C
	db $18,$71,$8C
	%SeqEnd()
DATA_1F_song_01_sub_02:
	db $18,$79,$8C
	db $18,$75,$8C
	db $18,$72,$8C
	db $18,$70,$8C
	%SeqEnd()
DATA_1F_song_05:	; Big Boss Clear
	dw DATA_1F_song_05_pattern_00
	%PhraseEnd()
DATA_1F_song_05_pattern_00:
	%Pattern(DATA_1F_song_05_pattern_00_voice_0, DATA_1F_song_05_pattern_00_voice_1, DATA_1F_song_05_pattern_00_voice_2, DATA_1F_song_05_pattern_00_voice_3, DATA_1F_song_05_pattern_00_voice_4, DATA_1F_song_05_pattern_00_voice_5, DATA_1F_song_05_pattern_00_voice_6, DATA_1F_song_05_pattern_00_voice_7)
DATA_1F_song_05_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($1D)
	%SeqMasterVolume($DC)
	%SeqMasterVolumeFade($58, $F0)
	%SeqInstrument($0A)
	%SeqPan($0E)
	%SeqVolume($DC)
	%SeqFineTune($00)
	%SeqVibrato($10, $17, $1E)
	%SeqCall(DATA_1F_song_05_sub_00, $02)
	db $B2
	db $18,$C9
	%SeqTempo($19)
	db $0C,$7B,$B2,$B3,$B5
	db $28,$B7
	%SeqMasterVolumeFade($64, $8C)
	db $20,$C8
	db $18,$C8,$C8
	db $18,$58,$C8
	%SeqEnd()
DATA_1F_song_05_pattern_00_voice_1:
	%SeqInstrument($0A)
	%SeqPan($0C)
	%SeqVolume($DC)
	%SeqVibrato($12, $19, $14)
	%SeqCall(DATA_1F_song_05_sub_01, $02)
	db $A2
	db $18,$C9
	db $0C,$7B,$A2,$A4,$A6
	db $28,$A8
	db $20,$C8
	db $18,$C8,$C8
	db $18,$58,$C8
DATA_1F_song_05_pattern_00_voice_2:
	%SeqInstrument($0A)
	%SeqPan($0A)
	%SeqVolume($DC)
	%SeqVibrato($10, $1C, $14)
	%SeqCall(DATA_1F_song_05_sub_02, $02)
	db $A9
	db $18,$C9
	db $0C,$7B,$A9,$AC,$AE
	db $28,$B0
	db $20,$C8
	db $18,$C8,$C8
	db $18,$58,$C8
DATA_1F_song_05_pattern_00_voice_3:
	%SeqInstrument($11)
	%SeqPan($09)
	%SeqVolume($C8)
	%SeqCall(DATA_1F_song_05_sub_03, $02)
	db $24,$7B,$A0
	db $0C,$A0,$A0,$A0
	db $02,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $04,$75,$A0
	db $04,$76,$A0
	db $04,$77,$A0
	db $04,$78,$A0
	db $04,$79,$A0
	db $04,$7A,$A0
	db $04,$7B,$A0,$A0
	db $04,$7C,$A0,$A0
	db $04,$7D,$A0,$A0
	db $04,$7F,$A0,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $04,$75,$A0
	db $04,$73,$A0
	db $04,$72,$A0
	db $04,$71,$A0,$A0,$A0,$A0,$A0
	db $06,$A0
	db $18,$C9
DATA_1F_song_05_pattern_00_voice_4:
	%SeqInstrument($12)
	%SeqPan($06)
	%SeqVolume($B4)
	%SeqVibrato($10, $18, $1E)
	db $0C,$7F,$A2,$A0,$9F,$9D,$9B,$9A,$A2,$A0,$9F,$9D,$9B,$9A
	db $24,$9A
	db $0C,$9A,$9B,$9D
	db $28,$9F
	db $20,$C8
	db $18,$C8,$C8,$C8
DATA_1F_song_05_pattern_00_voice_5:
	%SeqInstrument($0A)
	%SeqPan($08)
	%SeqVolume($DC)
	%SeqVibrato($0E, $17, $19)
	db $24,$7B,$96
	db $0C,$96,$94,$98
	db $24,$96
	db $0C,$96,$94,$98
	db $24,$96
	db $18,$96
	db $0C,$96
	db $28,$98
	db $20,$C8
	db $18,$C8,$C8,$C8
DATA_1F_song_05_pattern_00_voice_6:
	%SeqInstrument($11)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqCall(DATA_1F_song_05_sub_04, $02)
	db $24,$7B,$A0
	db $0C,$A0,$A0,$A0
	db $04,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $04,$75,$A0
	db $04,$76,$A0
	db $04,$77,$A0
	db $04,$78,$A0
	db $04,$79,$A0
	db $04,$7A,$A0
	db $04,$7B,$A0,$A0
	db $04,$7C,$A0,$A0
	db $04,$7D,$A0,$A0
	db $04,$7F,$A0,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $04,$75,$A0
	db $04,$73,$A0
	db $04,$72,$A0
	db $04,$71,$A0,$A0,$A0,$A0,$A0,$A0
	db $18,$C9
DATA_1F_song_05_pattern_00_voice_7:
	%SeqInstrument($0A)
	%SeqPan($04)
	%SeqVolume($78)
	%SeqVibrato($10, $17, $1E)
	db $04,$C9
	db $0C,$4A,$B2
	db $06,$B2,$B2
	db $0C,$3C,$B2,$B2
	db $0C,$4F,$B0,$B3
	db $0C,$4A,$B2
	db $06,$B2,$B2
	db $0C,$3C,$B2,$B2
	db $0C,$4F,$B0,$B3,$B2
	db $18,$C9
	db $0C,$7B,$B2,$B3,$B5
	db $28,$B7
	db $20,$C8
	db $18,$C8,$C8
	db $14,$58,$C8
	%SeqEnd()
DATA_1F_song_05_sub_00:
	db $0C,$4A,$B2
	db $06,$B2,$B2
	db $0C,$3C,$B2,$B2
	db $0C,$4F,$B0,$B3
	%SeqEnd()
DATA_1F_song_05_sub_01:
	db $0C,$4A,$A2
	db $06,$A2,$A2
	db $0C,$3C,$A2,$A2
	db $0C,$4F,$A2,$A2
	%SeqEnd()
DATA_1F_song_05_sub_02:
	db $0C,$4A,$A9
	db $06,$A9,$A9
	db $0C,$3C,$A9,$A9
	db $0C,$4F,$A7,$AB
	%SeqEnd()
DATA_1F_song_05_sub_03:
	db $02,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $04,$79,$A0
	db $04,$7A,$A0
	db $04,$7B,$A0
	db $04,$7C,$A0
	db $06,$7D,$A0
	db $0C,$7F,$A0,$A0,$A0
	%SeqEnd()
DATA_1F_song_05_sub_04:
	db $04,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $04,$79,$A0
	db $04,$7A,$A0
	db $04,$7B,$A0
	db $04,$7C,$A0
	db $04,$7D,$A0
	db $0C,$7F,$A0,$A0,$A0
	%SeqEnd()
DATA_1F_song_0B:	; Baby Bowser (Phase Cue)
	dw DATA_1F_song_0A_pattern_00
	%PhraseEnd()
DATA_1F_song_0C:	; Big Boss (No Intro)
	dw DATA_1F_song_0A_pattern_00
	dw DATA_1F_song_0A_pattern_04
	dw DATA_1F_song_0A_pattern_05
DATA_1F_song_0C_loop:
	dw DATA_1F_song_0A_pattern_06
	dw DATA_1F_song_0A_pattern_07
	dw DATA_1F_song_0A_pattern_08
	dw DATA_1F_song_0A_pattern_09
	dw DATA_1F_song_0A_pattern_0A
	dw DATA_1F_song_0A_pattern_0B
	%PhraseLoop($00FF, DATA_1F_song_0C_loop)
	%PhraseEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_1F_song_01
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($05-1))
	dw DATA_1F_song_05
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($09-1))
	dw DATA_1F_song_09
	dw DATA_1F_song_0A
	dw DATA_1F_song_0B
	dw DATA_1F_song_0C
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
