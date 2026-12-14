; Music block $2E, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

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
DATA_2E_song_07:	; Player Down
	dw DATA_2E_song_07_pattern_00
	dw DATA_2E_song_07_pattern_01
	%PhraseEnd()
DATA_2E_song_07_pattern_01:
	%Pattern(DATA_2E_song_07_pattern_01_voice_0, DATA_2E_song_07_pattern_01_voice_1, DATA_2E_song_07_pattern_01_voice_2, DATA_2E_song_07_pattern_01_voice_3, DATA_2E_song_07_pattern_01_voice_4, $0000, $0000, $0000)
DATA_2E_song_07_pattern_00:
	%Pattern(DATA_2E_song_07_pattern_00_voice_0, $0000, $0000, $0000, $0000, $0000, $0000, $0000)
DATA_2E_song_07_pattern_01_voice_0:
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
DATA_2E_song_07_pattern_01_voice_1:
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
DATA_2E_song_07_pattern_01_voice_2:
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
DATA_2E_song_07_pattern_01_voice_3:
	%SeqInstrument($08)
	%SeqVolume($AA)
	db $36,$C9
	db $06,$7F,$B4,$B2,$B0
	db $06,$7D,$AE,$AC,$AA
	db $06,$7C,$A8
	db $12,$A0
	db $46,$9F
DATA_2E_song_07_pattern_01_voice_4:
	%SeqInstrument($08)
	%SeqVolume($A0)
	db $48,$C9
	db $06,$7F,$B4,$B2,$B0
	db $06,$7D,$AE
	db $12,$C9
	db $46,$C9
DATA_2E_song_07_pattern_00_voice_0:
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
DATA_2E_song_08:	; Mario Kidnapped
	dw DATA_2E_song_08_pattern_00
	%PhraseEnd()
DATA_2E_song_08_pattern_00:
	%Pattern(DATA_2E_song_08_pattern_00_voice_0, DATA_2E_song_08_pattern_00_voice_1, DATA_2E_song_08_pattern_00_voice_2, DATA_2E_song_08_pattern_00_voice_3, $0000, $0000, $0000, $0000)
DATA_2E_song_08_pattern_00_voice_0:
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
DATA_2E_song_08_pattern_00_voice_1:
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
DATA_2E_song_08_pattern_00_voice_2:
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
DATA_2E_song_08_pattern_00_voice_3:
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
DATA_2E_song_03:	; Level Start
	dw DATA_2E_song_03_pattern_00
	%PhraseEnd()
DATA_2E_song_03_pattern_00:
	%Pattern(DATA_2E_song_03_pattern_00_voice_0, DATA_2E_song_03_pattern_00_voice_1, DATA_2E_song_03_pattern_00_voice_2, $0000, $0000, $0000, $0000, $0000)
DATA_2E_song_03_pattern_00_voice_0:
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
DATA_2E_song_03_pattern_00_voice_1:
	%SeqInstrument($02)
	%SeqVolume($C8)
	%SeqPan($08)
	db $1E,$C9
	db $18,$7F,$90,$90
	db $12,$90
	db $1E,$90
DATA_2E_song_03_pattern_00_voice_2:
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
DATA_2E_song_04:	; Game Over
	dw DATA_2E_song_04_pattern_00
	%PhraseEnd()
DATA_2E_song_04_pattern_00:
	%Pattern(DATA_2E_song_04_pattern_00_voice_0, DATA_2E_song_04_pattern_00_voice_1, DATA_2E_song_04_pattern_00_voice_2, DATA_2E_song_04_pattern_00_voice_3, DATA_2E_song_04_pattern_00_voice_4, DATA_2E_song_04_pattern_00_voice_5, DATA_2E_song_04_pattern_00_voice_6, DATA_2E_song_04_pattern_00_voice_7)
DATA_2E_song_04_pattern_00_voice_0:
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
	%SeqCall(DATA_2E_song_04_sub_00, $01)
	%SeqEnd()
DATA_2E_song_04_pattern_00_voice_1:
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
DATA_2E_song_04_pattern_00_voice_2:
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
DATA_2E_song_04_pattern_00_voice_3:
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
DATA_2E_song_04_pattern_00_voice_4:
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
	%SeqCall(DATA_2E_song_04_sub_00, $01)
DATA_2E_song_04_pattern_00_voice_5:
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
	%SeqCall(DATA_2E_song_04_sub_00, $01)
DATA_2E_song_04_pattern_00_voice_6:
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
DATA_2E_song_04_pattern_00_voice_7:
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
DATA_2E_song_04_sub_00:
	db $18,$C9,$C9,$C9,$C9,$C9,$C9,$C9,$C9
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_KeptSongs)
DATA_2E_song_01:	; Yoshi's Start Demo
	dw DATA_2E_song_01_pattern_00
	dw DATA_2E_song_01_pattern_01
	dw DATA_2E_song_01_pattern_02
DATA_2E_song_01_loop:
	dw DATA_2E_song_01_pattern_03
	dw DATA_2E_song_01_pattern_04
	%PhraseLoop($00FF, DATA_2E_song_01_loop)
	%PhraseEnd()
DATA_2E_song_01_pattern_00:
	%Pattern(DATA_2E_song_01_pattern_00_voice_0, DATA_2E_song_01_pattern_00_voice_1, DATA_2E_song_01_pattern_00_voice_2, DATA_2E_song_01_pattern_00_voice_3, $0000, $0000, $0000, DATA_2E_song_01_pattern_00_voice_7)
DATA_2E_song_01_pattern_01:
	%Pattern(DATA_2E_song_01_pattern_01_voice_0, DATA_2E_song_01_pattern_01_voice_1, DATA_2E_song_01_pattern_01_voice_2, DATA_2E_song_01_pattern_01_voice_3, $0000, $0000, $0000, DATA_2E_song_01_pattern_01_voice_7)
DATA_2E_song_01_pattern_02:
	%Pattern(DATA_2E_song_01_pattern_02_voice_0, DATA_2E_song_01_pattern_02_voice_1, DATA_2E_song_01_pattern_02_voice_2, DATA_2E_song_01_pattern_02_voice_3, DATA_2E_song_01_pattern_02_voice_4, DATA_2E_song_01_pattern_02_voice_5, $0000, DATA_2E_song_01_pattern_02_voice_7)
DATA_2E_song_01_pattern_03:
	%Pattern(DATA_2E_song_01_pattern_03_voice_0, DATA_2E_song_01_pattern_03_voice_1, DATA_2E_song_01_pattern_03_voice_2, DATA_2E_song_01_pattern_03_voice_3, DATA_2E_song_01_pattern_03_voice_4, $0000, $0000, DATA_2E_song_01_pattern_03_voice_7)
DATA_2E_song_01_pattern_04:
	%Pattern(DATA_2E_song_01_pattern_04_voice_0, DATA_2E_song_01_pattern_04_voice_1, DATA_2E_song_01_pattern_04_voice_2, DATA_2E_song_01_pattern_04_voice_3, DATA_2E_song_01_pattern_04_voice_4, $0000, $0000, DATA_2E_song_01_pattern_04_voice_7)
DATA_2E_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqMasterVolume($DC)
	%SeqTempo($1B)
	%SeqEchoOn($FF, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($5A, $28, $28)
	%SeqInstrument($12)
	%SeqVolume($3C)
	%SeqVibrato($0E, $1C, $1E)
	%SeqPan($0E)
	db $60,$7D,$B0
	%SeqVolumeFade($50, $A0)
	db $C8
	%SeqTempoFade($46, $1F)
	db $C8
	%SeqTempoFade($1E, $19)
	db $54,$C8
	db $0C,$C9
	%SeqEnd()
DATA_2E_song_01_pattern_00_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($3C)
	%SeqVolumeFade($C8, $A0)
	%SeqVibrato($0E, $1C, $1E)
	%SeqPan($10)
	db $60,$7D,$B0,$C8,$C8
	db $54,$C8
	db $0C,$C9
DATA_2E_song_01_pattern_00_voice_2:
	%SeqInstrument($1B)
	%SeqVolume($64)
	%SeqVibrato($0E, $1C, $1E)
	%SeqPan($0A)
	db $60,$C9
	%SeqVolumeFade($C8, $C8)
	db $C9
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7B,$AB
	db $0C,$49,$B0
	db $0C,$47,$B4
	db $0C,$45,$B7
DATA_2E_song_01_pattern_00_voice_3:
	%SeqInstrument($1B)
	%SeqVolume($64)
	%SeqVibrato($0E, $20, $20)
	%SeqPan($0C)
	db $60,$C9
	%SeqVolumeFade($C8, $B4)
	db $C9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7B,$A8
	db $0C,$49,$AB
	db $0C,$47,$B0
	db $0C,$45,$B4
DATA_2E_song_01_pattern_00_voice_7:
	%SeqInstrument($1B)
	%SeqVolume($3C)
	%SeqVibrato($0C, $1A, $1E)
	%SeqPan($04)
	db $60,$C9
	%SeqVolumeFade($C8, $78)
	db $C9
	db $06,$C9
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7B,$AB
	db $0C,$49,$B0
	db $0C,$47,$B4
	db $06,$45,$B7
DATA_2E_song_01_pattern_01_voice_0:
	%SeqVolume($50)
	%SeqVolumeFade($B4, $A0)
	%SeqTempoFade($46, $1F)
	db $60,$7D,$AE
	%SeqTempoFade($1E, $19)
	db $54,$C8
	db $0C,$C9
	%SeqVolume($50)
	%SeqVolumeFade($B4, $A0)
	%SeqTempoFade($3C, $1F)
	db $60,$AD
	%SeqTempoFade($1E, $19)
	db $54,$C8
	db $0C,$C9
	%SeqEnd()
DATA_2E_song_01_pattern_01_voice_1:
	%SeqVolume($50)
	%SeqVolumeFade($B4, $A0)
	db $60,$7D,$AE
	db $54,$C8
	db $0C,$C9
	%SeqVolume($50)
	%SeqVolumeFade($B4, $A0)
	db $60,$AD
	db $54,$C8
	db $0C,$C9
DATA_2E_song_01_pattern_01_voice_2:
	%SeqCall(DATA_2E_song_01_sub_00, $02)
DATA_2E_song_01_pattern_01_voice_3:
	%SeqCall(DATA_2E_song_01_sub_01, $02)
DATA_2E_song_01_pattern_01_voice_7:
	%SeqVolume($3C)
	%SeqVolumeFade($C8, $78)
	db $06,$C9
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$B0
	db $0C,$49,$B4
	db $0C,$77,$B7
	%SeqVolume($3C)
	%SeqVolumeFade($C8, $78)
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$B0
	db $0C,$49,$B4
	db $06,$47,$B7
DATA_2E_song_01_pattern_02_voice_0:
	%SeqVolume($A0)
	%SeqVolumeFade($B4, $A0)
	%SeqTempoFade($50, $10)
	db $60,$7D,$AC
	%SeqPan($0E)
	%SeqTempo($19)
	db $8C,$8C,$8C,$8C
	%SeqEnd()
DATA_2E_song_01_pattern_02_voice_1:
	%SeqVolume($64)
	%SeqVolumeFade($C8, $C8)
	db $60,$7D,$AC
	%SeqPan($04)
	db $0C,$98
	db $0C,$4D,$98
	db $0C,$7D,$98
	db $0C,$4D,$98
	db $0C,$7D,$98
	db $0C,$4D,$98
	db $0C,$7D,$98
	db $0C,$4D,$98
	%SeqCall(DATA_2E_song_01_sub_02, $03)
DATA_2E_song_01_pattern_02_voice_2:
	%SeqVolume($64)
	%SeqVolumeFade($C8, $C8)
	db $0C,$7D,$B7
	db $0C,$4B,$B5
	db $0C,$7D,$B0
	db $0C,$4B,$AC
	db $0C,$7D,$AB
	db $0C,$4B,$A9
	db $0C,$7D,$A4
	db $0C,$4B,$A9
	db $60,$7D,$A8,$A9
	db $30,$AB,$AD,$AE,$B0
DATA_2E_song_01_pattern_02_voice_3:
	%SeqVolume($64)
	%SeqVolumeFade($C8, $C8)
	db $0C,$7D,$B2
	db $0C,$4B,$B0
	db $0C,$7D,$AC
	db $0C,$4B,$A9
	db $0C,$7D,$A6
	db $0C,$4B,$A4
	db $0C,$7D,$A0
	db $0C,$4B,$A4
	db $60,$7D,$9F,$A1
	db $30,$A2,$A4,$A6,$A8
DATA_2E_song_01_pattern_02_voice_4:
	%SeqInstrument($18)
	%SeqPan($10)
	%SeqVolume($82)
	db $60,$C9,$C9,$C9,$C9
	db $08,$7D,$C3
	db $08,$7B,$C0,$BC
	db $08,$79,$B9
	db $08,$7D,$C0
	db $08,$7B,$BC,$B9
	db $08,$79,$B5
	db $08,$7D,$BC
	db $08,$7B,$B9,$B5
	db $08,$79,$B2
DATA_2E_song_01_pattern_02_voice_5:
	%SeqInstrument($18)
	%SeqPan($12)
	%SeqVolume($82)
	db $60,$C9,$C9,$C9,$C9
	db $04,$C9
	db $08,$7D,$C1
	db $08,$7B,$BE,$BA
	db $08,$79,$B7
	db $08,$7D,$BE
	db $08,$7B,$BA,$B7
	db $08,$79,$B4
	db $08,$7D,$BA
	db $08,$7B,$B7,$B4
	db $04,$79,$B0
DATA_2E_song_01_pattern_02_voice_7:
	%SeqVolume($3C)
	%SeqVolumeFade($C8, $78)
	db $06,$C9
	db $0C,$7D,$B7
	db $0C,$4B,$B5
	db $0C,$7D,$B0
	db $0C,$4B,$AC
	db $0C,$7D,$AB
	db $0C,$4B,$A9
	db $0C,$7D,$A4
	db $0C,$4B,$A9
	db $60,$7D,$A8,$A9
	db $30,$AB,$AD,$AE
	db $2A,$B0
DATA_2E_song_01_pattern_03_voice_0:
	%SeqTempo($1D)
	%SeqInstrument($1B)
	db $60,$7D,$91,$91,$8E,$8E
	%SeqEnd()
DATA_2E_song_01_pattern_03_voice_1:
	db $0C,$C9
	db $0C,$77,$9D,$9D,$9D
	db $0C,$79,$9D,$9D,$9D,$9D,$C9
	db $0C,$7B,$9D,$9D,$9D
	db $0C,$7D,$9D,$9D,$9D,$9D,$C9
	db $0C,$77,$9A,$9A,$9A
	db $0C,$79,$9A,$9A,$9A,$9A,$C9
	db $0C,$7B,$9A,$9A,$9A
	db $0C,$7D,$9A,$9A,$9A,$9A
DATA_2E_song_01_pattern_03_voice_2:
	%SeqVolume($B4)
	%SeqCall(DATA_2E_song_01_sub_03, $01)
	db $C9,$A4,$A4,$A4
	db $0C,$79,$A8,$A8,$A8,$A8,$C9,$AB,$AB,$AB,$AF,$AF
	db $0C,$77,$AF,$AF
DATA_2E_song_01_pattern_03_voice_3:
	%SeqVolume($B4)
	db $0C,$C9
	db $0C,$77,$A1,$A1,$A1
	db $0C,$79,$A4,$A4,$A4,$A4,$C9,$A8,$A8,$A8,$AB,$AB
	db $0C,$77,$AB,$AB,$C9,$A1,$A1,$A1
	db $0C,$79,$A4,$A4,$A4,$A4,$C9,$A8,$A8,$A8,$AB,$AB
	db $0C,$77,$AB,$AB
DATA_2E_song_01_pattern_03_voice_4:
	%SeqInstrument($1B)
	%SeqPan($08)
	%SeqVolume($B4)
	%SeqVibrato($0C, $1C, $1C)
	db $0C,$C9
	db $0C,$77,$9D,$9D,$9D
	db $0C,$79,$A1,$A1,$A1,$A1,$C9,$A4,$A4,$A4,$A8,$A8
	db $0C,$77,$A8,$A8,$C9,$9D,$9D,$9D
	db $0C,$79,$A1,$A1,$A1,$A1,$C9,$A4,$A4,$A4,$A8,$A8
	db $0C,$77,$A8,$A8
DATA_2E_song_01_pattern_03_voice_7:
	%SeqCall(DATA_2E_song_01_sub_04, $01)
	db $C9,$A4,$A4,$A4
	db $0C,$79,$A8,$A8,$A8,$A8,$C9,$AB,$AB,$AB,$AF,$AF
	db $0C,$77,$AF
	db $06,$AF
DATA_2E_song_01_pattern_04_voice_0:
	db $60,$7D,$93,$93,$8C,$8C
	%SeqEnd()
DATA_2E_song_01_pattern_04_voice_1:
	db $0C,$C9
	db $0C,$77,$9F,$9F,$9F
	db $0C,$79,$9F,$9F,$9F,$9F,$C9
	db $0C,$7B,$9F,$9F,$9F
	db $0C,$7D,$9F,$9F,$9F,$9F,$C9
	db $0C,$77,$98,$98,$98
	db $0C,$79,$98,$98,$98,$98,$C9
	db $0C,$7B,$98,$98,$98,$98,$98,$98,$98
DATA_2E_song_01_pattern_04_voice_2:
	%SeqCall(DATA_2E_song_01_sub_03, $01)
	db $C9,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8
DATA_2E_song_01_pattern_04_voice_3:
	db $0C,$C9
	db $0C,$77,$A1,$A1,$A1
	db $0C,$79,$A3,$A3,$A3,$A3,$C9,$A6,$A6,$A6,$A9,$A9
	db $0C,$77,$A9,$A9,$C9,$A3,$A3,$A3
	db $0C,$79,$A1,$A1,$A1,$A1,$A4,$A4,$A4,$A3
	db $0C,$7B,$A3,$A3,$A3,$A3
DATA_2E_song_01_pattern_04_voice_4:
	db $0C,$C9
	db $0C,$77,$9D,$9D,$9D
	db $0C,$79,$A1,$A1,$A1,$A1,$C9,$A3,$A3,$A3,$A6,$A6
	db $0C,$77,$A6,$A6,$C9,$9F,$9F,$9F
	db $0C,$79,$9D,$9D,$9D,$9D,$A1,$A1,$A1,$9F,$9F,$9F
	db $0C,$77,$9F,$9F
DATA_2E_song_01_pattern_04_voice_7:
	%SeqCall(DATA_2E_song_01_sub_04, $01)
	db $C9,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8,$A8
	db $06,$A8
	%SeqEnd()
DATA_2E_song_01_sub_00:
	%SeqVolume($64)
	%SeqVolumeFade($C8, $C8)
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$AD
	db $0C,$7D,$AB
	db $0C,$4B,$B0
	db $0C,$49,$B4
	db $0C,$47,$B7
	%SeqEnd()
DATA_2E_song_01_sub_01:
	%SeqVolume($64)
	%SeqVolumeFade($C8, $B4)
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$A9
	db $0C,$7D,$A8
	db $0C,$4B,$AB
	db $0C,$49,$B0
	db $0C,$47,$B4
	%SeqEnd()
DATA_2E_song_01_sub_02:
	db $0C,$7D,$98
	db $0C,$4D,$98
	db $0C,$7D,$98
	db $0C,$4D,$98
	db $0C,$7D,$98
	db $0C,$4D,$98
	db $0C,$7D,$98
	db $0C,$4D,$98
	%SeqEnd()
DATA_2E_song_01_sub_03:
	db $0C,$C9
	db $0C,$77,$A4,$A4,$A4
	db $0C,$79,$A8,$A8,$A8,$A8,$C9,$AB,$AB,$AB,$AF,$AF
	db $0C,$77,$AF,$AF
	%SeqEnd()
DATA_2E_song_01_sub_04:
	db $12,$C9
	db $0C,$77,$A4,$A4,$A4
	db $0C,$79,$A8,$A8,$A8,$A8,$C9,$AB,$AB,$AB,$AF,$AF
	db $0C,$77,$AF,$AF
	%SeqEnd()
DATA_2E_song_02:	; Welcome to Yoshi's Island
	dw DATA_2E_song_02_pattern_00
	dw DATA_2E_song_02_pattern_01
	%PhraseLoop($00FF, DATA_2E_song_02)
	%PhraseEnd()
DATA_2E_song_02_pattern_00:
	%Pattern(DATA_2E_song_02_pattern_00_voice_0, DATA_2E_song_02_pattern_00_voice_1, DATA_2E_song_02_pattern_00_voice_2, DATA_2E_song_02_pattern_00_voice_3, DATA_2E_song_02_pattern_00_voice_4, DATA_2E_song_02_pattern_00_voice_5, $0000, DATA_2E_song_02_pattern_00_voice_7)
DATA_2E_song_02_pattern_01:
	%Pattern(DATA_2E_song_02_pattern_01_voice_0, DATA_2E_song_02_pattern_01_voice_1, DATA_2E_song_02_pattern_01_voice_2, DATA_2E_song_02_pattern_01_voice_3, DATA_2E_song_02_pattern_01_voice_4, DATA_2E_song_02_pattern_01_voice_5, $0000, DATA_2E_song_02_pattern_01_voice_7)
DATA_2E_song_02_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqMasterVolume($78)
	%SeqMasterVolumeFade($60, $B4)
	%SeqTempo($25)
	%SeqEchoOn($FF, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($28, $14, $14)
	%SeqInstrument($1B)
	%SeqVolume($E6)
	%SeqVibrato($18, $1C, $18)
	%SeqPan($0E)
	%SeqCall(DATA_2E_song_02_sub_00, $03)
	%SeqMasterVolumeFade($60, $78)
	db $0C,$6F,$A6
	db $0C,$5D,$A6,$A6
	db $0C,$6F,$A6
	db $0C,$5D,$A6,$A6
	db $0C,$6F,$A6
	db $0C,$5D,$A6
	%SeqEnd()
DATA_2E_song_02_pattern_00_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($E6)
	%SeqVibrato($12, $1C, $18)
	%SeqPan($0D)
	%SeqCall(DATA_2E_song_02_sub_01, $04)
DATA_2E_song_02_pattern_00_voice_2:
	%SeqInstrument($1B)
	%SeqVolume($E6)
	%SeqVibrato($14, $1C, $14)
	%SeqPan($0B)
	%SeqCall(DATA_2E_song_02_sub_02, $04)
DATA_2E_song_02_pattern_00_voice_3:
	%SeqInstrument($18)
	%SeqVolume($E6)
	%SeqVibrato($14, $0A, $14)
	%SeqPan($04)
	db $24,$7F,$93,$9A
	db $18,$9F,$C8,$93,$9A,$9F
	db $24,$93,$9A
	db $18,$9F,$C8,$93,$9A,$9F
DATA_2E_song_02_pattern_00_voice_4:
	%SeqInstrument($1B)
	%SeqVolume($A0)
	%SeqVibrato($16, $16, $16)
	%SeqPan($12)
	db $04,$C9
	db $0C,$6F,$A6
	db $0C,$5D,$A6,$A6
	db $0C,$6F,$A6
	db $0C,$5D,$A6,$A6
	db $0C,$6F,$A6
	db $0C,$5D,$A6
	%SeqCall(DATA_2E_song_02_sub_00, $02)
	db $0C,$6F,$A6
	db $0C,$5D,$A6,$A6
	db $0C,$6F,$A6
	db $0C,$5D,$A6,$A6
	db $0C,$6F,$A6
	db $08,$5D,$A6
DATA_2E_song_02_pattern_00_voice_5:
	%SeqInstrument($18)
	%SeqVolume($B4)
	%SeqVibrato($14, $0A, $14)
	%SeqPan($02)
	db $02,$C9
	db $24,$7F,$93,$9A
	db $18,$9F,$C8,$93,$9A,$9F
	db $24,$93,$9A
	db $18,$9F,$C8,$93,$9A
	db $16,$9F
DATA_2E_song_02_pattern_00_voice_7:
	%SeqInstrument($02)
	%SeqVolume($F0)
	%SeqPan($0C)
	%SeqPitchEnvelopeTo($00, $08, $FD)
	%SeqCall(DATA_2E_song_02_sub_03, $01)
DATA_2E_song_02_pattern_01_voice_0:
	%SeqMasterVolumeFade($60, $78)
	%SeqCall(DATA_2E_song_02_sub_04, $03)
	%SeqMasterVolumeFade($60, $B4)
	db $0C,$6F,$A9
	db $0C,$5D,$A9,$A9
	db $0C,$6F,$A9
	db $0C,$5D,$A9,$A9
	db $0C,$6F,$A9
	db $0C,$5D,$A9
	%SeqEnd()
DATA_2E_song_02_pattern_01_voice_1:
	%SeqCall(DATA_2E_song_02_sub_05, $04)
DATA_2E_song_02_pattern_01_voice_2:
	%SeqCall(DATA_2E_song_02_sub_06, $04)
DATA_2E_song_02_pattern_01_voice_3:
	%SeqInstrument($18)
	%SeqVolume($E6)
	%SeqVibrato($14, $0A, $14)
	%SeqPan($04)
	db $24,$7F,$96,$9D
	db $18,$A2,$C8,$96,$9D,$A2
	db $24,$96,$9D
	db $18,$A2,$C8,$96,$9D,$A2
DATA_2E_song_02_pattern_01_voice_4:
	db $04,$C9
	db $0C,$6F,$A9
	db $0C,$5D,$A9,$A9
	db $0C,$6F,$A9
	db $0C,$5D,$A9,$A9
	db $0C,$6F,$A9
	db $0C,$5D,$A9
	%SeqCall(DATA_2E_song_02_sub_04, $02)
	db $0C,$6F,$A9
	db $0C,$5D,$A9,$A9
	db $0C,$6F,$A9
	db $0C,$5D,$A9,$A9
	db $0C,$6F,$A9
	db $08,$5D,$A9
DATA_2E_song_02_pattern_01_voice_5:
	%SeqInstrument($18)
	%SeqVolume($B4)
	%SeqVibrato($0A, $14, $14)
	%SeqPan($02)
	db $02,$C9
	db $24,$7F,$96,$9D
	db $18,$A2,$C8,$96,$9D,$A2
	db $24,$96,$9D
	db $18,$A2,$C8,$96,$9D
	db $16,$A2
DATA_2E_song_02_pattern_01_voice_7:
	%SeqCall(DATA_2E_song_02_sub_03, $01)
	%SeqEnd()
DATA_2E_song_02_sub_00:
	db $0C,$6F,$A6
	db $0C,$5D,$A6,$A6
	db $0C,$6F,$A6
	db $0C,$5D,$A6,$A6
	db $0C,$6F,$A6
	db $0C,$5D,$A6
	%SeqEnd()
DATA_2E_song_02_sub_01:
	db $0C,$5F,$A3
	db $0C,$4D,$A3,$A3
	db $0C,$5F,$A3
	db $0C,$4D,$A3,$A3
	db $0C,$5F,$A3
	db $0C,$4D,$A3
	%SeqEnd()
DATA_2E_song_02_sub_02:
	db $0C,$5F,$A1
	db $0C,$4D,$A1,$A1
	db $0C,$5F,$A1
	db $0C,$4D,$A1,$A1
	db $0C,$5F,$A1
	db $0C,$4D,$A1
	%SeqEnd()
DATA_2E_song_02_sub_03:
	db $18,$7F,$93
	db $0C,$3B,$AB
	db $18,$7F,$93
	db $0C,$3B,$AB
	db $18,$7F,$93
	db $0C,$C9
	db $0C,$37,$AB
	db $0C,$3F,$93
	db $0C,$37,$AB
	db $18,$7F,$93
	db $18,$3B,$AB
	db $18,$7F,$93
	db $0C,$3B,$AB
	db $18,$7F,$93
	db $0C,$3B,$AB
	db $18,$7F,$93
	db $0C,$C9
	db $0C,$37,$AB
	db $0C,$7F,$93
	db $0C,$37,$AB
	db $18,$7F,$93
	db $18,$3B,$AB
	%SeqEnd()
DATA_2E_song_02_sub_04:
	db $0C,$6F,$A9
	db $0C,$5D,$A9,$A9
	db $0C,$6F,$A9
	db $0C,$5D,$A9,$A9
	db $0C,$6F,$A9
	db $0C,$5D,$A9
	%SeqEnd()
DATA_2E_song_02_sub_05:
	db $0C,$5F,$A6
	db $0C,$4D,$A6,$A6
	db $0C,$5F,$A6
	db $0C,$4D,$A6,$A6
	db $0C,$5F,$A6
	db $0C,$4D,$A6
	%SeqEnd()
DATA_2E_song_02_sub_06:
	db $0C,$5F,$A4
	db $0C,$4D,$A4,$A4
	db $0C,$5F,$A4
	db $0C,$4D,$A4,$A4
	db $0C,$5F,$A4
	db $0C,$4D,$A4
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_2E_song_01
	dw DATA_2E_song_02
	dw DATA_2E_song_03
	dw DATA_2E_song_04
	dw $0000				; no song
	dw $0000				; no song
	dw DATA_2E_song_07
	dw DATA_2E_song_08
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
