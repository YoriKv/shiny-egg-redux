; The title song, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

DATA_title_song_01:	; Title Screen
	dw DATA_title_song_01_pattern_00
DATA_title_song_03:	; Title Screen (Final World)
	dw DATA_title_song_01_pattern_01
	dw DATA_title_song_01_pattern_01
	dw DATA_title_song_01_pattern_02
	dw DATA_title_song_01_pattern_02
	dw DATA_title_song_01_pattern_03
	dw DATA_title_song_01_pattern_04
	dw DATA_title_song_01_pattern_05
	dw DATA_title_song_01_pattern_06
DATA_title_song_01_loop:
	dw DATA_title_song_01_pattern_07
	dw DATA_title_song_01_pattern_08
	dw DATA_title_song_01_pattern_06
	%PhraseLoop($00FF, DATA_title_song_01_loop)
	%PhraseEnd()
DATA_title_song_01_pattern_00:
	%Pattern(DATA_title_song_01_pattern_00_voice_0, DATA_title_song_01_pattern_00_voice_1, DATA_title_song_01_pattern_00_voice_2, DATA_title_song_01_pattern_00_voice_3, DATA_title_song_01_pattern_00_voice_4, DATA_title_song_01_pattern_00_voice_5, $0000, $0000)
DATA_title_song_01_pattern_01:
	%Pattern($0000, $0000, $0000, $0000, DATA_title_song_01_pattern_01_voice_4, DATA_title_song_01_pattern_01_voice_5, $0000, DATA_title_song_01_pattern_01_voice_7)
DATA_title_song_01_pattern_03:
	%Pattern(DATA_title_song_01_pattern_03_voice_0, DATA_title_song_01_pattern_03_voice_1, DATA_title_song_01_pattern_03_voice_2, DATA_title_song_01_pattern_03_voice_3, DATA_title_song_01_pattern_03_voice_4, DATA_title_song_01_pattern_03_voice_5, $0000, $0000)
DATA_title_song_01_pattern_02:
	%Pattern(DATA_title_song_01_pattern_02_voice_0, $0000, $0000, $0000, DATA_title_song_01_pattern_02_voice_4, DATA_title_song_01_pattern_02_voice_5, $0000, $0000)
DATA_title_song_01_pattern_05:
	%Pattern(DATA_title_song_01_pattern_05_voice_0, DATA_title_song_01_pattern_05_voice_1, DATA_title_song_01_pattern_05_voice_2, DATA_title_song_01_pattern_05_voice_3, DATA_title_song_01_pattern_05_voice_4, DATA_title_song_01_pattern_05_voice_5, $0000, $0000)
	; no song reaches these
	db $43,$D3,$48,$D3,$62,$D3,$7E,$D3,$8B,$D3,$8F,$D3,$93,$D3,$9B,$D3
DATA_title_song_01_pattern_04:
	%Pattern(DATA_title_song_01_pattern_04_voice_0, DATA_title_song_01_pattern_04_voice_1, DATA_title_song_01_pattern_04_voice_2, DATA_title_song_01_pattern_04_voice_3, DATA_title_song_01_pattern_04_voice_4, DATA_title_song_01_pattern_04_voice_5, $0000, $0000)
DATA_title_song_01_pattern_06:
	%Pattern(DATA_title_song_01_pattern_06_voice_0, DATA_title_song_01_pattern_06_voice_1, DATA_title_song_01_pattern_06_voice_2, DATA_title_song_01_pattern_06_voice_3, DATA_title_song_01_pattern_06_voice_4, DATA_title_song_01_pattern_06_voice_5, DATA_title_song_01_pattern_06_voice_6, $0000)
DATA_title_song_01_pattern_08:
	%Pattern(DATA_title_song_01_pattern_08_voice_0, DATA_title_song_01_pattern_08_voice_1, DATA_title_song_01_pattern_08_voice_2, DATA_title_song_01_pattern_08_voice_3, DATA_title_song_01_pattern_08_voice_4, DATA_title_song_01_pattern_08_voice_5, DATA_title_song_01_pattern_08_voice_6, $0000)
DATA_title_song_01_pattern_07:
	%Pattern(DATA_title_song_01_pattern_07_voice_0, DATA_title_song_01_pattern_07_voice_1, DATA_title_song_01_pattern_07_voice_2, DATA_title_song_01_pattern_07_voice_3, DATA_title_song_01_pattern_07_voice_4, DATA_title_song_01_pattern_07_voice_5, DATA_title_song_01_pattern_07_voice_6, $0000)
	; no song reaches these
	db $79,$D5,$8C,$D5,$9A,$D5,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
DATA_title_song_01_pattern_00_voice_0:
	%SeqDrumBase($0B)
	%SeqEchoOff()
	%SeqMasterVolume($FF)
	%SeqTempo($14)
	%SeqInstrument($00)
	%SeqVolume($28)
	%SeqVolumeFade($C8, $A0)
	%SeqPan($0D)
	db $60,$7F,$98,$C8,$C8
	%SeqVolumeFade($60, $50)
	db $C8,$C8
	%SeqVolumeFade($60, $8C)
	db $C8
	%SeqVolumeFade($C8, $00)
	db $C8,$C8
	%SeqVolumeFade($60, $78)
	db $98,$C8
	db $7A,$C8
	%SeqVolumeFade($60, $00)
	db $60,$C8
	%SeqEnd()
DATA_title_song_01_pattern_00_voice_1:
	%SeqInstrument($00)
	%SeqVolume($28)
	%SeqVolumeFade($C8, $82)
	%SeqPan($07)
	db $60,$7F,$99,$C8
	%SeqVolumeFade($60, $14)
	db $C8,$97
	%SeqVolumeFade($60, $8C)
	db $C8,$C8,$C8
	%SeqVolumeFade($60, $00)
	db $C8,$C8,$C8
	db $7A,$C8
	db $60,$C8
DATA_title_song_01_pattern_00_voice_2:
	%SeqInstrument($01)
	db $60,$C9,$C9,$C9,$C9
	%SeqVolume($28)
	%SeqVolumeFade($C8, $8C)
	db $60,$7F,$A4,$C8
	%SeqVolumeFade($60, $3C)
	db $C8
	%SeqVolumeFade($60, $B4)
	db $A1
	%SeqVolumeFade($60, $28)
	db $C8
	%SeqVolumeFade($60, $78)
	db $A4
	%SeqVolumeFade($60, $28)
	db $7A,$C8
	db $60,$C8
DATA_title_song_01_pattern_00_voice_3:
	%SeqInstrument($01)
	db $60,$C9,$C9,$C9,$C9,$C9,$C9
	%SeqPan($08)
	%SeqVolume($78)
	db $08,$7F,$B0,$B0,$B0
	db $0C,$B0
	%SeqPan($03)
	db $08,$7B,$B0
	db $08,$79,$B0
	db $08,$77,$B0
	db $0C,$73,$B0
	db $18,$C9
	db $60,$C9,$C9
	%SeqPan($05)
	%SeqVolume($50)
	db $08,$7F,$B0,$B0,$B0
	db $0C,$B0
	%SeqPan($01)
	db $08,$7B,$B0
	db $08,$79,$B0
	db $08,$77,$B0
	db $0C,$73,$B0
	db $32,$C9
	db $60,$C9,$C9
DATA_title_song_01_pattern_00_voice_4:
	%SeqInstrument($02)
	db $60,$C9
	%SeqCall(DATA_title_song_01_sub_00, $07)
	%SeqVolume($3C)
	%SeqVolumeFade($60, $B4)
	db $13,$7F,$AB
	db $09,$B2
	db $0B,$AF,$AD
	db $08,$AB
	db $0B,$AD
	db $0A,$AD
	db $09,$AB
	db $08,$7B,$A9
	db $03,$C9
	db $0D,$79,$A3
	db $0C,$A6
	db $0C,$75,$AD
	db $0A,$73,$AD
	db $0B,$AB,$A9
	db $0A,$A3
	db $0E,$A6
	%SeqVolumeFade($60, $E6)
	%SeqPan($09)
	db $10,$79,$9F
	db $09,$C8
	db $10,$77,$A9
	db $0A,$C8
	db $09,$79,$9F
	db $08,$C8
	db $0F,$7B,$A3
	db $08,$C8
	db $0D,$AB
	db $06,$C8
	db $06,$79,$AB,$C8
	db $0C,$7F,$9F
	db $06,$C8
	db $0C,$9D
	db $06,$C8,$9F,$C8
	db $0C,$7B,$A3
	db $06,$C8
	db $0C,$AB
	db $06,$C8
	db $06,$79,$A3,$C8
DATA_title_song_01_pattern_00_voice_5:
	db $60,$C9
	%SeqCall(DATA_title_song_01_sub_00, $09)
	%SeqVolume($B4)
	%SeqVolumeFade($60, $E6)
	%SeqInstrument($02)
	%SeqPan($08)
	db $10,$C9
	db $09,$77,$A6
	db $10,$C8
	db $0A,$A6
	db $09,$C8
	db $08,$A6
	db $0F,$C8
	db $08,$75,$A9
	db $0D,$C8
	db $06,$79,$AD,$C8
	db $06,$77,$A9
	db $0C,$C9
	db $06,$7B,$A6
	db $0C,$C8
	db $06,$A6,$C8,$A6
	db $0C,$C8
	db $06,$79,$A9
	db $0C,$C8
	db $06,$A9,$C8
	db $06,$77,$A6
DATA_title_song_01_pattern_01_voice_4:
	%SeqCall(DATA_title_song_01_sub_01, $01)
	%SeqEnd()
DATA_title_song_01_pattern_01_voice_5:
	%SeqCall(DATA_title_song_01_sub_02, $01)
DATA_title_song_01_pattern_01_voice_7:
	%SeqEchoOff()
	%SeqMasterVolume($FF)
	%SeqTempo($14)
	db $60,$C9
DATA_title_song_01_pattern_03_voice_0:
	%SeqEchoOn($06, $00, $00)
	%SeqEchoParams($02, $3C, $02)
	%SeqEchoVolumeFade($50, $3C, $3C)
	%SeqCall(DATA_title_song_01_sub_03, $04)
	%SeqEnd()
DATA_title_song_01_pattern_03_voice_1:
	%SeqInstrument($04)
	%SeqVolume($C8)
	%SeqPan($0C)
	%SeqCall(DATA_title_song_01_sub_04, $01)
DATA_title_song_01_pattern_03_voice_2:
	%SeqCall(DATA_title_song_01_sub_05, $01)
DATA_title_song_01_pattern_03_voice_3:
	%SeqInstrument($06)
	%SeqVolume($C8)
	%SeqPan($0A)
	db $60,$C9,$C9,$C9
	db $54,$C9
	db $0C,$6D,$93
	%SeqPitchSlide($03, $0C, $87)
DATA_title_song_01_pattern_03_voice_4:
	%SeqCall(DATA_title_song_01_sub_06, $04)
DATA_title_song_01_pattern_03_voice_5:
	%SeqCall(DATA_title_song_01_sub_07, $04)
DATA_title_song_01_pattern_02_voice_0:
	%SeqInstrument($08)
	%SeqVolume($E6)
	%SeqPan($12)
	db $06,$7F,$A9
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	db $48,$C9
	%SeqEnd()
DATA_title_song_01_pattern_02_voice_4:
	db $0C,$7F,$9F
	db $06,$C8
	db $0C,$9D
	db $06,$C8,$9F,$C8
	db $0C,$7B,$A3
	db $06,$C8
	db $0C,$AB
	db $06,$C8
	db $06,$79,$A3,$C8
DATA_title_song_01_pattern_02_voice_5:
	db $0C,$C9
	db $06,$7D,$A6
	db $0C,$5B,$C8
	db $06,$7B,$A6
	db $06,$5B,$C8
	db $06,$7B,$A6
	db $0C,$59,$C8
	db $06,$79,$A9
	db $0C,$59,$C8
	db $06,$79,$A9
	db $06,$57,$C8
	db $06,$77,$A6
DATA_title_song_01_pattern_05_voice_0:
	%SeqCall(DATA_title_song_01_sub_08, $04)
	%SeqEnd()
DATA_title_song_01_pattern_05_voice_1:
	%SeqCall(DATA_title_song_01_sub_09, $01)
	db $13,$7A,$A3
	db $0B,$19,$A1
	db $06,$4A,$A4
	db $05,$5A,$A3
	db $2D,$7A,$9F
	db $0A,$C9
DATA_title_song_01_pattern_05_voice_2:
	db $0E,$C9
	db $10,$79,$A6
	db $01,$77,$A4
	db $41,$5A,$A6
	db $06,$4A,$A6
	db $07,$27,$A8
	db $01,$7A,$A9
	%SeqCall(DATA_title_song_01_sub_0A, $01)
	db $13,$7A,$A3
	db $0B,$19,$A1
	db $06,$4A,$A4
	db $05,$5A,$A3
	db $29,$7A,$9F
DATA_title_song_01_pattern_05_voice_3:
	%SeqCall(DATA_title_song_01_sub_0B, $01)
	db $12,$6F,$87
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0D,$6D,$91
	db $11,$6F,$93
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $08,$6D,$91
	db $04,$67,$93
DATA_title_song_01_pattern_05_voice_4:
	%SeqCall(DATA_title_song_01_sub_06, $04)
DATA_title_song_01_pattern_05_voice_5:
	%SeqCall(DATA_title_song_01_sub_07, $04)
	%SeqCall(DATA_title_song_01_sub_08, $04)
	%SeqEnd()
	; no song reaches these
	db $ED,$78,$E1,$0A,$10,$7A,$A3,$0C,$09,$A1,$0E,$1A,$A4,$14,$5A,$A3
	db $14,$39,$9F,$0E,$7A,$AB,$60,$C8,$C9,$C9,$E0,$05,$ED,$78,$E1,$0A
	db $10,$7A,$A3,$0C,$09,$A1,$0E,$1A,$A4,$14,$5A,$A3,$14,$39,$9F,$0E
	db $7A,$AB,$60,$C8,$C9,$C9,$10,$7D,$93,$1A,$91,$14,$90,$22,$8F,$60
	db $8E,$C9,$C9,$EF,$A8,$D6,$04,$EF,$C1,$D6,$04,$E0,$07,$ED,$B4,$EF
	db $DC,$D7,$04,$E0,$05,$ED,$78,$E1,$0A,$10,$7A,$AB,$0C,$09,$A9,$0E
	db $1A,$A1,$14,$5A,$AB,$14,$39,$A6,$0E,$7A,$B2,$60,$C8,$C9,$C9
DATA_title_song_01_pattern_04_voice_0:
	%SeqEchoOn($06, $3C, $3C)
	%SeqEchoParams($02, $3C, $02)
	%SeqCall(DATA_title_song_01_sub_03, $04)
	%SeqEnd()
DATA_title_song_01_pattern_04_voice_1:
	%SeqCall(DATA_title_song_01_sub_04, $01)
DATA_title_song_01_pattern_04_voice_2:
	%SeqCall(DATA_title_song_01_sub_0D, $01)
DATA_title_song_01_pattern_04_voice_3:
	%SeqInstrument($06)
	%SeqVolume($C8)
	%SeqPan($0B)
	%SeqCall(DATA_title_song_01_sub_0B, $01)
	db $12,$6F,$87
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0D,$6D,$91
	db $11,$6F,$93
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $09,$6D,$91
	db $03,$45,$93
DATA_title_song_01_pattern_04_voice_4:
	%SeqCall(DATA_title_song_01_sub_06, $04)
DATA_title_song_01_pattern_04_voice_5:
	%SeqCall(DATA_title_song_01_sub_07, $04)
DATA_title_song_01_pattern_06_voice_0:
	%SeqCall(DATA_title_song_01_sub_08, $04)
	%SeqEnd()
DATA_title_song_01_pattern_06_voice_1:
	%SeqCall(DATA_title_song_01_sub_09, $01)
	db $13,$7A,$A3
	db $0B,$19,$A1
	db $06,$4A,$A4
	db $05,$5A,$A3
	db $2D,$7A,$9F
	db $0A,$C9
DATA_title_song_01_pattern_06_voice_2:
	%SeqInstrument($04)
	%SeqVolume($50)
	%SeqPan($04)
	db $0E,$C9
	%SeqPan($04)
	db $10,$79,$A6
	db $01,$77,$A4
	db $41,$5A,$A6
	db $06,$4A,$A6
	db $07,$27,$A8
	db $01,$7A,$A9
	%SeqCall(DATA_title_song_01_sub_0A, $01)
	db $13,$7A,$A3
	db $0B,$19,$A1
	db $06,$4A,$A4
	db $05,$5A,$A3
	db $29,$7A,$9F
DATA_title_song_01_pattern_06_voice_3:
	%SeqCall(DATA_title_song_01_sub_0B, $01)
	db $12,$6F,$87
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0D,$6D,$91
	db $11,$6F,$93
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $08,$6D,$91
	db $04,$67,$93
DATA_title_song_01_pattern_06_voice_4:
	%SeqCall(DATA_title_song_01_sub_01, $01)
	%SeqCall(DATA_title_song_01_sub_06, $03)
DATA_title_song_01_pattern_06_voice_5:
	%SeqCall(DATA_title_song_01_sub_07, $04)
DATA_title_song_01_pattern_06_voice_6:
	%SeqInstrument($07)
	%SeqVolume($E6)
	%SeqCall(DATA_title_song_01_sub_0C, $04)
DATA_title_song_01_pattern_08_voice_0:
	%SeqCall(DATA_title_song_01_sub_08, $04)
	%SeqEnd()
DATA_title_song_01_pattern_08_voice_1:
	%SeqCall(DATA_title_song_01_sub_04, $01)
DATA_title_song_01_pattern_08_voice_2:
	%SeqCall(DATA_title_song_01_sub_05, $01)
DATA_title_song_01_pattern_08_voice_3:
	%SeqInstrument($06)
	%SeqVolume($C8)
	%SeqPan($0B)
	%SeqCall(DATA_title_song_01_sub_0B, $01)
	db $12,$6F,$87
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0D,$6D,$91
	db $11,$6F,$93
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $09,$6D,$91
	db $03,$45,$93
DATA_title_song_01_pattern_08_voice_4:
	%SeqCall(DATA_title_song_01_sub_01, $01)
	%SeqCall(DATA_title_song_01_sub_06, $03)
DATA_title_song_01_pattern_08_voice_5:
	%SeqCall(DATA_title_song_01_sub_02, $01)
	%SeqCall(DATA_title_song_01_sub_07, $03)
DATA_title_song_01_pattern_08_voice_6:
	%SeqInstrument($07)
	%SeqVolume($E6)
	%SeqCall(DATA_title_song_01_sub_0C, $04)
DATA_title_song_01_pattern_07_voice_0:
	%SeqCall(DATA_title_song_01_sub_08, $04)
	%SeqEnd()
DATA_title_song_01_pattern_07_voice_1:
	db $1E,$79,$9D
	db $06,$59,$9C,$9A,$98
	db $18,$69,$9A
	db $18,$79,$9F
	%SeqCall(DATA_title_song_01_sub_0E, $01)
	db $1E,$9D
	db $06,$49,$9C
	db $06,$59,$9A
	db $06,$49,$98
	db $18,$79,$9A,$C9
DATA_title_song_01_pattern_07_voice_2:
	db $0E,$C9
	db $1E,$79,$9D
	db $06,$59,$9C,$9A,$98
	db $18,$69,$9A
	db $18,$79,$9F
	%SeqCall(DATA_title_song_01_sub_0E, $01)
	db $1E,$9D
	db $06,$49,$9C
	db $06,$59,$9A
	db $06,$49,$98
	db $18,$79,$9A
	db $0A,$C9
DATA_title_song_01_pattern_07_voice_3:
	%SeqCall(DATA_title_song_01_sub_0F, $02)
DATA_title_song_01_pattern_07_voice_4:
	%SeqInstrument($04)
	%SeqPan($0C)
	%SeqVolume($8C)
	db $1E,$79,$98
	db $06,$59,$98,$97,$95
	db $18,$69,$97
	db $18,$79,$9A
	db $1E,$98
	db $06,$49,$98
	db $06,$59,$97
	db $06,$49,$95
	db $18,$79,$97,$C9
	db $1E,$98
	db $06,$59,$98,$97,$95
	db $18,$69,$97
	db $18,$79,$9A
	db $1E,$98
	db $06,$49,$98
	db $06,$59,$97
	db $06,$49,$95
	db $18,$79,$97,$C9
DATA_title_song_01_pattern_07_voice_5:
	%SeqInstrument($05)
	%SeqVolume($00)
	%SeqPan($03)
	db $60,$C9
	db $48,$C9
	db $18,$7D,$A4
	db $60,$C9
	db $48,$C9
	db $18,$A4
DATA_title_song_01_pattern_07_voice_6:
	%SeqInstrument($07)
	%SeqVolume($E6)
	%SeqCall(DATA_title_song_01_sub_0C, $04)
	%SeqTempo($29)
	%SeqMasterVolume($FA)
	%SeqInstrument($02)
	%SeqVoiceTranspose($FF)
	%SeqFineTune($B4)
	%SeqVolume($00)
	db $60,$7F,$A1,$A1,$A1,$A1
	%SeqEnd()
	; no song reaches these
	db $E5,$FA,$E0,$04,$F4,$32,$ED,$00,$EF,$91,$D8,$01,$95,$95,$E0,$06
	db $F4,$26,$ED,$C8,$EF,$91,$D8,$01,$95,$95,$00
DATA_title_song_01_sub_00:
	db $C9
	%SeqEnd()
DATA_title_song_01_sub_01:
	%SeqInstrument($02)
	%SeqVolume($E6)
	%SeqPan($09)
	db $0C,$7F,$9F
	db $06,$C8
	db $0C,$9D
	db $06,$C8,$9F,$C8
	db $0C,$7B,$A3
	db $06,$C8
	db $0C,$AB
	db $06,$C8
	db $06,$79,$A3,$C8
	%SeqEnd()
DATA_title_song_01_sub_02:
	%SeqInstrument($02)
	%SeqVolume($E6)
	%SeqPan($08)
	db $0C,$C9
	db $06,$7D,$A6
	db $0C,$5B,$C8
	db $06,$7B,$A6
	db $06,$5B,$C8
	db $06,$7B,$A6
	db $0C,$59,$C8
	db $06,$79,$A9
	db $0C,$59,$C8
	db $06,$79,$A9
	db $06,$57,$C8
	db $06,$77,$A6
	%SeqEnd()
DATA_title_song_01_sub_03:
	db $06,$7D,$AB
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	db $48,$C9
	%SeqEnd()
DATA_title_song_01_sub_04:
	db $11,$7A,$A6
	db $01,$79,$A4
	db $40,$49,$A6
	db $01,$C9
	db $06,$68,$A4
	db $06,$46,$A3
	db $01,$78,$A1
	db $0A,$C8
	db $06,$56,$A3
	db $0C,$17,$A1
	db $05,$59,$9F
	db $0D,$19,$9A
	db $30,$49,$9A
	db $02,$78,$9D
	db $12,$C8
	db $0C,$17,$9F
	db $05,$78,$A3
	db $0C,$19,$A1
	db $12,$69,$9F
	db $0E,$37,$9A
	db $04,$74,$9A
	db $0D,$28,$9C
	db $01,$C9
	db $10,$59,$9D
	db $0C,$19,$9F
	db $05,$68,$A3
	db $0D,$17,$A1
	db $1B,$78,$9F
	db $16,$C9
	%SeqEnd()
DATA_title_song_01_sub_05:
	%SeqInstrument($04)
	%SeqVolume($50)
	%SeqPan($04)
	db $0E,$C9
	db $11,$7A,$A6
	db $02,$79,$A4
	db $3F,$A6
	db $01,$C8
	db $06,$78,$A4
	db $06,$76,$A3
	db $01,$78,$A1
	db $0A,$C8
	db $06,$76,$A3
	db $0C,$77,$A1
	db $05,$79,$9F
	db $0D,$9A
	db $30,$9A
	db $02,$78,$9D
	db $12,$C8
	db $0C,$77,$9F
	db $05,$78,$A3
	db $0C,$79,$A1
	db $12,$9F
	db $0E,$77,$9A
	db $04,$74,$9A
	db $0D,$78,$9C
	db $01,$C8
	db $10,$79,$9D
	db $0C,$9F
	db $05,$78,$A3
	db $0D,$77,$A1
	db $23,$78,$9F
	%SeqEnd()
DATA_title_song_01_sub_06:
	db $0C,$7F,$9F
	db $06,$C8
	db $0C,$9D
	db $06,$C8,$9F,$C8
	db $0C,$7B,$A3
	db $06,$C8
	db $0C,$AB
	db $06,$C8
	db $06,$79,$A3,$C8
	%SeqEnd()
DATA_title_song_01_sub_07:
	db $0C,$C9
	db $06,$7D,$A6
	db $0C,$5B,$C8
	db $06,$7B,$A6
	db $06,$5B,$C8
	db $06,$7B,$A6
	db $0C,$59,$C8
	db $06,$79,$A9
	db $0C,$59,$C8
	db $06,$79,$A9
	db $06,$57,$C8
	db $06,$77,$A6
	%SeqEnd()
DATA_title_song_01_sub_08:
	db $06,$7D,$AB
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	db $06,$7D,$AB
	db $06,$79,$A9
	%SeqEnd()
DATA_title_song_01_sub_09:
	db $10,$79,$A6
	db $01,$77,$A4
	db $41,$5A,$A6
	db $06,$4A,$A6
	db $07,$27,$A8
	db $01,$7A,$A9
	db $0C,$68,$C8
	db $06,$28,$A8
	db $0B,$1B,$A9
	db $06,$59,$A8
	db $06,$3A,$A6
	db $05,$29,$A4
	db $30,$4A,$A6
	db $02,$7A,$A3
	db $12,$59,$C8
	db $0C,$09,$A1
	db $0D,$1A,$A4
	db $14,$5A,$A3
	db $15,$39,$9F
	db $0C,$1A,$9A
	%SeqEnd()
DATA_title_song_01_sub_0A:
	db $0C,$68,$C8
	db $06,$28,$A8
	db $0B,$1B,$A9
	db $06,$59,$A8
	db $06,$3A,$A6
	db $05,$29,$A4
	db $30,$4A,$A6
	db $02,$7A,$A3
	db $12,$59,$C8
	db $0C,$09,$A1
	db $0D,$1A,$A4
	db $14,$5A,$A3
	db $15,$39,$9F
	db $0C,$1A,$9A
	%SeqEnd()
DATA_title_song_01_sub_0B:
	db $12,$6F,$87
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0D,$6D,$91
	db $11,$6F,$93
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0C,$6D,$91
	db $12,$6F,$87
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0D,$6D,$91
	db $11,$6F,$93
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $08,$6D,$91
	db $04,$67,$91
	db $12,$6F,$87
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0D,$6D,$91
	db $11,$6F,$93
	db $06,$2D,$8E
	db $06,$15,$8E
	db $06,$2D,$8E
	db $0C,$6D,$91
	%SeqEnd()
DATA_title_song_01_sub_0C:
	%SeqPan($0C)
	db $0C,$7F,$93
	db $06,$93
	%SeqPan($08)
	db $06,$2F,$A5,$C9
	%SeqPan($0E)
	db $06,$7F,$8F,$8F
	db $06,$2F,$91
	%SeqPan($0C)
	db $0C,$7F,$93
	db $06,$93
	%SeqPan($08)
	db $06,$2F,$A5,$C9
	%SeqPan($0E)
	db $06,$7F,$8F,$8F
	db $06,$2F,$91
	%SeqEnd()
DATA_title_song_01_sub_0D:
	db $0E,$C9
	db $11,$7A,$A6
	db $02,$79,$A4
	db $3F,$A6
	db $01,$C8
	db $06,$78,$A4
	db $06,$76,$A3
	db $01,$78,$A1
	db $0A,$C8
	db $06,$76,$A3
	db $0C,$77,$A1
	db $05,$79,$9F
	db $0D,$9A
	db $30,$9A
	db $02,$78,$9D
	db $12,$C8
	db $0C,$77,$9F
	db $05,$78,$A3
	db $0C,$79,$A1
	db $12,$9F
	db $0E,$77,$9A
	db $04,$74,$9A
	db $0D,$78,$9C
	db $01,$C8
	db $10,$79,$9D
	db $0C,$9F
	db $05,$78,$A3
	db $0D,$77,$A1
	db $23,$78,$9F
	%SeqEnd()
DATA_title_song_01_sub_0E:
	db $1E,$9D
	db $06,$49,$9C
	db $06,$59,$9A
	db $06,$49,$98
	db $18,$79,$9A,$C9
	db $1E,$9D
	db $06,$59,$9C,$9A,$98
	db $18,$69,$9A
	db $18,$79,$9F
	%SeqEnd()
DATA_title_song_01_sub_0F:
	db $12,$79,$91
	db $06,$13,$91
	db $18,$19,$90
	db $30,$59,$8E
	db $12,$79,$91
	db $06,$13,$91
	db $18,$19,$90
	db $24,$59,$8E
	db $06,$2B,$8E,$9A
	%SeqEnd()
	; no song reaches these
	db $60,$7F,$95,$95,$00
DATA_title_song_02:	; Storybook
	dw DATA_title_song_02_pattern_00
DATA_title_song_02_loop:
	dw DATA_title_song_02_pattern_01
	dw DATA_title_song_02_pattern_02
	dw DATA_title_song_02_pattern_01
	dw DATA_title_song_02_pattern_02
	dw DATA_title_song_02_pattern_03
	dw DATA_title_song_02_pattern_04
	dw DATA_title_song_02_pattern_01
	dw DATA_title_song_02_pattern_02
	dw DATA_title_song_02_pattern_03
	dw DATA_title_song_02_pattern_04
	dw DATA_title_song_02_pattern_01
	dw DATA_title_song_02_pattern_02
	dw DATA_title_song_02_pattern_03
	dw DATA_title_song_02_pattern_05
	dw DATA_title_song_02_pattern_04
	dw DATA_title_song_02_pattern_06
	dw DATA_title_song_02_pattern_02
	%PhraseLoop($00FF, DATA_title_song_02_loop)
	%PhraseEnd()
DATA_title_song_02_pattern_02:
	%Pattern(DATA_title_song_02_pattern_02_voice_0, DATA_title_song_02_pattern_02_voice_1, DATA_title_song_02_pattern_02_voice_2, DATA_title_song_02_pattern_02_voice_3, DATA_title_song_02_pattern_02_voice_4, $0000, DATA_title_song_02_pattern_02_voice_6, $0000)
DATA_title_song_02_pattern_00:
	%Pattern(DATA_title_song_02_pattern_00_voice_0, DATA_title_song_02_pattern_00_voice_1, DATA_title_song_02_pattern_00_voice_2, DATA_title_song_02_pattern_00_voice_3, $0000, $0000, DATA_title_song_02_pattern_00_voice_6, $0000)
DATA_title_song_02_pattern_01:
	%Pattern(DATA_title_song_02_pattern_01_voice_0, DATA_title_song_02_pattern_01_voice_1, DATA_title_song_02_pattern_01_voice_2, DATA_title_song_02_pattern_01_voice_3, DATA_title_song_02_pattern_01_voice_4, $0000, DATA_title_song_02_pattern_01_voice_6, $0000)
DATA_title_song_02_pattern_03:
	%Pattern(DATA_title_song_02_pattern_03_voice_0, DATA_title_song_02_pattern_03_voice_1, DATA_title_song_02_pattern_03_voice_2, DATA_title_song_02_pattern_03_voice_3, DATA_title_song_02_pattern_03_voice_4, $0000, DATA_title_song_02_pattern_03_voice_6, $0000)
DATA_title_song_02_pattern_04:
	%Pattern(DATA_title_song_02_pattern_04_voice_0, DATA_title_song_02_pattern_04_voice_1, DATA_title_song_02_pattern_04_voice_2, DATA_title_song_02_pattern_04_voice_3, DATA_title_song_02_pattern_04_voice_4, $0000, DATA_title_song_02_pattern_04_voice_6, $0000)
DATA_title_song_02_pattern_05:
	%Pattern(DATA_title_song_02_pattern_05_voice_0, $0000, $0000, $0000, $0000, $0000, $0000, $0000)
DATA_title_song_02_pattern_06:
	%Pattern(DATA_title_song_02_pattern_06_voice_0, DATA_title_song_02_pattern_06_voice_1, DATA_title_song_02_pattern_06_voice_2, DATA_title_song_02_pattern_06_voice_3, DATA_title_song_02_pattern_06_voice_4, $0000, DATA_title_song_02_pattern_06_voice_6, DATA_title_song_02_pattern_06_voice_7)
DATA_title_song_02_pattern_02_voice_0:
	%SeqCall(DATA_title_song_02_sub_00, $01)
	db $B5,$B2,$B5,$B2
	db $5E,$C9
	db $01,$C9
	%SeqEnd()
DATA_title_song_02_pattern_02_voice_1:
	db $02,$C9
	db $0C,$7D,$A4
	db $30,$A4
	db $24,$A8
	db $18,$A9
	db $24,$A9
	db $18,$A8
	db $0C,$C9
	db $30,$A6
	db $2E,$AB
	db $0C,$C9
	db $18,$AB
	db $24,$AB
	db $18,$C9
	db $01,$C9
DATA_title_song_02_pattern_02_voice_2:
	db $20,$7D,$9D,$9D,$9D
	%SeqCall(DATA_title_song_02_sub_01, $03)
	db $01,$C9
DATA_title_song_02_pattern_02_voice_3:
	%SeqCall(DATA_title_song_02_sub_02, $01)
	db $0C,$5D,$C8
	db $0C,$7D,$A9
	db $18,$AD
	db $0C,$5D,$C8
	db $0C,$7D,$A9
	db $18,$AF,$A4,$A8
	db $30,$A4
	db $01,$C9
DATA_title_song_02_pattern_02_voice_4:
	%SeqCall(DATA_title_song_02_sub_03, $01)
	db $60,$C9
	db $01,$C9
DATA_title_song_02_pattern_02_voice_6:
	db $19,$C9
	db $18,$5D,$BB,$BB,$C9,$C9
	db $18,$5D,$B7
	db $30,$B7
	db $0C,$C9
	db $18,$6D,$B4,$B4,$B4
	db $0C,$B0
	db $60,$B0
DATA_title_song_02_pattern_00_voice_0:
	%SeqDrumBase($0B)
	%SeqEchoOff()
	%SeqTempo($10)
	%SeqMasterVolume($C8)
	%SeqInstrument($09)
	%SeqVolume($C8)
	db $30,$C9
	db $04,$C9
	db $30,$7D,$B4,$B2,$B4
	db $0C,$C9,$B2
	db $18,$BE,$C8
	db $44,$C9
	%SeqTempoFade($3C, $15)
	%SeqEnd()
DATA_title_song_02_pattern_00_voice_1:
	%SeqInstrument($09)
	%SeqVolume($BE)
	%SeqPan($0C)
	db $30,$C9
	db $0C,$C9
	db $0C,$7D,$B7,$B7,$B7,$C8,$B7,$B7,$B7,$C8,$B7,$B7,$B7
	db $18,$B7,$BB
	db $60,$C8
DATA_title_song_02_pattern_00_voice_2:
	%SeqInstrument($0A)
	%SeqVolume($A0)
	%SeqPan($05)
	db $30,$C9
	%SeqCall(DATA_title_song_02_sub_04, $01)
	db $9D,$9D,$9D
DATA_title_song_02_pattern_00_voice_3:
	%SeqInstrument($09)
	%SeqVolume($C8)
	db $30,$C9
	db $02,$C9
	db $30,$5D,$B0,$AF,$B0,$B2
	db $18,$C9
	db $2E,$C7
	db $18,$C9
DATA_title_song_02_pattern_00_voice_6:
	%SeqInstrument($09)
	%SeqVolume($C8)
	db $30,$C9
	db $30,$5D,$AB,$AB,$AD,$AF
	db $18,$C9
	db $30,$BE
	db $18,$C9
DATA_title_song_02_pattern_01_voice_0:
	%SeqCall(DATA_title_song_02_sub_00, $01)
	db $24,$B5,$B5
	db $18,$B0,$B2
	db $18,$7D,$AF,$AB
	db $16,$A8
	%SeqEnd()
DATA_title_song_02_pattern_01_voice_1:
	%SeqCall(DATA_title_song_02_sub_05, $01)
	db $0C,$C9
	db $30,$A1
	db $18,$AD
	db $0C,$A9
DATA_title_song_02_pattern_01_voice_2:
	%SeqCall(DATA_title_song_02_sub_04, $01)
	db $9D,$9D,$9D,$9D,$9D,$9D
DATA_title_song_02_pattern_01_voice_3:
	%SeqInstrument($09)
	%SeqVolume($BE)
	%SeqPan($08)
	%SeqCall(DATA_title_song_02_sub_02, $01)
	db $0C,$5D,$C8
	db $0C,$7D,$A9
	db $18,$AD
	db $0C,$5D,$C8
	db $0C,$7D,$AB
	db $18,$AD,$AA,$A6,$AF,$AB
DATA_title_song_02_pattern_01_voice_4:
	%SeqInstrument($09)
	%SeqVolume($C8)
	%SeqCall(DATA_title_song_02_sub_03, $01)
	db $60,$C9
DATA_title_song_02_pattern_01_voice_6:
	%SeqCall(DATA_title_song_02_sub_06, $01)
	db $0C,$C9
	db $18,$B0
	db $18,$7D,$AD,$A9
	db $0A,$A6
DATA_title_song_02_pattern_03_voice_0:
	db $02,$C9
	db $24,$7D,$B9,$B5
	db $18,$B0
	db $24,$B5,$B2
	db $18,$B7
	db $24,$B9,$B5
	db $18,$BC
	db $24,$BC,$B9
	db $16,$C9
	%SeqEnd()
DATA_title_song_02_pattern_03_voice_1:
	db $30,$5D,$A9,$A8,$A6,$A4,$A9,$A8,$A6,$A8
DATA_title_song_02_pattern_03_voice_2:
	%SeqCall(DATA_title_song_02_sub_04, $01)
	db $9D,$9D,$9D,$9D,$9D,$9D
DATA_title_song_02_pattern_03_voice_3:
	db $60,$C9,$C9,$C9
	db $0C,$C9
	db $30,$5D,$AA
	db $24,$AC
DATA_title_song_02_pattern_03_voice_4:
	db $30,$4D,$B0,$B0,$AD,$AB,$B0,$B0,$B4,$B2
DATA_title_song_02_pattern_03_voice_6:
	db $1A,$C9
	db $18,$7D,$B7,$B7,$C9,$C9,$B4,$B4,$C9,$C9,$B7,$B7,$C9,$C9,$BB
	db $2E,$BB
DATA_title_song_02_pattern_04_voice_0:
	db $02,$C9
	db $24,$7D,$BC,$BC
	db $18,$BC
	db $24,$BE,$BB
	db $18,$C0
	db $24,$C0,$BC
	db $18,$BC
	db $5E,$BE
	%SeqEnd()
DATA_title_song_02_pattern_04_voice_1:
	db $30,$5D,$AD,$AC,$AB,$AA,$A9,$A6,$AB
	db $18,$AD,$AF
DATA_title_song_02_pattern_04_voice_2:
	%SeqCall(DATA_title_song_02_sub_04, $01)
	db $9D,$9D,$9D,$9D,$9D,$9D
DATA_title_song_02_pattern_04_voice_3:
	db $0C,$C9
	db $30,$5D,$B0
	db $24,$AF
	db $0C,$C9
	db $30,$B0
	db $24,$B0
	db $0C,$C9
	db $30,$AD
	db $24,$B0
	db $0C,$C9
	db $18,$7D,$BC,$B9,$B5
	db $0C,$B2
DATA_title_song_02_pattern_04_voice_4:
	db $30,$4D,$B4,$B2,$B5,$B4,$B9,$B6
	db $60,$BB
DATA_title_song_02_pattern_04_voice_6:
	db $1A,$C9
	db $18,$7D,$BB,$BB,$C9,$C9,$BC,$BC,$C9,$C9,$BE
	db $24,$BB
	db $0A,$BE
	db $18,$BE,$BB,$B7,$B4
DATA_title_song_02_pattern_05_voice_0:
	%SeqTempoFade($F0, $10)
	%SeqEnd()
DATA_title_song_02_pattern_06_voice_0:
	%SeqTempoFade($C8, $05)
	%SeqCall(DATA_title_song_02_sub_00, $01)
	db $24,$B5,$B5
	db $18,$B0
	%SeqTempo($0A)
	db $30,$C9
	%SeqTempo($15)
	db $C9
	db $18,$B2
	db $18,$7D,$AF,$AB
	db $16,$A8
	%SeqEnd()
DATA_title_song_02_pattern_06_voice_1:
	%SeqCall(DATA_title_song_02_sub_05, $01)
	db $60,$C9
	db $0C,$C9
	db $30,$A1
	db $18,$AD
	db $0C,$A9
DATA_title_song_02_pattern_06_voice_2:
	db $20,$7D,$9D,$9D,$9D
	db $18,$9D,$9D,$9D,$9D
	db $12,$9D,$9D,$9D,$9D
	db $18,$9D
	%SeqPan($0F)
	%SeqVolume($E6)
	db $06,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2
	db $0C,$B2,$B2,$B2,$B2
	%SeqPan($05)
	%SeqVolume($A0)
	db $20,$9D,$9D,$9D
DATA_title_song_02_pattern_06_voice_3:
	%SeqInstrument($09)
	%SeqVolume($BE)
	%SeqPan($08)
	%SeqCall(DATA_title_song_02_sub_02, $01)
	db $0C,$5D,$C8
	db $0C,$7D,$A9
	db $18,$AD
	db $0C,$5D,$C8
	db $0C,$7D,$AB
	db $18,$AD
	db $60,$C9
	db $18,$AA,$A6,$AF,$AB
DATA_title_song_02_pattern_06_voice_4:
	%SeqInstrument($09)
	%SeqVolume($C8)
	%SeqCall(DATA_title_song_02_sub_03, $01)
	db $60,$C9,$C9
DATA_title_song_02_pattern_06_voice_6:
	%SeqCall(DATA_title_song_02_sub_06, $01)
	db $60,$C9
	db $0C,$C9
	db $18,$B0
	db $18,$7D,$AD,$A9
	db $0A,$A6
DATA_title_song_02_pattern_06_voice_7:
	db $60,$C9,$C9,$C9
	%SeqPan($03)
	%SeqVolume($AA)
	%SeqInstrument($0A)
	db $01,$C9
	db $06,$7D,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2
	db $0C,$B2,$B2,$B2,$B2
	%SeqPan($05)
	%SeqVolume($8C)
	db $5F,$C9
	%SeqEnd()
DATA_title_song_02_sub_00:
	db $02,$C9
	db $24,$5D,$BC
	db $18,$BC
	db $0C,$C9
	db $18,$7D,$B7
	db $24,$5D,$B9,$B9
	db $18,$6D,$B0
	%SeqEnd()
DATA_title_song_02_sub_01:
	db $9D,$9D,$9D
	%SeqEnd()
DATA_title_song_02_sub_02:
	db $18,$C9
	db $30,$7D,$AB
	db $18,$AB
	db $0C,$5D,$C8
	db $18,$7D,$A4
	db $24,$AD
	db $18,$AB
	%SeqEnd()
DATA_title_song_02_sub_03:
	db $18,$4D,$B4,$B4
	db $30,$C9
	db $18,$B5,$B5
	db $30,$C9
	db $18,$B0,$B0
	db $30,$C9
	%SeqEnd()
DATA_title_song_02_sub_04:
	db $20,$7D,$9D,$9D,$9D,$9D,$9D,$9D
	%SeqEnd()
DATA_title_song_02_sub_05:
	db $0C,$7D,$A4
	db $30,$A4
	db $24,$A8
	db $18,$A9
	db $24,$A9
	db $18,$A8
	db $0C,$C9
	db $30,$A6,$A8
	%SeqEnd()
DATA_title_song_02_sub_06:
	%SeqInstrument($09)
	%SeqVolume($C8)
	db $1A,$C9
	db $18,$5D,$BB,$BB,$C9,$C9
	db $18,$5D,$B7
	db $30,$B7
	db $18,$C9
	db $18,$6D,$B4
	db $30,$B4
	%SeqEnd()
