; Music block $1C, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

%SPCDataBlockStart(!ARAM_SPC_TblInstruments)
	db $00,$FF,$E0,$B8,$02,$D6
	db $01,$FF,$E0,$B8,$03,$CC
	db $02,$FF,$E0,$B8,$07,$A8
	db $03,$FF,$F6,$B8,$03,$FF
	db $04,$FF,$EC,$B8,$0A,$02
	db $05,$FF,$E0,$B8,$03,$C8
	db $06,$FF,$E0,$B8,$03,$00
	db $07,$FF,$E0,$B8,$07,$A8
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
	db $18,$FF,$F6,$B8,$01,$81
	db $19,$FC,$E0,$B8,$03,$00
	db $1A,$FF,$E0,$B8,$03,$00
	db $1B,$FF,$E0,$B8,$05,$3D
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_TblNoteGateVelocity)
	db $33,$66,$7F,$99,$B2,$CC,$E5,$FC
	db $19,$33,$4C,$66,$72,$7F,$8C,$99
	db $A5,$B2,$BF,$CC,$D8,$E5,$F2,$FC
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_KeptSongsLow)
DATA_1C_song_07:	; Player Down
	dw DATA_1C_song_07_pattern_00
	dw DATA_1C_song_07_pattern_01
	%PhraseEnd()
DATA_1C_song_07_pattern_01:
	%Pattern(DATA_1C_song_07_pattern_01_voice_0, DATA_1C_song_07_pattern_01_voice_1, DATA_1C_song_07_pattern_01_voice_2, DATA_1C_song_07_pattern_01_voice_3, DATA_1C_song_07_pattern_01_voice_4, $0000, $0000, $0000)
DATA_1C_song_07_pattern_00:
	%Pattern(DATA_1C_song_07_pattern_00_voice_0, $0000, $0000, $0000, $0000, $0000, $0000, $0000)
DATA_1C_song_07_pattern_01_voice_0:
	%SeqMasterVolume($DC)
	%SeqTempo($1D)
	%SeqInstrument($08)
	%SeqVolume($C8)
	db $06,$7F,$B4,$B2,$B0
	db $06,$7D,$AE,$AC,$AA
	db $06,$7C,$A8,$A6,$A4
	db $06,$7B,$A2,$A0,$9E
	db $06,$7A,$9C,$9A,$98
	db $06,$79,$96
	db $12,$7F,$A7
	db $46,$A6
	%SeqEnd()
DATA_1C_song_07_pattern_01_voice_1:
	%SeqInstrument($08)
	%SeqVolume($BE)
	db $12,$C9
	db $06,$7F,$B4,$B2,$B0
	db $06,$7D,$AE,$AC,$AA
	db $06,$7C,$A8,$A6,$A4
	db $06,$7B,$A2,$A0,$9E
	db $06,$7A,$9C
	db $12,$7F,$A3
	db $46,$A2
DATA_1C_song_07_pattern_01_voice_2:
	%SeqInstrument($08)
	%SeqVolume($B4)
	db $24,$C9
	db $06,$7F,$B4,$B2,$B0
	db $06,$7D,$AE,$AC,$AA
	db $06,$7C,$A8,$A6,$A4
	db $06,$7B,$A2
	%SeqInstrument($04)
	%SeqVolume($E6)
	db $12,$7F,$8D
	db $46,$8C
DATA_1C_song_07_pattern_01_voice_3:
	%SeqInstrument($08)
	%SeqVolume($AA)
	db $36,$C9
	db $06,$7F,$B4,$B2,$B0
	db $06,$7D,$AE,$AC,$AA
	db $06,$7C,$A8
	db $12,$A0
	db $46,$9F
DATA_1C_song_07_pattern_01_voice_4:
	%SeqInstrument($08)
	%SeqVolume($A0)
	db $48,$C9
	db $06,$7F,$B4,$B2,$B0
	db $06,$7D,$AE
	db $12,$C9
	db $46,$C9
DATA_1C_song_07_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqMasterVolume($DC)
	%SeqTempo($1D)
	%SeqInstrument($08)
	%SeqVolume($C8)
	db $03,$7F,$AB,$AD,$AF
	db $0A,$C9
	%SeqEnd()
	; no song reaches these
	db $00
DATA_1C_song_08:	; Mario Kidnapped
	dw DATA_1C_song_08_pattern_00
	%PhraseEnd()
DATA_1C_song_08_pattern_00:
	%Pattern(DATA_1C_song_08_pattern_00_voice_0, DATA_1C_song_08_pattern_00_voice_1, DATA_1C_song_08_pattern_00_voice_2, DATA_1C_song_08_pattern_00_voice_3, $0000, $0000, $0000, $0000)
DATA_1C_song_08_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqMasterVolume($E6)
	%SeqMasterVolumeFade($60, $64)
	%SeqTempo($15)
	%SeqInstrument($05)
	%SeqVolume($C8)
	%SeqPan($08)
	db $0C,$7F,$A4
	%SeqPitchSlide($02, $04, $B0)
	db $06,$A4
	%SeqPitchSlide($00, $05, $A9)
	db $A4
	%SeqPitchSlide($00, $05, $A8)
	db $A4
	%SeqPitchSlide($00, $05, $A7)
	db $A4
	%SeqPitchSlide($00, $05, $A6)
	db $A4
	%SeqPitchSlide($00, $05, $A5)
	db $A4
	%SeqPitchSlide($00, $05, $A4)
	db $A4
	%SeqPitchSlide($00, $05, $A3)
	db $A4
	%SeqPitchSlide($00, $05, $A2)
	db $A4
	%SeqPitchSlide($00, $05, $A1)
	db $A4
	%SeqPitchSlide($00, $05, $A0)
	db $A4
	%SeqPitchSlide($00, $05, $9F)
	db $A4
	%SeqPitchSlide($00, $05, $9E)
	%SeqEnd()
DATA_1C_song_08_pattern_00_voice_1:
	%SeqInstrument($05)
	%SeqVolume($C8)
	%SeqPan($04)
	db $08,$C9
	db $0C,$7F,$A8
	%SeqPitchSlide($02, $04, $B4)
	db $07,$A8
	%SeqPitchSlide($00, $05, $AD)
	db $04,$A8
	%SeqPitchSlide($00, $04, $AD)
	db $05,$A8
	%SeqPitchSlide($00, $05, $AD)
	db $08,$A8
	%SeqPitchSlide($00, $06, $AD)
	db $04,$A8
	%SeqPitchSlide($00, $04, $AD)
	db $03,$A8
	%SeqPitchSlide($00, $03, $AD)
	db $06,$A8
	%SeqPitchSlide($00, $05, $AD)
	db $07,$A8
	%SeqPitchSlide($00, $05, $AD)
	db $05,$A8
	%SeqPitchSlide($00, $05, $AD)
	db $04,$A8
	%SeqPitchSlide($00, $04, $AD)
	db $06,$A8
	%SeqPitchSlide($00, $05, $AD)
	db $05,$C9
DATA_1C_song_08_pattern_00_voice_2:
	%SeqInstrument($05)
	%SeqVolume($C8)
	%SeqPan($12)
	db $04,$C9
	db $06,$7F,$9E
	%SeqPitchSlide($02, $04, $9F)
	db $9E
	%SeqPitchSlide($00, $05, $A1)
	db $08,$9E
	%SeqPitchSlide($00, $05, $A2)
	db $06,$9E
	%SeqPitchSlide($00, $05, $A3)
	db $08,$9E
	%SeqPitchSlide($00, $05, $A4)
	db $06,$9E
	%SeqPitchSlide($00, $05, $A5)
	db $08,$9E
	%SeqPitchSlide($00, $05, $A6)
	db $06,$9E
	%SeqPitchSlide($00, $05, $A7)
	db $9E
	%SeqPitchSlide($00, $05, $A8)
	db $08,$9E
	%SeqPitchSlide($00, $05, $A9)
	db $06,$9E
	%SeqPitchSlide($00, $05, $AA)
	db $9E
	%SeqPitchSlide($00, $05, $AB)
DATA_1C_song_08_pattern_00_voice_3:
	%SeqInstrument($05)
	%SeqVolume($C8)
	%SeqPan($0C)
	db $02,$C9
	db $04,$7F,$AC
	%SeqPitchSlide($02, $04, $B4)
	db $07,$AC
	%SeqPitchSlide($00, $05, $AD)
	db $04,$AC
	%SeqPitchSlide($00, $04, $A9)
	db $05,$AC
	%SeqPitchSlide($00, $05, $AD)
	db $08,$AC
	%SeqPitchSlide($00, $06, $A9)
	db $04,$AC
	%SeqPitchSlide($00, $04, $AD)
	db $03,$AC
	%SeqPitchSlide($00, $03, $A9)
	db $06,$AC
	%SeqPitchSlide($00, $05, $AD)
	db $07,$AC
	%SeqPitchSlide($00, $05, $A9)
	db $05,$AC
	%SeqPitchSlide($00, $05, $AD)
	db $04,$AC
	%SeqPitchSlide($00, $04, $A9)
	db $06,$AC
	%SeqPitchSlide($00, $05, $AD)
	db $13,$C9
	%SeqEnd()
DATA_1C_song_03:	; Level Start
	dw DATA_1C_song_03_pattern_00
	%PhraseEnd()
DATA_1C_song_03_pattern_00:
	%Pattern(DATA_1C_song_03_pattern_00_voice_0, DATA_1C_song_03_pattern_00_voice_1, DATA_1C_song_03_pattern_00_voice_2, $0000, $0000, $0000, $0000, $0000)
DATA_1C_song_03_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqMasterVolume($E6)
	%SeqTempo($19)
	%SeqInstrument($02)
	%SeqVolume($C8)
	%SeqPan($0C)
	%SeqPitchEnvelopeTo($02, $04, $FB)
	db $1E,$C9
	db $0C,$7F,$9A
	db $07,$19,$97
	db $06,$37,$98
	db $0C,$7F,$9A
	db $06,$7B,$97
	db $06,$29,$98
	db $06,$3F,$9A
	db $06,$39,$97
	db $05,$15,$97
	db $1E,$7F,$9A
	%SeqEnd()
DATA_1C_song_03_pattern_00_voice_1:
	%SeqInstrument($02)
	%SeqVolume($C8)
	%SeqPan($08)
	db $1E,$C9
	db $18,$7F,$90,$90
	db $12,$90
	db $1E,$90
DATA_1C_song_03_pattern_00_voice_2:
	%SeqInstrument($11)
	%SeqVolume($C8)
	%SeqPan($0A)
	db $1E,$C9
	db $18,$7F,$85
	db $18,$1B,$85
	db $0C,$7F,$85
	db $06,$C9
	db $1E,$85
	%SeqEnd()
DATA_1C_song_04:	; Game Over
	dw DATA_1C_song_04_pattern_00
	%PhraseEnd()
DATA_1C_song_04_pattern_00:
	%Pattern(DATA_1C_song_04_pattern_00_voice_0, DATA_1C_song_04_pattern_00_voice_1, DATA_1C_song_04_pattern_00_voice_2, DATA_1C_song_04_pattern_00_voice_3, DATA_1C_song_04_pattern_00_voice_4, DATA_1C_song_04_pattern_00_voice_5, DATA_1C_song_04_pattern_00_voice_6, DATA_1C_song_04_pattern_00_voice_7)
DATA_1C_song_04_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($1D)
	%SeqMasterVolume($FA)
	%SeqInstrument($13)
	%SeqPan($09)
	%SeqVolume($DC)
	db $32,$53,$A6
	db $2E,$77,$A8
	db $5A,$C9
	db $06,$7A,$9F
	db $10,$34,$C8
	db $10,$64,$A6
	db $0D,$36,$A6
	db $0B,$35,$A6
	db $0A,$48,$9C
	db $0B,$46,$A6
	db $0D,$37,$9C
	db $06,$68,$93
	db $05,$C9
	db $0D,$49,$A4
	db $0C,$28,$9E
	db $15,$29,$9D
	db $0F,$2A,$96
	db $07,$7A,$8F
	db $17,$C9
	%SeqCall(DATA_1C_song_04_sub_00, $01)
	%SeqEnd()
DATA_1C_song_04_pattern_00_voice_1:
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($DC)
	db $24,$C9
	db $3C,$5A,$A6
	db $43,$C9
	db $1D,$6B,$9D
	db $0D,$C9
	db $0F,$56,$9C
	db $0E,$38,$9C
	db $0A,$59,$9C
	db $0D,$36,$A6
	db $07,$53,$A2
	db $0E,$35,$A2
	db $0A,$58,$A6
	db $04,$C9
	db $0C,$67,$93
	db $0D,$69,$93
	db $0E,$49,$93
	db $14,$39,$96
	db $21,$3A,$91
	db $30,$C9
	db $30,$79,$BE
	db $46,$C8
	db $1A,$C9
DATA_1C_song_04_pattern_00_voice_2:
	%SeqInstrument($13)
	%SeqPan($09)
	%SeqVolume($DC)
	db $02,$C9
	db $14,$54,$A8
	db $4A,$C9
	db $1F,$C9
	db $3B,$5A,$A1
	db $06,$7A,$9C
	db $15,$54,$C8
	db $0D,$34,$9C
	db $0D,$59,$9C
	db $0C,$75,$93
	db $0B,$56,$A6
	db $05,$78,$9C,$C9
	db $0A,$56,$A6
	db $06,$78,$9C
	db $09,$C9
	db $0E,$39,$A2
	db $0B,$37,$9D
	db $14,$3A,$9B
	db $2A,$93
	db $2E,$C9
	db $04,$74,$BB
	db $2E,$C9
	db $18,$C9,$C9,$C9,$C9
DATA_1C_song_04_pattern_00_voice_3:
	%SeqInstrument($13)
	%SeqPan($0A)
	%SeqVolume($DC)
	db $14,$C9
	db $14,$5A,$A7
	db $38,$C9
	db $30,$C9
	db $2A,$5B,$9F
	db $06,$7A,$A2
	db $18,$C8
	db $04,$69,$A6
	db $0B,$C9
	db $09,$36,$A6
	db $0F,$38,$9C
	db $09,$57,$9C
	db $0C,$56,$A6
	db $09,$59,$9C
	db $03,$76,$A6
	db $0D,$59,$C8,$9F
	db $0B,$39,$9B
	db $16,$5A,$93
	db $25,$3C,$92
	db $2E,$C9
	db $04,$74,$BA
	db $2E,$C9
	db $18,$C9,$C9,$C9,$C9
DATA_1C_song_04_pattern_00_voice_4:
	%SeqInstrument($13)
	%SeqPan($09)
	%SeqVolume($F0)
	db $03,$C9
	db $11,$6F,$AB
	db $0F,$AB
	db $2E,$6D,$AB
	db $0F,$65,$AD
	db $01,$78,$C8
	db $11,$AB
	db $0D,$64,$A4
	db $11,$4A,$A7
	db $13,$4C,$A7
	db $18,$A7
	db $05,$7B,$A6
	db $60,$C8,$C9
	%SeqCall(DATA_1C_song_04_sub_00, $01)
DATA_1C_song_04_pattern_00_voice_5:
	%SeqInstrument($13)
	%SeqPan($0B)
	%SeqVolume($DC)
	db $32,$C9
	db $2E,$7F,$B0
	db $1F,$C9
	db $12,$69,$91
	db $12,$6C,$8F
	db $18,$8D
	db $05,$7C,$98
	db $39,$68,$C8
	db $06,$98
	db $0A,$6A,$98
	db $0A,$64,$98
	db $0A,$5A,$98
	db $03,$7A,$98
	db $09,$5A,$C8
	db $0E,$98,$98
	db $0A,$57,$98
	db $04,$7A,$98
	db $2D,$C8
	%SeqCall(DATA_1C_song_04_sub_00, $01)
DATA_1C_song_04_pattern_00_voice_6:
	%SeqInstrument($13)
	%SeqPan($0C)
	%SeqVolume($F0)
	db $01,$C9
	db $12,$77,$A2
	db $10,$7A,$A1
	db $0E,$A0
	db $2F,$7B,$9F
	db $1F,$77,$9E
	db $12,$49,$9D
	db $12,$4A,$9B
	db $18,$4C,$99
	db $05,$7B,$8C
	db $45,$69,$C8
	db $09,$59,$8C
	db $0A,$5A,$8C
	db $08,$7A,$8C
	db $10,$69,$C8
	db $1B,$8C
	db $1D,$56,$8C
	db $18,$76,$8C
	db $60,$C8
	db $2D,$C8
	db $33,$C9
DATA_1C_song_04_pattern_00_voice_7:
	%SeqInstrument($13)
	%SeqPan($0A)
	%SeqVolume($DC)
	db $01,$C9
	db $14,$62,$A7
	db $4B,$C9
	db $57,$C9
	db $09,$52,$93
	db $2D,$C9
	db $07,$A2,$A2
	db $25,$42,$A2
	db $60,$C9
	db $2E,$C9
	db $32,$72,$B4
	db $2B,$C8
	db $35,$C9
	%SeqEnd()
DATA_1C_song_04_sub_00:
	db $18,$C9,$C9,$C9,$C9,$C9,$C9,$C9,$C9
	%SeqEnd()
DATA_1C_song_05:	; Goal
	dw DATA_1C_song_05_pattern_00
	%PhraseEnd()
DATA_1C_song_05_pattern_00:
	%Pattern(DATA_1C_song_05_pattern_00_voice_0, DATA_1C_song_05_pattern_00_voice_1, DATA_1C_song_05_pattern_00_voice_2, $0000, DATA_1C_song_05_pattern_00_voice_4, DATA_1C_song_05_pattern_00_voice_5, DATA_1C_song_05_pattern_00_voice_6, DATA_1C_song_05_pattern_00_voice_7)
DATA_1C_song_05_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($1F)
	%SeqMasterVolume($DC)
	%SeqMasterVolumeFade($58, $F0)
	%SeqInstrument($0A)
	%SeqPan($0E)
	%SeqVolume($DC)
	%SeqFineTune($00)
	%SeqVibrato($10, $17, $1E)
	db $16,$4A,$A6
	db $17,$A9
	db $15,$AE
	db $16,$3C,$B2
	db $08,$4F,$B5
	db $20,$C9
	db $20,$7B,$B7
	%SeqMasterVolumeFade($64, $8C)
	db $C8,$C8,$C8
	db $20,$58,$C8
	%SeqEnd()
DATA_1C_song_05_pattern_00_voice_1:
	%SeqInstrument($0A)
	%SeqPan($0C)
	%SeqVolume($DC)
	%SeqFineTune($00)
	%SeqVibrato($12, $19, $14)
	db $15,$4A,$9D
	db $17,$4C,$A2
	db $15,$4B,$A6
	db $19,$3C,$A9
	db $06,$6F,$B0
	db $24,$C9
	db $3C,$7B,$B2
	db $20,$C8,$C8
	db $20,$58,$C8
DATA_1C_song_05_pattern_00_voice_2:
	%SeqInstrument($0A)
	%SeqPan($0A)
	%SeqVolume($DE)
	%SeqFineTune($00)
	%SeqVibrato($10, $1C, $14)
	db $15,$5A,$A2
	db $17,$4A,$A6,$A9
	db $15,$4D,$AE
	db $08,$5F,$A6
	db $21,$C9
	db $3F,$7C,$A8
	db $20,$C8,$C8
	db $20,$58,$C8
DATA_1C_song_05_pattern_00_voice_4:
	%SeqInstrument($12)
	%SeqPan($06)
	%SeqVolume($8C)
	%SeqVibrato($10, $18, $1E)
	db $58,$7F,$A2
	db $08,$A1
	db $20,$C9
	db $40,$9F
	db $20,$C8,$C8
	db $20,$58,$C8
DATA_1C_song_05_pattern_00_voice_5:
	%SeqInstrument($0A)
	%SeqPan($08)
	%SeqVolume($DC)
	%SeqVibrato($0E, $17, $19)
	db $16,$2B,$9F
	db $17,$2C,$9F
	db $16,$1C,$9F
	db $15,$2C,$9F
	db $08,$2F,$9A
	db $06,$C9
	db $0C,$1B,$9A
	db $0D,$1C,$99
	db $41,$7A,$98
	db $20,$C8,$C8
	db $20,$58,$C8
DATA_1C_song_05_pattern_00_voice_6:
	%SeqInstrument($12)
	%SeqPan($0D)
	%SeqVolume($8C)
	%SeqVibrato($14, $17, $28)
	db $58,$7F,$9F
	db $08,$9D
	db $20,$C9
	db $40,$9C
	db $20,$C8,$C8
	db $20,$58,$C8
DATA_1C_song_05_pattern_00_voice_7:
	%SeqInstrument($0A)
	%SeqPan($07)
	%SeqVolume($A0)
	%SeqFineTune($00)
	%SeqVibrato($0E, $17, $1E)
	db $04,$C9
	db $16,$4A,$A6
	db $17,$A9
	db $15,$AE
	db $16,$3C,$B2
	db $08,$4F,$B5
	db $20,$C9
	db $40,$7B,$B7
	db $20,$C8,$C8
	db $1C,$58,$C8
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_KeptSongs)
DATA_1C_song_06:	; Score
	dw DATA_1C_song_06_pattern_00
DATA_1C_song_06_loop:
	dw DATA_1C_song_06_pattern_01
	dw DATA_1C_song_06_pattern_02
	dw DATA_1C_song_06_pattern_03
	dw DATA_1C_song_06_pattern_04
	%PhraseLoop($00FF, DATA_1C_song_06_loop)
	%PhraseEnd()
DATA_1C_song_06_pattern_01:
	%Pattern(DATA_1C_song_06_pattern_01_voice_0, DATA_1C_song_06_pattern_01_voice_1, DATA_1C_song_06_pattern_01_voice_2, DATA_1C_song_06_pattern_01_voice_3, DATA_1C_song_06_pattern_01_voice_4, DATA_1C_song_06_pattern_01_voice_5, DATA_1C_song_06_pattern_01_voice_6, DATA_1C_song_06_pattern_01_voice_7)
DATA_1C_song_06_pattern_02:
	%Pattern(DATA_1C_song_06_pattern_02_voice_0, DATA_1C_song_06_pattern_02_voice_1, DATA_1C_song_06_pattern_02_voice_2, DATA_1C_song_06_pattern_02_voice_3, DATA_1C_song_06_pattern_02_voice_4, DATA_1C_song_06_pattern_02_voice_5, DATA_1C_song_06_pattern_02_voice_6, DATA_1C_song_06_pattern_02_voice_7)
DATA_1C_song_06_pattern_03:
	%Pattern(DATA_1C_song_06_pattern_03_voice_0, DATA_1C_song_06_pattern_03_voice_1, DATA_1C_song_06_pattern_03_voice_2, DATA_1C_song_06_pattern_03_voice_3, DATA_1C_song_06_pattern_03_voice_4, DATA_1C_song_06_pattern_03_voice_5, DATA_1C_song_06_pattern_03_voice_6, DATA_1C_song_06_pattern_03_voice_7)
DATA_1C_song_06_pattern_04:
	%Pattern(DATA_1C_song_06_pattern_04_voice_0, DATA_1C_song_06_pattern_04_voice_1, DATA_1C_song_06_pattern_04_voice_2, DATA_1C_song_06_pattern_04_voice_3, DATA_1C_song_06_pattern_04_voice_4, DATA_1C_song_06_pattern_04_voice_5, DATA_1C_song_06_pattern_04_voice_6, DATA_1C_song_06_pattern_04_voice_7)
DATA_1C_song_06_pattern_00:
	%Pattern(DATA_1C_song_06_pattern_00_voice_0, DATA_1C_song_06_pattern_00_voice_1, DATA_1C_song_06_pattern_00_voice_2, DATA_1C_song_06_pattern_00_voice_3, DATA_1C_song_06_pattern_00_voice_4, DATA_1C_song_06_pattern_00_voice_5, DATA_1C_song_06_pattern_00_voice_6, $0000)
DATA_1C_song_06_pattern_01_voice_0:
	%SeqInstrument($0A)
	%SeqPan($0B)
	%SeqVolume($C8)
	%SeqVibrato($12, $14, $14)
	db $16,$5B,$AD
	db $0E,$19,$AC
	db $18,$69,$AD
	db $0C,$49,$AE
	db $0B,$19,$AF
	db $0D,$1A,$B0
	%SeqCall(DATA_1C_song_06_sub_00, $01)
	db $60,$58,$C8
	%SeqEnd()
DATA_1C_song_06_pattern_01_voice_1:
	%SeqInstrument($0A)
	%SeqPan($0A)
	%SeqVolume($FA)
	db $0C,$4B,$91
	db $0C,$26,$9D
	db $0C,$4C,$8C
	db $0C,$2B,$9D
	db $0C,$2A,$91,$9D
	db $0C,$2C,$8C
	db $0C,$2A,$9D
	db $0C,$2C,$91
	db $0C,$2A,$9D
	db $0C,$2C,$8C
	db $0C,$2A,$9D
	db $0C,$2C,$91
	db $0C,$2B,$9D
	db $0C,$3C,$8C
	db $0C,$2B,$9D
	db $0C,$2C,$91
	db $0C,$2A,$9D
	db $0C,$3C,$8C
	db $0C,$2C,$9D
	db $0C,$2B,$91
	db $0C,$2A,$9D
	db $0C,$4B,$8C
	db $0C,$2B,$9D
	db $0C,$3C,$93
	db $0C,$2C,$9F
	db $0C,$3C,$8C
	db $0C,$2C,$9F
	db $0C,$2B,$93,$9F
	db $0C,$4B,$8C
	db $0C,$2C,$9F
DATA_1C_song_06_pattern_01_voice_2:
	%SeqInstrument($0A)
	%SeqPan($0C)
	%SeqVolume($F0)
	db $0C,$C9
	db $0C,$2C,$A1,$C9
	db $0C,$2B,$A1,$C9
	db $0C,$2A,$A1,$C9,$A1,$C9,$A1,$C9,$A1,$C9
	db $0C,$2B,$A1,$C9,$A1,$C9
	db $0C,$2A,$A1,$C9
	db $0C,$2C,$A1,$C9
	db $0C,$2A,$A1,$C9
	db $0C,$2B,$A1,$C9
	db $0C,$2C,$A2,$C9,$A2,$C9
	db $0C,$2B,$A2,$C9
	db $0C,$2C,$A2
DATA_1C_song_06_pattern_01_voice_3:
	%SeqInstrument($0E)
	%SeqPan($08)
	%SeqVolume($C8)
	db $16,$5B,$B4
	db $0E,$19,$B3
	db $18,$69,$B4
	db $0C,$49,$B5
	db $0B,$19,$B6
	db $0D,$1A,$B7
	db $2F,$6C,$B9
	db $31,$5B,$B7
	db $02,$C9
	db $16,$5C,$B9
	db $0C,$1A,$B7
	db $18,$5B,$B9
	db $0C,$4A,$B7
	db $0C,$39,$B4
	db $0B,$3A,$B0
	db $01,$7B,$AF
	db $18,$58,$C8
	%SeqInstrument($13)
	db $06,$7B,$9F
	db $06,$7D,$A2,$A6
	db $06,$7F,$A8,$A2,$A6,$A8,$AB,$A6,$A8,$AB,$AE
DATA_1C_song_06_pattern_01_voice_4:
	%SeqInstrument($0A)
	%SeqPan($0D)
	%SeqVolume($B4)
	%SeqVibrato($10, $14, $17)
	db $17,$5B,$A4
	db $0D,$29,$A3
	db $18,$69,$A4
	db $0C,$2B,$A5
	db $0C,$39,$A6
	db $0C,$1A,$A8
	db $30,$6C,$A9
	db $30,$47,$A9
	db $18,$5C,$A9
	db $0C,$4A,$A8
	db $18,$2B,$A9
	db $0C,$4B,$A8
	db $0C,$59,$A4
	db $0C,$3A,$A3
	db $60,$5A,$A2
DATA_1C_song_06_pattern_01_voice_5:
	%SeqInstrument($02)
	%SeqPan($07)
	%SeqVolume($B4)
	%SeqCall(DATA_1C_song_06_sub_01, $03)
	db $06,$7C,$A0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0,$A0,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$7C,$A0
	db $06,$7B,$A0
DATA_1C_song_06_pattern_01_voice_6:
	%SeqInstrument($02)
	%SeqVolume($B4)
	%SeqPan($0D)
	db $24,$7F,$90
	db $0C,$90
	db $24,$90
	db $0C,$90
	%SeqCall(DATA_1C_song_06_sub_02, $02)
	db $24,$90
	db $0C,$90
	db $18,$90,$90
DATA_1C_song_06_pattern_01_voice_7:
	%SeqInstrument($0A)
	%SeqPan($06)
	%SeqVolume($8C)
	%SeqFineTune($00)
	%SeqVibrato($10, $15, $12)
	db $04,$C9
	db $16,$5B,$AD
	db $0E,$19,$AC
	db $18,$69,$AD
	db $0C,$49,$AE
	db $0B,$19,$AF
	db $0D,$1A,$B0
	%SeqCall(DATA_1C_song_06_sub_00, $01)
	db $5C,$58,$C8
DATA_1C_song_06_pattern_02_voice_0:
	db $19,$6B,$A8
	db $0C,$58,$A7
	db $17,$2A,$A8
	db $0C,$7B,$AB
	db $0C,$49,$AE
	db $0C,$2A,$B2
	%SeqCall(DATA_1C_song_06_sub_03, $01)
	db $60,$59,$AD
	%SeqEnd()
DATA_1C_song_06_pattern_02_voice_1:
	db $0C,$2B,$93
	db $0C,$2C,$9F
	db $0C,$3C,$8C
	db $0C,$2B,$9F
	db $0C,$2C,$93
	db $0C,$2B,$9F
	db $0C,$3B,$8C
	db $0C,$2B,$9F,$93
	db $0C,$2C,$9F
	db $0C,$3C,$8C
	db $0C,$2B,$9F
	db $0C,$2C,$93
	db $0C,$2B,$9F
	db $0C,$3C,$8C
	db $0C,$2B,$9F
	db $0C,$2C,$93
	db $0C,$2B,$9F
	db $0C,$3C,$8C
	db $0C,$2C,$9F
	db $0C,$3B,$93
	db $0C,$2C,$9F
	db $0C,$4C,$8C
	db $0C,$2B,$9F
	db $0C,$2A,$91
	db $0C,$2B,$9D
	db $0C,$4C,$8C
	db $0C,$2B,$9D
	db $0C,$2A,$91,$9D
	db $0C,$4B,$8C
	db $0C,$2B,$9D
DATA_1C_song_06_pattern_02_voice_2:
	db $0C,$C9
	db $0C,$2C,$A2,$C9
	db $0C,$2B,$A2,$C9,$A2,$C9,$A2,$C9
	db $0C,$2C,$A2,$C9
	db $0C,$2B,$A2,$C9,$A2,$C9,$A2,$C9,$A2,$C9
	db $0C,$2C,$A2,$C9,$A2,$C9
	db $0C,$2B,$A2,$C9,$A1,$C9,$A1,$C9
	db $0C,$2A,$A1,$C9
	db $0C,$2B,$A1
DATA_1C_song_06_pattern_02_voice_3:
	%SeqInstrument($0E)
	db $19,$6B,$AF
	db $0C,$58,$AE
	db $17,$2A,$AF
	db $0C,$7B,$B2
	db $0C,$49,$B5
	db $0C,$2A,$B9
	db $32,$69,$BB
	db $2E,$4B,$B9
	db $18,$6C,$BC
	db $0D,$1A,$BB
	db $17,$3B,$BC
	db $0C,$7A,$BB
	db $0D,$49,$B9
	db $0B,$B7
	db $18,$79,$B4
	%SeqInstrument($13)
	db $06,$7B,$A1,$A4
	db $06,$7D,$A6,$A9
	db $06,$7F,$A4,$A6,$A9,$AD,$A6,$A9,$AD,$B0
DATA_1C_song_06_pattern_02_voice_4:
	db $18,$6B,$9F
	db $0C,$58,$9E
	db $18,$3A,$9F
	db $0C,$7B,$A2
	db $0C,$49,$A6
	db $0C,$3A,$A9
	db $32,$69,$AB
	db $2E,$5B,$A9
	db $18,$6C,$AE
	db $0D,$3A,$AE
	db $17,$3B,$AE
	db $0C,$7A,$AB
	db $0D,$49,$A9
	db $0B,$A8
	db $60,$59,$A4
DATA_1C_song_06_pattern_02_voice_5:
	%SeqCall(DATA_1C_song_06_sub_01, $03)
	db $06,$7C,$A0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0,$A0,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$7C,$A0
	db $06,$7B,$A0
DATA_1C_song_06_pattern_02_voice_6:
	db $24,$7F,$90
	db $0C,$90
	db $24,$90
	db $0C,$90
	%SeqCall(DATA_1C_song_06_sub_02, $02)
	db $24,$90
	db $0C,$90
	db $18,$90,$90
DATA_1C_song_06_pattern_02_voice_7:
	db $04,$C9
	db $19,$6B,$A8
	db $0C,$58,$A7
	db $17,$2A,$A8
	db $0C,$7B,$AB
	db $0C,$49,$AE
	db $0C,$2A,$B2
	%SeqCall(DATA_1C_song_06_sub_03, $01)
	db $5C,$59,$AD
DATA_1C_song_06_pattern_03_voice_0:
	db $19,$5B,$AD
	db $0D,$38,$AC
	db $17,$1A,$AD
	db $0B,$58,$AE
	db $0C,$AF
	db $0C,$3A,$B0
	db $30,$7B,$B2
	db $2F,$4A,$B0
	db $01,$7B,$A9
	db $0B,$C8
	db $0D,$4A,$AD
	db $0B,$1A,$B0
	db $19,$2B,$B5
	db $0D,$5C,$B9
	db $17,$39,$B7
	db $5F,$5A,$B5
	db $01,$7C,$B7
	%SeqEnd()
DATA_1C_song_06_pattern_03_voice_1:
	db $0C,$2B,$91
	db $0C,$2A,$9D
	db $0C,$4C,$8C
	db $0C,$2B,$9D,$91,$9D
	db $0C,$3C,$8C
	db $0C,$2B,$9D,$91,$9D
	db $0C,$4C,$8C
	db $0C,$2B,$9D,$91,$9D
	db $0C,$4C,$8C
	db $0C,$2B,$9D
	db $0C,$3B,$91
	db $0C,$2B,$9D
	db $0C,$4C,$8C
	db $0C,$2B,$9D
	db $0C,$3B,$91,$9D
	db $0C,$4B,$8C
	db $0C,$2B,$9D
	db $0C,$3B,$96
	db $0C,$2A,$A2
	db $0C,$4B,$91
	db $0C,$2B,$A2
	db $0C,$3B,$96
	db $0C,$2B,$A2
	db $0C,$3A,$91
	db $0C,$2B,$A2
DATA_1C_song_06_pattern_03_voice_2:
	db $0C,$C9
	db $0C,$2A,$A1,$C9
	db $0C,$2B,$A1,$C9,$A1,$C9,$A1,$C9,$A1,$C9,$A1,$C9,$A1,$C9,$A1,$C9
	db $A1,$C9,$A1,$C9
	db $0C,$3B,$A1,$C9
	db $0C,$2B,$A1,$C9
	db $0C,$2A,$A6,$C9
	db $0C,$2B,$A6,$C9,$A6,$C9,$A6
DATA_1C_song_06_pattern_03_voice_3:
	%SeqInstrument($10)
	%SeqVolume($C8)
	%SeqPan($06)
	%SeqVibrato($10, $14, $17)
	db $18,$5B,$B9
	db $0C,$58,$B8
	db $18,$1A,$B9
	db $0C,$3B,$BA
	db $0C,$58,$BB
	db $0C,$3A,$BC
	db $2F,$7B,$BE
	db $31,$4A,$BC
	db $0C,$7B,$B5
	db $0C,$4A,$B9
	db $0B,$3A,$BC
	db $19,$2B,$C1
	db $0D,$5C,$C5
	db $17,$39,$C3
	db $60,$5A,$C1
DATA_1C_song_06_pattern_03_voice_4:
	db $19,$5B,$A4
	db $0D,$38,$A3
	db $17,$1A,$A4
	db $0B,$58,$A5
	db $0C,$A6
	db $0C,$3A,$A8
	db $2F,$7B,$A9
	db $30,$4A,$A9
	db $01,$7B,$A1
	db $0B,$C8
	db $0D,$4A,$A4
	db $0B,$1A,$A9
	db $19,$2B,$AD
	db $0D,$5C,$B0
	db $17,$39,$B0
	db $5F,$5A,$AE
	db $01,$70,$AF
DATA_1C_song_06_pattern_03_voice_5:
	%SeqCall(DATA_1C_song_06_sub_01, $03)
	db $06,$7C,$A0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0,$A0,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$7C,$A0
	db $06,$7B,$A0
DATA_1C_song_06_pattern_03_voice_6:
	db $24,$7F,$90
	db $0C,$90
	db $24,$90
	db $0C,$90
	%SeqCall(DATA_1C_song_06_sub_02, $02)
	db $24,$90
	db $0C,$90
	db $18,$90,$90
DATA_1C_song_06_pattern_03_voice_7:
	%SeqInstrument($12)
	%SeqPan($11)
	%SeqVolume($A0)
	%SeqVibrato($12, $14, $15)
	db $30,$7F,$9D
	db $18,$98,$95
	db $24,$91
	db $0C,$90,$91,$95,$98,$9C
	db $30,$9D
	db $18,$98,$95
	db $48,$96
	db $0C,$95,$96
DATA_1C_song_06_pattern_04_voice_0:
	db $18,$7B,$C8
	db $0D,$1B,$B5
	db $18,$3B,$B7
	db $0C,$6C,$B5
	db $0B,$7A,$B7
	db $0B,$39,$B8
	db $01,$7B,$B9
	db $17,$69,$C8
	db $0D,$49,$B8
	db $18,$2A,$B9
	db $0C,$7A,$BA
	db $18,$2C,$B6
	db $18,$5B,$B9
	db $0D,$19,$B2
	db $18,$3A,$B9
	db $0C,$19,$B2
	db $17,$4B,$B7
	db $42,$7B,$B5
	db $1E,$C9
	%SeqEnd()
DATA_1C_song_06_pattern_04_voice_1:
	db $0C,$4C,$97
	db $0C,$2B,$A3
	db $0C,$4A,$91
	db $0C,$2C,$A3
	db $0C,$4C,$97
	db $0C,$2C,$A3
	db $0C,$5B,$91
	db $0C,$2C,$A3
	db $0C,$4C,$98
	db $0C,$2C,$A4
	db $0C,$4C,$91
	db $0C,$2C,$A4
	db $0C,$3B,$9A
	db $0C,$2B,$A6
	db $0C,$4C,$9E
	db $0C,$27,$A6
	db $0C,$2A,$93
	db $0C,$2C,$A2
	db $0C,$3C,$9A
	db $0C,$2C,$A2
	db $0C,$3C,$8C
	db $0C,$2C,$9F
	db $0C,$4C,$93
	db $0C,$2C,$9F
	db $0C,$3B,$91
	db $0C,$2B,$9D
	db $0C,$3C,$8C
	db $0C,$2C,$9D
	db $0C,$3B,$91
	db $0C,$2B,$9D
	db $0C,$3C,$8C
	db $05,$6C,$9D
	db $07,$C9
DATA_1C_song_06_pattern_04_voice_2:
	db $0C,$C9
	db $0C,$2B,$A6,$C9
	db $0C,$2C,$A6,$C9,$A6,$C9,$A6,$C9,$A9,$C9,$A9,$C9
	db $0C,$2B,$A1,$C9
	db $0C,$27,$A1,$C9
	db $0C,$2C,$A6,$C9,$A6,$C9,$A4,$C9,$A4,$C9
	db $0C,$2B,$A1,$C9
	db $0C,$2C,$A1,$C9
	db $0C,$2B,$A1,$C9
	db $05,$6C,$A1
	db $07,$C9
DATA_1C_song_06_pattern_04_voice_3:
	db $18,$78,$C3
	db $0D,$1B,$C1
	db $18,$3B,$C3
	db $0C,$6C,$C1
	db $0B,$7A,$C3
	db $0B,$39,$C4
	db $01,$7B,$C5
	db $17,$69,$C8
	db $0D,$49,$C4
	db $18,$2A,$C5
	db $0C,$7A,$C6
	db $18,$2C,$C2
	db $18,$5B,$C5
	db $0D,$19,$BE
	db $18,$3A,$C5
	db $0C,$19,$BE
	db $17,$4B,$C3
	db $42,$7B,$C1
	db $1E,$C9
DATA_1C_song_06_pattern_04_voice_4:
	db $18,$7B,$AF
	db $0D,$1B,$AD
	db $18,$3B,$AF
	db $0C,$6C,$AD
	db $0B,$7A,$AF
	db $0B,$39,$B0
	db $01,$7B,$B0
	db $17,$69,$C8
	db $0D,$49,$AF
	db $18,$2A,$B0
	db $0C,$7A,$B2
	db $18,$2C,$B0
	db $18,$5B,$B0
	db $0D,$19,$AE
	db $18,$3A,$B0
	db $0C,$19,$A8
	db $17,$4B,$AE
	db $42,$7B,$AD
	db $1E,$C9
DATA_1C_song_06_pattern_04_voice_5:
	%SeqCall(DATA_1C_song_06_sub_01, $03)
	db $06,$7C,$A0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0,$A0,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$7C,$A0
	db $06,$7B,$A0
DATA_1C_song_06_pattern_04_voice_6:
	db $24,$7F,$90
	db $0C,$90
	db $24,$90
	db $0C,$90
	%SeqCall(DATA_1C_song_06_sub_02, $02)
	db $24,$90
	db $0C,$90
	db $18,$90,$90
DATA_1C_song_06_pattern_04_voice_7:
	db $48,$7F,$97
	db $0C,$96,$97
	db $24,$98
	db $0C,$99
	db $18,$9A,$95
	db $24,$96
	db $0C,$93
	db $18,$98,$90
	db $0C,$91
	db $06,$90,$8E
	db $0C,$8C
	db $06,$8E,$90
	db $30,$91
DATA_1C_song_06_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($21)
	%SeqMasterVolume($F0)
	%SeqInstrument($0A)
	%SeqPan($0E)
	%SeqVolume($DC)
	%SeqVibrato($12, $14, $14)
	db $18,$7B,$B7,$B7,$B7,$B7
	%SeqEnd()
DATA_1C_song_06_pattern_00_voice_1:
	%SeqInstrument($0A)
	%SeqPan($0C)
	%SeqVolume($DC)
	%SeqVibrato($12, $19, $14)
	db $18,$7B,$B2,$B2,$B2,$B2
DATA_1C_song_06_pattern_00_voice_2:
	%SeqInstrument($0A)
	%SeqPan($0A)
	%SeqVolume($DC)
	%SeqVibrato($10, $1C, $14)
	db $18,$C9
	db $18,$7C,$A8,$A8,$A8
DATA_1C_song_06_pattern_00_voice_3:
	%SeqInstrument($0A)
	%SeqPan($08)
	%SeqVolume($DC)
	%SeqVibrato($0E, $17, $19)
	db $18,$5D,$9F
	db $18,$3D,$98,$9A
	db $18,$7D,$9C
DATA_1C_song_06_pattern_00_voice_4:
	%SeqInstrument($12)
	%SeqPan($06)
	%SeqVolume($78)
	%SeqVibrato($10, $18, $1E)
	db $18,$7F,$A2,$9F,$A1,$A2
DATA_1C_song_06_pattern_00_voice_5:
	%SeqInstrument($0A)
	%SeqPan($07)
	%SeqVolume($8C)
	%SeqFineTune($00)
	%SeqVibrato($0E, $17, $1E)
	db $18,$5D,$AB
	db $18,$7B,$A4,$A6,$A8
DATA_1C_song_06_pattern_00_voice_6:
	%SeqInstrument($12)
	%SeqPan($0D)
	%SeqVolume($78)
	%SeqVibrato($14, $17, $28)
	db $18,$7F,$9D,$9C,$9D,$9F
	%SeqEnd()
DATA_1C_song_06_sub_00:
	db $2F,$6C,$B2
	db $31,$5B,$B0
	db $02,$C9
	db $16,$5C,$B2
	db $0C,$1A,$B0
	db $18,$5B,$B2
	db $0C,$4A,$B0
	db $0C,$39,$AD
	db $0B,$3A,$A9
	db $01,$7B,$A8
	%SeqEnd()
DATA_1C_song_06_sub_01:
	db $06,$7C,$A0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0,$A0,$A0
	db $06,$7C,$A0
	db $06,$7B,$A0
	db $06,$35,$A0
	db $06,$7B,$A0
	db $06,$3F,$B0
	db $06,$7B,$A0
	db $06,$7C,$A0
	db $06,$7B,$A0
	%SeqEnd()
DATA_1C_song_06_sub_02:
	db $24,$90
	db $0C,$90
	db $24,$90
	db $0C,$90
	%SeqEnd()
DATA_1C_song_06_sub_03:
	db $32,$69,$B4
	db $2E,$4B,$B2
	db $18,$6C,$B5
	db $0D,$1A,$B4
	db $17,$3B,$B5
	db $0C,$7A,$B4
	db $0D,$49,$B2
	db $0B,$B0
	%SeqEnd()
DATA_1C_song_02:	; Powerful Infant
	dw DATA_1C_song_02_pattern_00
	dw DATA_1C_song_02_pattern_01
	dw DATA_1C_song_02_pattern_02
	dw DATA_1C_song_02_pattern_03
DATA_1C_song_02_loop:
	dw DATA_1C_song_02_pattern_04
	dw DATA_1C_song_02_pattern_05
	dw DATA_1C_song_02_pattern_06
	dw DATA_1C_song_02_pattern_07
	%PhraseLoop($00FF, DATA_1C_song_02_loop)
	%PhraseEnd()
DATA_1C_song_02_pattern_01:
	%Pattern(DATA_1C_song_02_pattern_01_voice_0, DATA_1C_song_02_pattern_01_voice_1, DATA_1C_song_02_pattern_01_voice_2, DATA_1C_song_02_pattern_01_voice_3, DATA_1C_song_02_pattern_01_voice_4, $0000, DATA_1C_song_02_pattern_01_voice_6, DATA_1C_song_02_pattern_01_voice_7)
DATA_1C_song_02_pattern_02:
	%Pattern(DATA_1C_song_02_pattern_02_voice_0, DATA_1C_song_02_pattern_02_voice_1, DATA_1C_song_02_pattern_02_voice_2, DATA_1C_song_02_pattern_02_voice_3, DATA_1C_song_02_pattern_02_voice_4, DATA_1C_song_02_pattern_02_voice_5, DATA_1C_song_02_pattern_02_voice_6, DATA_1C_song_02_pattern_02_voice_7)
DATA_1C_song_02_pattern_00:
	%Pattern(DATA_1C_song_02_pattern_00_voice_0, DATA_1C_song_02_pattern_00_voice_1, $0000, DATA_1C_song_02_pattern_00_voice_3, DATA_1C_song_02_pattern_00_voice_4, $0000, DATA_1C_song_02_pattern_00_voice_6, $0000)
DATA_1C_song_02_pattern_04:
	%Pattern(DATA_1C_song_02_pattern_04_voice_0, DATA_1C_song_02_pattern_04_voice_1, DATA_1C_song_02_pattern_04_voice_2, DATA_1C_song_02_pattern_04_voice_3, DATA_1C_song_02_pattern_04_voice_4, DATA_1C_song_02_pattern_04_voice_5, DATA_1C_song_02_pattern_04_voice_6, DATA_1C_song_02_pattern_04_voice_7)
DATA_1C_song_02_pattern_06:
	%Pattern(DATA_1C_song_02_pattern_06_voice_0, DATA_1C_song_02_pattern_06_voice_1, DATA_1C_song_02_pattern_06_voice_2, DATA_1C_song_02_pattern_06_voice_3, DATA_1C_song_02_pattern_06_voice_4, DATA_1C_song_02_pattern_06_voice_5, DATA_1C_song_02_pattern_06_voice_6, DATA_1C_song_02_pattern_06_voice_7)
DATA_1C_song_02_pattern_07:
	%Pattern(DATA_1C_song_02_pattern_07_voice_0, DATA_1C_song_02_pattern_07_voice_1, DATA_1C_song_02_pattern_07_voice_2, DATA_1C_song_02_pattern_07_voice_3, DATA_1C_song_02_pattern_07_voice_4, DATA_1C_song_02_pattern_07_voice_5, DATA_1C_song_02_pattern_07_voice_6, DATA_1C_song_02_pattern_07_voice_7)
DATA_1C_song_02_pattern_03:
	%Pattern(DATA_1C_song_02_pattern_03_voice_0, DATA_1C_song_02_pattern_03_voice_1, DATA_1C_song_02_pattern_03_voice_2, DATA_1C_song_02_pattern_03_voice_3, DATA_1C_song_02_pattern_03_voice_4, DATA_1C_song_02_pattern_03_voice_5, DATA_1C_song_02_pattern_03_voice_6, DATA_1C_song_02_pattern_03_voice_7)
DATA_1C_song_02_pattern_05:
	%Pattern(DATA_1C_song_02_pattern_05_voice_0, DATA_1C_song_02_pattern_05_voice_1, DATA_1C_song_02_pattern_05_voice_2, DATA_1C_song_02_pattern_05_voice_3, DATA_1C_song_02_pattern_05_voice_4, DATA_1C_song_02_pattern_05_voice_5, DATA_1C_song_02_pattern_05_voice_6, DATA_1C_song_02_pattern_05_voice_7)
DATA_1C_song_02_pattern_01_voice_0:
	%SeqCall(DATA_1C_song_02_sub_00, $01)
	%SeqEnd()
DATA_1C_song_02_pattern_01_voice_1:
	%SeqCall(DATA_1C_song_02_sub_01, $01)
DATA_1C_song_02_pattern_01_voice_2:
	%SeqVolume($8C)
	%SeqInstrument($12)
	%SeqPan($0E)
	db $60,$C9,$C9,$C9
	db $30,$C9
	%SeqVibrato($14, $15, $14)
	db $18,$7F,$AB,$AC
DATA_1C_song_02_pattern_01_voice_3:
	%SeqCall(DATA_1C_song_02_sub_02, $02)
	%SeqCall(DATA_1C_song_02_sub_03, $01)
DATA_1C_song_02_pattern_01_voice_4:
	%SeqCall(DATA_1C_song_02_sub_04, $02)
DATA_1C_song_02_pattern_01_voice_6:
	%SeqCall(DATA_1C_song_02_sub_05, $02)
DATA_1C_song_02_pattern_01_voice_7:
	%SeqVolume($78)
	%SeqInstrument($12)
	%SeqPan($0A)
	db $60,$C9,$C9,$C9
	db $38,$C9
	%SeqVibrato($14, $15, $15)
	db $18,$7F,$AB
	db $10,$AC
DATA_1C_song_02_pattern_02_voice_0:
	%SeqPan($08)
	%SeqCall(DATA_1C_song_02_sub_00, $01)
	%SeqEnd()
DATA_1C_song_02_pattern_02_voice_1:
	%SeqVolume($B4)
	%SeqPan($0D)
	%SeqCall(DATA_1C_song_02_sub_01, $01)
DATA_1C_song_02_pattern_02_voice_2:
	db $60,$7F,$AD
	db $30,$C8,$B4
	db $60,$AF
	db $30,$C8,$AB
DATA_1C_song_02_pattern_02_voice_3:
	%SeqCall(DATA_1C_song_02_sub_02, $02)
	%SeqCall(DATA_1C_song_02_sub_03, $01)
DATA_1C_song_02_pattern_02_voice_4:
	%SeqCall(DATA_1C_song_02_sub_06, $01)
DATA_1C_song_02_pattern_02_voice_5:
	%SeqVolume($8C)
	%SeqInstrument($12)
	%SeqPan($06)
	%SeqVibrato($12, $16, $13)
	db $60,$7F,$A9,$C8,$A8
	db $30,$C8,$C9
DATA_1C_song_02_pattern_02_voice_6:
	%SeqCall(DATA_1C_song_02_sub_05, $02)
DATA_1C_song_02_pattern_02_voice_7:
	db $08,$C9
	db $60,$7F,$AD
	db $30,$C8,$B4
	db $60,$AF
	db $30,$C8
	db $28,$AB
DATA_1C_song_02_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqMasterVolume($C8)
	%SeqTempo($31)
	%SeqVolume($C8)
	%SeqFineTune($00)
	%SeqInstrument($08)
	%SeqPan($08)
	%SeqCall(DATA_1C_song_02_sub_00, $01)
	%SeqEnd()
DATA_1C_song_02_pattern_00_voice_1:
	%SeqVolume($B4)
	%SeqInstrument($08)
	%SeqFineTune($00)
	%SeqPan($0D)
	%SeqCall(DATA_1C_song_02_sub_01, $01)
DATA_1C_song_02_pattern_00_voice_3:
	%SeqVolume($C8)
	%SeqInstrument($04)
	%SeqFineTune($00)
	%SeqCall(DATA_1C_song_02_sub_02, $02)
	%SeqCall(DATA_1C_song_02_sub_03, $01)
DATA_1C_song_02_pattern_00_voice_4:
	%SeqCall(DATA_1C_song_02_sub_04, $02)
DATA_1C_song_02_pattern_00_voice_6:
	%SeqVolume($AA)
	%SeqInstrument($18)
	%SeqPan($04)
	%SeqCall(DATA_1C_song_02_sub_05, $02)
DATA_1C_song_02_pattern_04_voice_0:
	%SeqCall(DATA_1C_song_02_sub_00, $01)
	%SeqEnd()
DATA_1C_song_02_pattern_04_voice_1:
	%SeqCall(DATA_1C_song_02_sub_01, $01)
DATA_1C_song_02_pattern_04_voice_2:
	db $60,$7F,$B2
	db $30,$C8,$B9
	db $60,$B4
	db $30,$B0,$B1
DATA_1C_song_02_pattern_04_voice_3:
	%SeqCall(DATA_1C_song_02_sub_07, $01)
	db $24,$C8
	db $0C,$37,$87
	db $18,$1F,$87
	db $0C,$6F,$8C
	db $0C,$37,$8C
DATA_1C_song_02_pattern_04_voice_4:
	%SeqCall(DATA_1C_song_02_sub_04, $02)
DATA_1C_song_02_pattern_04_voice_5:
	db $60,$7F,$A9,$A6,$A4,$A8
DATA_1C_song_02_pattern_04_voice_6:
	%SeqCall(DATA_1C_song_02_sub_05, $02)
DATA_1C_song_02_pattern_04_voice_7:
	db $08,$C9
	db $60,$7F,$B2
	db $30,$C8
	db $28,$B9
	%SeqVolume($8C)
	db $60,$AF,$AB
DATA_1C_song_02_pattern_06_voice_0:
	%SeqCall(DATA_1C_song_02_sub_00, $01)
	%SeqEnd()
DATA_1C_song_02_pattern_06_voice_1:
	%SeqCall(DATA_1C_song_02_sub_01, $01)
DATA_1C_song_02_pattern_06_voice_2:
	db $48,$7F,$B9
	db $18,$B5
	db $20,$B4,$B2,$B0
	db $60,$AF
	db $30,$AB,$AC
DATA_1C_song_02_pattern_06_voice_3:
	%SeqCall(DATA_1C_song_02_sub_07, $01)
	db $24,$C8
	db $0C,$1F,$93
	db $0C,$4F,$87
	db $0C,$1F,$93
	db $18,$5F,$87
DATA_1C_song_02_pattern_06_voice_4:
	%SeqCall(DATA_1C_song_02_sub_04, $02)
DATA_1C_song_02_pattern_06_voice_5:
	db $60,$7F,$A9
	db $20,$A4,$A3,$A1
	db $60,$9F,$A3
DATA_1C_song_02_pattern_06_voice_6:
	%SeqCall(DATA_1C_song_02_sub_05, $02)
DATA_1C_song_02_pattern_06_voice_7:
	db $60,$7F,$B2
	db $30,$A9,$A8
	db $60,$A6,$A8
DATA_1C_song_02_pattern_07_voice_0:
	%SeqCall(DATA_1C_song_02_sub_00, $01)
	%SeqEnd()
DATA_1C_song_02_pattern_07_voice_1:
	%SeqCall(DATA_1C_song_02_sub_01, $01)
DATA_1C_song_02_pattern_07_voice_2:
	db $60,$7F,$AD
	db $30,$C8,$B4
	db $60,$AF
	db $20,$AF,$B0,$B1
DATA_1C_song_02_pattern_07_voice_3:
	%SeqCall(DATA_1C_song_02_sub_07, $01)
	db $0C,$29,$93
	db $0C,$4F,$93
	db $0C,$29,$93
	db $0C,$4F,$93
	db $0C,$2D,$87,$87
	db $0C,$7F,$87
	%SeqPitchSlide($00, $04, $9F)
	db $0C,$4B,$87
	%SeqPitchSlide($08, $04, $8C)
DATA_1C_song_02_pattern_07_voice_4:
	%SeqCall(DATA_1C_song_02_sub_04, $02)
DATA_1C_song_02_pattern_07_voice_5:
	db $60,$7F,$A6,$A4,$9F,$C8
DATA_1C_song_02_pattern_07_voice_6:
	%SeqCall(DATA_1C_song_02_sub_05, $02)
DATA_1C_song_02_pattern_07_voice_7:
	db $60,$7F,$A9
	db $30,$C8,$B4
	db $60,$A8
	db $20,$C9,$AB,$AA
DATA_1C_song_02_pattern_03_voice_0:
	%SeqCall(DATA_1C_song_02_sub_00, $01)
	%SeqEnd()
DATA_1C_song_02_pattern_03_voice_1:
	%SeqCall(DATA_1C_song_02_sub_01, $01)
DATA_1C_song_02_pattern_03_voice_2:
	db $60,$7F,$AD
	db $30,$C8,$B4
	db $60,$AF
	db $20,$AF,$B0,$B1
DATA_1C_song_02_pattern_03_voice_3:
	%SeqCall(DATA_1C_song_02_sub_02, $02)
	%SeqCall(DATA_1C_song_02_sub_03, $01)
DATA_1C_song_02_pattern_03_voice_4:
	%SeqCall(DATA_1C_song_02_sub_06, $01)
DATA_1C_song_02_pattern_03_voice_5:
	db $60,$7F,$A9,$C8,$A8,$C8
DATA_1C_song_02_pattern_03_voice_6:
	%SeqCall(DATA_1C_song_02_sub_05, $02)
DATA_1C_song_02_pattern_03_voice_7:
	db $08,$C9
	db $60,$7F,$AD
	db $30,$C8,$B4
	db $60,$AF
	db $20,$AF,$B0
	db $18,$B1
DATA_1C_song_02_pattern_05_voice_0:
	%SeqCall(DATA_1C_song_02_sub_00, $01)
	%SeqEnd()
DATA_1C_song_02_pattern_05_voice_1:
	%SeqCall(DATA_1C_song_02_sub_01, $01)
DATA_1C_song_02_pattern_05_voice_2:
	db $60,$7F,$B2
	db $30,$C8,$B9
	db $60,$B4
	db $30,$BB,$B7
DATA_1C_song_02_pattern_05_voice_3:
	%SeqCall(DATA_1C_song_02_sub_07, $01)
	db $24,$C8
	db $0C,$37,$87
	db $18,$1F,$87
	db $0C,$6F,$8C
	db $0C,$37,$8C
DATA_1C_song_02_pattern_05_voice_4:
	%SeqCall(DATA_1C_song_02_sub_04, $02)
DATA_1C_song_02_pattern_05_voice_5:
	db $48,$7F,$A9
	db $18,$A8,$A6,$A4,$A3,$9F
	db $48,$A1
	db $18,$A8
	db $30,$AB,$A8
DATA_1C_song_02_pattern_05_voice_6:
	%SeqCall(DATA_1C_song_02_sub_05, $02)
DATA_1C_song_02_pattern_05_voice_7:
	db $60,$7F,$AD
	db $30,$C8,$AF
	db $60,$AB,$B4
	%SeqEnd()
DATA_1C_song_02_sub_00:
	db $0D,$7F,$A9
	db $0B,$0B,$A9
	db $0D,$7D,$A9
	db $0B,$0B,$A9
	db $0D,$7D,$A9
	db $0B,$0B,$A9
	db $0D,$0B,$A9
	db $0B,$7F,$A9
	db $0D,$1B,$A9
	db $0B,$7F,$A9
	db $0D,$1B,$A9
	db $0B,$A9
	db $0D,$7F,$A9
	db $0B,$0B,$A9
	db $0D,$7F,$A9
	db $0B,$2B,$A9
	db $0D,$7F,$A8
	db $0B,$0B,$A8
	db $0D,$7D,$A8
	db $0B,$0B,$A8
	db $0D,$7D,$A8
	db $0B,$0B,$A8
	db $0D,$0B,$A8
	db $0B,$7F,$A8
	db $0D,$1B,$A8
	db $0B,$7F,$A8
	db $0D,$1B,$A8
	db $0B,$A8
	db $0D,$7F,$A8
	db $0B,$0B,$A8
	db $0D,$7F,$A8
	db $0B,$2B,$A8
	%SeqEnd()
DATA_1C_song_02_sub_01:
	db $01,$C9
	db $0B,$7F,$A6
	db $0D,$0B,$A6
	db $0B,$7D,$A6
	db $0D,$0B,$A6
	db $0B,$7D,$A6
	db $0D,$0B,$A6
	db $0B,$5D,$A6
	db $0D,$7F,$A6
	db $0B,$1B,$A6
	db $0D,$7F,$A6
	db $0B,$0B,$A6
	db $0D,$A6
	db $0B,$7F,$A6
	db $0D,$6F,$A6
	db $0B,$7F,$A6
	db $0D,$29,$A6
	db $0B,$7F,$A4
	db $0D,$0B,$A4
	db $0B,$5D,$A4
	db $0D,$0B,$A4
	db $0B,$7D,$A4
	db $0D,$0B,$A4
	db $0B,$5D,$A4
	db $0D,$7F,$A4
	db $0B,$1B,$A4
	db $0D,$7F,$A4
	db $0B,$0B,$A4
	db $0D,$A4
	db $0B,$7F,$A4
	db $0D,$6F,$A4
	db $0B,$7F,$A4
	db $0C,$29,$A4
	%SeqEnd()
DATA_1C_song_02_sub_02:
	db $24,$6F,$8E
	db $0C,$3F,$8E
	db $24,$6F,$8E
	db $06,$C8
	db $06,$2F,$8E
	%SeqEnd()
DATA_1C_song_02_sub_03:
	db $24,$6F,$8C
	db $0C,$3F,$8C
	db $24,$6F,$8C
	db $06,$C8
	db $06,$3F,$8C
	db $24,$6F,$8C
	db $0C,$3F,$8C
	db $24,$6F,$8C
	db $06,$C8
	db $06,$2F,$8C
	%SeqEnd()
DATA_1C_song_02_sub_04:
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF
	db $0C,$7D,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7D,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$7D,$BF
	db $0C,$27,$BF
	%SeqEnd()
DATA_1C_song_02_sub_05:
	db $0C,$7F,$9D
	db $0C,$79,$9D
	db $0C,$5B,$9D
	db $0C,$79,$9D
	db $0C,$7D,$9D
	db $0C,$79,$9D,$9D
	db $0C,$7F,$9D
	db $0C,$19,$9D
	db $0C,$7F,$9D
	db $0C,$79,$9D,$9D
	db $0C,$7F,$9D
	db $0C,$79,$9D
	db $0C,$7F,$9D
	db $0C,$79,$9D
	%SeqEnd()
DATA_1C_song_02_sub_06:
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF
	db $0C,$7D,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7D,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$7D,$BF
	db $0C,$27,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF
	db $0C,$7D,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7D,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$27,$BF,$BF
	%SeqVolume($C8)
	%SeqInstrument($02)
	db $0C,$7F,$BB
	%SeqVolume($78)
	%SeqInstrument($03)
	db $0C,$7D,$BF
	db $0C,$2D,$BF
	%SeqEnd()
DATA_1C_song_02_sub_07:
	db $24,$6F,$8E,$89
	db $18,$8E
	db $24,$C8
	db $0C,$37,$89
	db $18,$1F,$89
	db $0C,$6F,$8E
	db $0C,$37,$8E
	db $24,$6F,$8C,$87
	db $18,$8C
	%SeqEnd()
DATA_1C_song_01:	; Map (World 1)
DATA_1C_song_09:	; Map (World 1)
	dw DATA_1C_song_01_pattern_00
	%PhraseLoop($00FF, DATA_1C_song_01)
	%PhraseEnd()
DATA_1C_song_0A:	; Map (World 2)
	dw DATA_1C_song_0A_pattern_00
	%PhraseLoop($00FF, DATA_1C_song_0A)
	%PhraseEnd()
DATA_1C_song_0B:	; Map (World 3)
	dw DATA_1C_song_0B_pattern_00
	%PhraseLoop($00FF, DATA_1C_song_0B)
	%PhraseEnd()
DATA_1C_song_0C:	; Map (World 4)
	dw DATA_1C_song_0C_pattern_00
	%PhraseLoop($00FF, DATA_1C_song_0C)
	%PhraseEnd()
DATA_1C_song_0D:	; Map (World 5)
	dw DATA_1C_song_0D_pattern_00
	%PhraseLoop($00FF, DATA_1C_song_0D)
	%PhraseEnd()
DATA_1C_song_0E:	; Map (World 6)
	dw DATA_1C_song_0E_pattern_00
	%PhraseLoop($00FF, DATA_1C_song_0E)
	%PhraseEnd()
DATA_1C_song_0F:	; Map (World 7)
	dw DATA_1C_song_0F_pattern_00
	%PhraseLoop($00FF, DATA_1C_song_0F)
	%PhraseEnd()
DATA_1C_song_01_pattern_00:
	%Pattern(DATA_1C_song_01_pattern_00_voice_0, DATA_1C_song_01_pattern_00_voice_1, DATA_1C_song_01_pattern_00_voice_2, DATA_1C_song_01_pattern_00_voice_3, $0000, $0000, $0000, $0000)
DATA_1C_song_0A_pattern_00:
	%Pattern(DATA_1C_song_0A_pattern_00_voice_0, DATA_1C_song_0A_pattern_00_voice_1, DATA_1C_song_0A_pattern_00_voice_2, DATA_1C_song_0A_pattern_00_voice_3, DATA_1C_song_0A_pattern_00_voice_4, $0000, $0000, $0000)
DATA_1C_song_0B_pattern_00:
	%Pattern(DATA_1C_song_0B_pattern_00_voice_0, DATA_1C_song_0B_pattern_00_voice_1, DATA_1C_song_0B_pattern_00_voice_2, DATA_1C_song_0B_pattern_00_voice_3, DATA_1C_song_0B_pattern_00_voice_4, DATA_1C_song_0B_pattern_00_voice_5, DATA_1C_song_0B_pattern_00_voice_6, $0000)
DATA_1C_song_0C_pattern_00:
	%Pattern(DATA_1C_song_0C_pattern_00_voice_0, DATA_1C_song_0C_pattern_00_voice_1, DATA_1C_song_0C_pattern_00_voice_2, DATA_1C_song_0C_pattern_00_voice_3, DATA_1C_song_0C_pattern_00_voice_4, DATA_1C_song_0C_pattern_00_voice_5, DATA_1C_song_0C_pattern_00_voice_6, DATA_1C_song_0C_pattern_00_voice_7)
DATA_1C_song_0D_pattern_00:
	%Pattern(DATA_1C_song_0D_pattern_00_voice_0, DATA_1C_song_0D_pattern_00_voice_1, DATA_1C_song_0D_pattern_00_voice_2, DATA_1C_song_0D_pattern_00_voice_3, DATA_1C_song_0D_pattern_00_voice_4, DATA_1C_song_0D_pattern_00_voice_5, DATA_1C_song_0D_pattern_00_voice_6, DATA_1C_song_0D_pattern_00_voice_7)
DATA_1C_song_0E_pattern_00:
	%Pattern(DATA_1C_song_0E_pattern_00_voice_0, DATA_1C_song_0E_pattern_00_voice_1, DATA_1C_song_0E_pattern_00_voice_2, DATA_1C_song_0E_pattern_00_voice_3, DATA_1C_song_0E_pattern_00_voice_4, DATA_1C_song_0E_pattern_00_voice_5, DATA_1C_song_0E_pattern_00_voice_6, DATA_1C_song_0E_pattern_00_voice_7)
DATA_1C_song_0F_pattern_00:
	%Pattern(DATA_1C_song_0F_pattern_00_voice_0, DATA_1C_song_0F_pattern_00_voice_1, DATA_1C_song_0F_pattern_00_voice_2, DATA_1C_song_0F_pattern_00_voice_3, DATA_1C_song_0F_pattern_00_voice_4, DATA_1C_song_0F_pattern_00_voice_5, DATA_1C_song_0F_pattern_00_voice_6, DATA_1C_song_0F_pattern_00_voice_7)
DATA_1C_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($DC)
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($DC)
	%SeqCall(DATA_1C_song_01_sub_00, $01)
	db $30,$C8
	%SeqEnd()
DATA_1C_song_01_pattern_00_voice_1:
	%SeqInstrument($13)
	%SeqPan($0A)
	%SeqVolume($DC)
	%SeqCall(DATA_1C_song_01_sub_01, $01)
	db $30,$C8
DATA_1C_song_01_pattern_00_voice_2:
	%SeqInstrument($13)
	%SeqPan($0C)
	%SeqVolume($DC)
	db $06,$3C,$A6,$A6
	db $0C,$0B,$A8
	db $0C,$2D,$AB
	db $0C,$0B,$A8
	db $12,$5D,$AB
	db $1E,$0C,$AF
	%SeqCall(DATA_1C_song_01_sub_02, $01)
	db $06,$5D,$B0
	db $06,$6B,$B0
	db $0C,$0B,$AF
	db $0C,$0C,$AB,$A8
	db $12,$6E,$AB
	db $12,$0D,$AB
	db $0C,$7D,$AB
	db $30,$C8
DATA_1C_song_01_pattern_00_voice_3:
	%SeqInstrument($13)
	%SeqPan($04)
	%SeqVolume($8C)
	%SeqCall(DATA_1C_song_01_sub_03, $01)
	db $30,$C8
DATA_1C_song_0A_pattern_00_voice_0:
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($DC)
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($DC)
	%SeqCall(DATA_1C_song_01_sub_00, $01)
	db $30,$C8
	%SeqEnd()
DATA_1C_song_0A_pattern_00_voice_1:
	%SeqInstrument($13)
	%SeqPan($0A)
	%SeqVolume($DC)
	%SeqCall(DATA_1C_song_01_sub_01, $01)
	db $30,$C8
DATA_1C_song_0A_pattern_00_voice_2:
	%SeqInstrument($13)
	%SeqPan($0C)
	%SeqVolume($DC)
	db $06,$3C,$A6,$A6
	db $0C,$0B,$A8
	db $0C,$2D,$AB
	db $0C,$0B,$A8
	db $12,$5D,$AB
	db $1E,$0C,$AF
	%SeqCall(DATA_1C_song_01_sub_02, $01)
	db $06,$5D,$B0
	db $06,$6B,$B0
	db $0C,$0B,$AF
	db $0C,$0C,$AB,$A8
	db $12,$6E,$AB
	db $12,$0D,$AB
	db $0C,$7D,$AB
	db $30,$C8
DATA_1C_song_0A_pattern_00_voice_3:
	%SeqInstrument($13)
	%SeqPan($04)
	%SeqVolume($8C)
	%SeqCall(DATA_1C_song_01_sub_03, $01)
	db $30,$C8
DATA_1C_song_0A_pattern_00_voice_4:
	%SeqCall(DATA_1C_song_0A_sub_04, $01)
DATA_1C_song_0B_pattern_00_voice_0:
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($DC)
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($C8)
	%SeqCall(DATA_1C_song_01_sub_00, $01)
	db $30,$C8
	%SeqEnd()
DATA_1C_song_0B_pattern_00_voice_1:
	%SeqInstrument($13)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqCall(DATA_1C_song_01_sub_01, $01)
	db $30,$C8
DATA_1C_song_0B_pattern_00_voice_2:
	%SeqInstrument($13)
	%SeqPan($0C)
	%SeqVolume($C8)
	db $06,$3C,$A6,$A6
	db $0C,$0B,$A8
	db $0C,$2D,$AB
	db $0C,$0B,$A8
	db $12,$5D,$AB
	db $1E,$0C,$AF
	%SeqCall(DATA_1C_song_01_sub_02, $01)
	db $06,$5D,$B0
	db $06,$6B,$B0
	db $0C,$0B,$AF
	db $0C,$0C,$AB,$A8
	db $12,$6E,$AB
	db $12,$0D,$AB
	db $0C,$7D,$AB
	db $30,$C8
DATA_1C_song_0B_pattern_00_voice_3:
	%SeqInstrument($13)
	%SeqPan($04)
	%SeqVolume($78)
	%SeqCall(DATA_1C_song_01_sub_03, $01)
	db $30,$C8
DATA_1C_song_0B_pattern_00_voice_4:
	%SeqInstrument($02)
	%SeqPan($0E)
	%SeqVolume($F0)
	%SeqCall(DATA_1C_song_0B_sub_04, $01)
DATA_1C_song_0B_pattern_00_voice_5:
	%SeqCall(DATA_1C_song_0B_sub_05, $01)
	db $30,$C8
DATA_1C_song_0B_pattern_00_voice_6:
	%SeqCall(DATA_1C_song_0B_sub_06, $01)
	db $30,$C8
DATA_1C_song_0C_pattern_00_voice_0:
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($C8)
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($C8)
	%SeqCall(DATA_1C_song_01_sub_00, $01)
	db $30,$C8
	%SeqEnd()
DATA_1C_song_0C_pattern_00_voice_1:
	%SeqInstrument($13)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqCall(DATA_1C_song_01_sub_01, $01)
	db $30,$C8
DATA_1C_song_0C_pattern_00_voice_2:
	%SeqInstrument($13)
	%SeqPan($0C)
	%SeqVolume($C8)
	db $06,$3C,$A6,$A6
	db $0C,$0B,$A8
	db $0C,$2D,$AB
	db $0C,$0B,$A8
	db $12,$5D,$AB
	db $1E,$0C,$AF
	%SeqCall(DATA_1C_song_01_sub_02, $01)
	db $06,$5D,$B0
	db $06,$6B,$B0
	db $0C,$0B,$AF
	db $0C,$0C,$AB,$A8
	db $12,$6E,$AB
	db $12,$0D,$AB
	db $0C,$7D,$AB
	db $30,$C8
DATA_1C_song_0C_pattern_00_voice_3:
	%SeqInstrument($13)
	%SeqPan($04)
	%SeqVolume($78)
	%SeqCall(DATA_1C_song_01_sub_03, $01)
	db $30,$C8
DATA_1C_song_0C_pattern_00_voice_4:
	%SeqCall(DATA_1C_song_0A_sub_04, $01)
DATA_1C_song_0C_pattern_00_voice_5:
	%SeqCall(DATA_1C_song_0B_sub_05, $01)
	db $30,$C8
DATA_1C_song_0C_pattern_00_voice_6:
	%SeqCall(DATA_1C_song_0B_sub_06, $01)
	db $30,$C8
DATA_1C_song_0C_pattern_00_voice_7:
	%SeqInstrument($08)
	%SeqPan($12)
	%SeqVolume($8C)
	%SeqCall(DATA_1C_song_0C_sub_07, $02)
	db $06,$07,$B0,$B0,$B0,$B0
	db $06,$37,$B0
	db $06,$07,$B0,$B0
	db $06,$3D,$B0
DATA_1C_song_0D_pattern_00_voice_0:
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($C8)
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($C8)
	%SeqCall(DATA_1C_song_01_sub_00, $01)
	db $30,$C8
	%SeqEnd()
DATA_1C_song_0D_pattern_00_voice_1:
	%SeqCall(DATA_1C_song_0D_sub_05, $01)
	db $30,$C8
DATA_1C_song_0D_pattern_00_voice_2:
	%SeqInstrument($13)
	%SeqPan($0C)
	%SeqVolume($C8)
	db $06,$3C,$A6,$A6
	db $0C,$0B,$A8
	db $0C,$2D,$AB
	db $0C,$0B,$A8
	db $12,$5D,$AB
	db $1E,$0C,$AF
	%SeqCall(DATA_1C_song_01_sub_02, $01)
	db $06,$5D,$B0
	db $06,$6B,$B0
	db $0C,$0B,$AF
	db $0C,$0C,$AB,$A8
	db $12,$6E,$AB
	db $12,$0D,$AB
	db $0C,$7D,$AB
	db $30,$C8
DATA_1C_song_0D_pattern_00_voice_3:
	%SeqInstrument($13)
	%SeqPan($04)
	%SeqVolume($78)
	%SeqCall(DATA_1C_song_01_sub_03, $01)
	db $30,$C8
DATA_1C_song_0D_pattern_00_voice_4:
	%SeqCall(DATA_1C_song_0A_sub_04, $01)
DATA_1C_song_0D_pattern_00_voice_5:
	%SeqInstrument($1A)
	%SeqPan($07)
	%SeqVolume($B4)
	%SeqVibrato($0A, $1C, $18)
	%SeqCall(DATA_1C_song_0D_sub_06, $01)
	db $30,$C8
DATA_1C_song_0D_pattern_00_voice_6:
	%SeqCall(DATA_1C_song_0D_sub_07, $01)
	db $30,$C8
DATA_1C_song_0D_pattern_00_voice_7:
	%SeqInstrument($08)
	%SeqPan($12)
	%SeqVolume($8C)
	%SeqCall(DATA_1C_song_0C_sub_07, $02)
	db $06,$07,$B0,$B0,$B0,$B0
	db $06,$37,$B0
	db $06,$07,$B0,$B0
	db $06,$3D,$B0
DATA_1C_song_0E_pattern_00_voice_0:
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($C8)
	%SeqInstrument($13)
	%SeqPan($08)
	%SeqVolume($C8)
	%SeqCall(DATA_1C_song_01_sub_00, $01)
	db $30,$C8
	%SeqEnd()
DATA_1C_song_0E_pattern_00_voice_1:
	%SeqCall(DATA_1C_song_0D_sub_05, $01)
	db $30,$C8
DATA_1C_song_0E_pattern_00_voice_2:
	%SeqCall(DATA_1C_song_0E_sub_06, $01)
	db $30,$C8
DATA_1C_song_0E_pattern_00_voice_3:
	%SeqInstrument($1A)
	%SeqPan($04)
	%SeqVolume($8C)
	%SeqCall(DATA_1C_song_01_sub_03, $01)
	db $30,$C8
DATA_1C_song_0E_pattern_00_voice_4:
	%SeqCall(DATA_1C_song_0A_sub_04, $01)
DATA_1C_song_0E_pattern_00_voice_5:
	%SeqCall(DATA_1C_song_0E_sub_07, $01)
	db $30,$C8
DATA_1C_song_0E_pattern_00_voice_6:
	%SeqCall(DATA_1C_song_0D_sub_07, $01)
	db $30,$C8
DATA_1C_song_0E_pattern_00_voice_7:
	%SeqInstrument($08)
	%SeqPan($12)
	%SeqVolume($8C)
	%SeqCall(DATA_1C_song_0C_sub_07, $02)
	db $06,$07,$B0,$B0,$B0,$B0
	db $06,$37,$B0
	db $06,$07,$B0,$B0
	db $06,$3D,$B0
DATA_1C_song_0F_pattern_00_voice_0:
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($C8)
	%SeqInstrument($03)
	%SeqPan($08)
	%SeqVolume($DC)
	%SeqCall(DATA_1C_song_01_sub_00, $01)
	db $30,$C8
	%SeqEnd()
DATA_1C_song_0F_pattern_00_voice_1:
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqVolume($DC)
	db $06,$3F,$87,$93
	db $0C,$3C,$87
	db $18,$0C,$89
	db $12,$6C,$8B
	db $1E,$0C,$8C
	db $06,$3C,$8E
	db $06,$3F,$9A
	db $0C,$3C,$8E
	db $18,$0C,$8C
	db $12,$6C,$8B
	db $1E,$0B,$89
	db $06,$3F,$87,$93
	db $0C,$87
	db $18,$0C,$89
	db $12,$6C,$8B
	db $1E,$0C,$8C
	db $06,$3C,$8E,$9A
	db $0C,$8E
	db $18,$0C,$8C
	db $12,$6C,$8A
	db $12,$0C,$88
	db $0C,$7D,$87
	db $30,$C8
DATA_1C_song_0F_pattern_00_voice_2:
	%SeqCall(DATA_1C_song_0E_sub_06, $01)
	db $30,$C8
DATA_1C_song_0F_pattern_00_voice_3:
	%SeqInstrument($0A)
	%SeqPan($04)
	%SeqVolume($A0)
	%SeqCall(DATA_1C_song_01_sub_03, $01)
	%SeqInstrument($18)
	db $04,$C9
	db $08,$7F,$C1,$BE,$BB,$BC,$B9
	db $04,$B5
DATA_1C_song_0F_pattern_00_voice_4:
	%SeqCall(DATA_1C_song_0A_sub_04, $01)
DATA_1C_song_0F_pattern_00_voice_5:
	%SeqCall(DATA_1C_song_0E_sub_07, $01)
	%SeqInstrument($18)
	%SeqVolume($A0)
	db $08,$7F,$C3,$C0,$BC,$BE,$BB,$B7
DATA_1C_song_0F_pattern_00_voice_6:
	%SeqInstrument($1B)
	%SeqPan($0B)
	%SeqVolume($A0)
	%SeqVibrato($14, $0C, $1D)
	db $42,$7F,$97
	db $1E,$7C,$98
	db $42,$7F,$97
	db $1E,$7D,$95
	db $42,$7F,$93
	db $1E,$9C
	db $42,$6E,$9A
	db $12,$98
	db $0C,$7E,$97
	db $30,$C8
DATA_1C_song_0F_pattern_00_voice_7:
	%SeqInstrument($08)
	%SeqPan($12)
	%SeqVolume($8C)
	%SeqCall(DATA_1C_song_0C_sub_07, $02)
	db $06,$07,$B0,$B0,$B0,$B0
	db $06,$37,$B0
	db $06,$07,$B0,$B0
	db $06,$3D,$B0
	%SeqEnd()
DATA_1C_song_01_sub_00:
	db $06,$2B,$A3
	db $06,$38,$A3
	db $0C,$0C,$A4
	db $0C,$2C,$A8
	db $0C,$0B,$A4
	db $12,$4D,$A6
	db $1E,$0D,$A6
	db $06,$3C,$A8
	db $12,$2B,$A8
	db $0C,$0C,$A8
	db $0C,$07,$A4
	db $12,$6D,$A6
	db $1E,$0D,$A4
	db $06,$2C,$A3
	db $06,$3A,$A3
	db $0C,$2B,$A4
	db $0C,$2C,$A8
	db $0C,$0B,$A4
	db $12,$5D,$A6
	db $1E,$0C,$A6
	db $06,$4D,$A8
	db $06,$3B,$A8
	db $0C,$07,$A8
	db $0C,$0B,$A8,$A4
	db $12,$6E,$A6
	db $12,$0C,$A4
	db $0C,$7C,$A3
	%SeqEnd()
DATA_1C_song_01_sub_01:
	db $18,$3C,$93
	db $18,$0C,$95
	db $12,$6C,$97
	db $1E,$0C,$98
	db $18,$3C,$9A
	db $18,$0C,$98
	db $12,$6C,$97
	db $1E,$0B,$95
	db $18,$3D,$93
	db $18,$0C,$95
	db $12,$6C,$97
	db $1E,$0C,$98
	db $18,$3C,$9A
	db $18,$0C,$98
	db $12,$6C,$96
	db $12,$0C,$94
	db $0C,$7D,$93
	%SeqEnd()
DATA_1C_song_01_sub_02:
	db $06,$4D,$B0
	db $06,$7B,$B0
	db $0C,$0B,$AF
	db $0C,$0D,$AB
	db $0C,$0B,$A8
	db $12,$5D,$AB
	db $1E,$0D,$AB
	db $06,$2C,$A6
	db $06,$3C,$A6
	db $0C,$0B,$A8
	db $0C,$2D,$AB
	db $0C,$0B,$A8
	db $12,$4D,$AB
	db $1E,$0D,$AF
	%SeqEnd()
DATA_1C_song_01_sub_03:
	db $04,$C9
	db $06,$3C,$A6,$A6
	db $0C,$0B,$A8
	db $0C,$2D,$AB
	db $0C,$0B,$A8
	db $12,$5D,$AB
	db $1E,$0C,$AF
	db $06,$4D,$B0
	db $06,$7B,$B0
	db $0C,$0B,$AF
	db $0C,$0D,$AB
	db $0C,$0B,$A8
	db $12,$5D,$AB
	db $1E,$0D,$AB
	db $06,$2C,$A6
	db $06,$3C,$A6
	db $0C,$0B,$A8
	db $0C,$2D,$AB
	db $0C,$0B,$A8
	db $12,$4D,$AB
	db $1E,$0D,$AF
	db $06,$5D,$B0
	db $06,$6B,$B0
	db $0C,$0B,$AF
	db $0C,$0C,$AB,$A8
	db $12,$6E,$AB
	db $12,$0D,$AB
	db $08,$7D,$AB
	%SeqEnd()
DATA_1C_song_0A_sub_04:
	%SeqInstrument($02)
	%SeqPan($0E)
	%SeqVolume($FA)
	db $07,$17,$AF
	db $0A,$00,$AF
	db $06,$12,$AF
	db $0C,$0F,$AF
	db $0C,$25,$A1
	db $12,$0F,$AF
	db $06,$16,$AF
	db $0C,$0F,$AF
	db $06,$26,$A1
	db $06,$10,$AF
	db $01,$7F,$AF
	db $05,$12,$C8
	db $0C,$02,$AF
	db $06,$13,$AF
	db $0C,$0D,$AF
	db $0C,$27,$A1
	db $06,$1C,$AF
	db $06,$12,$AF,$AF
	db $07,$15,$AF
	db $0B,$0B,$AF
	db $0D,$76,$A1
	db $07,$17,$AF
	db $0A,$00,$AF
	db $06,$12,$AF
	db $0C,$0F,$AF
	db $0C,$25,$A1
	db $12,$0F,$AF
	db $06,$16,$AF
	db $0C,$0F,$AF
	db $06,$26,$A1
	db $06,$10,$AF
	db $01,$7F,$AF
	db $05,$12,$C8
	db $0C,$02,$AF
	db $06,$13,$AF
	db $0C,$0D,$AF
	db $0C,$27,$A1
	db $06,$1C,$AF
	db $06,$12,$AF,$AF
	db $07,$15,$AF
	db $0B,$0B,$AF
	db $0D,$76,$A1
	db $06,$16,$AF
	db $0C,$C9
	db $07,$15,$AF
	db $0B,$0B,$AF
	db $0C,$76,$A1
	%SeqEnd()
DATA_1C_song_0B_sub_04:
	db $07,$17,$AF
	db $0A,$00,$AF
	db $06,$12,$AF
	db $0C,$0F,$AF
	db $0C,$25,$A1
	db $12,$0F,$AF
	db $06,$16,$AF
	db $0C,$0F,$AF
	db $06,$26,$A1
	db $06,$10,$AF
	db $01,$7F,$AF
	db $05,$12,$C8
	db $0C,$02,$AF
	db $06,$13,$AF
	db $0C,$0D,$AF
	db $0C,$27,$A1
	db $06,$1C,$AF
	db $06,$12,$AF,$AF
	db $07,$15,$AF
	db $0B,$0B,$AF
	db $0D,$76,$A1
	db $07,$17,$AF
	db $0A,$00,$AF
	db $06,$12,$AF
	db $0C,$0F,$AF
	db $0C,$25,$A1
	db $12,$0F,$AF
	db $06,$16,$AF
	db $0C,$0F,$AF
	db $06,$26,$A1
	db $06,$10,$AF
	db $01,$7F,$AF
	db $05,$12,$C8
	db $0C,$02,$AF
	db $06,$13,$AF
	db $0C,$0D,$AF
	db $0C,$27,$A1
	db $06,$1C,$AF
	db $06,$12,$AF,$AF
	db $07,$15,$AF
	db $0B,$0B,$AF
	db $0D,$76,$A1
	db $06,$16,$AF
	db $0C,$C9
	db $07,$15,$AF
	db $0B,$0B,$AF
	db $0C,$76,$A1
	%SeqEnd()
DATA_1C_song_0B_sub_05:
	%SeqInstrument($1B)
	%SeqPan($07)
	%SeqVolume($A0)
	%SeqVibrato($0A, $1C, $18)
	db $2E,$C9
	db $12,$7D,$A3
	db $20,$1C,$A4
	db $2E,$C9
	db $12,$5D,$A3
	db $20,$1D,$A1
	db $2E,$C9
	db $12,$7D,$A3
	db $20,$1F,$A4
	db $2E,$C9
	db $12,$6E,$A3
	db $12,$1E,$A1
	db $0E,$7E,$9F
	%SeqEnd()
DATA_1C_song_0B_sub_06:
	%SeqInstrument($1B)
	%SeqPan($0B)
	%SeqVolume($A0)
	%SeqVibrato($0A, $1B, $1D)
	db $2E,$C9
	db $12,$7D,$9A
	db $20,$1C,$9C
	db $2E,$C9
	db $12,$5D,$9A
	db $20,$1D,$98
	db $2E,$C9
	db $12,$7D,$9A
	db $20,$1F,$9C
	db $2E,$C9
	db $12,$6E,$9A
	db $12,$1E,$98
	db $0E,$7E,$97
	%SeqEnd()
DATA_1C_song_0C_sub_07:
	db $06,$07,$B0,$B0,$B0,$B0
	db $06,$3D,$B0
	db $06,$07,$B0,$B0
	db $06,$3D,$B0
	db $06,$37,$B0
	db $06,$07,$B0,$B0
	db $06,$3D,$B0
	db $06,$1D,$B0
	db $06,$09,$B0
	db $06,$1D,$B0
	db $06,$09,$B0
	db $06,$07,$B0,$B0,$B0,$B0
	db $06,$3D,$B0
	db $06,$07,$B0,$B0
	db $06,$3D,$B0
	db $06,$3D,$B0
	db $06,$07,$B0,$B0
	db $06,$3D,$B0
	db $06,$1D,$B0
	db $06,$09,$B0
	db $06,$1D,$B0
	db $06,$09,$B0
	%SeqEnd()
DATA_1C_song_0D_sub_05:
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqVolume($DC)
	db $18,$3C,$87
	db $18,$0C,$89
	db $12,$6C,$8B
	db $1E,$0C,$8C
	db $18,$3C,$8E
	db $18,$0C,$8C
	db $12,$6C,$8B
	db $1E,$0B,$89
	db $18,$3D,$87
	db $18,$0C,$89
	db $12,$6C,$8B
	db $1E,$0C,$8C
	db $18,$3C,$8E
	db $18,$0C,$8C
	db $12,$6C,$8A
	db $12,$0C,$88
	db $0C,$7D,$87
	%SeqEnd()
DATA_1C_song_0D_sub_06:
	db $30,$C9
	db $12,$7D,$BB
	db $1E,$1C,$BC
	db $30,$C9
	db $12,$5D,$BB
	db $1E,$1D,$B9
	db $30,$C9
	db $12,$7D,$BB
	db $1E,$1F,$BC
	db $30,$C9
	db $12,$6E,$BB
	db $12,$1E,$B9
	db $0C,$7E,$B7
	%SeqEnd()
DATA_1C_song_0D_sub_07:
	%SeqInstrument($0A)
	%SeqPan($0B)
	%SeqVolume($E6)
	%SeqVibrato($0A, $1B, $1D)
	db $30,$C9
	db $12,$7D,$A6
	db $1E,$1C,$A8
	db $30,$C9
	db $12,$5D,$A6
	db $1E,$1D,$A4
	db $30,$C9
	db $12,$7D,$A6
	db $1E,$1F,$A8
	db $30,$C9
	db $12,$6E,$A6
	db $12,$1E,$A4
	db $0C,$7E,$A3
	%SeqEnd()
DATA_1C_song_0E_sub_06:
	%SeqInstrument($1A)
	%SeqPan($0C)
	%SeqVolume($DC)
	db $06,$3C,$B2,$B2
	db $0C,$0B,$B4
	db $0C,$2D,$B7
	db $0C,$0B,$B4
	db $12,$5D,$B7
	db $1E,$0C,$BB
	db $06,$4D,$BC
	db $06,$7B,$BC
	db $0C,$0B,$BB
	db $0C,$0D,$B7
	db $0C,$0B,$B4
	db $12,$5D,$B7
	db $1E,$0D,$B7
	db $06,$2C,$B2
	db $06,$3C,$B2
	db $0C,$0B,$B4
	db $0C,$2D,$B7
	db $0C,$0B,$B4
	db $12,$4D,$B7
	db $1E,$0D,$BB
	db $06,$5D,$BC
	db $06,$6B,$BC
	db $0C,$0B,$BB
	db $0C,$0C,$B7,$B4
	db $12,$6E,$B7
	db $12,$0D,$B7
	db $0C,$7D,$B7
	%SeqEnd()
DATA_1C_song_0E_sub_07:
	%SeqInstrument($10)
	%SeqPan($07)
	%SeqVolume($C8)
	%SeqVibrato($0A, $1C, $18)
	db $30,$C9
	db $12,$7D,$BB
	db $1E,$1C,$BC
	db $30,$C9
	db $12,$5D,$BB
	db $1E,$1D,$B9
	db $30,$C9
	db $12,$7D,$BB
	db $1E,$1F,$BC
	db $30,$C9
	db $12,$6E,$BB
	db $12,$1E,$B9
	db $0C,$7E,$B7
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_1C_song_01
	dw DATA_1C_song_02
	dw DATA_1C_song_03
	dw DATA_1C_song_04
	dw DATA_1C_song_05
	dw DATA_1C_song_06
	dw DATA_1C_song_07
	dw DATA_1C_song_08
	dw DATA_1C_song_09
	dw DATA_1C_song_0A
	dw DATA_1C_song_0B
	dw DATA_1C_song_0C
	dw DATA_1C_song_0D
	dw DATA_1C_song_0E
	dw DATA_1C_song_0F
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
