; Music block $34, written by `yi audio source` from the walk of its songs (yi_tools/audio_source.py).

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
	db $14,$FD,$E0,$B8,$02,$3F
	db $15,$FD,$E0,$B8,$02,$3F
	db $16,$FF,$E0,$B8,$02,$3F
	db $17,$FD,$E0,$B8,$07,$A8
	db $18,$FF,$E0,$B8,$07,$A8
	db $19,$FF,$E0,$B8,$03,$CD
	db $1A,$FD,$E0,$B8,$01,$C7
	db $1B,$FF,$E0,$B8,$01,$C7
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_TblNoteGateVelocity)
	db $33,$66,$7F,$99,$B2,$CC,$E5,$FC
	db $19,$33,$4C,$66,$72,$7F,$8C,$99
	db $A5,$B2,$BF,$CC,$D8,$E5,$F2,$FC
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_LevelSongData)
DATA_34_song_01:	; Bowser
	dw DATA_34_song_01_pattern_00
	dw DATA_34_song_01_pattern_01
	dw DATA_34_song_01_pattern_02
	dw DATA_34_song_01_pattern_03
	dw DATA_34_song_01_pattern_04
DATA_34_song_01_loop:
	dw DATA_34_song_01_pattern_05
	dw DATA_34_song_01_pattern_06
	dw DATA_34_song_01_pattern_07
	dw DATA_34_song_01_pattern_08
	dw DATA_34_song_01_pattern_09
	dw DATA_34_song_01_pattern_0A
	dw DATA_34_song_01_pattern_0B
	dw DATA_34_song_01_pattern_0C
	dw DATA_34_song_01_pattern_0D
	dw DATA_34_song_01_pattern_0E
	dw DATA_34_song_01_pattern_0F
	dw DATA_34_song_01_pattern_10
	dw DATA_34_song_01_pattern_11
	dw DATA_34_song_01_pattern_12
	dw DATA_34_song_01_pattern_13
	dw DATA_34_song_01_pattern_14
	%PhraseLoop($00FF, DATA_34_song_01_loop)
	%PhraseEnd()
DATA_34_song_01_pattern_00:
	%Pattern(DATA_34_song_01_pattern_00_voice_0, DATA_34_song_01_pattern_00_voice_1, DATA_34_song_01_pattern_00_voice_2, DATA_34_song_01_pattern_00_voice_3, $0000, $0000, $0000, DATA_34_song_01_pattern_00_voice_7)
DATA_34_song_01_pattern_01:
	%Pattern(DATA_34_song_01_pattern_01_voice_0, DATA_34_song_01_pattern_01_voice_1, DATA_34_song_01_pattern_01_voice_2, DATA_34_song_01_pattern_01_voice_3, $0000, $0000, $0000, DATA_34_song_01_pattern_01_voice_7)
DATA_34_song_01_pattern_03:
	%Pattern(DATA_34_song_01_pattern_03_voice_0, DATA_34_song_01_pattern_03_voice_1, DATA_34_song_01_pattern_03_voice_2, DATA_34_song_01_pattern_03_voice_3, $0000, $0000, $0000, $0000)
DATA_34_song_01_pattern_04:
	%Pattern(DATA_34_song_01_pattern_04_voice_0, DATA_34_song_01_pattern_04_voice_1, DATA_34_song_01_pattern_04_voice_2, DATA_34_song_01_pattern_04_voice_3, $0000, $0000, $0000, DATA_34_song_01_pattern_04_voice_7)
DATA_34_song_01_pattern_02:
	%Pattern(DATA_34_song_01_pattern_02_voice_0, DATA_34_song_01_pattern_02_voice_1, DATA_34_song_01_pattern_02_voice_2, DATA_34_song_01_pattern_02_voice_3, $0000, $0000, $0000, DATA_34_song_01_pattern_02_voice_7)
DATA_34_song_01_pattern_0A:
	%Pattern(DATA_34_song_01_pattern_0A_voice_0, DATA_34_song_01_pattern_0A_voice_1, DATA_34_song_01_pattern_0A_voice_2, DATA_34_song_01_pattern_0A_voice_3, $0000, $0000, DATA_34_song_01_pattern_0A_voice_6, DATA_34_song_01_pattern_0A_voice_7)
DATA_34_song_01_pattern_08:
	%Pattern(DATA_34_song_01_pattern_08_voice_0, DATA_34_song_01_pattern_08_voice_1, DATA_34_song_01_pattern_08_voice_2, DATA_34_song_01_pattern_08_voice_3, $0000, $0000, DATA_34_song_01_pattern_08_voice_6, DATA_34_song_01_pattern_08_voice_7)
DATA_34_song_01_pattern_0C:
	%Pattern(DATA_34_song_01_pattern_0C_voice_0, DATA_34_song_01_pattern_0C_voice_1, DATA_34_song_01_pattern_0C_voice_2, DATA_34_song_01_pattern_0C_voice_3, $0000, $0000, DATA_34_song_01_pattern_0C_voice_6, DATA_34_song_01_pattern_0C_voice_7)
DATA_34_song_01_pattern_05:
	%Pattern(DATA_34_song_01_pattern_05_voice_0, DATA_34_song_01_pattern_05_voice_1, DATA_34_song_01_pattern_05_voice_2, DATA_34_song_01_pattern_05_voice_3, DATA_34_song_01_pattern_05_voice_4, $0000, DATA_34_song_01_pattern_05_voice_6, DATA_34_song_01_pattern_05_voice_7)
DATA_34_song_01_pattern_06:
	%Pattern(DATA_34_song_01_pattern_06_voice_0, DATA_34_song_01_pattern_06_voice_1, DATA_34_song_01_pattern_06_voice_2, DATA_34_song_01_pattern_06_voice_3, $0000, $0000, DATA_34_song_01_pattern_06_voice_6, DATA_34_song_01_pattern_06_voice_7)
DATA_34_song_01_pattern_07:
	%Pattern(DATA_34_song_01_pattern_07_voice_0, DATA_34_song_01_pattern_07_voice_1, DATA_34_song_01_pattern_07_voice_2, DATA_34_song_01_pattern_07_voice_3, $0000, $0000, DATA_34_song_01_pattern_07_voice_6, DATA_34_song_01_pattern_07_voice_7)
DATA_34_song_01_pattern_09:
	%Pattern(DATA_34_song_01_pattern_09_voice_0, DATA_34_song_01_pattern_09_voice_1, DATA_34_song_01_pattern_09_voice_2, DATA_34_song_01_pattern_09_voice_3, $0000, $0000, DATA_34_song_01_pattern_09_voice_6, DATA_34_song_01_pattern_09_voice_7)
DATA_34_song_01_pattern_0B:
	%Pattern(DATA_34_song_01_pattern_0B_voice_0, DATA_34_song_01_pattern_0B_voice_1, DATA_34_song_01_pattern_0B_voice_2, DATA_34_song_01_pattern_0B_voice_3, $0000, $0000, DATA_34_song_01_pattern_0B_voice_6, DATA_34_song_01_pattern_0B_voice_7)
DATA_34_song_01_pattern_0D:
	%Pattern(DATA_34_song_01_pattern_0D_voice_0, DATA_34_song_01_pattern_0D_voice_1, DATA_34_song_01_pattern_0D_voice_2, DATA_34_song_01_pattern_0D_voice_3, DATA_34_song_01_pattern_0D_voice_4, $0000, DATA_34_song_01_pattern_0D_voice_6, DATA_34_song_01_pattern_0D_voice_7)
DATA_34_song_01_pattern_0E:
	%Pattern(DATA_34_song_01_pattern_0E_voice_0, DATA_34_song_01_pattern_0E_voice_1, DATA_34_song_01_pattern_0E_voice_2, DATA_34_song_01_pattern_0E_voice_3, $0000, $0000, DATA_34_song_01_pattern_0E_voice_6, DATA_34_song_01_pattern_0E_voice_7)
DATA_34_song_01_pattern_0F:
	%Pattern(DATA_34_song_01_pattern_0F_voice_0, DATA_34_song_01_pattern_0F_voice_1, DATA_34_song_01_pattern_0F_voice_2, DATA_34_song_01_pattern_0F_voice_3, $0000, $0000, DATA_34_song_01_pattern_0F_voice_6, DATA_34_song_01_pattern_0F_voice_7)
DATA_34_song_01_pattern_10:
	%Pattern(DATA_34_song_01_pattern_10_voice_0, DATA_34_song_01_pattern_10_voice_1, DATA_34_song_01_pattern_10_voice_2, DATA_34_song_01_pattern_10_voice_3, $0000, $0000, DATA_34_song_01_pattern_10_voice_6, DATA_34_song_01_pattern_10_voice_7)
DATA_34_song_01_pattern_11:
	%Pattern(DATA_34_song_01_pattern_11_voice_0, DATA_34_song_01_pattern_11_voice_1, DATA_34_song_01_pattern_11_voice_2, DATA_34_song_01_pattern_11_voice_3, $0000, $0000, DATA_34_song_01_pattern_11_voice_6, DATA_34_song_01_pattern_11_voice_7)
DATA_34_song_01_pattern_12:
	%Pattern(DATA_34_song_01_pattern_12_voice_0, DATA_34_song_01_pattern_12_voice_1, DATA_34_song_01_pattern_12_voice_2, DATA_34_song_01_pattern_12_voice_3, $0000, $0000, DATA_34_song_01_pattern_12_voice_6, DATA_34_song_01_pattern_12_voice_7)
DATA_34_song_01_pattern_13:
	%Pattern(DATA_34_song_01_pattern_13_voice_0, DATA_34_song_01_pattern_13_voice_1, DATA_34_song_01_pattern_13_voice_2, DATA_34_song_01_pattern_13_voice_3, $0000, $0000, DATA_34_song_01_pattern_13_voice_6, DATA_34_song_01_pattern_13_voice_7)
DATA_34_song_01_pattern_14:
	%Pattern(DATA_34_song_01_pattern_14_voice_0, DATA_34_song_01_pattern_14_voice_1, DATA_34_song_01_pattern_14_voice_2, DATA_34_song_01_pattern_14_voice_3, DATA_34_song_01_pattern_14_voice_4, $0000, DATA_34_song_01_pattern_14_voice_6, DATA_34_song_01_pattern_14_voice_7)
DATA_34_song_01_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqMasterVolume($FA)
	%SeqTempo($19)
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqPan($0A)
	db $3C,$C9
	db $12,$2D,$AA
	%SeqPitchSlide($02, $02, $AB)
	db $AD,$B2
	db $2A,$7D,$B1
	db $0C,$C8,$AD,$AB
	db $0F,$C9
	%SeqPan($08)
	db $0C,$77,$AD,$AB
	db $0F,$C9
	%SeqPan($06)
	db $0C,$72,$AD,$AB
	db $12,$C9
	%SeqEnd()
DATA_34_song_01_pattern_00_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($C8)
	%SeqPan($0C)
	db $4B,$C9
	db $12,$29,$AA
	%SeqPitchSlide($02, $02, $AB)
	db $AD,$B2
	db $2A,$79,$B1
	db $0C,$C8,$AD,$AB
	db $0F,$C9
	%SeqPan($0E)
	db $0C,$73,$AD,$AB
	db $0F,$C9
	%SeqPan($10)
	db $0C,$71,$AD,$AB
	db $03,$C9
DATA_34_song_01_pattern_00_voice_2:
	%SeqInstrument($0A)
	%SeqVolume($C8)
	%SeqPan($0F)
	db $60,$7D,$8E,$C8,$C8
DATA_34_song_01_pattern_00_voice_3:
	%SeqInstrument($1B)
	%SeqVolume($8C)
	%SeqPan($00)
	db $3C,$C9
	db $06,$C9
	db $12,$2D,$AA
	%SeqPitchSlide($02, $02, $AB)
	db $AD
	%SeqCall(DATA_34_song_01_sub_00, $01)
DATA_34_song_01_pattern_00_voice_7:
	%SeqInstrument($12)
	%SeqVolume($C8)
	%SeqPan($05)
	db $60,$7D,$8E,$C8,$C8
DATA_34_song_01_pattern_01_voice_0:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqPan($0A)
	db $3C,$C9
	db $12,$2D,$AB,$AD,$B2
	db $2A,$7D,$B1
	db $0C,$C8,$AD,$AB
	db $18,$B7
	%SeqPitchSlide($0C, $06, $B9)
	db $0F,$C9
	%SeqPan($08)
	db $18,$77,$B7
	%SeqPitchSlide($0C, $06, $B9)
	db $0F,$C9
	%SeqPan($06)
	db $18,$72,$B7
	%SeqPitchSlide($0C, $06, $B9)
	db $0F,$C9
	%SeqEnd()
DATA_34_song_01_pattern_01_voice_1:
	%SeqInstrument($1B)
	%SeqVolume($C8)
	%SeqPan($0C)
	%SeqCall(DATA_34_song_01_sub_01, $01)
	db $18,$B7
	%SeqPitchSlide($0C, $06, $B9)
	db $0F,$C9
	%SeqPan($0E)
	db $18,$73,$B7
	%SeqPitchSlide($0C, $06, $B9)
	db $0F,$C9
	%SeqPan($10)
	db $18,$71,$B7
	%SeqPitchSlide($0C, $06, $B9)
DATA_34_song_01_pattern_01_voice_2:
	%SeqInstrument($0A)
	%SeqVolume($C8)
	%SeqPan($0F)
	db $60,$7D,$8F,$C8,$C8
	db $0F,$C8
	db $06,$C9
DATA_34_song_01_pattern_01_voice_3:
	%SeqCall(DATA_34_song_01_sub_02, $01)
	db $B2
	db $2A,$7D,$B1
	db $0C,$C8,$AD,$AB
	db $18,$B7
	%SeqPitchSlide($0C, $06, $B9)
	db $4E,$C9
	db $09,$C9
DATA_34_song_01_pattern_01_voice_7:
	%SeqInstrument($12)
	%SeqVolume($C8)
	%SeqPan($05)
	db $60,$7D,$8F,$C8,$C8
	db $0F,$C8
	db $06,$C9
DATA_34_song_01_pattern_03_voice_0:
	%SeqInstrument($04)
	%SeqPan($0A)
	%SeqTempo($31)
	db $0C,$7D,$A0,$9F,$9D
	db $18,$9A
	db $0C,$98,$94,$93,$91
	%SeqCall(DATA_34_song_01_sub_03, $02)
	%SeqCall(DATA_34_song_01_sub_04, $01)
	%SeqEnd()
DATA_34_song_01_pattern_03_voice_1:
	%SeqInstrument($19)
	%SeqVolume($C8)
	%SeqPan($12)
	db $3C,$7D,$A7
	%SeqPan($04)
	db $30,$A8
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_03_voice_2:
	%SeqInstrument($18)
	%SeqPan($0A)
	%SeqVolume($F0)
	db $0C,$7D,$98,$98,$98,$98,$98,$98,$98,$98,$98,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqCall(DATA_34_song_01_sub_06, $01)
	%SeqInstrument($18)
	db $18,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98
DATA_34_song_01_pattern_03_voice_3:
	%SeqInstrument($1B)
	%SeqPan($08)
	%SeqVolume($F0)
	db $0C,$7D,$A0
	db $0C,$7B,$9F,$9D
	db $18,$9A
	db $0C,$7D,$98
	db $0C,$7B,$94,$93,$91
	%SeqCall(DATA_34_song_01_sub_07, $01)
	db $0C,$98
	db $24,$9D
	db $0C,$9A,$98
	db $18,$9D
DATA_34_song_01_pattern_04_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_04_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_04_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_04_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_04_voice_7:
	%SeqInstrument($1B)
	%SeqVolume($E6)
	%SeqPan($08)
	%SeqCall(DATA_34_song_01_sub_07, $01)
	db $0C,$98
	db $24,$9D
	db $0C,$9A,$98,$9D,$9F
DATA_34_song_01_pattern_02_voice_0:
	%SeqVolume($F0)
	%SeqPan($0A)
	db $3C,$C9
	db $12,$2D,$AB,$AD,$B2
	db $2A,$7D,$B1
	db $0C,$C8,$AD,$AB
	db $0F,$C9
	%SeqPan($08)
	db $0C,$77,$AD,$AB
	db $0F,$C9
	%SeqPan($06)
	db $0C,$72,$AD,$AB
	db $0F,$C9
	%SeqPan($04)
	db $03,$71,$AD
	%SeqEnd()
DATA_34_song_01_pattern_02_voice_1:
	%SeqVolume($C8)
	%SeqPan($0C)
	%SeqCall(DATA_34_song_01_sub_01, $01)
	db $0F,$C9
	%SeqPan($0E)
	db $0C,$73,$AD,$AB
	db $0F,$C9
	%SeqPan($10)
	db $0C,$71,$AD,$AB
	db $03,$C9
DATA_34_song_01_pattern_02_voice_2:
	%SeqInstrument($0A)
	%SeqVolume($C8)
	%SeqPan($0F)
	db $48,$7D,$90
	db $30,$91,$92
	db $18,$93,$94,$95,$96,$97
DATA_34_song_01_pattern_02_voice_3:
	%SeqCall(DATA_34_song_01_sub_02, $01)
	%SeqCall(DATA_34_song_01_sub_00, $01)
DATA_34_song_01_pattern_02_voice_7:
	%SeqInstrument($12)
	%SeqVolume($C8)
	%SeqPan($05)
	db $48,$7D,$90
	db $30,$91,$92
	db $18,$93,$94,$95,$96,$97
DATA_34_song_01_pattern_0A_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_0A_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_0A_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_0A_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_0A_voice_6:
	db $04,$C9
	db $0C,$7D,$A6
	db $24,$6D,$A9
	%SeqPitchSlide($18, $08, $A6)
	db $18,$A8
	%SeqPitchSlide($06, $04, $A9)
	db $A6
	%SeqPitchSlide($0C, $02, $A4)
	db $10,$7D,$AC
	db $08,$AB,$A9,$A6,$A4
	db $10,$A9
	db $08,$A6,$A4,$A1,$A0
	db $10,$AC
	db $08,$AB,$A9,$A6,$A4
	db $10,$A9
	db $08,$A6,$A4,$A1,$A0
	db $10,$A9
	db $08,$A6,$A4,$A1,$A0
	db $06,$9F,$9D,$9F,$A0,$A1,$A4,$A6
	db $02,$A9
DATA_34_song_01_pattern_0A_voice_7:
	db $0C,$7D,$A6
	db $24,$6D,$A9
	%SeqPitchSlide($18, $08, $A6)
	db $18,$A8
	%SeqPitchSlide($06, $04, $A9)
	db $A6
	%SeqPitchSlide($0C, $02, $A4)
	db $10,$7D,$AC
	db $08,$AB,$A9,$A6,$A4
	db $10,$AC
	db $08,$AB,$A9,$A6,$A4
	db $10,$AC
	db $08,$AB,$A9,$A6,$A4
	db $10,$A9
	db $08,$A6,$A4,$A1,$A0
	db $10,$A9
	db $08,$A6,$A4,$A1,$A0
	db $06,$9F,$9D,$9F,$A0,$A1,$A4,$A6,$A9
DATA_34_song_01_pattern_08_voice_0:
	%SeqCall(DATA_34_song_01_sub_0B, $01)
	%SeqEnd()
DATA_34_song_01_pattern_08_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_08_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_08_voice_3:
	%SeqCall(DATA_34_song_01_sub_0C, $01)
DATA_34_song_01_pattern_08_voice_6:
	db $04,$C9
	db $24,$7D,$BF
	%SeqPitchSlide($06, $04, $C0)
	db $C2
	%SeqPitchSlide($06, $04, $C3)
	db $18,$BF
	%SeqPitchSlide($06, $04, $C0)
	%SeqCall(DATA_34_song_01_sub_0D, $01)
	db $C8
	db $08,$B0,$AD,$B0,$AD,$B0,$AD,$B0,$AD,$B0,$AD,$B0
DATA_34_song_01_pattern_08_voice_7:
	db $24,$7D,$BF
	%SeqPitchSlide($06, $04, $C0)
	db $C2
	%SeqPitchSlide($06, $04, $C3)
	db $18,$BF
	%SeqPitchSlide($06, $04, $C0)
	%SeqCall(DATA_34_song_01_sub_0D, $01)
	db $C8
	db $08,$B0,$AD,$B0,$AD,$B0,$AD,$B0,$B0,$B0,$B0,$B0
	db $04,$B0
DATA_34_song_01_pattern_0C_voice_0:
	%SeqCall(DATA_34_song_01_sub_0E, $01)
	%SeqEnd()
DATA_34_song_01_pattern_0C_voice_1:
	%SeqCall(DATA_34_song_01_sub_0F, $01)
DATA_34_song_01_pattern_0C_voice_2:
	%SeqCall(DATA_34_song_01_sub_10, $01)
DATA_34_song_01_pattern_0C_voice_3:
	%SeqCall(DATA_34_song_01_sub_11, $01)
DATA_34_song_01_pattern_0C_voice_6:
	db $04,$C9
	db $08,$5D,$C0,$BE,$C1,$C0,$BE,$C1,$C0,$BE,$C0,$BE,$BC,$C0,$BE,$BC
	db $BE,$BC
	db $0C,$B9,$B8,$B7,$B5
	db $10,$B2
	%SeqPitchSlide($06, $04, $AD)
	db $24,$7D,$AB,$AA
	db $18,$A9
	db $0C,$C8
	db $24,$A8
	db $18,$A7
	db $14,$A6
DATA_34_song_01_pattern_0C_voice_7:
	db $08,$5D,$C0,$BE,$C1,$C0,$BE,$C1,$C0,$BE,$C0,$BE,$BC,$C0,$BE,$BC
	db $BE,$BC
	db $0C,$B9,$B8,$B7,$B5
	db $10,$B2
	%SeqPitchSlide($06, $04, $B0)
	db $24,$7D,$AB,$AA
	db $18,$A9
	db $0C,$C8
	db $24,$A8
	db $18,$A7,$A6
DATA_34_song_01_pattern_05_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_05_voice_1:
	%SeqInstrument($06)
	%SeqVolume($00)
	%SeqPan($0B)
	%SeqVibratoOff()
	db $60,$7D,$BC
	%SeqVolumeFade($B4, $AA)
	db $C8,$C8
	db $48,$C8
	db $18,$C9
DATA_34_song_01_pattern_05_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_05_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_05_voice_4:
	%SeqCall(DATA_34_song_01_sub_12, $01)
DATA_34_song_01_pattern_05_voice_6:
	%SeqInstrument($1B)
	%SeqVolume($B4)
	%SeqPan($05)
	%SeqVibratoOff()
	db $06,$C9
	db $60,$7D,$B4
	%SeqPitchSlide($06, $04, $B5)
	db $C8
	db $30,$C8
	%SeqVolumeFade($30, $00)
	db $C8
	db $48,$C8
	%SeqVolume($F0)
	db $0C,$B2
	db $06,$AD
DATA_34_song_01_pattern_05_voice_7:
	%SeqInstrument($1B)
	%SeqVolume($F0)
	%SeqPan($0B)
	%SeqVibrato($78, $10, $46)
	db $60,$7D,$B4
	%SeqPitchSlide($06, $04, $B5)
	db $C8
	db $30,$C8
	%SeqVolumeFade($30, $00)
	db $C8
	db $48,$C8
	%SeqVolume($F0)
	db $0C,$B2,$AD
DATA_34_song_01_pattern_06_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_06_voice_1:
	%SeqCall(DATA_34_song_01_sub_12, $01)
DATA_34_song_01_pattern_06_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_06_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_06_voice_6:
	%SeqVibrato($3C, $0D, $32)
	db $04,$C9
	db $60,$7D,$B4
	%SeqPitchSlide($06, $04, $B5)
	%SeqCall(DATA_34_song_01_sub_13, $01)
	db $0C,$1D,$B2,$B0,$B5,$B2
	db $0C,$3D,$AD,$AC,$AB
	db $08,$A9
DATA_34_song_01_pattern_06_voice_7:
	%SeqPan($0B)
	%SeqVibrato($3C, $10, $3C)
	db $60,$7D,$B4
	%SeqPitchSlide($06, $04, $B5)
	%SeqCall(DATA_34_song_01_sub_13, $01)
	db $0C,$B2,$AD
	db $0C,$7F,$B5
	db $0C,$7D,$B2
	db $0C,$3D,$AD,$AC,$AB,$A9
DATA_34_song_01_pattern_07_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_07_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_07_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_07_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_07_voice_6:
	db $04,$C9
	db $0C,$2D,$A6,$A4,$A5,$A6,$A9,$AB,$AC,$AD
	%SeqCall(DATA_34_song_01_sub_14, $01)
	db $24,$BF
	%SeqPitchSlide($06, $04, $C0)
	db $BF
	%SeqPitchSlide($06, $04, $C0)
	db $14,$0D,$BF
	%SeqPitchSlide($06, $04, $C0)
DATA_34_song_01_pattern_07_voice_7:
	%SeqPan($0B)
	%SeqVibratoOff()
	db $0C,$2D,$A6,$A4,$A5,$A6,$A9,$AB,$AC,$AD
	%SeqCall(DATA_34_song_01_sub_14, $01)
	db $24,$BF
	%SeqPitchSlide($06, $04, $C0)
	db $BF
	%SeqPitchSlide($06, $04, $C0)
	db $18,$BF
	%SeqPitchSlide($06, $04, $C0)
DATA_34_song_01_pattern_09_voice_0:
	%SeqCall(DATA_34_song_01_sub_0B, $01)
	%SeqEnd()
DATA_34_song_01_pattern_09_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_09_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_09_voice_3:
	%SeqCall(DATA_34_song_01_sub_0C, $01)
DATA_34_song_01_pattern_09_voice_6:
	db $08,$7D,$C8,$B0,$AD,$B0,$AD,$B0,$AD,$B0,$AD,$B0,$AD,$B0
	db $04,$AD
	%SeqCall(DATA_34_song_01_sub_15, $01)
	db $24,$9A,$98
	db $14,$A5
DATA_34_song_01_pattern_09_voice_7:
	db $04,$7D,$C8
	db $08,$B0,$AD,$B0,$AD,$B0,$AD,$B0,$AD,$B0,$AD,$B0
	db $04,$AD
	%SeqCall(DATA_34_song_01_sub_15, $01)
	db $24,$9A,$98
	db $18,$99
DATA_34_song_01_pattern_0B_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_0B_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_0B_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_0B_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_0B_voice_6:
	db $04,$C9
	db $08,$5D,$AD,$B0,$B1,$B2,$B5,$B7,$B8,$B9,$B2,$B5,$B7,$B8,$B9,$B5
	db $B7,$B8,$B9,$BC,$B5,$B7,$B8,$B9
	db $10,$BC
	%SeqPitchSlide($18, $0C, $C0)
	db $28,$C8
	db $08,$BC,$BD,$BE,$C1,$C0,$BE,$C1,$C0,$BE,$C1,$C0,$BE,$C1,$C0,$BE
	db $C1,$C0,$BE
	db $04,$C1
DATA_34_song_01_pattern_0B_voice_7:
	db $08,$5D,$AD,$B0,$B1,$B2,$B5,$B7,$B8,$B9,$B2,$B5,$B7,$B8,$B9,$B5
	db $B7,$B8,$B9,$BC,$B5,$B7,$B8,$B9
	db $10,$7D,$BC
	%SeqPitchSlide($18, $0C, $C0)
	db $28,$5D,$C8
	db $08,$BC,$BD,$BE,$C1,$C0,$BE,$C1,$C0,$BE,$C1,$C0,$BE,$C1,$C0,$BE
	db $C1,$C0,$BE,$C1
DATA_34_song_01_pattern_0D_voice_0:
	%SeqCall(DATA_34_song_01_sub_0E, $01)
	%SeqEnd()
DATA_34_song_01_pattern_0D_voice_1:
	%SeqCall(DATA_34_song_01_sub_0F, $01)
DATA_34_song_01_pattern_0D_voice_2:
	%SeqCall(DATA_34_song_01_sub_10, $01)
DATA_34_song_01_pattern_0D_voice_3:
	%SeqCall(DATA_34_song_01_sub_11, $01)
DATA_34_song_01_pattern_0D_voice_4:
	%SeqInstrument($06)
	%SeqVolume($E6)
	%SeqPan($09)
	db $60,$C9,$C9
	db $30,$C9
	db $04,$73,$A4,$A5
	db $04,$75,$A6,$A7
	db $04,$76,$A8,$A9
	db $04,$77,$AA,$AB
	db $04,$78,$AC,$AD
	db $04,$79,$AE,$AF
	db $04,$76,$A8,$A9
	db $04,$77,$AA,$AB
	db $04,$78,$AC,$AD
	db $04,$79,$AE,$AF
	db $04,$7A,$B0,$B1
	db $04,$7B,$B2,$B3
	db $04,$7C,$B4,$B5
	db $04,$7D,$B6,$B7
	db $04,$7F,$B8,$B9,$BA,$BB
	db $04,$7A,$B0,$B1
	db $04,$7B,$B2,$B3
DATA_34_song_01_pattern_0D_voice_6:
	db $04,$C9
	db $24,$7D,$AF,$AE
	db $18,$AD
	db $0C,$C8
	db $24,$AC
	db $18,$3D,$AB
	db $18,$2D,$AA
	db $24,$7D,$AF,$AE
	db $18,$AD
	db $0C,$C8
	db $24,$AC
	db $18,$3D,$AB
	db $14,$2D,$AA
DATA_34_song_01_pattern_0D_voice_7:
	%SeqCall(DATA_34_song_01_sub_16, $02)
DATA_34_song_01_pattern_0E_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_0E_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_0E_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_0E_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_0E_voice_6:
	%SeqInstrument($06)
	%SeqVolume($C8)
	%SeqPan($0B)
	%SeqVibrato($28, $1E, $46)
	db $60,$7D,$AD,$C8
	db $30,$C8
	db $24,$B0
	db $0C,$AD,$C8
	db $24,$B0
	db $18,$B2,$B2
DATA_34_song_01_pattern_0E_voice_7:
	%SeqInstrument($06)
	%SeqVolume($C8)
	%SeqPan($09)
	%SeqVibrato($28, $1E, $46)
	db $60,$7D,$B2,$C8
	db $30,$C8
	db $24,$B5
	db $0C,$B2,$C8
	db $24,$B5
	db $18,$B7,$B8
DATA_34_song_01_pattern_0F_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_0F_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_0F_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_0F_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_0F_voice_6:
	db $24,$7D,$B4,$B3
	db $18,$B2
	db $0C,$C8
	db $24,$B0
	db $18,$A8,$AB
	db $0C,$AD,$A8,$AD,$AC,$AB,$A8,$A7,$A6,$A4,$A1,$9F,$A8,$9F,$A1,$9F
	db $A1
DATA_34_song_01_pattern_0F_voice_7:
	db $24,$7D,$B9,$B8
	db $18,$B7
	db $0C,$C8
	db $24,$B5
	db $18,$AD,$B0
	db $0C,$B2,$AD,$B2,$B1,$B0,$AD,$AC,$AB,$A9,$A6,$A4,$AD,$A4,$A6,$A4
	db $A6
DATA_34_song_01_pattern_10_voice_0:
	%SeqCall(DATA_34_song_01_sub_0B, $01)
	%SeqEnd()
DATA_34_song_01_pattern_10_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_10_voice_2:
	%SeqPan($0A)
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_10_voice_3:
	%SeqCall(DATA_34_song_01_sub_0C, $01)
DATA_34_song_01_pattern_10_voice_6:
	db $0C,$7D,$A4,$A1,$A4,$A6,$A4,$A6,$A7,$A8,$AB,$AC,$AD,$B0,$B2,$B3
	db $C9,$BC,$C8
	db $14,$BC
	db $10,$BC
	db $0E,$BC
	db $0C,$BC,$BC
	db $0A,$BC
	db $02,$C8
	db $0A,$BC,$BC,$BD,$BD,$BD,$BD,$BE,$BE,$BE
	db $04,$BE
DATA_34_song_01_pattern_10_voice_7:
	db $0C,$7D,$A9,$A6,$A9,$AB,$A9,$AB,$AC,$AD,$B0,$B1,$B2,$B5,$B7,$B8
	db $18,$B9
	db $14,$B9
	db $10,$B9
	db $0E,$B9
	db $0C,$B9,$B9,$B9
	db $0A,$B9,$B9,$B9,$B9,$B9,$B9,$B9,$B9,$B9,$B9
	db $06,$B9
DATA_34_song_01_pattern_11_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_11_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_11_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_11_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_11_voice_6:
	db $06,$C9
	db $0A,$7D,$C1,$C1,$C1,$C1,$C1,$C1,$C1,$C1,$C1
	db $08,$BC,$BB,$BA,$B9,$BC,$BB,$BA,$B9,$B8,$B7,$B4,$B2,$B0,$AF,$AE
	db $AD
	db $04,$AC,$AB,$AA,$A9,$A8,$A7,$A6,$A5,$A4,$A3,$A2,$A1,$A0,$9F,$9E
	db $9D
	db $60,$A1
DATA_34_song_01_pattern_11_voice_7:
	db $04,$C9
	db $0A,$7D,$B9,$B9,$B9,$B9,$B9,$B9,$B9,$B9
	db $0C,$B9
	db $08,$C1,$C0,$BF,$BE,$C1,$C0,$BF,$BE,$BD,$BC,$B9,$B7,$B5,$B4,$B3
	db $B2
	db $04,$B1,$B0,$AF,$AE,$AD,$AC,$AB,$AA,$A9,$A8,$A7,$A6,$A5,$A4,$A3
	db $A2
	db $60,$A6
DATA_34_song_01_pattern_12_voice_0:
	%SeqCall(DATA_34_song_01_sub_0E, $01)
	%SeqEnd()
DATA_34_song_01_pattern_12_voice_1:
	%SeqCall(DATA_34_song_01_sub_0F, $01)
DATA_34_song_01_pattern_12_voice_2:
	%SeqCall(DATA_34_song_01_sub_10, $01)
DATA_34_song_01_pattern_12_voice_3:
	%SeqCall(DATA_34_song_01_sub_11, $01)
DATA_34_song_01_pattern_12_voice_6:
	db $0C,$7D,$A8,$A7,$A8,$AB,$A8,$AB,$AD,$AB,$AD,$B0,$AD,$B0,$B2,$B0
	db $B2,$B4,$A8,$A7,$A8,$AB,$A8,$AB,$AD,$AB,$AD,$B0,$AD,$B0,$B2,$B0
	db $B2,$B4
DATA_34_song_01_pattern_12_voice_7:
	db $0C,$7D,$AD,$AC,$AD,$B0,$AD,$B0,$B2,$B0,$B2,$B5,$B2,$B5,$B7,$B5
	db $B7,$B9,$AD,$AC,$AD,$B0,$AD,$B0,$B2,$B0,$B2,$B5,$B2,$B5,$B7,$B5
	db $B7,$B9
DATA_34_song_01_pattern_13_voice_0:
	%SeqCall(DATA_34_song_01_sub_0E, $01)
	%SeqEnd()
DATA_34_song_01_pattern_13_voice_1:
	%SeqCall(DATA_34_song_01_sub_0F, $01)
DATA_34_song_01_pattern_13_voice_2:
	%SeqCall(DATA_34_song_01_sub_10, $01)
DATA_34_song_01_pattern_13_voice_3:
	%SeqCall(DATA_34_song_01_sub_11, $01)
DATA_34_song_01_pattern_13_voice_6:
	db $0C,$7D,$AD,$AB,$AD,$B0,$AD,$B0,$B2,$B0,$B2,$B4,$B2,$B4,$B7,$B4
	db $B7,$B9,$AD,$AB,$AD,$B0,$AD,$B0,$B2,$B0,$B2,$B4,$B2,$B4,$B7,$B4
	db $B7,$B9
DATA_34_song_01_pattern_13_voice_7:
	db $0C,$7D,$B2,$B0,$B2,$B5,$B2,$B5,$B7,$B5,$B7,$B9,$B7,$B9,$BC,$B9
	db $BC,$BE,$B2,$B0,$B2,$B5,$B2,$B5,$B7,$B5,$B7,$B9,$B7,$B9,$BC,$B9
	db $BC,$BE
DATA_34_song_01_pattern_14_voice_0:
	%SeqCall(DATA_34_song_01_sub_08, $01)
	%SeqEnd()
DATA_34_song_01_pattern_14_voice_1:
	%SeqCall(DATA_34_song_01_sub_05, $01)
DATA_34_song_01_pattern_14_voice_2:
	%SeqCall(DATA_34_song_01_sub_09, $01)
	%SeqCall(DATA_34_song_01_sub_06, $01)
DATA_34_song_01_pattern_14_voice_3:
	%SeqCall(DATA_34_song_01_sub_0A, $01)
DATA_34_song_01_pattern_14_voice_4:
	%SeqInstrument($1B)
	%SeqVolume($E6)
	%SeqPan($08)
	%SeqCall(DATA_34_song_01_sub_07, $01)
	db $0C,$98
	db $24,$9D
	db $0C,$9A,$98,$9D,$9F
DATA_34_song_01_pattern_14_voice_6:
	db $60,$7D,$B0
	db $30,$C8
	db $04,$AF,$AE,$AD,$AC,$AB
	db $04,$7B,$AA
	db $04,$79,$A9
	db $04,$77,$A8
	db $04,$75,$A7
	db $04,$73,$A6
	db $04,$72,$A4
	db $04,$72,$A3
	db $04,$71,$A1
	db $5C,$C9
	db $60,$C9
DATA_34_song_01_pattern_14_voice_7:
	db $60,$7D,$B5
	db $30,$C8
	db $04,$B4,$B3,$B2,$B1,$B0
	db $04,$7B,$AF
	db $04,$79,$AE
	db $04,$77,$AD
	db $04,$75,$AC
	db $04,$73,$AB
	db $04,$72,$A9
	db $04,$72,$A8
	db $04,$71,$A6
	db $5C,$C9
	db $60,$C9
	%SeqEnd()
DATA_34_song_01_sub_00:
	db $B2
	db $2A,$7D,$B1
	db $0C,$C8,$AD,$AB
	db $0C,$73,$AB
	db $0C,$72,$AB
	db $0C,$72,$AB
	db $0C,$71,$AB,$AB,$AB,$AB
	db $06,$AB
	%SeqEnd()
DATA_34_song_01_sub_01:
	db $4B,$C9
	db $12,$29,$AB,$AD,$B2
	db $2A,$79,$B1
	db $0C,$C8,$AD,$AB
	%SeqEnd()
DATA_34_song_01_sub_02:
	%SeqInstrument($1B)
	%SeqVolume($8C)
	%SeqPan($00)
	db $42,$C9
	db $12,$2D,$AB,$AD
	%SeqEnd()
DATA_34_song_01_sub_03:
	db $8E,$8E,$8E,$8E,$8E,$8E,$8E,$8E
	%SeqEnd()
DATA_34_song_01_sub_04:
	db $18,$8E
	db $0C,$8C
	db $24,$91
	db $18,$8E
	db $0C,$8C
	db $24,$91
	db $0C,$8E,$8C,$91,$93
	%SeqEnd()
DATA_34_song_01_sub_05:
	%SeqPan($0D)
	db $18,$79,$A6,$A6,$A6,$A6,$A6,$A6,$A6,$A6
	%SeqPan($12)
	db $24,$7D,$A7
	%SeqPan($04)
	db $A8
	%SeqPan($12)
	db $18,$A7
	db $0C,$C8
	%SeqPan($04)
	db $24,$A8
	%SeqPan($12)
	db $18,$A7
	%SeqPan($04)
	db $A8
	%SeqEnd()
DATA_34_song_01_sub_06:
	%SeqInstrument($18)
	db $18,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqInstrument($18)
	db $18,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqInstrument($18)
	db $18,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqEnd()
DATA_34_song_01_sub_07:
	db $0C,$7D,$9A,$9A,$9A,$9A,$9A,$9A,$9A,$9A,$9A,$9A,$9A,$9A,$9A,$9A
	db $9A,$9A
	db $18,$9A
	db $0C,$98
	db $24,$9D
	db $18,$9A
	%SeqEnd()
DATA_34_song_01_sub_08:
	db $0C,$7D,$8E,$8E,$8E,$8E,$8E,$8E,$8E,$8E,$8E,$8E,$8E,$8E,$8E,$8E
	db $8E,$8E
	db $18,$8E
	db $0C,$8C
	db $24,$91
	db $18,$8E
	db $0C,$8C
	db $24,$91
	db $0C,$8E,$8C,$91,$93
	%SeqEnd()
DATA_34_song_01_sub_09:
	%SeqInstrument($18)
	db $18,$7D,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqInstrument($18)
	db $18,$98
	%SeqInstrument($11)
	db $01,$9A
	db $17,$9A
	%SeqEnd()
DATA_34_song_01_sub_0A:
	%SeqInstrument($1B)
	%SeqVolume($E6)
	%SeqPan($0E)
	db $0C,$7D,$AD,$AD,$AD,$AD,$AD,$AD,$AD,$AD,$AD,$AD,$AD,$AD,$AD,$AD
	db $AD,$AD
	db $18,$AD
	db $0C,$AB
	db $24,$B0
	db $18,$AD
	db $0C,$AB
	db $24,$B0
	db $0C,$AD,$AB,$B0,$B2
	%SeqEnd()
DATA_34_song_01_sub_0B:
	db $0C,$7D,$93,$93,$93,$93,$93,$93,$93,$93,$93,$93,$93,$93,$93,$93
	db $93,$93
	db $18,$93
	db $0C,$91
	db $24,$96
	db $18,$93
	db $0C,$91
	db $24,$96
	db $0C,$93,$91,$96,$98
	%SeqEnd()
DATA_34_song_01_sub_0C:
	%SeqInstrument($1B)
	%SeqVolume($E6)
	%SeqPan($0E)
	db $0C,$7D,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2,$B2
	db $B2,$B2
	db $18,$B2
	db $0C,$B0
	db $24,$B5
	db $18,$B2
	db $0C,$B0
	db $24,$B5
	db $0C,$B2,$B0,$B5,$B7
	%SeqEnd()
DATA_34_song_01_sub_0D:
	db $30,$C8
	db $0C,$BF,$BE,$BC,$BE,$BC,$B9,$B7,$B3,$B2,$B0,$AD
	db $08,$B0
	db $04,$AD
	%SeqEnd()
DATA_34_song_01_sub_0E:
	db $24,$7D,$95,$94
	db $18,$93
	db $0C,$C8
	db $24,$92
	db $18,$91,$90
	db $24,$95,$94
	db $18,$93
	db $0C,$C8
	db $24,$92
	db $18,$91,$90
	%SeqEnd()
DATA_34_song_01_sub_0F:
	%SeqPan($12)
	db $24,$7D,$A7
	%SeqPan($04)
	db $A8
	%SeqPan($12)
	db $18,$A7
	db $0C,$C8
	%SeqPan($04)
	db $24,$A8
	%SeqPan($12)
	db $18,$A7
	%SeqPan($04)
	db $A8
	%SeqPan($12)
	db $24,$A7
	%SeqPan($04)
	db $A8
	%SeqPan($12)
	db $18,$A7
	db $0C,$C8
	%SeqPan($04)
	db $24,$A8
	%SeqPan($12)
	db $18,$A7
	%SeqPan($04)
	db $A8
	%SeqEnd()
DATA_34_song_01_sub_10:
	%SeqInstrument($11)
	db $01,$7F,$9A
	db $0B,$9A
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $0B,$9A
	%SeqInstrument($18)
	db $0C,$98,$98
	%SeqInstrument($11)
	db $01,$9A
	db $0B,$9A
	db $01,$9A
	db $0B,$9A
	%SeqEnd()
DATA_34_song_01_sub_11:
	db $24,$7D,$A8,$A7
	db $18,$A6
	db $0C,$C8
	db $24,$A5
	db $18,$A4,$A3
	db $24,$A8,$A7
	db $18,$A6
	db $0C,$C8
	db $24,$A5
	db $18,$A4,$A3
	%SeqEnd()
DATA_34_song_01_sub_12:
	%SeqInstrument($19)
	%SeqVolume($C8)
	%SeqPan($0D)
	db $18,$79,$A6,$A6,$A6,$A6,$A6,$A6,$A6,$A6
	%SeqPan($12)
	db $24,$7D,$A7
	%SeqPan($04)
	db $A8
	%SeqPan($12)
	db $18,$A7
	db $0C,$C8
	%SeqPan($04)
	db $24,$A8
	%SeqPan($12)
	db $18,$A7
	%SeqPan($04)
	db $A8
	%SeqEnd()
DATA_34_song_01_sub_13:
	db $48,$C8
	db $0C,$B2,$AD
	db $60,$B4
	%SeqPitchSlide($06, $04, $B5)
	%SeqEnd()
DATA_34_song_01_sub_14:
	db $B0
	db $18,$B2,$B5,$B7
	db $0C,$7D,$B9
	db $0C,$2D,$C8
	db $54,$7D,$BC
	%SeqPitchSlide($18, $18, $C0)
	%SeqEnd()
DATA_34_song_01_sub_15:
	db $08,$AB,$A9,$A6
	%SeqPitchSlide($06, $04, $A5)
	db $24,$A1,$A0,$9F,$9E
	db $18,$9D
	%SeqEnd()
DATA_34_song_01_sub_16:
	db $24,$7D,$AF,$AE
	db $18,$AD
	db $0C,$C8
	db $24,$AC
	db $18,$3D,$AB
	db $18,$2D,$AA
	%SeqEnd()
DATA_34_song_0A:	; Bowser Clear
	dw DATA_34_song_0A_pattern_00
	%PhraseEnd()
DATA_34_song_0A_pattern_00:
	%Pattern(DATA_34_song_0A_pattern_00_voice_0, DATA_34_song_0A_pattern_00_voice_1, DATA_34_song_0A_pattern_00_voice_2, DATA_34_song_0A_pattern_00_voice_3, DATA_34_song_0A_pattern_00_voice_4, DATA_34_song_0A_pattern_00_voice_5, DATA_34_song_0A_pattern_00_voice_6, DATA_34_song_0A_pattern_00_voice_7)
DATA_34_song_0A_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($15)
	%SeqMasterVolume($FF)
	%SeqInstrument($0A)
	%SeqPan($0E)
	%SeqVolume($FA)
	%SeqVibrato($10, $17, $1E)
	db $0C,$C9
	db $06,$4F,$B2,$B2
	db $0C,$3F,$B2,$B5
	db $0C,$7F,$B5
	db $06,$B4,$B2
	db $18,$B4
	db $18,$6F,$B0
	db $12,$4C,$B3
	db $06,$3B,$B0
	db $18,$6C,$B2
	db $12,$3F,$B3
	db $06,$B5
	db $30,$7B,$B7
	%SeqMasterVolumeFade($50, $8C)
	db $60,$C8
	%SeqEnd()
DATA_34_song_0A_pattern_00_voice_1:
	%SeqInstrument($0A)
	%SeqPan($0C)
	%SeqVolume($FA)
	%SeqVibrato($12, $19, $14)
	db $0C,$C9
	db $06,$4F,$A2,$A2
	db $0C,$3F,$A2,$A6
	db $0C,$7F,$A6
	db $06,$A4,$A2
	db $18,$A4
	db $18,$6F,$9F
	db $12,$4C,$A4
	db $06,$3B,$A0
	db $18,$6C,$A2
	db $12,$3F,$A4
	db $06,$A6
	db $30,$7B,$A8
	db $60,$C8
DATA_34_song_0A_pattern_00_voice_2:
	%SeqInstrument($0A)
	%SeqPan($0A)
	%SeqVolume($FA)
	%SeqVibrato($10, $1C, $14)
	db $0C,$C9
	db $06,$4F,$A6,$A6
	db $0C,$3F,$A6,$A9
	db $0C,$7F,$A9
	db $06,$A8,$A6
	db $18,$A8
	db $18,$6F,$A4
	db $12,$4C,$A7
	db $06,$3B,$A4
	db $18,$6C,$A6
	db $12,$3F,$A7
	db $06,$A9
	db $30,$7B,$AB
	db $60,$C8
DATA_34_song_0A_pattern_00_voice_3:
	%SeqInstrument($11)
	%SeqPan($09)
	%SeqVolume($C8)
	db $04,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $04,$79,$A0
	db $04,$7A,$A0
	db $04,$7B,$A0
	db $04,$7C,$A0
	db $04,$7D,$A0
	db $0C,$7F,$A0,$A0
	db $06,$A0,$A0
	db $04,$A0
	db $04,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0,$A0,$A0
	db $04,$77,$A0
	db $04,$79,$A0
	db $04,$7A,$A0
	db $04,$7B,$A0,$A0,$A0
	db $09,$7F,$A0,$A0
	db $06,$A0
	db $04,$A0,$A0
	db $04,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $09,$7F,$A0,$A0
	db $06,$A0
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
	db $3A,$C9
DATA_34_song_0A_pattern_00_voice_4:
	%SeqInstrument($0A)
	%SeqPan($06)
	%SeqVolume($B4)
	%SeqVibrato($10, $18, $1E)
	db $60,$7F,$8C
	db $18,$C8
	db $48,$8A
	db $60,$8C
	db $30,$C8
DATA_34_song_0A_pattern_00_voice_5:
	%SeqInstrument($0A)
	%SeqPan($08)
	%SeqVolume($FA)
	%SeqVibrato($0E, $17, $19)
	db $0C,$C9
	db $06,$4F,$A9,$A9
	db $0C,$3F,$A9,$AE
	db $0C,$7F,$AE
	db $06,$AB,$AB
	db $18,$AB
	db $18,$6F,$A8
	db $12,$4C,$A0
	db $06,$3B,$A7
	db $18,$6C,$A9
	db $12,$3F,$AC
	db $06,$AE
	db $30,$7B,$B0
	db $60,$C8
DATA_34_song_0A_pattern_00_voice_6:
	%SeqInstrument($11)
	%SeqPan($09)
	%SeqVolume($C8)
	db $02,$C9
	db $04,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $04,$77,$A0
	db $04,$79,$A0
	db $04,$7A,$A0
	db $04,$7B,$A0
	db $04,$7C,$A0
	db $02,$7D,$A0
	db $0C,$7F,$A0,$A0
	db $06,$A0
	db $08,$A0
	db $04,$A0
	db $04,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0,$A0,$A0
	db $04,$77,$A0
	db $04,$79,$A0
	db $04,$7A,$A0
	db $04,$7B,$A0,$A0
	db $02,$A0
	db $09,$7F,$A0,$A0
	db $08,$A0
	db $04,$A0,$A0
	db $04,$7D,$A0
	db $04,$7B,$A0
	db $04,$79,$A0
	db $02,$77,$A0
	db $09,$7F,$A0,$A0
	db $08,$A0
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
	db $38,$C9
DATA_34_song_0A_pattern_00_voice_7:
	%SeqInstrument($19)
	%SeqPan($04)
	%SeqVolume($FA)
	db $48,$7F,$A1
	db $18,$C9
	db $18,$7A,$A1,$A1,$C9,$A1
	db $60,$7F,$A1
	db $30,$C9
	%SeqEnd()
DATA_34_song_09:	; Luigi's Rescue
	dw DATA_34_song_09_pattern_00
	dw DATA_34_song_09_pattern_01
	dw DATA_34_song_09_pattern_02
DATA_34_song_09_loop:
	dw DATA_34_song_09_pattern_03
	dw DATA_34_song_09_pattern_04
	dw DATA_34_song_09_pattern_03
	dw DATA_34_song_09_pattern_04
	%PhraseLoop($00FF, DATA_34_song_09_loop)
	%PhraseEnd()
DATA_34_song_09_pattern_03:
	%Pattern(DATA_34_song_09_pattern_03_voice_0, DATA_34_song_09_pattern_03_voice_1, DATA_34_song_09_pattern_03_voice_2, DATA_34_song_09_pattern_03_voice_3, DATA_34_song_09_pattern_03_voice_4, $0000, $0000, $0000)
DATA_34_song_09_pattern_04:
	%Pattern(DATA_34_song_09_pattern_04_voice_0, DATA_34_song_09_pattern_04_voice_1, DATA_34_song_09_pattern_04_voice_2, DATA_34_song_09_pattern_04_voice_3, DATA_34_song_09_pattern_04_voice_4, $0000, $0000, $0000)
DATA_34_song_09_pattern_01:
	%Pattern(DATA_34_song_09_pattern_01_voice_0, DATA_34_song_09_pattern_01_voice_1, DATA_34_song_09_pattern_01_voice_2, DATA_34_song_09_pattern_01_voice_3, $0000, $0000, $0000, DATA_34_song_09_pattern_01_voice_7)
DATA_34_song_09_pattern_02:
	%Pattern(DATA_34_song_09_pattern_02_voice_0, DATA_34_song_09_pattern_02_voice_1, DATA_34_song_09_pattern_02_voice_2, DATA_34_song_09_pattern_02_voice_3, DATA_34_song_09_pattern_02_voice_4, $0000, $0000, $0000)
DATA_34_song_09_pattern_00:
	%Pattern(DATA_34_song_09_pattern_00_voice_0, DATA_34_song_09_pattern_00_voice_1, DATA_34_song_09_pattern_00_voice_2, DATA_34_song_09_pattern_00_voice_3, $0000, $0000, $0000, $0000)
DATA_34_song_09_pattern_03_voice_0:
	%SeqCall(DATA_34_song_09_sub_00, $01)
	db $B5,$B2,$B5,$B2
	db $5E,$C9
	db $01,$C9
	%SeqEnd()
DATA_34_song_09_pattern_03_voice_1:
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
DATA_34_song_09_pattern_03_voice_2:
	db $19,$C9
	db $18,$5D,$BB,$BB,$C9,$C9
	db $18,$5D,$B7
	db $30,$B7
	db $0C,$C9
	db $18,$6D,$B4,$B4,$B4
	db $0C,$B0
	db $60,$B0
DATA_34_song_09_pattern_03_voice_3:
	%SeqCall(DATA_34_song_09_sub_01, $01)
	db $0C,$5D,$C8
	db $0C,$7D,$A9
	db $18,$AD
	db $0C,$5D,$C8
	db $0C,$7D,$A9
	db $18,$AF,$A4,$A8
	db $30,$A4
	db $01,$C9
DATA_34_song_09_pattern_03_voice_4:
	%SeqCall(DATA_34_song_09_sub_02, $01)
	db $01,$C9
DATA_34_song_09_pattern_04_voice_0:
	%SeqTempo($15)
	%SeqMasterVolume($C8)
	%SeqInstrument($0E)
	%SeqVolume($C8)
	%SeqVibratoOff()
	%SeqCall(DATA_34_song_09_sub_00, $01)
	%SeqCall(DATA_34_song_09_sub_03, $01)
	%SeqEnd()
DATA_34_song_09_pattern_04_voice_1:
	%SeqCall(DATA_34_song_09_sub_04, $01)
DATA_34_song_09_pattern_04_voice_2:
	%SeqCall(DATA_34_song_09_sub_05, $01)
DATA_34_song_09_pattern_04_voice_3:
	%SeqCall(DATA_34_song_09_sub_06, $01)
DATA_34_song_09_pattern_04_voice_4:
	%SeqInstrument($0E)
	%SeqVolume($C8)
	%SeqVibratoOff()
	%SeqCall(DATA_34_song_09_sub_02, $01)
DATA_34_song_09_pattern_01_voice_0:
	%SeqMasterVolume($B4)
	%SeqTempo($17)
	%SeqInstrument($0A)
	%SeqVolume($C8)
	%SeqPan($06)
	%SeqVibratoOff()
	db $3C,$7D,$93
	db $0C,$3D,$9F,$9F,$9F
	%SeqMasterVolumeFade($28, $C8)
	db $3C,$7D,$93
	db $0C,$3D,$9F,$9F,$9F
	%SeqMasterVolumeFade($28, $F0)
	%SeqTempoFade($B4, $0B)
	db $3C,$7D,$93
	db $0C,$3D,$9F,$9F,$9F
	%SeqMasterVolumeFade($28, $FF)
	db $30,$7D,$93,$9F
	db $18,$C8
	%SeqMasterVolumeFade($28, $78)
	db $48,$C8
	%SeqEnd()
DATA_34_song_09_pattern_01_voice_1:
	%SeqInstrument($0A)
	%SeqVolume($DC)
	%SeqVibrato($12, $1C, $1E)
	db $0C,$C9
	db $0C,$4D,$A6,$A6,$A8,$A8
	db $24,$A9
	%SeqCall(DATA_34_song_09_sub_07, $01)
	db $60,$C8
DATA_34_song_09_pattern_01_voice_2:
	%SeqInstrument($0A)
	%SeqVolume($DC)
	%SeqVibrato($12, $1C, $1E)
	%SeqPan($0C)
	db $0C,$C9
	db $0C,$4D,$A3,$A3,$A4,$A4
	db $24,$A6
	db $0C,$C9,$A6,$A6,$A8,$A8
	db $24,$A9
	db $0C,$C9,$A9,$A9,$AB,$AB,$AD,$AD,$AF,$AF,$B0,$B0,$B2
	db $30,$7D,$B2
	db $60,$C8
DATA_34_song_09_pattern_01_voice_3:
	%SeqInstrument($0A)
	%SeqVolume($C8)
	%SeqVibrato($12, $1C, $1E)
	%SeqPan($08)
	db $0C,$C9
	db $0C,$4D,$A1,$A1,$A3,$A3
	db $24,$A4
	db $0C,$C9,$A4,$A4,$A6,$A6
	db $24,$A8
	db $0C,$C9,$A8,$A8,$A9,$A9,$AB,$AB,$AD,$AD,$AF,$AF,$B0
	db $30,$7D,$AF
	db $60,$C8
DATA_34_song_09_pattern_01_voice_7:
	%SeqInstrument($0A)
	%SeqVolume($8C)
	%SeqVibrato($12, $1C, $1E)
	%SeqPan($04)
	db $12,$C9
	db $0C,$4D,$A6,$A6,$A8,$A8
	db $24,$A9
	%SeqCall(DATA_34_song_09_sub_07, $01)
	db $5A,$C8
DATA_34_song_09_pattern_02_voice_0:
	%SeqTempo($0E)
	%SeqTempoFade($50, $15)
	%SeqMasterVolume($C8)
	%SeqInstrument($0E)
	%SeqVolume($C8)
	%SeqVibratoOff()
	%SeqCall(DATA_34_song_09_sub_00, $01)
	%SeqCall(DATA_34_song_09_sub_03, $01)
	%SeqEnd()
DATA_34_song_09_pattern_02_voice_1:
	%SeqCall(DATA_34_song_09_sub_04, $01)
DATA_34_song_09_pattern_02_voice_2:
	%SeqCall(DATA_34_song_09_sub_05, $01)
DATA_34_song_09_pattern_02_voice_3:
	%SeqCall(DATA_34_song_09_sub_06, $01)
DATA_34_song_09_pattern_02_voice_4:
	%SeqInstrument($0E)
	%SeqVolume($C8)
	%SeqVibratoOff()
	%SeqCall(DATA_34_song_09_sub_02, $01)
DATA_34_song_09_pattern_00_voice_0:
	%SeqDrumBase($1C)
	%SeqEchoOff()
	%SeqTempo($19)
	%SeqMasterVolume($C8)
	%SeqInstrument($12)
	%SeqVolume($DC)
	%SeqPan($04)
	%SeqPanFade($30, $10)
	%SeqVibrato($00, $01, $5A)
	db $30,$7D,$A6
	%SeqPitchSlide($18, $18, $9F)
	%SeqPanFade($30, $04)
	db $C8
	%SeqPitchSlide($00, $30, $A6)
	db $60,$C8
	%SeqPitchSlide($00, $50, $B2)
	%SeqVolumeFade($C8, $1E)
	%SeqPanFade($B4, $0A)
	db $C8,$C8
	db $18,$C8
	%SeqEnd()
DATA_34_song_09_pattern_00_voice_1:
	%SeqInstrument($12)
	%SeqVolume($DC)
	%SeqPan($04)
	%SeqPanFade($30, $10)
	%SeqVibrato($00, $12, $5A)
	%SeqCall(DATA_34_song_09_sub_08, $01)
	db $18,$C8
DATA_34_song_09_pattern_00_voice_2:
	%SeqInstrument($01)
	%SeqVolume($F0)
	%SeqPan($04)
	db $3C,$C9
	db $05,$7D,$AB,$AB,$A9,$B0
	db $08,$A6,$9F
	%SeqPan($0A)
	%SeqVolume($78)
	db $3C,$C9
	db $05,$AD,$AD,$AB,$B2
	db $08,$A8,$A1
	db $05,$AD,$AD,$AB,$B2
	db $08,$A8,$A1
	db $3C,$C9
	%SeqPan($0A)
	%SeqVolume($64)
	db $05,$AE,$AE,$AC,$B3
	db $08,$A9,$A2
	db $05,$AE,$AE,$AC,$B3
	db $08,$A9,$A2
	db $18,$C9,$C9
DATA_34_song_09_pattern_00_voice_3:
	%SeqInstrument($00)
	%SeqVolume($78)
	%SeqPan($04)
	%SeqPanFade($30, $10)
	%SeqVibrato($00, $12, $5A)
	%SeqCall(DATA_34_song_09_sub_08, $01)
	db $18,$C8
	%SeqEnd()
DATA_34_song_09_sub_00:
	db $02,$C9
	db $24,$5D,$BC
	db $18,$BC
	db $0C,$C9
	db $18,$7D,$B7
	db $24,$5D,$B9,$B9
	db $18,$6D,$B0
	%SeqEnd()
DATA_34_song_09_sub_01:
	db $18,$C9
	db $30,$7D,$AB
	db $18,$AB
	db $0C,$5D,$C8
	db $18,$7D,$A4
	db $24,$AD
	db $18,$AB
	%SeqEnd()
DATA_34_song_09_sub_02:
	db $18,$4D,$B4,$B4
	db $30,$C9
	db $18,$B5,$B5
	db $30,$C9
	db $18,$B0,$B0
	db $30,$C9
	db $60,$C9
	%SeqEnd()
DATA_34_song_09_sub_03:
	db $24,$B5,$B5
	db $18,$B0,$B2
	db $18,$7D,$AF,$AB
	db $16,$A8
	%SeqEnd()
DATA_34_song_09_sub_04:
	%SeqInstrument($0E)
	%SeqVolume($BE)
	%SeqPan($0C)
	%SeqVibratoOff()
	db $0C,$7D,$A4
	db $30,$A4
	db $24,$A8
	db $18,$A9
	db $24,$A9
	db $18,$A8
	db $0C,$C9
	db $30,$A6,$A8
	db $0C,$C9
	db $30,$A1
	db $18,$AD
	db $0C,$A9
	%SeqEnd()
DATA_34_song_09_sub_05:
	%SeqInstrument($0E)
	%SeqVolume($C8)
	%SeqVibratoOff()
	db $1A,$C9
	db $18,$5D,$BB,$BB,$C9,$C9
	db $18,$5D,$B7
	db $30,$B7
	db $18,$C9
	db $18,$6D,$B4
	db $30,$B4
	db $0C,$C9
	db $18,$B0
	db $18,$7D,$AD,$A9
	db $0A,$A6
	%SeqEnd()
DATA_34_song_09_sub_06:
	%SeqInstrument($0E)
	%SeqVolume($BE)
	%SeqPan($08)
	%SeqVibratoOff()
	db $18,$C9
	db $30,$7D,$AB
	db $18,$AB
	db $0C,$5D,$C8
	db $18,$7D,$A4
	db $24,$AD
	db $18,$AB
	db $0C,$5D,$C8
	db $0C,$7D,$A9
	db $18,$AD
	db $0C,$5D,$C8
	db $0C,$7D,$AB
	db $18,$AD,$AA,$A6,$AF,$AB
	%SeqEnd()
DATA_34_song_09_sub_07:
	db $0C,$C9,$A9,$A9,$AB,$AB
	db $24,$AD
	db $0C,$C9,$AD,$AD,$AF,$AF,$B0,$B0,$B2,$B2,$B4,$B4,$B5
	db $30,$7D,$B7
	%SeqEnd()
DATA_34_song_09_sub_08:
	db $30,$7D,$B7
	%SeqPitchSlide($18, $18, $B0)
	%SeqPanFade($30, $04)
	db $C8
	%SeqPitchSlide($00, $30, $B7)
	%SeqPanFade($32, $06)
	db $60,$C8
	%SeqPitchSlide($00, $50, $C3)
	%SeqPanFade($32, $0A)
	%SeqVolumeFade($C8, $1E)
	db $C8
	%SeqPanFade($32, $0C)
	db $C8
	%SeqEnd()
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($01-1))
	dw DATA_34_song_01
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers+2*($09-1))
	dw DATA_34_song_09
	dw DATA_34_song_0A
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)
