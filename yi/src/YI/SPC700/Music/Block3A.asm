; Music block $3A, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

%SPCDataBlockStart(!ARAM_SPC_TblInstruments)
	db $00,$FE,$70,$B8,$04,$FF
	db $01,$FF,$E0,$B8,$05,$3D
	db $02,$FF,$E0,$B8,$07,$03
	db $03,$FF,$F0,$B8,$02,$00
	db $04,$FF,$EC,$B8,$06,$5F
	db $05,$FF,$E0,$B8,$08,$02
	db $06,$FF,$F6,$B8,$01,$81
	db $07,$FF,$E0,$B8,$04,$96
	db $08,$FF,$E0,$B8,$03,$74
	db $09,$8F,$19,$B8,$03,$00
	db $0A,$FF,$F0,$B8,$07,$7F
	db $0B,$FF,$E7,$B8,$0E,$FF
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_TblNoteGateVelocity)
	db $33,$66,$7F,$99,$B2,$CC,$E5,$FC
	db $19,$33,$4C,$66,$72,$7F,$8C,$99
	db $A5,$B2,$BF,$CC,$D8,$E5,$F2,$FC
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_EndingSongData)
DATA_3A_song_01:	; Ending (Part 1)
	dw DATA_3A_song_01_pattern_00
	dw DATA_3A_song_01_pattern_01
	dw DATA_3A_song_01_pattern_02
	dw DATA_3A_song_01_pattern_03
	dw DATA_3A_song_01_pattern_04
	dw DATA_3A_song_01_pattern_05
	dw DATA_3A_song_01_pattern_06
	%PhraseEnd()
DATA_3A_song_01_pattern_01:
	%Pattern(DATA_3A_song_01_pattern_01_voice_0, DATA_3A_song_01_pattern_01_voice_1, DATA_3A_song_01_pattern_01_voice_2, DATA_3A_song_01_pattern_01_voice_3, DATA_3A_song_01_pattern_01_voice_4, DATA_3A_song_01_pattern_01_voice_5, DATA_3A_song_01_pattern_01_voice_6, $0000)
DATA_3A_song_01_pattern_03:
	%Pattern(DATA_3A_song_01_pattern_03_voice_0, DATA_3A_song_01_pattern_03_voice_1, DATA_3A_song_01_pattern_03_voice_2, DATA_3A_song_01_pattern_03_voice_3, DATA_3A_song_01_pattern_03_voice_4, DATA_3A_song_01_pattern_03_voice_5, DATA_3A_song_01_pattern_03_voice_6, DATA_3A_song_01_pattern_03_voice_7)
DATA_3A_song_01_pattern_05:
	%Pattern(DATA_3A_song_01_pattern_05_voice_0, DATA_3A_song_01_pattern_05_voice_1, DATA_3A_song_01_pattern_05_voice_2, DATA_3A_song_01_pattern_05_voice_3, DATA_3A_song_01_pattern_05_voice_4, DATA_3A_song_01_pattern_05_voice_5, DATA_3A_song_01_pattern_05_voice_6, DATA_3A_song_01_pattern_05_voice_7)
DATA_3A_song_01_pattern_02:
	%Pattern(DATA_3A_song_01_pattern_02_voice_0, DATA_3A_song_01_pattern_02_voice_1, DATA_3A_song_01_pattern_02_voice_2, DATA_3A_song_01_pattern_02_voice_3, DATA_3A_song_01_pattern_02_voice_4, DATA_3A_song_01_pattern_02_voice_5, DATA_3A_song_01_pattern_02_voice_6, DATA_3A_song_01_pattern_02_voice_7)
DATA_3A_song_01_pattern_00:
	%Pattern(DATA_3A_song_01_pattern_00_voice_0, DATA_3A_song_01_pattern_00_voice_1, DATA_3A_song_01_pattern_00_voice_2, DATA_3A_song_01_pattern_00_voice_3, DATA_3A_song_01_pattern_00_voice_4, DATA_3A_song_01_pattern_00_voice_5, DATA_3A_song_01_pattern_00_voice_6, DATA_3A_song_01_pattern_00_voice_7)
DATA_3A_song_01_pattern_04:
	%Pattern(DATA_3A_song_01_pattern_04_voice_0, DATA_3A_song_01_pattern_04_voice_1, DATA_3A_song_01_pattern_04_voice_2, DATA_3A_song_01_pattern_04_voice_3, DATA_3A_song_01_pattern_04_voice_4, DATA_3A_song_01_pattern_04_voice_5, DATA_3A_song_01_pattern_04_voice_6, DATA_3A_song_01_pattern_04_voice_7)
DATA_3A_song_01_pattern_06:
	%Pattern(DATA_3A_song_01_pattern_06_voice_0, DATA_3A_song_01_pattern_06_voice_1, DATA_3A_song_01_pattern_06_voice_2, DATA_3A_song_01_pattern_06_voice_3, DATA_3A_song_01_pattern_06_voice_4, DATA_3A_song_01_pattern_06_voice_5, DATA_3A_song_01_pattern_06_voice_6, DATA_3A_song_01_pattern_06_voice_7)
DATA_3A_song_01_pattern_01_voice_0:
	%SeqTempo($0F)
	%SeqMasterVolume($8C)
	%SeqMasterVolumeFade($C0, $DC)
	%SeqInstrument($0A)
	%SeqPan($0A)
	%SeqVolume($F0)
	%SeqEchoOn($FF, $28, $28)
	%SeqEchoParams($02, $1E, $02)
	%SeqVibratoOff()
	%SeqVoiceTranspose($F4)
	%SeqCall(DATA_3A_song_01_sub_00, $01)
	%SeqEnd()
DATA_3A_song_01_pattern_01_voice_1:
	%SeqInstrument($0A)
	%SeqPan($0A)
	%SeqVolume($F0)
	%SeqVoiceTranspose($F4)
	%SeqCall(DATA_3A_song_01_sub_01, $01)
DATA_3A_song_01_pattern_01_voice_2:
	%SeqInstrument($00)
	%SeqVoiceTranspose($00)
	%SeqPan($0C)
	%SeqVolume($FA)
	db $0C,$C9
	db $11,$6B,$93
	db $07,$C9
	db $14,$6A,$9A
	db $04,$C9
	db $19,$67,$9F
	db $0B,$77,$A8
	%SeqCall(DATA_3A_song_01_sub_02, $01)
DATA_3A_song_01_pattern_01_voice_3:
	%SeqInstrument($00)
	%SeqVoiceTranspose($00)
	%SeqPan($0C)
	%SeqVolume($FA)
	%SeqCall(DATA_3A_song_01_sub_03, $01)
DATA_3A_song_01_pattern_01_voice_4:
	%SeqInstrument($00)
	%SeqVoiceTranspose($00)
	%SeqPan($0C)
	%SeqVolume($FA)
	%SeqCall(DATA_3A_song_01_sub_04, $01)
	db $60,$48,$C8
DATA_3A_song_01_pattern_01_voice_5:
	%SeqInstrument($0B)
	%SeqPan($06)
	%SeqVolume($82)
	%SeqVibrato($18, $26, $1E)
	db $5F,$C9
	db $60,$C9,$C9,$C9
	db $48,$7D,$93
	db $18,$9F
	db $48,$9D
	db $18,$9C
	db $48,$9A
	db $18,$97
	db $61,$6D,$98
DATA_3A_song_01_pattern_01_voice_6:
	%SeqInstrument($0B)
	%SeqPan($09)
	%SeqVolume($6E)
	%SeqVibrato($18, $28, $1E)
	db $65,$C9
	db $60,$C9,$C9,$C9
	db $48,$7D,$93
	db $18,$9F
	db $48,$9D
	db $18,$9C
	db $48,$9A
	db $18,$97
	db $5B,$6D,$98
DATA_3A_song_01_pattern_03_voice_0:
	%SeqTempo($0F)
	%SeqMasterVolume($B4)
	%SeqMasterVolumeFade($8C, $FA)
	%SeqInstrument($01)
	%SeqVolume($E6)
	%SeqVibrato($0A, $28, $26)
	%SeqPan($0B)
	%SeqVoiceTranspose($00)
	db $18,$7D,$AD
	db $24,$7B,$A3
	db $0C,$77,$A3
	db $08,$79,$A3,$A3
	db $08,$7B,$AD,$AD,$AF,$AD
	db $48,$67,$AB
	db $18,$7D,$A9
	db $24,$7B,$A1
	db $0C,$A1
	db $08,$7D,$A1
	db $08,$7B,$A1
	db $08,$7D,$A9
	%SeqMasterVolumeFade($5A, $C8)
	db $A9
	db $08,$79,$AB
	db $08,$7B,$A9
	db $48,$6B,$A8
	%SeqMasterVolumeFade($8C, $FA)
	%SeqCall(DATA_3A_song_01_sub_05, $01)
	db $0C,$79,$A9
	db $0C,$6B,$A6
	db $0C,$7B,$AB
	db $0C,$6B,$A8
	db $0C,$7B,$AD
	%SeqTempoFade($18, $0C)
	db $0C,$6B,$A9
	%SeqMasterVolumeFade($C8, $8C)
	db $0C,$7B,$B0
	db $0C,$6B,$AD
	%SeqTempo($19)
	db $18,$7D,$AF,$C8,$C8,$C8,$C8,$C8,$C8
	db $18,$68,$C8
	%SeqEnd()
DATA_3A_song_01_pattern_03_voice_1:
	%SeqInstrument($0B)
	%SeqVolume($C8)
	%SeqVibrato($0A, $2B, $26)
	%SeqPan($06)
	%SeqVoiceTranspose($00)
	db $2F,$7D,$91
	db $30,$93,$90,$95,$8E,$93
	db $60,$8C
	db $30,$91,$91,$90,$95
	db $18,$6D,$8E,$90,$91,$92
	db $60,$7D,$93
	db $61,$C8
DATA_3A_song_01_pattern_03_voice_2:
	%SeqInstrument($02)
	%SeqVolume($B4)
	%SeqPan($0C)
	%SeqVibrato($14, $14, $14)
	%SeqFineTune($00)
	db $0A,$C9
	db $0C,$79,$A1
	db $0C,$5B,$A1,$A1,$C9
	db $0C,$5D,$A3,$A3,$A3,$C9
	db $0C,$79,$A3
	db $0C,$5B,$A3,$A3,$C9
	db $0C,$5D,$A5,$A5,$A5,$C9
	db $0C,$79,$A4
	db $0C,$5B,$A4,$A4,$C9
	db $0C,$5D,$A3,$A3,$A3,$C9
	db $0C,$79,$A3
	db $0C,$5B,$A3,$A4,$A6
	db $0C,$5D,$A8,$A9,$AB,$C9
	db $0C,$79,$A1
	db $0C,$5B,$A1,$A1,$C9
	db $0C,$5D,$A3,$A3,$A3,$C9
	db $0C,$79,$A3
	db $0C,$5B,$A3,$A3,$C9
	db $0C,$5D,$A5,$A5,$A5,$C9
	db $0C,$79,$A1,$C9
	db $0C,$5B,$A3,$C9
	db $0C,$5D,$A4,$C9,$A4,$C9
	db $56,$79,$A3
	db $60,$C8
DATA_3A_song_01_pattern_03_voice_3:
	%SeqInstrument($02)
	%SeqVolume($B4)
	%SeqPan($0D)
	%SeqVibrato($14, $14, $14)
	%SeqFineTune($00)
	db $0A,$C9
	db $0C,$79,$9D
	db $0C,$5B,$9D,$9D,$C9
	db $0C,$5D,$9D,$9D,$9D,$C9
	db $0C,$79,$9F
	db $0C,$5B,$9F,$9F,$C9
	db $0C,$5D,$A1,$A1,$A1,$C9
	db $0C,$79,$A1
	db $0C,$5B,$A1,$A1,$C9
	db $0C,$5D,$9D,$9D,$9D,$C9
	db $0C,$79,$9F
	db $0C,$5B,$9F,$A1,$A3
	db $0C,$5D,$A4,$A6,$A8,$C9
	db $0C,$79,$9D
	db $0C,$5B,$9D,$9D,$C9
	db $0C,$5D,$9D,$9D,$9D,$C9
	db $0C,$79,$9F
	db $0C,$5B,$9F,$9F,$C9
	db $0C,$5D,$9F,$9F,$9F,$C9
	db $0C,$79,$9D,$C9
	db $0C,$5B,$9F,$C9
	db $0C,$5D,$A1,$C9,$A1,$C9
	db $56,$79,$9F
	db $60,$C8
DATA_3A_song_01_pattern_03_voice_4:
	%SeqInstrument($03)
	%SeqPan($0E)
	%SeqVolume($DC)
	db $60,$C9,$C9,$C9
	db $03,$77,$8C,$8E,$90,$91,$93,$95,$96,$98,$9A,$9C,$9D,$9F,$A1,$A2
	db $A4,$A6,$A8,$A9,$AB,$AD,$AE,$B0,$B2,$B4
	db $03,$75,$B5,$B7
	db $03,$73,$B9,$BA
	db $03,$72,$BC,$BE,$C0,$C1
	db $60,$C9,$C9,$C9
	db $03,$75,$C3,$C1,$C0,$BE,$BC,$BB,$B9,$B7,$BE,$BC,$BB,$B9,$B7,$B5
	db $B4,$B2,$B9,$B7,$B5,$B4,$B2,$B0,$AF,$AD,$B5,$B4,$B2,$B0,$AF,$AD
	db $AB,$A9,$B2,$B0,$AF,$AD,$AB,$A9,$A8,$A6,$AF,$AD,$AB,$A9,$A8,$A6
	db $A4,$A3,$A8,$A6,$A4,$A3,$A1,$9F,$9D,$9C
	db $03,$73,$9A,$98
	db $03,$72,$97,$95
	db $03,$71,$93,$91,$90,$8E
DATA_3A_song_01_pattern_03_voice_5:
	%SeqInstrument($01)
	%SeqVolume($D2)
	%SeqVibrato($0A, $2B, $26)
	%SeqPan($08)
	db $16,$C9
	db $0C,$6B,$9A,$98
	db $30,$97
	db $18,$C9
	db $0C,$9C,$9A
	db $30,$99,$C9,$C9
	db $18,$C9,$9F,$A3,$A6,$C9
	db $0C,$9A,$98
	db $30,$97
	db $18,$C9
	db $0C,$69,$9F,$A2
	db $30,$A1
	db $18,$6B,$A1,$A3,$A4,$A4
	db $60,$79,$A9
	db $62,$C8
DATA_3A_song_01_pattern_03_voice_6:
	%SeqInstrument($07)
	%SeqVolume($FA)
	%SeqPan($11)
	db $60,$C9
	%SeqCall(DATA_3A_song_01_sub_06, $07)
	db $48,$C9
	db $0C,$7F,$93,$93
DATA_3A_song_01_pattern_03_voice_7:
	%SeqInstrument($01)
	%SeqVolume($96)
	%SeqVibrato($0A, $28, $26)
	%SeqPan($05)
	db $04,$C9
	db $18,$7D,$AD
	db $24,$7B,$A3
	db $0C,$77,$A3
	db $08,$79,$A3,$A3
	db $08,$7B,$AD,$AD,$AF,$AD
	db $48,$69,$AB
	db $18,$7D,$A9
	db $24,$7B,$A1
	db $0C,$A1
	db $08,$7D,$A1
	db $08,$7B,$A1
	db $08,$7D,$A9,$A9
	db $08,$79,$AB
	db $08,$7B,$A9
	db $48,$6B,$A8
	%SeqCall(DATA_3A_song_01_sub_05, $01)
	db $0C,$79,$A9
	db $0C,$5B,$A6
	db $0C,$7B,$AB
	db $0C,$5B,$A8
	db $0C,$7B,$AD
	db $0C,$5B,$A9
	db $0C,$7B,$B0
	db $0C,$5B,$AD
	db $30,$7D,$AF,$C8
	db $5C,$68,$C8
DATA_3A_song_01_pattern_05_voice_0:
	%SeqMasterVolume($DC)
	%SeqMasterVolumeFade($5A, $F0)
	%SeqPan($06)
	db $60,$79,$91
	%SeqMasterVolumeFade($5A, $C8)
	db $8C
	%SeqMasterVolumeFade($5A, $F0)
	db $91
	%SeqMasterVolumeFade($5A, $C8)
	db $8C
	%SeqMasterVolumeFade($B4, $FA)
	db $30,$7D,$95
	db $30,$6D,$94
	%SeqCall(DATA_3A_song_01_sub_07, $01)
	%SeqTempoFade($50, $0A)
	db $30,$7D,$94
	db $30,$6D,$96
	%SeqEnd()
DATA_3A_song_01_pattern_05_voice_1:
	%SeqInstrument($06)
	%SeqPan($0C)
	db $24,$7D,$9D
	db $0C,$9D
	db $24,$9D
	db $0C,$9D,$C9,$98,$98,$9F,$9F,$A4,$A4,$A8
	db $24,$9D
	db $0C,$9D
	db $24,$9D
	db $0C,$9D,$C9,$98,$98,$9F,$9F,$A4,$A4,$A8
	%SeqInstrument($0B)
	db $2F,$95
	db $30,$6D,$94
	%SeqCall(DATA_3A_song_01_sub_07, $01)
	db $30,$7D,$94
	db $31,$6D,$96
DATA_3A_song_01_pattern_05_voice_2:
	%SeqInstrument($02)
	%SeqVolume($C8)
	%SeqPan($07)
	%SeqVibrato($0A, $28, $1E)
	db $0C,$C9
	db $0C,$1D,$A4,$A4,$A4,$A4,$A4,$A9,$AB
	%SeqCall(DATA_3A_song_01_sub_08, $01)
	db $0C,$7D,$A9
	db $06,$A8,$A6
	db $48,$A8
	%SeqInstrument($01)
	%SeqVolume($C8)
	%SeqPan($0B)
	db $0C,$C9
	db $0C,$6D,$A4,$A4,$A4,$A8,$A8,$AD,$AF
	%SeqCall(DATA_3A_song_01_sub_09, $01)
	db $B7,$B5,$B7,$B5,$B3,$B2,$B3,$B2
DATA_3A_song_01_pattern_05_voice_3:
	%SeqInstrument($02)
	%SeqVolume($C8)
	%SeqPan($08)
	%SeqVibrato($0A, $28, $20)
	db $0C,$C9
	db $0C,$1D,$A0,$A0,$A0,$A0,$A0,$A4,$A4
	db $60,$7D,$9F
	db $0C,$C9
	db $0C,$1D,$A0,$A0,$A0,$A0,$A0,$A0,$A4
	db $0C,$7D,$A4
	db $06,$9F,$9F
	db $48,$9F
	%SeqInstrument($01)
	%SeqVolume($C8)
	%SeqPan($0A)
	db $0C,$C9
	db $0C,$6D,$A1,$A1,$A1,$A4,$A4,$A8,$A8,$C9,$A4,$A4,$A4,$A8,$A8,$A8
	db $A8,$AD,$AD,$AD,$AD,$AB,$AB,$AB,$AB,$B0,$B0,$B0,$B0,$AE,$AE,$AE
	db $AE
DATA_3A_song_01_pattern_05_voice_4:
	%SeqInstrument($05)
	%SeqVolume($50)
	%SeqPan($12)
	%SeqVibrato($08, $28, $28)
	db $60,$C9
	db $0C,$C9
	db $06,$6B,$A8,$A9
	db $0C,$A8
	db $06,$AB,$AD
	db $0C,$AB
	db $06,$B4,$B5
	db $18,$B4
	db $60,$C9
	db $0C,$C9
	db $06,$A8,$A9
	db $0C,$A8
	db $06,$AB,$AD
	db $0C,$AB
	db $06,$B4,$B5
	db $18,$B4
	%SeqInstrument($02)
	%SeqVolume($C8)
	%SeqPan($07)
	%SeqVibrato($0A, $28, $1E)
	db $60,$C9
	db $0C,$C9
	db $0C,$6D,$9C,$9C,$9C,$A1,$A1,$A3,$A4,$A8,$A6,$A8,$A6,$A4,$A3,$A4
	db $A3,$AB,$A9,$AB,$A9,$A7,$A6,$A7,$A6
DATA_3A_song_01_pattern_05_voice_5:
	%SeqInstrument($08)
	%SeqVolume($B4)
	%SeqPan($0C)
	db $60,$C9,$C9,$C9,$C9,$C9,$C9
	db $0C,$C9
	db $06,$6F,$B0,$B0
	db $0C,$B0
	db $06,$B0,$B0
	db $18,$B0
	db $0C,$C9
	db $06,$B0,$B0
	db $0C,$C9
	db $06,$B0,$B0
	db $0C,$B0
	db $06,$B0,$B0
	db $0C,$B0
	db $06,$B0,$B0
	db $0C,$B0
	db $06,$B0,$B0
DATA_3A_song_01_pattern_05_voice_6:
	%SeqInstrument($05)
	%SeqVolume($3C)
	%SeqPan($02)
	%SeqVibrato($08, $28, $28)
	db $60,$C9
	db $12,$C9
	db $06,$7B,$A8,$A9
	db $0C,$A8
	db $06,$AB,$AD
	db $0C,$AB
	db $06,$B4,$B5
	db $18,$B4
	db $60,$C9
	db $0C,$C9
	db $06,$A8,$A9
	db $0C,$A8
	db $06,$AB,$AD
	db $0C,$AB
	db $06,$B4,$B5
	db $12,$B4
	%SeqInstrument($07)
	%SeqVolume($DC)
	%SeqPan($11)
	db $60,$C9,$C9,$C9
	db $54,$C9
	db $06,$7D,$96,$96
DATA_3A_song_01_pattern_05_voice_7:
	%SeqInstrument($02)
	%SeqVolume($64)
	%SeqPan($0D)
	%SeqVibrato($0A, $28, $1E)
	db $12,$C9
	db $0C,$1D,$A4,$A4,$A4,$A4,$A4,$A9,$AB
	%SeqCall(DATA_3A_song_01_sub_08, $01)
	db $0C,$7D,$A9
	db $06,$A8,$A6
	db $42,$A8
	%SeqInstrument($01)
	%SeqVolume($8C)
	%SeqPan($04)
	db $12,$C9
	db $0C,$6D,$A4,$A4,$A4,$A8,$A8,$AD,$AF
	%SeqCall(DATA_3A_song_01_sub_09, $01)
	db $B7,$B5,$B7,$B5,$B3,$B2,$B3
	db $06,$B2
DATA_3A_song_01_pattern_02_voice_0:
	%SeqMasterVolume($DC)
	%SeqMasterVolumeFade($5A, $FA)
	%SeqCall(DATA_3A_song_01_sub_00, $01)
	%SeqEnd()
DATA_3A_song_01_pattern_02_voice_1:
	%SeqCall(DATA_3A_song_01_sub_01, $01)
DATA_3A_song_01_pattern_02_voice_2:
	db $0C,$C9
	db $11,$67,$93
	db $07,$C9
	db $14,$6A,$9A
	db $04,$C9
	db $19,$67,$9F
	db $0B,$77,$A8
	%SeqCall(DATA_3A_song_01_sub_02, $01)
DATA_3A_song_01_pattern_02_voice_3:
	%SeqCall(DATA_3A_song_01_sub_03, $01)
DATA_3A_song_01_pattern_02_voice_4:
	%SeqCall(DATA_3A_song_01_sub_04, $01)
	db $24,$C8
	%SeqInstrument($01)
	%SeqVolume($AA)
	db $08,$A1
	db $08,$76,$A4
	db $08,$7A,$A3
	db $08,$78,$A6
	db $08,$7A,$A9,$A8
	db $08,$7C,$AB
	db $04,$7F,$AE
DATA_3A_song_01_pattern_02_voice_5:
	%SeqVolume($82)
	db $2F,$7D,$93
	db $18,$98,$9C
	db $48,$9A
	db $18,$98
	db $48,$97
	db $18,$95
	db $60,$6D,$93
	db $18,$7D,$93,$93
	db $30,$9C
	db $48,$9A
	db $18,$98,$97,$8E
	db $30,$93,$93
	db $0C,$98,$98,$9C
	db $0D,$9F
DATA_3A_song_01_pattern_02_voice_6:
	%SeqVolume($82)
	db $47,$C9
	db $18,$7D,$9F
	%SeqCall(DATA_3A_song_01_sub_0A, $01)
	%SeqCall(DATA_3A_song_01_sub_0B, $01)
	db $18,$9D
	db $48,$A1
	db $18,$9F,$9D
	db $30,$9A,$9C
	db $0C,$9F,$9F,$A4
	db $0D,$A8
DATA_3A_song_01_pattern_02_voice_7:
	%SeqVolume($AA)
	%SeqInstrument($01)
	%SeqPan($0D)
	%SeqVibrato($0A, $28, $26)
	db $18,$79,$A8
	db $24,$7A,$9F
	db $0C,$79,$9F
	db $08,$7A,$9F
	db $08,$7C,$9F
	db $08,$7B,$A8
	db $08,$7D,$A8
	db $08,$7B,$AB
	db $08,$7A,$A9
	db $48,$6A,$A1
	db $18,$7C,$A6
	db $25,$79,$9D
	db $0B,$9D
	db $09,$7A,$9D
	db $07,$9D
	db $08,$79,$A3,$A6
	db $07,$A8
	db $09,$A4
	db $48,$69,$9F
	%SeqVolume($BE)
	db $18,$7A,$A8
	db $24,$79,$9F
	db $0C,$9F
	db $08,$9F,$9F,$A8,$A8,$AB
	db $08,$77,$A9
	db $48,$67,$A1
	db $18,$77,$A1
	db $24,$7B,$A3
	db $0C,$77,$A3
	db $08,$78,$A3
	db $08,$77,$A8,$A6
	db $20,$67,$A6
	%SeqVolume($AA)
	db $08,$79,$9F
	db $08,$75,$A3
	db $08,$77,$A6,$A4
	db $08,$79,$A8
	db $08,$7C,$A6
	db $08,$7B,$A9
	db $08,$7D,$AD
DATA_3A_song_01_pattern_00_voice_0:
	%SeqDrumBase($0C)
	%SeqTempo($25)
	%SeqMasterVolume($78)
	%SeqMasterVolumeFade($C8, $FA)
	%SeqInstrument($0B)
	%SeqPan($11)
	%SeqVolume($FA)
	%SeqEchoOn($FF, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($28, $28, $28)
	%SeqVibrato($0C, $2B, $28)
	db $60,$7F,$87,$C8,$C8
	%SeqTempoFade($60, $04)
	db $C8
	%SeqMasterVolumeFade($12, $50)
	db $13,$C8
	%SeqEnd()
DATA_3A_song_01_pattern_00_voice_1:
	%SeqInstrument($04)
	%SeqVolume($D2)
	%SeqPan($12)
	db $30,$7D,$A3,$9F
	%SeqCall(DATA_3A_song_01_sub_0C, $01)
	db $60,$9F
	db $13,$68,$C8
DATA_3A_song_01_pattern_00_voice_2:
	%SeqInstrument($03)
	%SeqVolume($BE)
	%SeqPan($0F)
	db $30,$C9
	db $04,$75,$93
	db $04,$77,$95
	db $04,$78,$97
	db $04,$79,$98
	db $04,$7A,$9A
	db $04,$7B,$9C
	db $04,$7C,$9D
	db $04,$7D,$9F
	db $04,$7E,$A1
	db $04,$7F,$A3
	db $04,$7E,$A4
	db $04,$7D,$A6
	%SeqVolumeFade($5A, $78)
	db $04,$7C,$A8
	db $04,$7B,$A9
	db $04,$7A,$AB
	db $04,$79,$AD
	db $04,$78,$AF
	db $04,$77,$B0
	db $04,$76,$B2
	db $04,$75,$B4
	db $04,$74,$B5
	db $0C,$72,$B7
	db $04,$75,$93
	db $04,$77,$95
	db $04,$78,$97
	db $04,$79,$98
	db $04,$7A,$9A
	db $04,$7B,$9C
	db $04,$7C,$9D
	db $04,$7D,$9F
	db $04,$7E,$A1
	db $04,$7F,$A3
	db $04,$7E,$A4
	db $04,$7D,$A6
	%SeqVolumeFade($C8, $5A)
	db $04,$7C,$A8
	db $04,$7B,$A9
	db $04,$7A,$AB
	db $04,$79,$AD
	db $04,$78,$AF
	db $04,$77,$B0
	db $04,$76,$B2
	db $04,$75,$B4
	db $04,$74,$B5
	db $0C,$72,$B7
	db $04,$75,$93
	db $04,$77,$95
	db $04,$78,$97
	db $04,$79,$98
	db $04,$7A,$9A
	db $04,$7B,$9C
	db $04,$7C,$9D
	db $04,$7D,$9F
	db $04,$7E,$A1
	db $04,$7F,$A3
	db $04,$7E,$A4
	db $04,$7D,$A6
	%SeqInstrument($01)
	%SeqVolume($FA)
	%SeqPan($05)
	db $08,$75,$A9,$AB,$AD,$AF
	db $08,$79,$B0
	db $08,$75,$AF
	db $08,$79,$B2
	db $08,$75,$B0
	db $08,$79,$B4
	db $08,$75,$B2
	db $10,$79,$B5
	db $13,$C8
DATA_3A_song_01_pattern_00_voice_3:
	%SeqInstrument($01)
	%SeqVolume($FA)
	%SeqPan($0A)
	db $08,$79,$97
	db $08,$75,$95,$93,$95,$97,$98,$9A,$9C
	db $08,$79,$9D
	db $08,$75,$9C,$9A,$9C,$9D,$9F,$A1,$A3
	db $08,$79,$A4
	db $08,$75,$A3,$A1,$A3,$A4,$A6,$A8,$A9
	db $08,$79,$AB
	db $08,$75,$A9,$A8,$A9,$AB,$AD,$AF,$B0
	db $08,$79,$B2
	db $08,$75,$B0,$AF,$B0,$B2,$B4,$B5,$B7
	db $08,$79,$B9
	db $08,$75,$B7
	db $08,$79,$BB
	db $08,$75,$B9
	db $08,$79,$BC
	db $08,$75,$BB
	db $10,$79,$BE
	db $13,$C8
DATA_3A_song_01_pattern_00_voice_4:
	%SeqInstrument($03)
	%SeqVolume($8C)
	%SeqPan($0D)
	db $04,$75,$93
	db $04,$77,$95
	db $04,$78,$97
	db $04,$79,$98
	db $04,$7A,$9A
	db $04,$7B,$9C
	db $04,$7C,$9D
	db $04,$7D,$9F
	db $04,$7E,$A1
	db $04,$7F,$A3
	db $04,$7E,$A4
	db $04,$7D,$A6
	db $04,$7C,$A8
	db $04,$7B,$A9
	db $04,$7A,$AB
	db $04,$79,$AD
	db $04,$78,$AF
	db $04,$77,$B0
	db $04,$76,$B2
	db $04,$75,$B4
	db $04,$74,$B5
	db $0C,$72,$B7
	%SeqVolumeFade($5A, $78)
	db $04,$75,$93
	db $04,$77,$95
	db $04,$78,$97
	db $04,$79,$98
	db $04,$7A,$9A
	db $04,$7B,$9C
	db $04,$7C,$9D
	db $04,$7D,$9F
	db $04,$7E,$A1
	db $04,$7F,$A3
	db $04,$7E,$A4
	db $04,$7D,$A6
	db $04,$7C,$A8
	db $04,$7B,$A9
	db $04,$7A,$AB
	db $04,$79,$AD
	db $04,$78,$AF
	db $04,$77,$B0
	db $04,$76,$B2
	db $04,$75,$B4
	db $04,$74,$B5
	db $0C,$72,$B7
	%SeqInstrument($01)
	%SeqVolume($FA)
	%SeqPan($0E)
	db $08,$79,$9A
	db $08,$75,$98,$97,$98,$9A,$9C,$9D,$9F
	db $08,$79,$A1
	db $08,$75,$9F,$9D,$9F,$A1,$A3,$A4,$A6
	db $08,$79,$A9
	db $08,$75,$A8
	db $08,$79,$AB
	db $08,$75,$A9
	db $08,$79,$AD
	db $08,$75,$AB
	db $10,$79,$AD
	db $13,$C8
DATA_3A_song_01_pattern_00_voice_5:
	%SeqInstrument($01)
	%SeqVolume($AA)
	%SeqPan($08)
	%SeqVibrato($19, $26, $20)
	db $60,$C9
	db $60,$7F,$9A
	db $60,$7D,$A3,$A9
	db $13,$C8
DATA_3A_song_01_pattern_00_voice_6:
	%SeqInstrument($01)
	%SeqVolume($AA)
	%SeqPan($06)
	%SeqVibrato($18, $28, $1E)
	db $30,$C9
	db $30,$7F,$97,$C8,$9D,$C8
	db $30,$7D,$A6,$C8,$AF
	db $13,$C8
DATA_3A_song_01_pattern_00_voice_7:
	%SeqInstrument($04)
	%SeqVolume($D2)
	%SeqPan($02)
	db $08,$C9
	db $30,$7D,$A3,$9F
	%SeqCall(DATA_3A_song_01_sub_0C, $01)
	db $58,$65,$9F
	db $13,$C9
DATA_3A_song_01_pattern_04_voice_0:
	%SeqMasterVolume($F0)
	%SeqTempo($0F)
	%SeqCall(DATA_3A_song_01_sub_0D, $01)
	%SeqMasterVolumeFade($B4, $A0)
	db $18,$A8
	db $30,$6B,$9F
	db $08,$78,$9D
	db $08,$77,$A6,$A3
	db $18,$A6
	db $48,$6B,$A4
	%SeqEnd()
DATA_3A_song_01_pattern_04_voice_1:
	%SeqInstrument($03)
	%SeqVolume($B4)
	%SeqPan($06)
	db $18,$7D,$8C
	db $30,$8C
	db $18,$87,$8E
	db $30,$8E
	db $18,$8C
	%SeqCall(DATA_3A_song_01_sub_0E, $01)
	db $8C,$8C
	db $30,$8A
	db $18,$89,$89
	db $30,$88
	db $18,$87,$87
	db $30,$8B
	db $18,$8C,$8C
	db $08,$8C,$8C,$8C,$8C,$8C,$8C
DATA_3A_song_01_pattern_04_voice_2:
	%SeqInstrument($05)
	%SeqVolume($8C)
	%SeqPan($09)
	%SeqVibrato($14, $2D, $18)
	%SeqFineTune($00)
	db $18,$69,$A8
	db $24,$6A,$9F
	db $0C,$69,$9F
	db $08,$6A,$9F
	db $08,$6C,$9F
	db $08,$6B,$A8
	db $08,$6D,$A8
	db $08,$6B,$AB
	db $08,$6A,$A9
	db $48,$A1
	db $18,$6C,$A6
	db $25,$69,$9D
	db $0B,$9D
	db $09,$6A,$9D
	db $07,$9D
	db $08,$69,$A3,$A6
	db $07,$A8
	db $09,$A4
	db $48,$9F
	db $18,$6A,$A8
	db $30,$69,$9F
	db $08,$A8,$A6,$A8
	db $18,$A9
	db $30,$A1
	db $08,$67,$A9,$A8,$A6
	db $18,$A8
	db $30,$6B,$9F
	db $08,$68,$9D
	db $08,$67,$A6,$A3
	db $18,$A6
	db $48,$6B,$A4
DATA_3A_song_01_pattern_04_voice_3:
	%SeqCall(DATA_3A_song_01_sub_0F, $01)
	db $9C,$9C,$9C,$A4,$A4,$A4,$AB,$AB
	db $08,$79,$AB,$B0
	db $08,$77,$B0,$B0
	db $08,$7B,$9D,$9D,$9D,$A4,$A4,$A4,$AC,$AC
	db $08,$79,$AC,$B5
	db $08,$77,$B5,$B5
	db $08,$7B,$9F,$9F,$9F,$A8,$A8,$A8,$AF
	db $08,$79,$AF,$AF
	db $08,$77,$B5
	db $08,$75,$B5,$B5
	db $08,$7B,$9C,$9C,$9C,$A4,$A4,$A4,$AB
	db $08,$79,$AB,$AB
	db $08,$77,$B4
	db $08,$75,$B4
	db $08,$73,$B4
DATA_3A_song_01_pattern_04_voice_4:
	%SeqCall(DATA_3A_song_01_sub_10, $01)
	db $C9
	db $08,$98,$9F,$9F,$9F,$A8,$A8,$A8
	db $08,$79,$AE,$AE
	db $08,$77,$AE,$B4
	db $04,$B4,$C9
	db $08,$7B,$98,$A1,$A1,$A1,$A9,$A9,$A9,$B0
	db $08,$79,$B0,$B0
	db $08,$77,$B8
	db $04,$B8,$C9
	db $08,$7B,$9C,$A4,$A4,$A4,$AB,$AB,$A9
	db $08,$79,$B2,$B2
	db $08,$77,$B2
	db $08,$75,$B7
	db $04,$73,$B7,$C9
	db $08,$7B,$98,$9F,$9F,$9F,$A8,$A8,$A8
	db $08,$79,$B0,$B0
	db $08,$77,$B0
	db $08,$75,$B7
	db $04,$73,$B7
DATA_3A_song_01_pattern_04_voice_5:
	%SeqInstrument($02)
	%SeqVolume($78)
	%SeqPan($07)
	%SeqVibrato($0A, $2D, $28)
	db $45,$7D,$98
	db $18,$9F
	%SeqCall(DATA_3A_song_01_sub_0A, $01)
	%SeqCall(DATA_3A_song_01_sub_0B, $01)
	db $18,$9D,$A1
	db $30,$A0
	db $18,$9F,$9D
	db $30,$9A
	db $63,$6D,$9C
DATA_3A_song_01_pattern_04_voice_6:
	%SeqVolume($C8)
	db $60,$7D,$98,$C9,$C9
	db $54,$C9
	db $06,$93,$93
	db $60,$98,$C9,$C9,$C9
DATA_3A_song_01_pattern_04_voice_7:
	%SeqInstrument($05)
	%SeqVolume($5A)
	%SeqPan($0E)
	%SeqVibrato($14, $2E, $18)
	db $06,$C9
	db $18,$79,$A8
	db $24,$7A,$9F
	db $0C,$79,$9F
	db $08,$7A,$9F
	db $08,$7C,$9F
	db $08,$7B,$A8
	db $08,$7D,$A8
	db $08,$7B,$AB
	db $08,$7A,$A9
	db $48,$A1
	db $18,$7C,$A6
	db $25,$79,$9D
	db $0B,$9D
	db $09,$7A,$9D
	db $07,$9D
	db $08,$79,$A3,$A6
	db $07,$A8
	db $09,$A4
	db $48,$9F
	db $18,$7A,$A8
	db $30,$79,$9F
	db $08,$A8,$A6,$A8
	db $18,$A9
	db $30,$A1
	db $08,$77,$A9,$A8,$A6
	db $18,$A8
	db $30,$7B,$9F
	db $08,$78,$9D
	db $08,$77,$A6,$A3
	db $18,$A6
	db $42,$7B,$A4
DATA_3A_song_01_pattern_06_voice_0:
	%SeqTranspose($03)
	%SeqMasterVolume($F0)
	%SeqTempo($0F)
	%SeqPan($09)
	%SeqVolume($FA)
	%SeqCall(DATA_3A_song_01_sub_0D, $01)
	%SeqMasterVolumeFade($B4, $A0)
	%SeqTempoFade($FA, $0A)
	db $18,$A8
	db $30,$6B,$9F
	db $08,$78,$9D
	db $08,$77,$A6,$A3
	db $18,$A6
	db $18,$6B,$A4,$AB,$A9,$A4,$A2,$A9,$A7,$A2,$A0,$A5,$A8
	%SeqMasterVolumeFade($5A, $46)
	db $60,$AC
	%SeqEnd()
DATA_3A_song_01_pattern_06_voice_1:
	%SeqInstrument($0B)
	%SeqVolume($B4)
	%SeqPan($06)
	db $18,$7D,$8C
	db $48,$8C
	db $18,$8E
	db $30,$8E
	db $18,$8C
	%SeqCall(DATA_3A_song_01_sub_0E, $01)
	db $98,$98,$96,$96,$95,$95,$94,$94,$93,$93,$97,$97
	db $30,$94,$94,$92,$92,$90,$90
	db $60,$90
DATA_3A_song_01_pattern_06_voice_2:
	%SeqInstrument($09)
	%SeqVolume($78)
	%SeqPan($10)
	%SeqVibratoOff()
	db $18,$79,$C0
	db $24,$6A,$B7
	db $0C,$69,$B7
	db $08,$7A,$B7
	db $08,$7C,$B7
	db $08,$7B,$C0
	db $08,$7D,$C0
	db $08,$7B,$C3
	db $08,$7A,$C1
	db $48,$6A,$B9
	db $18,$7C,$BE
	db $25,$69,$B5
	db $0B,$B5
	db $09,$7A,$B5
	db $07,$B5
	db $08,$79,$BB,$BE
	db $07,$C0
	db $09,$BC
	db $48,$69,$B7
	%SeqInstrument($04)
	%SeqVolume($FA)
	%SeqPan($12)
	db $18,$7A,$A8
	db $48,$69,$9F
	%SeqCall(DATA_3A_song_01_sub_11, $01)
	db $30,$AC
	db $30,$67,$AC
DATA_3A_song_01_pattern_06_voice_3:
	%SeqCall(DATA_3A_song_01_sub_0F, $01)
	%SeqInstrument($01)
	db $06,$C9,$9C,$9C,$9C,$9F,$9F,$A4,$A4,$A8,$A8,$AB,$AB,$B0,$B0,$B4
	db $B4,$C9,$9D,$9D,$9D,$A1,$A1,$A6,$A6,$A9,$A9,$AD,$AD,$B2,$B2,$B5
	db $B5,$C9,$9D,$9D,$9D,$A3,$A3,$A6,$A6,$A9,$A9,$AF,$AF,$B2,$B2,$B5
	db $B5,$C9,$9B,$9B,$9B,$A0,$A0,$A4,$A4,$A7,$A7,$AC,$AC,$B0,$B0,$B3
	db $B3
	db $60,$99,$97,$C8
DATA_3A_song_01_pattern_06_voice_4:
	%SeqCall(DATA_3A_song_01_sub_10, $01)
	%SeqInstrument($01)
	db $06,$C9,$98,$98,$98,$9C,$9C,$9F,$9F,$A4,$A4,$A8,$A8,$AB,$AB,$B0
	db $B0,$C9,$9A,$9A,$9A,$9D,$9D,$A1,$A1,$A6,$A6,$A9,$A9,$AD,$AD,$B2
	db $B2,$C9,$9A,$9A,$9A,$9D,$9D,$A3,$A3,$A6,$A6,$A9,$A9,$AF,$AF,$B2
	db $B2,$C9,$98,$98,$98,$9B,$9B,$A0,$A0,$A4,$A4,$A7,$A7,$AC,$AC,$B0
	db $B0
	db $60,$9D,$9B,$C8
DATA_3A_song_01_pattern_06_voice_5:
	%SeqInstrument($08)
	%SeqVolume($B4)
	%SeqPan($0E)
	%SeqVibrato($0A, $2D, $28)
	db $48,$7D,$9F
	db $18,$9F
	%SeqCall(DATA_3A_song_01_sub_0A, $01)
	db $54,$6D,$9C
	db $0C,$93
	db $18,$98
	db $18,$7D,$98
	db $30,$9F
	db $18,$9D
	db $48,$98
	db $18,$9F,$9D
	db $30,$9A
	db $60,$6D,$A4,$A2,$A0,$C8
DATA_3A_song_01_pattern_06_voice_6:
	db $60,$7D,$8C
	db $30,$8E
	db $04,$73,$8E,$8E,$8E,$8E,$8E,$8E,$8E
	db $04,$75,$8E
	db $04,$77,$8E
	db $04,$79,$8E
	db $04,$7B,$8E
	db $04,$7D,$8E
	db $30,$8B
	db $04,$73,$93,$93,$93,$93,$93,$93
	db $04,$75,$93,$93
	db $04,$77,$93
	db $04,$75,$93
	db $04,$7B,$93
	db $04,$7D,$93
	db $30,$8C
	db $04,$73,$93,$93,$93,$93,$93,$93,$93
	db $04,$75,$93
	db $04,$77,$93
	db $04,$79,$93
	db $04,$7B,$93
	db $04,$7D,$93
	db $48,$8C
	db $04,$73,$8C
	db $04,$75,$8C
	db $04,$77,$8C
	db $04,$79,$8C
	db $04,$7B,$8C
	db $04,$7D,$8C
	db $60,$95,$93,$94,$C9,$C9,$C9
DATA_3A_song_01_pattern_06_voice_7:
	%SeqInstrument($02)
	%SeqVolume($D2)
	%SeqPan($08)
	%SeqVibrato($0A, $28, $28)
	db $18,$C9
	db $18,$79,$A8
	db $30,$7A,$9F
	db $18,$C9
	db $08,$7D,$A8
	db $08,$7B,$AB
	db $08,$7A,$A9
	db $30,$A1
	db $18,$C9
	db $18,$7C,$A6
	db $30,$69,$9D
	db $18,$C9
	db $08,$79,$A6
	db $07,$A8
	db $09,$A4
	db $30,$69,$9F
	%SeqInstrument($04)
	%SeqVolume($C8)
	%SeqPan($02)
	%SeqVibratoOff()
	db $04,$C9
	db $18,$7A,$A8
	db $48,$69,$9F
	%SeqCall(DATA_3A_song_01_sub_11, $01)
	db $30,$AC
	db $2C,$67,$AC
	%SeqEnd()
DATA_3A_song_01_sub_00:
	db $19,$C9
	db $31,$6C,$AB
	db $11,$3D,$AB
	db $05,$7C,$B4
	db $0B,$1C,$C8
	db $0F,$4C,$B7
	db $46,$6C,$AD
	db $18,$C9
	db $2D,$5A,$A9
	db $10,$3D,$A9
	db $0B,$3B,$B2
	db $06,$C9
	db $0F,$4B,$B4
	db $4B,$6A,$AB
	db $17,$C9
	db $31,$5B,$AB
	db $10,$3D,$AB
	db $08,$6B,$B4
	db $09,$C9
	db $0F,$4C,$B7
	db $48,$6B,$AD
	db $17,$C9
	db $30,$5A,$AF
	db $12,$4B,$AF
	db $07,$7C,$B2
	db $1A,$4A,$C8
	db $46,$6A,$B0
	%SeqEnd()
DATA_3A_song_01_sub_01:
	db $3D,$3A,$B4
	db $16,$3C,$AB
	db $0D,$4E,$AB
	db $02,$C9
	db $10,$4D,$B4
	db $4C,$2C,$B5
	db $02,$7D,$B2
	db $3A,$3A,$C8
	db $14,$A9
	db $0F,$3C,$A9
	db $03,$7C,$B2
	db $0E,$4A,$C8
	db $50,$2A,$B0
	db $02,$7E,$B4
	db $3C,$3A,$C8
	db $14,$AB
	db $0F,$3B,$AB
	db $01,$7C,$B4
	db $10,$5B,$C8
	db $4F,$2B,$B5
	db $01,$7B,$AD
	db $3C,$39,$C8
	db $15,$AF
	db $0F,$5D,$B4
	db $01,$C9
	db $5F,$2D,$B2
	%SeqEnd()
DATA_3A_song_01_sub_02:
	db $0E,$68,$C8
	db $0A,$C9
	db $19,$79,$9A
	db $0D,$6A,$9D
	db $0A,$C9
	db $16,$67,$A8
	db $02,$C9
	db $0B,$C9
	db $17,$77,$9A
	db $10,$57,$A1
	db $09,$C9
	db $17,$77,$A6
	db $0E,$A6
	db $04,$68,$C8
	db $12,$C9
	db $19,$79,$98
	db $17,$69,$9C
	db $11,$67,$A4
	db $09,$C9
	db $0B,$C9
	db $18,$79,$93
	db $17,$6A,$9A
	db $0A,$67,$9F
	db $0E,$C9
	db $0E,$77,$A8
	db $12,$68,$C8
	db $04,$C9
	db $18,$77,$9A
	db $18,$69,$9D
	db $10,$6A,$A8
	db $0A,$C9
	db $0C,$C9
	db $18,$77,$9A
	db $18,$67,$A3
	db $18,$77,$A1
	db $0C,$A6
	db $19,$67,$C8
	db $17,$77,$98
	db $1A,$67,$9C
	db $16,$9A
	%SeqEnd()
DATA_3A_song_01_sub_03:
	db $19,$C9
	db $18,$79,$98
	db $17,$67,$9C
	db $18,$79,$A4
	db $0D,$6A,$C8
	db $17,$7A,$95
	db $18,$6B,$9C
	db $16,$67,$A1
	db $02,$C9
	db $0C,$79,$A9
	db $17,$67,$C8
	db $17,$77,$9D
	db $19,$67,$A3
	db $02,$C9
	db $17,$63,$A1
	db $0B,$C9
	db $18,$77,$93
	db $17,$69,$9A
	db $11,$9F
	db $07,$C9
	db $0E,$6A,$A6
	db $17,$C9
	db $17,$75,$98
	db $19,$65,$9C
	db $19,$77,$A4
	db $0B,$6C,$C8
	db $18,$7C,$95
	db $18,$6A,$9C
	db $19,$67,$A1
	db $0C,$79,$A9
	db $19,$67,$C8
	db $18,$A1
	db $17,$77,$9D
	db $18,$75,$A3
	db $0C,$67,$C8
	db $19,$77,$93
	db $18,$65,$9A,$9F
	db $0B,$77,$9C
	%SeqEnd()
DATA_3A_song_01_sub_04:
	db $60,$6C,$8C
	db $5F,$6D,$8E
	db $01,$7C,$93
	db $5D,$6A,$C8
	db $03,$7A,$8C
	db $5D,$5C,$C8
	db $03,$7C,$8C
	db $5F,$5D,$C8
	db $01,$7D,$8E
	db $5F,$5A,$C8
	db $01,$7A,$93
	db $5F,$5A,$C8
	db $01,$7A,$8C
	%SeqEnd()
DATA_3A_song_01_sub_05:
	db $18,$7B,$AD
	db $24,$7D,$A3
	db $0C,$A3
	db $08,$77,$A3,$A3,$AD
	db $08,$7B,$AD,$AF,$AD
	db $3C,$7D,$AB
	db $0C,$6D,$AB
	%SeqEnd()
DATA_3A_song_01_sub_06:
	db $C9
	%SeqEnd()
DATA_3A_song_01_sub_07:
	db $30,$7D,$93
	db $30,$6D,$92
	db $30,$7D,$91
	db $30,$6D,$93
	%SeqEnd()
DATA_3A_song_01_sub_08:
	db $0C,$7D,$A8
	db $54,$C8
	db $0C,$C9
	db $0C,$1D,$A4,$A4,$A4,$A4,$A4,$A6,$A9
	%SeqEnd()
DATA_3A_song_01_sub_09:
	db $C9,$A8,$A8,$A8,$AD,$AD,$AF,$B0,$B4,$B2,$B4,$B2,$B0,$AF,$B0,$AF
	%SeqEnd()
DATA_3A_song_01_sub_0A:
	db $48,$9D
	db $18,$A1
	db $48,$9F
	db $18,$9D
	%SeqEnd()
DATA_3A_song_01_sub_0B:
	db $60,$6D,$9C
	db $18,$C9
	db $18,$7D,$98
	db $30,$9F
	%SeqEnd()
DATA_3A_song_01_sub_0C:
	db $18,$69,$C8
	db $30,$79,$A3
	db $18,$9F
	db $30,$65,$C8
	db $30,$75,$A3
	%SeqEnd()
DATA_3A_song_01_sub_0D:
	db $18,$79,$A8
	db $24,$6A,$9F
	db $0C,$69,$9F
	db $08,$7A,$9F
	db $08,$7C,$9F
	db $08,$7B,$A8
	db $08,$7D,$A8
	db $08,$7B,$AB
	db $08,$7A,$A9
	db $48,$6A,$A1
	db $18,$7C,$A6
	db $25,$69,$9D
	db $0B,$9D
	db $09,$7A,$9D
	db $07,$9D
	db $08,$79,$A3,$A6
	db $07,$A8
	db $09,$A4
	db $48,$69,$9F
	db $18,$7A,$A8
	db $30,$69,$9F
	db $08,$79,$A8,$A6,$A8
	db $18,$A9
	db $30,$69,$A1
	db $08,$77,$A9,$A8,$A6
	%SeqEnd()
DATA_3A_song_01_sub_0E:
	db $8B
	db $30,$8B
	db $18,$87,$8C
	db $30,$8C
	db $18,$87
	%SeqEnd()
DATA_3A_song_01_sub_0F:
	%SeqInstrument($00)
	%SeqVolume($DC)
	%SeqPan($0C)
	db $08,$7B,$9C,$9C,$9C,$A4,$A4,$A4,$AB,$AB,$AB,$B4,$B4,$B4,$9D,$9D
	db $9D,$A4,$A4,$A4,$A9,$A9,$A9,$B0,$B0,$B0,$9A,$9A,$9A,$9F,$9F,$9F
	db $A6,$A6,$A6,$AB,$AB,$AB,$9C,$9C,$9C,$A4,$A4,$A4,$AB,$AB,$AB,$B4
	db $B4,$B4
	%SeqInstrument($01)
	%SeqVolume($B4)
	%SeqPan($0C)
	%SeqEnd()
DATA_3A_song_01_sub_10:
	%SeqInstrument($00)
	%SeqVolume($DC)
	%SeqPan($0C)
	db $04,$C9
	db $08,$7B,$98,$9F,$9F,$9F,$A8,$A8,$A8,$B0,$B0,$B0,$B7
	db $04,$B7,$C9
	db $08,$9A,$A1,$A1,$A1,$A8,$A8,$A8,$AD,$AD,$AD,$B4
	db $04,$B4,$C9
	db $08,$97,$9D,$9D,$9D,$A3,$A3,$A3,$A9,$A9,$A9,$AF
	db $04,$AF,$C9
	db $08,$98,$9F,$9F,$9F,$A8,$A8,$A8,$B0,$B0,$B0,$B7
	db $04,$B7
	%SeqInstrument($01)
	%SeqVolume($B4)
	%SeqPan($0C)
	%SeqEnd()
DATA_3A_song_01_sub_11:
	db $18,$79,$A9
	db $48,$69,$A1
	db $18,$77,$A8
	db $48,$6B,$9F
	db $18,$77,$A6
	db $48,$6B,$A4
	db $18,$A4
	db $48,$A2
	db $18,$A2
	db $48,$A0
	%SeqEnd()
DATA_3A_song_02:	; Ending (Part 2)
	dw DATA_3A_song_02_pattern_00
	dw DATA_3A_song_02_pattern_01
	dw DATA_3A_song_02_pattern_02
	%PhraseEnd()
DATA_3A_song_02_pattern_00:
	%Pattern(DATA_3A_song_02_pattern_00_voice_0, DATA_3A_song_02_pattern_00_voice_1, DATA_3A_song_02_pattern_00_voice_2, DATA_3A_song_02_pattern_00_voice_3, $0000, $0000, $0000, $0000)
DATA_3A_song_02_pattern_01:
	%Pattern(DATA_3A_song_02_pattern_01_voice_0, DATA_3A_song_02_pattern_01_voice_1, DATA_3A_song_02_pattern_01_voice_2, DATA_3A_song_02_pattern_01_voice_3, DATA_3A_song_02_pattern_01_voice_4, DATA_3A_song_02_pattern_01_voice_5, $0000, DATA_3A_song_02_pattern_01_voice_7)
DATA_3A_song_02_pattern_02:
	%Pattern(DATA_3A_song_02_pattern_02_voice_0, DATA_3A_song_02_pattern_02_voice_1, DATA_3A_song_02_pattern_02_voice_2, DATA_3A_song_02_pattern_02_voice_3, DATA_3A_song_02_pattern_02_voice_4, DATA_3A_song_02_pattern_02_voice_5, DATA_3A_song_02_pattern_02_voice_6, DATA_3A_song_02_pattern_02_voice_7)
DATA_3A_song_02_pattern_00_voice_0:
	%SeqDrumBase($0B)
	%SeqEchoOff()
	%SeqTempo($17)
	%SeqMasterVolume($C8)
	%SeqInstrument($03)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqTranspose($FF)
	db $1D,$C9
	db $17,$7A,$9C
	db $16,$7C,$98
	db $16,$7B,$98
	db $17,$9C
	db $1A,$7C,$9C
	db $23,$7D,$A1
	db $0C,$97
	db $19,$C8
	db $16,$7C,$A4
	db $15,$7B,$A3
	db $15,$7C,$9D
	db $07,$7D,$A6
	db $0F,$C8
	db $22,$7B,$9D
	db $25,$75,$95
	db $0A,$7C,$90
	db $0F,$C8
	db $16,$7A,$A3
	db $16,$7B,$A4
	db $17,$7C,$9C
	db $0E,$7D,$A4
	db $0A,$C8
	db $1B,$79,$9B
	db $1F,$7D,$A4
	db $1C,$7A,$A0
	db $04,$C8
	db $1C,$78,$9A
	db $15,$7A,$9A
	db $15,$7C,$9D
	db $16,$9F
	db $02,$C8
	db $1B,$79,$9D
	db $19,$75,$9D
	db $1F,$77,$9A
	db $06,$78,$9D
	db $05,$C8
	db $1D,$C8
	%SeqEnd()
DATA_3A_song_02_pattern_00_voice_1:
	%SeqInstrument($03)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqFineTune($00)
	db $1C,$C9
	db $0E,$79,$98
	db $15,$7A,$93
	db $16,$79,$95
	db $0B,$97
	db $0D,$C8
	db $23,$77,$95
	db $18,$7C,$9C
	db $18,$7B,$9C
	db $19,$C8
	db $16,$7A,$9A
	db $15,$7B,$9A
	db $15,$7D,$A4
	db $07,$7A,$9F
	db $0F,$C8
	db $16,$7C,$A4
	db $23,$7A,$A3
	db $18,$77,$97
	db $0E,$C8
	db $17,$9C
	db $16,$7A,$9C
	db $17,$7B,$9F
	db $0C,$7C,$9F
	db $02,$7B,$98
	db $18,$C8
	db $2B,$98
	db $1D,$7A,$9D
	db $04,$C8
	db $1B,$7B,$9F
	db $16,$77,$98
	db $15,$7B,$98
	db $16,$7A,$98
	db $01,$C8
	db $0F,$75,$9A
	db $19,$7A,$97
	db $1B,$79,$97
	db $1C,$93
	db $02,$C8
	db $1B,$77,$97
DATA_3A_song_02_pattern_00_voice_2:
	%SeqInstrument($03)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqFineTune($00)
	db $1D,$7C,$8C
	db $17,$9F
	db $16,$7B,$9C
	db $16,$7C,$9C
	db $01,$C8
	db $16,$7D,$9F
	db $25,$7C,$A3
	db $24,$79,$97
	db $02,$C8
	db $17,$7C,$8E,$9D
	db $1E,$7B,$9D
	db $0B,$7A,$9A
	db $07,$7B,$A3
	db $19,$C8
	db $24,$79,$97
	db $23,$7C,$A4
	db $02,$C8
	db $0D,$7A,$97
	db $17,$7E,$A6
	db $15,$7A,$9F
	db $18,$7C,$A6
	db $0D,$7D,$AB
	db $0A,$C8
	db $1D,$7E,$A9
	db $2A,$7A,$9B
	db $0F,$98
	db $05,$C8
	db $1B,$78,$8E
	db $16,$7C,$9D
	db $14,$77,$9A
	db $12,$7A,$9A
	db $04,$C8
	db $03,$C8
	db $1A,$A1
	db $1B,$75,$9A
	db $1E,$79,$9D
	db $06,$78,$A3
	db $04,$C8
	db $1D,$C8
DATA_3A_song_02_pattern_00_voice_3:
	%SeqInstrument($03)
	%SeqPan($0A)
	%SeqVolume($C8)
	%SeqFineTune($00)
	db $10,$C9
	db $0F,$79,$90
	db $16,$7A,$A3
	db $16,$7B,$A1
	db $15,$7C,$A3
	db $02,$C8
	db $23,$A4
	db $23,$7B,$93
	db $18,$7C,$A3
	db $0D,$C8
	db $18,$7A,$95
	db $14,$97
	db $1F,$98
	db $08,$79,$9D
	db $03,$C8
	db $22,$7C,$98
	db $18,$7B,$9D
	db $23,$9D
	db $0E,$C8
	db $0C,$9F
	db $15,$7A,$9A
	db $17,$97
	db $0D,$79,$9A
	db $0D,$7B,$8F
	db $0A,$C8
	db $2B,$7A,$9F
	db $19,$76,$98
	db $12,$C8
	db $03,$C8
	db $0E,$7A,$98
	db $1A,$79,$95
	db $14,$77,$95
	db $15,$78,$95
	db $0C,$77,$95
	db $03,$C8
	db $1A,$78,$93
	db $1C,$7A,$A3
	db $1E,$7B,$A4
	db $07,$7C,$A6
	db $02,$C8
	db $1D,$C8
DATA_3A_song_02_pattern_01_voice_0:
	%SeqMasterVolume($8C)
	%SeqMasterVolumeFade($C8, $DC)
	%SeqTempo($0F)
	%SeqInstrument($05)
	%SeqVolume($C8)
	%SeqVibrato($0A, $1E, $1E)
	%SeqPan($0B)
	db $18,$6D,$A8
	db $24,$9F
	db $0C,$9F
	db $08,$9F,$9F,$A8,$A8,$AB,$A9
	%SeqTempo($0C)
	db $30,$B0
	db $18,$AC
	%SeqTempoFade($50, $0F)
	%SeqMasterVolumeFade($5A, $96)
	db $0C,$AB,$9F,$9F,$A1,$A1,$A3,$A3,$A6
	db $36,$38,$C8
	%SeqEnd()
DATA_3A_song_02_pattern_01_voice_1:
	%SeqInstrument($03)
	%SeqVolume($C8)
	db $08,$7D,$8C
	db $28,$9F
	db $08,$8A
	db $28,$9F
	db $08,$89
	db $28,$95
	db $08,$88
	db $28,$94
	db $0C,$87,$97,$9A,$9D,$9D,$A9,$A9,$B5
	db $36,$C8
DATA_3A_song_02_pattern_01_voice_2:
	%SeqInstrument($03)
	%SeqVolume($C8)
	db $02,$C9
	db $08,$7D,$93
	db $28,$A4
	db $08,$93
	db $26,$A4
	db $02,$C8
	db $08,$91
	db $28,$A4
	db $08,$91
	db $26,$A4
	db $03,$C9
	db $0C,$8E,$91,$9D,$A1,$A1,$AD,$AD
	db $09,$B9
	db $36,$C8
DATA_3A_song_02_pattern_01_voice_3:
	%SeqInstrument($03)
	%SeqVolume($C8)
	db $04,$C9
	db $30,$7D,$98
	db $2C,$96
	db $04,$C8
	db $30,$98
	db $2C,$98
	db $06,$C9
	db $0C,$91,$95,$A1,$A3,$A3,$A3,$AF
	db $06,$AF
	db $36,$C8
DATA_3A_song_02_pattern_01_voice_4:
	%SeqInstrument($03)
	%SeqVolume($C8)
	db $06,$C9
	db $30,$7D,$9C
	db $2A,$9C
	db $06,$C8
	db $30,$9D
	db $2A,$9D
	db $09,$C9
	db $0C,$95,$97,$9A,$A6,$A6,$A6,$B2
	db $03,$79,$BE
	db $36,$C8
DATA_3A_song_02_pattern_01_voice_5:
	%SeqInstrument($01)
	%SeqVolume($C8)
	%SeqPan($08)
	%SeqVibrato($10, $28, $28)
	db $30,$7F,$98,$96,$95,$94
	db $60,$7D,$93
	db $36,$68,$C8
DATA_3A_song_02_pattern_01_voice_7:
	%SeqInstrument($05)
	%SeqVolume($78)
	%SeqVibrato($0A, $1E, $1E)
	%SeqPan($04)
	db $06,$C9
	db $18,$6D,$A8
	db $24,$9F
	db $0C,$9F
	db $08,$9F,$9F,$A8,$A8,$AB,$A9
	%SeqTempo($0C)
	db $30,$B0
	db $18,$AC
	%SeqTempoFade($50, $10)
	db $0C,$AB,$9F,$9F,$A1,$A1,$A3,$A3
	db $06,$A6
	db $36,$C8
DATA_3A_song_02_pattern_02_voice_0:
	%SeqMasterVolumeFade($78, $C8)
	%SeqInstrument($0A)
	%SeqVolume($C8)
	%SeqVibratoOff()
	%SeqTempo($13)
	db $08,$7D,$9F,$A4,$A8,$AB,$B0,$B4
	db $18,$B7,$B4
	db $08,$A0,$A4,$A7,$AC,$B0,$B3
	db $18,$B8,$B3
	%SeqTempoFade($5A, $08)
	db $08,$A2,$A6,$A9,$AE,$B2,$B5
	db $18,$BA
	db $08,$BA,$BA,$BA
	%SeqTempo($13)
	db $30,$BC
	%SeqTempoFade($28, $1B)
	db $28,$C8
	%SeqTempoFade($0A, $0C)
	db $08,$58,$C8
	db $30,$78,$C8
	%SeqMasterVolumeFade($30, $32)
	db $30,$28,$C8
	%SeqEnd()
DATA_3A_song_02_pattern_02_voice_1:
	%SeqInstrument($03)
	db $30,$7D,$93
	db $18,$9C,$9F
	db $30,$94
	db $18,$9B,$A0
	db $30,$96
	db $18,$9D,$A2
	db $0C,$C8
	db $18,$8C,$9F,$B0
	db $0C,$B4
	db $60,$C8
DATA_3A_song_02_pattern_02_voice_2:
	%SeqInstrument($03)
	db $03,$C9
	db $30,$7D,$98
	db $18,$9F
	db $15,$A4
	db $03,$C8
	db $30,$98
	db $18,$A0
	db $15,$A4
	db $03,$C8
	db $30,$9A
	db $18,$A2
	db $15,$A6
	db $0C,$C8
	db $06,$C9
	db $18,$93,$A4,$A8
	db $06,$B7
	db $60,$C8
DATA_3A_song_02_pattern_02_voice_3:
	%SeqInstrument($03)
	db $06,$C9
	db $30,$7D,$9C
	db $18,$A4
	db $12,$A8
	db $06,$C9
	db $30,$9B
	db $18,$A4
	db $12,$A7
	db $06,$C9
	db $30,$9D
	db $18,$A6
	db $12,$A9
	db $18,$C8,$98,$A8,$AB
	db $60,$BC
DATA_3A_song_02_pattern_02_voice_4:
	%SeqInstrument($03)
	db $60,$C9,$C9,$C9
	db $1E,$7D,$C8
	db $18,$9C,$AB
	db $12,$B0
	db $06,$C8
	db $5A,$C0
DATA_3A_song_02_pattern_02_voice_5:
	%SeqInstrument($08)
	%SeqVolume($C8)
	%SeqVibrato($0A, $28, $28)
	%SeqPan($08)
	db $60,$7D,$8C,$88,$8A
	db $24,$8C,$C8
	db $18,$98
	db $60,$C8
DATA_3A_song_02_pattern_02_voice_6:
	%SeqInstrument($08)
	%SeqVolume($C8)
	%SeqPan($06)
	%SeqVibrato($10, $28, $28)
	db $60,$C9,$C9,$C9
	db $24,$C9
	db $3C,$7D,$93
	db $24,$C8
	db $3C,$7F,$8C
DATA_3A_song_02_pattern_02_voice_7:
	%SeqInstrument($0A)
	%SeqVolume($78)
	%SeqVibratoOff()
	%SeqPan($10)
	db $04,$C9
	db $08,$7D,$9F,$A4,$A8,$AB,$B0,$B4
	db $18,$B7,$B4
	db $08,$A0,$A4,$A7,$AC,$B0,$B3
	db $18,$B8,$B3
	db $08,$A2,$A6,$A9,$AE,$B2,$B5
	db $18,$BA
	db $08,$BA,$BA,$BA
	db $60,$BC
	db $5C,$C8
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_3A_song_01
	dw DATA_3A_song_02
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
