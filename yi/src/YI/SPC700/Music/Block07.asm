; Music block $07, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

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
DATA_07_song_01:	; Bonus Game
	dw DATA_07_song_01_pattern_00
DATA_07_song_01_loop:
	dw DATA_07_song_01_pattern_01
	dw DATA_07_song_01_pattern_02
	dw DATA_07_song_01_pattern_03
	dw DATA_07_song_01_pattern_04
	dw DATA_07_song_01_pattern_05
	dw DATA_07_song_01_pattern_06
	%PhraseLoop($00FF, DATA_07_song_01_loop)
	%PhraseEnd()
DATA_07_song_01_pattern_01:
	%Pattern(DATA_07_song_01_pattern_01_voice_0, DATA_07_song_01_pattern_01_voice_1, DATA_07_song_01_pattern_01_voice_2, DATA_07_song_01_pattern_01_voice_3, DATA_07_song_01_pattern_01_voice_4, $0000, $0000, DATA_07_song_01_pattern_01_voice_7)
DATA_07_song_01_pattern_02:
	%Pattern(DATA_07_song_01_pattern_02_voice_0, DATA_07_song_01_pattern_02_voice_1, DATA_07_song_01_pattern_02_voice_2, DATA_07_song_01_pattern_02_voice_3, DATA_07_song_01_pattern_02_voice_4, $0000, DATA_07_song_01_pattern_02_voice_6, DATA_07_song_01_pattern_02_voice_7)
DATA_07_song_01_pattern_03:
	%Pattern(DATA_07_song_01_pattern_03_voice_0, DATA_07_song_01_pattern_03_voice_1, DATA_07_song_01_pattern_03_voice_2, DATA_07_song_01_pattern_03_voice_3, DATA_07_song_01_pattern_03_voice_4, $0000, $0000, DATA_07_song_01_pattern_03_voice_7)
DATA_07_song_01_pattern_04:
	%Pattern(DATA_07_song_01_pattern_04_voice_0, DATA_07_song_01_pattern_04_voice_1, DATA_07_song_01_pattern_04_voice_2, DATA_07_song_01_pattern_04_voice_3, DATA_07_song_01_pattern_04_voice_4, $0000, DATA_07_song_01_pattern_04_voice_6, DATA_07_song_01_pattern_04_voice_7)
DATA_07_song_01_pattern_05:
	%Pattern(DATA_07_song_01_pattern_05_voice_0, DATA_07_song_01_pattern_05_voice_1, DATA_07_song_01_pattern_05_voice_2, DATA_07_song_01_pattern_05_voice_3, DATA_07_song_01_pattern_05_voice_4, $0000, DATA_07_song_01_pattern_05_voice_6, DATA_07_song_01_pattern_05_voice_7)
DATA_07_song_01_pattern_06:
	%Pattern(DATA_07_song_01_pattern_06_voice_0, DATA_07_song_01_pattern_06_voice_1, DATA_07_song_01_pattern_06_voice_2, DATA_07_song_01_pattern_06_voice_3, DATA_07_song_01_pattern_06_voice_4, $0000, DATA_07_song_01_pattern_06_voice_6, DATA_07_song_01_pattern_06_voice_7)
DATA_07_song_01_pattern_00:
	%Pattern(DATA_07_song_01_pattern_00_voice_0, DATA_07_song_01_pattern_00_voice_1, DATA_07_song_01_pattern_00_voice_2, DATA_07_song_01_pattern_00_voice_3, DATA_07_song_01_pattern_00_voice_4, $0000, DATA_07_song_01_pattern_00_voice_6, $0000)
DATA_07_song_01_pattern_01_voice_0:
	%SeqMasterVolume($C8)
	%SeqInstrument($1B)
	%SeqPan($0A)
	%SeqVolume($DC)
	%SeqTremolo($00, $28, $46)
	db $46,$79,$BC
	db $32,$78,$BB
	db $18,$BC
	%SeqCall(DATA_07_song_01_sub_00, $01)
	db $78,$77,$B5
	db $18,$C9
	%SeqEnd()
DATA_07_song_01_pattern_01_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($B4)
	%SeqPan($0E)
	db $48,$4B,$98,$93,$98,$93,$98,$93,$9A,$95
DATA_07_song_01_pattern_01_voice_2:
	%SeqInstrument($1B)
	%SeqVolume($A0)
	%SeqPan($08)
	db $18,$C9
	db $18,$4B,$AB
	db $30,$AB
	db $18,$AB
	db $18,$7B,$AB
	%SeqCall(DATA_07_song_01_sub_01, $02)
	db $18,$4B,$C8,$AD
	db $30,$AD
	db $18,$AD
	db $18,$7B,$AD
DATA_07_song_01_pattern_01_voice_3:
	%SeqInstrument($1B)
	%SeqVolume($A0)
	%SeqPan($06)
	db $18,$C9
	db $18,$4B,$A8
	db $30,$A8
	db $18,$A8
	db $18,$7B,$A8
	%SeqCall(DATA_07_song_01_sub_02, $02)
	db $18,$4B,$C8,$A9
	db $30,$A9
	db $18,$A9
	db $18,$7B,$A9
DATA_07_song_01_pattern_01_voice_4:
	%SeqInstrument($1B)
	%SeqPan($0C)
	%SeqVolume($B4)
	%SeqTremolo($00, $1E, $46)
	db $46,$79,$B4
	db $32,$78,$B4
	db $18,$B4
	db $48,$79,$B4
	db $46,$49,$B4
	db $02,$78,$B4
	db $17,$C8
	db $16,$76,$B4
	db $19,$77,$B4
	db $18,$79,$B4
	db $19,$68,$B4
	db $19,$78,$B0
	db $48,$77,$B2,$C9
DATA_07_song_01_pattern_01_voice_7:
	%SeqInstrument($1B)
	%SeqPan($04)
	%SeqVolume($8C)
	db $06,$C9
	db $46,$79,$BC
	db $32,$78,$BB
	db $18,$BC
	%SeqCall(DATA_07_song_01_sub_00, $01)
	db $48,$77,$B5
	db $42,$C9
DATA_07_song_01_pattern_02_voice_0:
	db $46,$7A,$BE
	db $2F,$79,$BC
	db $18,$78,$BE
	db $03,$79,$BC
	%SeqCall(DATA_07_song_01_sub_03, $01)
	db $78,$C8
	db $18,$C9
	%SeqEnd()
DATA_07_song_01_pattern_02_voice_1:
	db $48,$4B,$9A,$95,$9A,$95,$9A,$95,$98,$93
DATA_07_song_01_pattern_02_voice_2:
	%SeqCall(DATA_07_song_01_sub_04, $03)
	db $18,$4B,$C8,$AB
	db $30,$AB
	db $18,$AB
	db $18,$7B,$AB
DATA_07_song_01_pattern_02_voice_3:
	%SeqCall(DATA_07_song_01_sub_05, $02)
	db $18,$4B,$C8,$A9
	db $30,$A9
	db $18,$6B,$A9
	db $18,$7B,$A9
	db $18,$4B,$C8,$A8
	db $30,$A8
	db $18,$A8
	db $18,$7B,$A8
DATA_07_song_01_pattern_02_voice_4:
	db $46,$79,$B5
	db $32,$78,$B5
	db $18,$B5
	db $48,$79,$B5
	db $46,$49,$B5
	db $02,$78,$B5
	db $17,$C8
	db $16,$76,$B5
	db $19,$77,$B5
	db $18,$79,$B5
	db $19,$68,$B5
	db $19,$78,$B5
	db $48,$77,$AB,$C9
DATA_07_song_01_pattern_02_voice_6:
	db $48,$C9,$C9,$C9,$C9,$C9,$C9
	%SeqInstrument($02)
	%SeqVolume($DC)
	db $18,$C9
	db $08,$75,$B5
	db $08,$79,$B5
	db $08,$7B,$B5
	db $08,$7D,$B5
	db $08,$7F,$B5
	db $08,$7D,$B5
	db $08,$7C,$B5
	db $08,$7B,$B5
	db $08,$7A,$B5
	db $08,$79,$B5
	db $08,$78,$B5
	db $08,$77,$B5
	db $08,$76,$B5
	db $08,$75,$B5
	db $08,$74,$B5
DATA_07_song_01_pattern_02_voice_7:
	db $06,$C9
	db $46,$7A,$BE
	db $2F,$79,$BC
	db $18,$78,$BE
	db $03,$79,$BC
	%SeqCall(DATA_07_song_01_sub_03, $01)
	db $48,$58,$C8
	db $42,$C9
DATA_07_song_01_pattern_03_voice_0:
	db $45,$79,$BC
	db $31,$BB
	db $18,$BC
	db $02,$BB
	%SeqCall(DATA_07_song_01_sub_06, $01)
	db $78,$58,$C8
	db $18,$C9
	%SeqEnd()
DATA_07_song_01_pattern_03_voice_1:
	db $48,$4B,$98,$93,$98,$93,$98,$9C,$9D,$98
DATA_07_song_01_pattern_03_voice_2:
	db $18,$C9
	db $18,$4B,$AB
	db $30,$AB
	db $18,$AB
	db $18,$7B,$AB
	%SeqCall(DATA_07_song_01_sub_01, $02)
	db $18,$4B,$C8,$AD
	db $30,$AD
	db $18,$AD
	db $18,$7B,$AD
DATA_07_song_01_pattern_03_voice_3:
	db $18,$C9
	db $18,$4B,$A8
	db $30,$A8
	db $18,$A8
	db $18,$7B,$A8
	%SeqCall(DATA_07_song_01_sub_02, $02)
	db $18,$4B,$C8,$A9
	db $30,$A9
	db $18,$A9
	db $18,$7B,$A9
DATA_07_song_01_pattern_03_voice_4:
	db $46,$79,$B4
	db $32,$78,$B4
	db $18,$B4
	db $48,$79,$B4
	db $46,$49,$B0
	db $02,$78,$AB
	db $17,$C8
	db $16,$76,$AD
	db $19,$77,$AF
	db $18,$79,$B4
	db $19,$68,$B5
	db $19,$78,$B7
	db $48,$77,$B0,$C9
DATA_07_song_01_pattern_03_voice_7:
	db $06,$C9
	db $45,$79,$BC
	db $31,$BB
	db $18,$BC
	db $02,$BB
	%SeqCall(DATA_07_song_01_sub_06, $01)
	db $48,$58,$C8
	db $42,$C9
DATA_07_song_01_pattern_04_voice_0:
	db $45,$7A,$C1
	db $32,$77,$C0
	db $17,$78,$BE
	db $02,$77,$C0
	%SeqCall(DATA_07_song_01_sub_07, $01)
	db $78,$58,$C8
	db $18,$C9
	%SeqEnd()
DATA_07_song_01_pattern_04_voice_1:
	db $48,$4B,$9D,$9E,$9F,$A1,$9A,$93,$98,$93
DATA_07_song_01_pattern_04_voice_2:
	db $18,$4B,$C8,$AD
	db $30,$AD
	db $18,$AD
	db $18,$7B,$AD
	db $18,$4B,$C8,$AB
	db $30,$AB
	db $18,$AD
	db $18,$7B,$AD
	db $18,$4B,$C8,$AD
	db $30,$AD
	db $18,$AF
	db $18,$7B,$AF
	db $18,$4B,$C8,$B0
	db $30,$B0
	db $18,$B0
	db $18,$7B,$B0
DATA_07_song_01_pattern_04_voice_3:
	db $18,$4B,$C8,$A9
	db $30,$A9
	db $18,$AA
	db $18,$7B,$AA
	db $18,$4B,$C8,$A8
	db $30,$A8
	db $18,$A8
	db $18,$7B,$A8
	db $18,$4B,$C8,$A9
	db $30,$A9
	db $18,$A9
	db $18,$7B,$A9
	db $18,$4B,$C8,$A8
	db $30,$A8
	db $18,$A8
	db $18,$7B,$A8
DATA_07_song_01_pattern_04_voice_4:
	db $45,$7A,$B9
	db $32,$77,$B9
	db $17,$78,$B9
	db $02,$77,$B7
	db $45,$C8
	db $31,$59,$B0
	db $16,$68,$B0
	db $04,$79,$B2
	db $2E,$C8
	db $17,$B5
	db $2F,$68,$B5
	db $17,$76,$B7
	db $05,$77,$B4
	db $48,$58,$C8,$C9
DATA_07_song_01_pattern_04_voice_6:
	db $48,$C9,$C9,$C9,$C9,$C9,$C9
	db $18,$C9
	db $08,$75,$B5
	db $08,$79,$B5
	db $08,$7B,$B5
	db $08,$7D,$B5
	db $08,$7F,$B5
	db $08,$7D,$B5
	db $08,$7C,$B5
	db $08,$7B,$B5
	db $08,$7A,$B5
	db $08,$79,$B5
	db $08,$78,$B5
	db $08,$77,$B5
	db $08,$76,$B5
	db $08,$75,$B5
	db $08,$74,$B5
DATA_07_song_01_pattern_04_voice_7:
	db $06,$C9
	db $45,$7A,$C1
	db $32,$77,$C0
	db $17,$78,$BE
	db $02,$77,$C0
	%SeqCall(DATA_07_song_01_sub_07, $01)
	db $48,$58,$C8
	db $42,$C9
DATA_07_song_01_pattern_05_voice_0:
	db $0C,$7D,$B9
	db $0C,$76,$B5
	db $0C,$78,$B9
	db $0C,$75,$B5
	db $0C,$76,$B9
	db $0D,$65,$B5
	db $0D,$74,$B9
	db $0D,$72,$B5
	db $2D,$79,$BC
	%SeqCall(DATA_07_song_01_sub_08, $01)
	db $0C,$7D,$B4
	db $0C,$75,$B0
	db $0B,$78,$B4
	db $0D,$66,$B0
	db $0A,$65,$B4
	db $0E,$76,$B0
	db $09,$78,$B4
	db $0D,$B0
	db $32,$69,$B7
	%SeqEnd()
DATA_07_song_01_pattern_05_voice_1:
	db $48,$2B,$9D,$9D,$9C,$9C,$9A,$9A,$98,$98
DATA_07_song_01_pattern_05_voice_2:
	%SeqCall(DATA_07_song_01_sub_09, $01)
	db $C9,$A8,$A8,$C9,$A8,$A8
DATA_07_song_01_pattern_05_voice_3:
	%SeqCall(DATA_07_song_01_sub_0A, $01)
	db $C9,$A4,$A4,$C9,$A4,$A4
DATA_07_song_01_pattern_05_voice_4:
	db $0C,$7D,$B0,$C9
	db $0C,$78,$B0,$C9
	db $0C,$76,$B0
	db $0D,$C9,$B0,$C9
	db $2D,$79,$B9
	db $0C,$7D,$B0,$C9
	db $0C,$78,$B0,$C9
	db $0C,$76,$B0
	db $0D,$C9,$B0,$C9
	db $2D,$79,$B7
	db $0C,$7D,$AF,$C9,$AF,$C9
	db $0C,$76,$AF
	db $0D,$C9,$AF,$C9
	db $2D,$79,$AB
	db $0C,$7D,$AB,$C9
	db $0C,$78,$AB,$C9
	db $0C,$76,$AB
	db $0D,$C9,$AB,$C9
	db $2D,$79,$B4
DATA_07_song_01_pattern_05_voice_6:
	%SeqInstrument($0E)
	%SeqVolume($8C)
	%SeqPan($10)
	db $0C,$7D,$C0
	db $0C,$76,$BC
	db $0C,$78,$C0
	db $0C,$75,$BC
	db $0C,$76,$C0
	db $0D,$65,$BC
	db $0D,$74,$C0
	db $0D,$72,$BC
	db $2D,$79,$C3
	db $0C,$7D,$BE
	db $0D,$76,$BB
	db $0C,$79,$BE
	db $0C,$76,$BB
	db $0B,$78,$BE
	db $0C,$76,$BB
	db $0B,$79,$BE
	db $0D,$77,$BB
	db $30,$79,$C3
	db $0C,$7D,$BC
	db $0C,$78,$B9,$BC
	db $0C,$77,$B9
	db $0B,$BC
	db $0B,$67,$B9
	db $0E,$38,$BC
	db $0C,$71,$B9
	db $30,$79,$C2
	db $0C,$7D,$BB
	db $0C,$75,$B7
	db $0B,$78,$BB
	db $0D,$66,$B7
	db $0A,$65,$BB
	db $0E,$76,$B7
	db $09,$78,$BB
	db $0D,$B7
	db $32,$69,$BE
DATA_07_song_01_pattern_05_voice_7:
	db $06,$C9
	db $0C,$7D,$B9
	db $0C,$76,$B5
	db $0C,$78,$B9
	db $0C,$75,$B5
	db $0C,$76,$B9
	db $0D,$65,$B5
	db $0D,$74,$B9
	db $0D,$72,$B5
	db $2D,$79,$BC
	%SeqCall(DATA_07_song_01_sub_08, $01)
	db $0C,$7D,$B4
	db $0C,$75,$B0
	db $0B,$78,$B4
	db $0D,$66,$B0
	db $0A,$65,$B4
	db $0E,$76,$B0
	db $09,$78,$B4
	db $0D,$B0
	db $2C,$69,$B7
DATA_07_song_01_pattern_06_voice_0:
	db $0C,$78,$B9
	db $0D,$B5
	db $0A,$77,$B9
	db $0E,$B5
	db $0A,$78,$B9
	db $0E,$67,$B5
	db $09,$78,$B9
	db $0F,$68,$B5
	db $2F,$79,$BC
	%SeqCall(DATA_07_song_01_sub_0B, $01)
	db $78,$C8
	db $18,$C9
	%SeqEnd()
DATA_07_song_01_pattern_06_voice_1:
	db $48,$2B,$9D,$9D,$9C,$A1,$9A,$9F,$98,$98
DATA_07_song_01_pattern_06_voice_2:
	%SeqCall(DATA_07_song_01_sub_09, $01)
	db $C9,$A8,$A8
	db $48,$A8
DATA_07_song_01_pattern_06_voice_3:
	%SeqCall(DATA_07_song_01_sub_0A, $01)
	db $C9,$A4,$A4
	db $48,$A4
DATA_07_song_01_pattern_06_voice_4:
	db $0C,$7D,$B0,$C9
	db $0C,$78,$B0,$C9
	db $0C,$76,$B0
	db $0D,$C9,$B0,$C9
	db $2D,$79,$B9
	db $0C,$7D,$B0,$C9
	db $0C,$78,$B0,$C9
	db $0C,$76,$B0
	db $0D,$C9,$B0,$C9
	db $21,$79,$BD
	db $0C,$BD
	db $18,$7D,$B9,$B9,$B9,$B5,$B5,$B5
	db $78,$B4
	db $18,$C9
DATA_07_song_01_pattern_06_voice_6:
	db $0C,$78,$C0
	db $0D,$BC
	db $0A,$77,$C0
	db $0E,$BC
	db $0A,$78,$C0
	db $0E,$67,$BC
	db $09,$78,$C0
	db $0F,$68,$BC
	db $2F,$79,$C3
	db $0C,$78,$BE
	db $0C,$74,$BB
	db $0B,$78,$BE
	db $0D,$76,$BB
	db $0A,$BE
	db $0D,$67,$BB
	db $0B,$78,$BE
	db $0C,$67,$BB
	db $26,$7A,$C7
	db $0C,$C7
	db $16,$C7
	db $1A,$77,$C5
	db $18,$76,$C3
	db $1A,$79,$C0
	db $15,$67,$C2
	db $16,$79,$C5
	db $03,$C3
	db $78,$C8
	db $18,$C9
DATA_07_song_01_pattern_06_voice_7:
	db $06,$C9
	db $0C,$78,$B9
	db $0D,$B5
	db $0A,$77,$B9
	db $0E,$B5
	db $0A,$78,$B9
	db $0E,$67,$B5
	db $09,$78,$B9
	db $0F,$68,$B5
	db $2F,$79,$BC
	%SeqCall(DATA_07_song_01_sub_0B, $01)
	db $78,$C8
	db $12,$C9
DATA_07_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($33)
	%SeqMasterVolume($C8)
	%SeqInstrument($1B)
	%SeqPan($0A)
	%SeqVolume($C8)
	db $18,$79,$B7
	db $0C,$78,$B7,$B7
	db $18,$B7,$B7,$B5,$B2
	db $22,$AF
	db $0A,$48,$AF,$AF,$AF,$AF,$AF,$AF,$AF,$AF,$AF,$AF,$AF
	%SeqEnd()
DATA_07_song_01_pattern_00_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($C8)
	%SeqPan($0C)
	db $18,$79,$9F
	db $0C,$78,$9F,$9F
	db $18,$9F,$9F,$A1,$A2
	db $78,$A3
	db $18,$C9
DATA_07_song_01_pattern_00_voice_2:
	%SeqInstrument($1B)
	%SeqPan($08)
	%SeqVolume($C8)
	db $18,$79,$AF
	db $0C,$78,$AF,$AF
	db $18,$AF,$AF,$AF,$AF
	db $22,$AB
	db $0A,$48,$AB,$AB,$AB,$AB,$AB,$AB,$AB,$AB,$AB,$AB,$AB
DATA_07_song_01_pattern_00_voice_3:
	%SeqInstrument($1B)
	%SeqPan($06)
	%SeqVolume($C8)
	db $18,$79,$AB
	db $0C,$78,$AB,$AB
	db $18,$AB,$AB,$AB,$AB
	db $1D,$A6
	db $0A,$48,$A6,$A6,$A6,$A6,$A6,$A6,$A6,$A6,$A6,$A6
	db $0F,$A6
DATA_07_song_01_pattern_00_voice_4:
	%SeqInstrument($1B)
	%SeqPan($0E)
	%SeqVolume($C8)
	db $18,$79,$9A
	db $0C,$78,$9A,$9A
	db $18,$9A,$9A,$9C,$9D
	db $1D,$A9
	db $0A,$48,$A9,$A9,$A9,$A9,$A9,$A9,$A9,$A9,$A9,$A9
	db $0F,$A9
DATA_07_song_01_pattern_00_voice_6:
	%SeqInstrument($02)
	%SeqVolume($DC)
	db $48,$C9,$C9
	db $18,$C9
	db $08,$75,$B5
	db $08,$79,$B5
	db $08,$7B,$B5
	db $08,$7D,$B5
	db $08,$7F,$B5
	db $08,$7D,$B5
	db $08,$7C,$B5
	db $08,$7B,$B5
	db $08,$7A,$B5
	db $08,$79,$B5
	db $08,$78,$B5
	db $08,$77,$B5
	db $08,$76,$B5
	db $08,$75,$B5
	db $08,$74,$B5
	%SeqEnd()
DATA_07_song_01_sub_00:
	db $48,$79,$BB
	db $46,$49,$B7
	db $02,$78,$BB
	db $17,$C8
	db $16,$76,$B9
	db $19,$77,$BB
	db $18,$79,$B9
	db $19,$68,$B7
	db $19,$78,$B4
	%SeqEnd()
DATA_07_song_01_sub_01:
	db $18,$4B,$C8,$AB
	db $30,$AB
	db $18,$AB
	db $18,$7B,$AB
	%SeqEnd()
DATA_07_song_01_sub_02:
	db $18,$4B,$C8,$A8
	db $30,$A8
	db $18,$A8
	db $18,$7B,$A8
	%SeqEnd()
DATA_07_song_01_sub_03:
	db $44,$C8
	db $49,$48,$BB
	db $03,$7A,$BE
	db $17,$C8
	db $17,$78,$BC
	db $18,$79,$BE
	db $17,$78,$BC
	db $17,$68,$BB
	db $16,$78,$B9
	db $06,$79,$B4
	%SeqEnd()
DATA_07_song_01_sub_04:
	db $18,$4B,$C8,$AD
	db $30,$AD
	db $18,$AD
	db $18,$7B,$AD
	%SeqEnd()
DATA_07_song_01_sub_05:
	db $18,$4B,$C8,$A9
	db $30,$A9
	db $18,$A9
	db $18,$7B,$A9
	%SeqEnd()
DATA_07_song_01_sub_06:
	db $45,$C8
	db $4A,$59,$B7
	db $01,$7A,$B4
	db $16,$C8
	db $19,$68,$B5
	db $18,$78,$B7
	db $17,$79,$BC
	db $19,$BE
	db $17,$78,$C0
	db $02,$B9
	%SeqEnd()
DATA_07_song_01_sub_07:
	db $45,$C8
	db $31,$59,$B7
	db $16,$68,$B8
	db $04,$79,$B9
	db $2E,$C8
	db $17,$BC
	db $2F,$68,$BB
	db $17,$76,$C0
	db $05,$77,$BC
	%SeqEnd()
DATA_07_song_01_sub_08:
	db $0C,$7D,$B7
	db $0D,$76,$B4
	db $0C,$79,$B7
	db $0C,$76,$B4
	db $0B,$78,$B7
	db $0C,$76,$B4
	db $0B,$79,$B7
	db $0D,$77,$B4
	db $30,$79,$BC
	db $0C,$7D,$B5
	db $0C,$78,$B2,$B5
	db $0C,$77,$B2
	db $0B,$B5
	db $0B,$67,$B2
	db $0E,$38,$B5
	db $0C,$71,$B2
	db $30,$79,$BB
	%SeqEnd()
DATA_07_song_01_sub_09:
	db $18,$C9
	db $18,$4B,$AD,$AD,$C9,$AD,$AD,$C9,$AB,$AB,$C9,$AB,$AB,$C9,$A9,$A9
	db $C9,$A9,$A9
	%SeqEnd()
DATA_07_song_01_sub_0A:
	db $18,$C9
	db $18,$4B,$A9,$A9,$C9,$A9,$A9,$C9,$A8,$A8,$C9,$A8,$A8,$C9,$A6,$A6
	db $C9,$A6,$A6
	%SeqEnd()
DATA_07_song_01_sub_0B:
	db $0C,$78,$B7
	db $0C,$74,$B4
	db $0B,$78,$B7
	db $0D,$76,$B4
	db $0A,$B7
	db $0D,$67,$B4
	db $0B,$78,$B7
	db $0C,$67,$B4
	db $26,$7A,$C0
	db $0C,$C0
	db $16,$C0
	db $1A,$77,$BE
	db $18,$76,$BC
	db $1A,$79,$B9
	db $15,$67,$BB
	db $16,$79,$BE
	db $03,$BC
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_07_song_01
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
