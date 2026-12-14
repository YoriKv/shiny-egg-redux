; Music block $28, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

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

%SPCDataBlockStart(!ARAM_SPC_LevelSongData)
DATA_28_song_01:	; Castle & Fortress
	dw DATA_28_song_01_pattern_00
	dw DATA_28_song_01_pattern_01
	dw DATA_28_song_01_pattern_01
DATA_28_song_01_loop:
	dw DATA_28_song_01_pattern_02
	dw DATA_28_song_01_pattern_02
	dw DATA_28_song_01_pattern_03
	dw DATA_28_song_01_pattern_04
	dw DATA_28_song_01_pattern_05
	dw DATA_28_song_01_pattern_06
	%PhraseLoop($00FF, DATA_28_song_01_loop)
	%PhraseEnd()
DATA_28_song_01_pattern_00:
	%Pattern(DATA_28_song_01_pattern_00_voice_0, DATA_28_song_01_pattern_00_voice_1, $0000, DATA_28_song_01_pattern_00_voice_3, DATA_28_song_01_pattern_00_voice_4, DATA_28_song_01_pattern_00_voice_5, $0000, $0000)
DATA_28_song_01_pattern_02:
	%Pattern(DATA_28_song_01_pattern_02_voice_0, DATA_28_song_01_pattern_02_voice_1, DATA_28_song_01_pattern_02_voice_2, DATA_28_song_01_pattern_02_voice_3, DATA_28_song_01_pattern_02_voice_4, $0000, $0000, $0000)
DATA_28_song_01_pattern_05:
	%Pattern(DATA_28_song_01_pattern_05_voice_0, DATA_28_song_01_pattern_05_voice_1, DATA_28_song_01_pattern_05_voice_2, $0000, $0000, $0000, $0000, $0000)
DATA_28_song_01_pattern_01:
	%Pattern(DATA_28_song_01_pattern_01_voice_0, DATA_28_song_01_pattern_01_voice_1, DATA_28_song_01_pattern_01_voice_2, $0000, DATA_28_song_01_pattern_01_voice_4, $0000, $0000, $0000)
DATA_28_song_01_pattern_03:
	%Pattern(DATA_28_song_01_pattern_03_voice_0, DATA_28_song_01_pattern_03_voice_1, DATA_28_song_01_pattern_03_voice_2, DATA_28_song_01_pattern_03_voice_3, DATA_28_song_01_pattern_03_voice_4, DATA_28_song_01_pattern_03_voice_5, $0000, $0000)
DATA_28_song_01_pattern_04:
	%Pattern(DATA_28_song_01_pattern_04_voice_0, DATA_28_song_01_pattern_04_voice_1, DATA_28_song_01_pattern_04_voice_2, $0000, DATA_28_song_01_pattern_04_voice_4, $0000, $0000, $0000)
DATA_28_song_01_pattern_06:
	%Pattern(DATA_28_song_01_pattern_06_voice_0, DATA_28_song_01_pattern_06_voice_1, DATA_28_song_01_pattern_06_voice_2, DATA_28_song_01_pattern_06_voice_3, $0000, $0000, $0000, $0000)
DATA_28_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqMasterVolume($DC)
	%SeqTempo($19)
	%SeqEchoOn($FF, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($28, $0A, $0A)
	%SeqInstrument($1B)
	%SeqVolume($50)
	%SeqVolumeFade($96, $E6)
	%SeqVibrato($00, $50, $5A)
	%SeqPan($06)
	db $60,$7D,$8C,$C8,$C8
	%SeqVolumeFade($96, $64)
	db $C8,$C8
	%SeqEnd()
DATA_28_song_01_pattern_00_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($50)
	%SeqVolumeFade($96, $E6)
	%SeqVibrato($14, $28, $32)
	%SeqPan($0E)
	db $60,$7D,$8C,$C8,$C8
	%SeqVolumeFade($96, $64)
	db $C8,$C8
DATA_28_song_01_pattern_00_voice_3:
	%SeqInstrument($10)
	%SeqPan($0A)
	%SeqVolume($F0)
	%SeqVibrato($14, $18, $1E)
	db $14,$C9
	db $1E,$68,$A4
	db $05,$79,$A5
	db $09,$38,$A7
	db $09,$57,$A4
	db $0A,$37,$A5
	db $09,$38,$A8
	db $04,$75,$AB
	%SeqCall(DATA_28_song_01_sub_00, $01)
	db $60,$68,$A4
DATA_28_song_01_pattern_00_voice_4:
	%SeqInstrument($10)
	%SeqPan($11)
	%SeqVolume($AA)
	%SeqVibrato($0F, $18, $1E)
	db $1A,$C9
	db $1E,$68,$A4
	db $05,$79,$A5
	db $09,$38,$A7
	db $09,$57,$A4
	db $0A,$37,$A5
	db $09,$38,$A8
	db $04,$75,$AB
	%SeqCall(DATA_28_song_01_sub_00, $01)
	db $5A,$68,$A4
DATA_28_song_01_pattern_00_voice_5:
	%SeqInstrument($02)
	%SeqPan($0E)
	%SeqVolume($3C)
	%SeqVolumeFade($78, $C8)
	db $28,$C9
	db $03,$3D,$AB,$AB,$AB
	db $06,$5D,$AB,$A6,$AB
	db $08,$A6
	db $0A,$AB
	db $0B,$AB
	db $0E,$AB
	db $12,$A6
	db $14,$AB
	db $18,$AB
	db $08,$A6
	db $04,$AB
	db $08,$AB
	db $60,$C9
	db $12,$C9
	db $08,$A6
	db $08,$5F,$AB
	db $06,$5D,$A6
	db $06,$5F,$AB,$AB,$AB
	db $06,$5D,$A6
	db $06,$5F,$AB,$AB,$AB
	db $06,$5D,$A6
	db $08,$5F,$AB,$AB
	db $10,$AB
	db $48,$C9
DATA_28_song_01_pattern_02_voice_0:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($18, $1C, $18)
	%SeqPan($06)
	db $48,$7D,$8C
	db $48,$6D,$8E
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$8F
	db $48,$6D,$8E
	%SeqMasterVolumeFade($90, $F0)
	db $48,$7D,$91
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$94
	db $48,$6D,$93
	%SeqEnd()
DATA_28_song_01_pattern_02_voice_1:
	%SeqCall(DATA_28_song_01_sub_01, $01)
	db $C9
	db $31,$5B,$A1
	db $17,$C9
	db $1A,$1B,$A4
	db $17,$A4
	%SeqCall(DATA_28_song_01_sub_02, $01)
	db $C9
	db $31,$5B,$A9
DATA_28_song_01_pattern_02_voice_2:
	%SeqCall(DATA_28_song_01_sub_03, $01)
	db $17,$C9
	db $1A,$1B,$A0
	db $17,$A0
	%SeqCall(DATA_28_song_01_sub_04, $01)
	db $C9
	db $31,$5D,$A3
DATA_28_song_01_pattern_02_voice_3:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($12, $1E, $18)
	%SeqPan($0A)
	db $17,$7D,$A4
	db $1A,$1D,$A7
	db $17,$AB
	%SeqCall(DATA_28_song_01_sub_05, $01)
	db $17,$7D,$B0
	db $19,$1D,$AF
	db $18,$C9
DATA_28_song_01_pattern_02_voice_4:
	%SeqInstrument($1B)
	%SeqVolume($AA)
	%SeqVibrato($0E, $1F, $18)
	%SeqPan($08)
	db $0A,$C9
	db $17,$7D,$A4
	db $1A,$1D,$A7
	db $17,$AB
	%SeqCall(DATA_28_song_01_sub_05, $01)
	db $17,$7D,$B0
	db $19,$1D,$AF
	db $0E,$C9
DATA_28_song_01_pattern_05_voice_0:
	%SeqMasterVolume($B4)
	%SeqMasterVolumeFade($90, $E6)
	%SeqInstrument($1B)
	%SeqVolume($C8)
	%SeqVibrato($18, $1C, $18)
	%SeqPan($06)
	db $48,$7D,$8C
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$8C
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $F0)
	db $48,$7D,$8C
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$8C
	db $48,$6D,$93
	%SeqEnd()
DATA_28_song_01_pattern_05_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($15, $1C, $18)
	%SeqPan($0C)
	%SeqCall(DATA_28_song_01_sub_06, $02)
DATA_28_song_01_pattern_05_voice_2:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($14, $1E, $1B)
	%SeqPan($0E)
	%SeqCall(DATA_28_song_01_sub_07, $02)
DATA_28_song_01_pattern_01_voice_0:
	%SeqMasterVolume($B4)
	%SeqMasterVolumeFade($90, $E6)
	%SeqTempo($23)
	%SeqEchoOn($FF, $00, $00)
	%SeqEchoParams($02, $1E, $02)
	%SeqEchoVolumeFade($60, $28, $28)
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($18, $1C, $18)
	%SeqPan($06)
	db $48,$7D,$8C
	db $48,$6D,$8E
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$8F
	db $48,$6D,$8E
	%SeqEnd()
DATA_28_song_01_pattern_01_voice_1:
	%SeqCall(DATA_28_song_01_sub_01, $01)
	db $C9
	db $31,$5B,$A1
DATA_28_song_01_pattern_01_voice_2:
	%SeqCall(DATA_28_song_01_sub_03, $01)
DATA_28_song_01_pattern_01_voice_4:
	%SeqInstrument($1B)
	%SeqVolume($AA)
	%SeqVibrato($15, $1C, $18)
	%SeqPan($08)
	db $21,$C9
	db $1A,$1B,$9F
	db $17,$9F
	%SeqCall(DATA_28_song_01_sub_08, $01)
	db $C9
	db $27,$5B,$A1
DATA_28_song_01_pattern_03_voice_0:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($18, $1C, $18)
	%SeqPan($06)
	db $48,$7D,$94
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$94
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $F0)
	db $48,$7D,$94
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$94,$93,$C8
	%SeqEnd()
DATA_28_song_01_pattern_03_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($15, $1C, $18)
	%SeqPan($0C)
	%SeqCall(DATA_28_song_01_sub_09, $01)
	db $C9
	db $31,$5B,$A6
	%SeqCall(DATA_28_song_01_sub_09, $01)
	db $C9
	db $31,$7B,$A6
	db $48,$C8
DATA_28_song_01_pattern_03_voice_2:
	%SeqInstrument($18)
	%SeqVolume($C8)
	%SeqPan($0A)
	db $48,$C9
	db $0C,$5D,$9F,$A6,$A6,$AB,$AB,$B2
	db $48,$C8
	db $0C,$9F,$A6,$A6,$AB,$AB,$B2
	db $48,$C8
	db $0C,$A3,$A9,$A9,$AF,$AF,$B5
	db $48,$C8
	db $0C,$A6,$AF,$AF,$AF,$B2
	db $0C,$7D,$B2
	db $18,$4D,$C7
	db $12,$B8
	db $0F,$B5,$B2
DATA_28_song_01_pattern_03_voice_3:
	%SeqInstrument($10)
	%SeqVolume($F0)
	%SeqVibrato($18, $1E, $18)
	%SeqPan($09)
	db $24,$7D,$B0
	db $0C,$6D,$AC
	db $0C,$7D,$AA
	db $0C,$1D,$AC
	db $48,$7D,$AB
	%SeqCall(DATA_28_song_01_sub_0A, $01)
	db $24,$B5
	db $0C,$6D,$B2
	db $0C,$7D,$B0
	db $0C,$1D,$B2
	db $48,$7D,$AF
	db $24,$B8
	db $0C,$6D,$B5
	db $0C,$7D,$B3
	db $0C,$1D,$B5
	db $18,$7D,$B2
	db $30,$BB
	db $48,$C8
DATA_28_song_01_pattern_03_voice_4:
	%SeqInstrument($10)
	%SeqVolume($AA)
	%SeqVibrato($0E, $1F, $18)
	%SeqPan($05)
	db $0A,$C9
	db $24,$7D,$B0
	db $0C,$6D,$AC
	db $0C,$7D,$AA
	db $0C,$1D,$AC
	db $48,$7D,$AB
	db $24,$B0
	db $0C,$6D,$AC
	db $0C,$7D,$AA
	db $0C,$1D,$AC
	db $3E,$7D,$AB
	%SeqCall(DATA_28_song_01_sub_0A, $01)
	db $24,$B0
	db $0C,$6D,$AC
	db $0C,$7D,$AA
	db $0C,$1D,$AC
	db $18,$7D,$AB
	db $30,$B5
	%SeqInstrument($18)
	%SeqVolume($A0)
	%SeqPan($04)
	db $04,$C9
	db $18,$4D,$C7
	db $12,$B8,$B5
	db $08,$B2
DATA_28_song_01_pattern_03_voice_5:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($14, $1E, $1B)
	%SeqPan($0E)
	db $17,$C9
	db $1A,$1B,$A4
	db $17,$A4
	%SeqCall(DATA_28_song_01_sub_04, $03)
	db $C9
	db $31,$7D,$A3
	db $48,$C8
DATA_28_song_01_pattern_04_voice_0:
	db $48,$C9,$C9
	db $3C,$C9
	db $0C,$7D,$8B
	db $48,$C8
	%SeqEnd()
DATA_28_song_01_pattern_04_voice_1:
	db $48,$C9,$C9
	db $3C,$C9
	db $0C,$7D,$8B
	db $48,$C8
DATA_28_song_01_pattern_04_voice_2:
	db $0C,$4D,$B5,$B2
	db $0B,$AF,$AC
	db $09,$B2,$AF
	db $08,$AC,$A9,$AF,$AC
	db $06,$A9,$A6,$AC,$A9,$A6,$A3,$A9,$A6,$A3,$A0,$A6,$A3,$A0,$9D,$A3
	db $A0,$9D,$9A
	db $0C,$7D,$97
	db $48,$C8
DATA_28_song_01_pattern_04_voice_4:
	db $04,$C9
	db $0C,$4D,$B5,$B2
	db $0B,$AF,$AC
	db $09,$B2,$AF
	db $08,$AC,$A9,$AF,$AC
	db $06,$A9,$A6,$AC,$A9,$A6,$A3,$A9,$A6,$A3,$A0,$A6,$A3,$A0,$9D,$A3
	db $A0,$9D,$9A
	db $08,$7D,$97
	db $48,$C8
DATA_28_song_01_pattern_06_voice_0:
	%SeqMasterVolume($B4)
	%SeqMasterVolumeFade($90, $E6)
	%SeqInstrument($1B)
	%SeqVolume($C8)
	%SeqVibrato($18, $1C, $18)
	%SeqPan($06)
	db $48,$7D,$8C
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$8C
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $F0)
	db $48,$7D,$8C
	db $48,$6D,$93
	%SeqMasterVolumeFade($90, $B4)
	db $48,$7D,$8C
	db $48,$6D,$93
	%SeqEnd()
DATA_28_song_01_pattern_06_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($15, $1C, $18)
	%SeqPan($0C)
	%SeqCall(DATA_28_song_01_sub_06, $02)
DATA_28_song_01_pattern_06_voice_2:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($14, $1E, $1B)
	%SeqPan($0E)
	%SeqCall(DATA_28_song_01_sub_07, $02)
DATA_28_song_01_pattern_06_voice_3:
	%SeqInstrument($0E)
	%SeqVolume($F0)
	db $18,$7D,$AA,$AB,$AE,$AD,$AC,$AE
	db $48,$AD
	db $30,$AA
	db $18,$AD
	db $30,$AC
	db $18,$A9
	db $30,$A8
	db $18,$B1
	db $48,$B0,$AC
	%SeqEnd()
DATA_28_song_01_sub_00:
	db $06,$22,$C8
	db $09,$32,$AE
	db $2D,$67,$B0
	db $05,$46,$B1
	db $02,$75,$B3
	db $09,$74,$B0
	db $07,$58,$AF
	db $0D,$79,$B0
	db $39,$C8
	db $08,$78,$B4
	db $07,$79,$B7
	db $02,$77,$B4
	db $07,$68,$B1
	db $07,$46,$B0
	db $08,$42,$AE
	db $01,$C9
	db $07,$47,$B0
	db $07,$66,$B1
	db $0A,$57,$B0
	db $0A,$62,$AE
	db $0B,$64,$AB
	db $0E,$75,$A8
	db $0D,$57,$A5
	db $0E,$66,$A2
	db $02,$77,$A4
	db $07,$48,$A5
	%SeqEnd()
DATA_28_song_01_sub_01:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($15, $1C, $18)
	%SeqPan($0C)
	db $17,$C9
	db $1A,$1B,$9F
	db $17,$9F,$C9
	db $31,$5D,$A1
	db $17,$C9
	db $1A,$1B,$A2
	db $17,$A2
	%SeqEnd()
DATA_28_song_01_sub_02:
	db $C9
	db $31,$5D,$A6
	db $17,$C9
	db $1A,$1B,$A7
	db $17,$A7
	%SeqEnd()
DATA_28_song_01_sub_03:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqVibrato($14, $1E, $1B)
	%SeqPan($0E)
	db $17,$C9
	db $1A,$1B,$9B
	db $17,$9B,$C9
	db $31,$5D,$9E
	db $17,$C9
	db $1A,$1B,$9F
	db $17,$9F,$C9
	db $31,$5D,$9E
	%SeqEnd()
DATA_28_song_01_sub_04:
	db $C9
	db $31,$5D,$A3
	db $17,$C9
	db $1A,$1B,$A4
	db $17,$A4
	%SeqEnd()
DATA_28_song_01_sub_05:
	db $17,$7D,$AA
	db $1A,$1D,$AD
	db $17,$C9
	db $24,$7D,$AE
	db $0C,$5D,$B0,$AE,$AD
	db $17,$7D,$AB
	db $19,$1D,$A6
	db $18,$C9
	db $17,$7D,$A9
	db $1A,$1D,$AC
	db $17,$B0
	db $17,$7D,$AF
	db $1A,$1D,$B2
	db $17,$C9
	db $24,$7D,$B3
	db $0C,$5D,$B5,$B3,$B2
	%SeqEnd()
DATA_28_song_01_sub_06:
	db $17,$C9
	db $1A,$1B,$A1
	db $17,$A1,$C9
	db $31,$7D,$A2
	db $17,$C9
	db $1A,$1B,$A3
	db $17,$A3,$C9
	db $31,$7B,$A2
	%SeqEnd()
DATA_28_song_01_sub_07:
	db $17,$C9
	db $1A,$1B,$9B
	db $17,$9B,$C9
	db $31,$7D,$9C
	db $17,$C9
	db $1A,$1B,$9D
	db $17,$9D,$C9
	db $31,$7B,$9C
	%SeqEnd()
DATA_28_song_01_sub_08:
	db $C9
	db $31,$5D,$A1
	db $17,$C9
	db $1A,$1B,$A2
	db $17,$A2
	%SeqEnd()
DATA_28_song_01_sub_09:
	db $17,$C9
	db $1A,$1B,$A7
	db $17,$A7,$C9
	db $31,$5D,$A6
	db $17,$C9
	db $1A,$1B,$A7
	db $17,$A7
	%SeqEnd()
DATA_28_song_01_sub_0A:
	db $24,$B0
	db $0C,$6D,$AC
	db $0C,$7D,$AA
	db $0C,$1D,$AC
	db $48,$7D,$AB
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_28_song_01
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
