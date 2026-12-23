
; The cartridge assembles its page-0 operands written $00xx absolute; custom-audio assembles them direct page,
; a byte and a cycle shorter each (MOV!Page0).
if !Define_YI_Feature_CustomAudio == !TRUE
	!Page0 = ".b"
else
	!Page0 = ""
endif

; The cartridge's stream is the engine and the title's data in one: a reset and game over send both. Under
; custom-audio the title's chunks (its instrument table here, and its song, pointers, directory and samples
; at the end) are a second stream after the engine's end, the title's own block in row 0, which a project's
; Title set takes the place of (Banks/Bank50.asm, docs/yi/audio-songs.md "The Title template").

; The title song's N-SPC instrument table: 6-byte records (SRCN, ADSR1, ADSR2, GAIN, pitch multiplier
; hi, lo), indexed by the $E0 opcode's instrument. Every music block uploads its own table here.
macro TitleInstrumentTable()
%SPCDataBlockStart(!ARAM_SPC_TblInstruments)
DATA_title_screen_instrument_table:
	db $00,$FF,$E0,$B8,$06,$1C,$01,$FF,$E0,$B8,$02,$1E,$02,$FF,$E0,$B8
	db $03,$C5,$03,$FF,$F6,$B8,$03,$FF,$04,$FF,$E0,$B8,$08,$02,$05,$FF
	db $E0,$B8,$04,$7E,$06,$FF,$EC,$B8,$0A,$02,$07,$FF,$E0,$B8,$07,$A8
	db $08,$FF,$E0,$B8,$07,$A8,$09,$FF,$EF,$B8,$03,$C0,$0A,$FF,$E0,$B8
	db $01,$AB
%SPCDataBlockEnd()
endmacro

if !Define_YI_Feature_CustomAudio == !FALSE
	%TitleInstrumentTable()
endif

; Where the rows a song may index end: a block's table and a custom song's rows stop short of it.
base !ARAM_SPC_TblInstrumentsEnd
DATA_instrument_table_end:
base off

; Note parameters a sequence's quantization/velocity byte indexes: $3FE8 holds 8 gate lengths (high
; nibble), $3FF0 16 velocities (low nibble). Every music block uploads the same 24 bytes again.
%SPCDataBlockStart(!ARAM_SPC_TblNoteGateVelocity)
DATA_note_gate_and_velocity_table:
	db $33,$66,$7F,$99,$B2,$CC,$E5,$FC,$19,$33,$4C,$66,$72,$7F,$8C,$99
	db $A5,$B2,$BF,$CC,$D8,$E5,$F2,$FC
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_EngineCode)
CODE_spc_engine_boot:
	CLRP
	MOV X, #$CF
	MOV SP, X
	MOV A, #$00
	MOV X, A
CODE_spc_clear_zero_page_loop:
	MOV (X+), A
if !Define_YI_Feature_CustomAudio == !TRUE
	CMP X, #$F0						; custom-audio's voice flags too
else
	CMP X, #$E0
endif
	BNE CODE_spc_clear_zero_page_loop
	MOV X, #$00
CODE_spc_clear_shadow_table_0200_loop:
	MOV $0200+x, A
	INC X
	BNE CODE_spc_clear_shadow_table_0200_loop
CODE_spc_clear_shadow_table_0300_loop:
	MOV $0300+x, A
	INC X
	BNE CODE_spc_clear_shadow_table_0300_loop
if !Define_YI_Feature_CustomAudio == !TRUE
	MOV !ARAM_SPC_CustomEchoEndPage, #!ARAM_SPC_StockEchoEnd
	MOV !ARAM_SPC_CustomKeyOffTick, #$02
endif
	INC A
	CALL CODE_music_dsp_echo_commit
	SET5 $48
	MOV A, #$60
	MOV Y, #$0C
	CALL CODE_spc_dsp_write
	MOV Y, #$1C
	CALL CODE_spc_dsp_write
	MOV A, #DATA_title_screen_sample_directory>>8
	MOV Y, #$5D
	CALL CODE_spc_dsp_write
	MOV A, #$F0
	MOV!Page0 $00F1, A
	MOV A, #$10
	MOV!Page0 $00FA, A
	MOV $53, A
	MOV A, #$01
	MOV!Page0 $00F1, A
CODE_spc_main_loop_top:
	MOV Y, #$0A
CODE_spc_flush_dsp_shadows:
	CMP Y, #$05
	BEQ CODE_0451
	BCS CODE_spc_flush_dsp_shadow_slot
	CMP $4C, $4D
	BNE CODE_spc_post_flush_reset
CODE_0451:
	BBS7 $4C, CODE_spc_post_flush_reset
CODE_spc_flush_dsp_shadow_slot:
	MOV A, DATA_spc_dsp_shadow_indices+y
	MOV!Page0 $00F2, A
	MOV A, DATA_spc_dsp_shadow_src_addrs+y
	MOV X, A
	MOV A, (X)
	MOV!Page0 $00F3, A
CODE_spc_post_flush_reset:
	DBNZ Y, CODE_spc_flush_dsp_shadows
	MOV $45, Y
	MOV $46, Y
	MOV A, $18
	EOR A, $19
	LSR A
	LSR A
	NOTC
	ROR $18
	ROR $19
CODE_spc_wait_timer0_tick:
	MOV!Page0 Y, $00FD
	BEQ CODE_spc_wait_timer0_tick
	PUSH Y
	MOV A, #$38
	MUL YA
	CLRC
	ADC A, $43
	MOV $43, A
	BCC CODE_spc_tempo_accumulator
	CALL CODE_music_command_dispatch
	MOV X, #$01
	CALL CODE_spc_port_read_stable
if !Define_YI_Feature_CustomAudio == !FALSE
	MOV X, #$02                                ; port 2 lands in $02, which nothing reads, and the
	CALL CODE_spc_port_read_stable             ; 65816 never reads the port's echo
endif
	CALL CODE_sfx_decode_dispatch
	CALL CODE_sfx_mailbox_poll
	CMP $4C, $4D
	BEQ CODE_spc_tempo_accumulator
	INC $03C7
	MOV A, $03C7
	LSR A
	BCS CODE_spc_tempo_accumulator
	INC $4C
CODE_spc_tempo_accumulator:
	MOV A, $53
	POP Y
	MUL YA
	CLRC
	ADC A, $51
	MOV $51, A
	BCC CODE_spc_channel_dispatch_loop
	MOV A, $03F8
	BNE CODE_04BE
	CALL CODE_music_tick_entry
	MOV X, #$00
	CALL CODE_spc_port_read_edge
CODE_04BE:
	JMP CODE_spc_main_loop_top

CODE_spc_channel_dispatch_loop:
	MOV A, $04
	BEQ CODE_04D7
	MOV X, #$00
	MOV $47, #$01
CODE_spc_channel_step:
	MOV A, $31+x
	BEQ CODE_04D1
	CALL CODE_voice_subtick_update
CODE_04D1:
	INC X
	INC X
	ASL $47
	BNE CODE_spc_channel_step
CODE_04D7:
	JMP CODE_spc_main_loop_top

;---------------------------------------------------------------------------

CODE_spc_port_read_stable:
	MOV A, $04+x
	MOV!Page0 $00F4+x, A
CODE_spc_port_read_retry:
	MOV!Page0 A, $00F4+x
	CMP!Page0 A, $00F4+x
	BNE CODE_spc_port_read_retry
	MOV Y, A
	MOV $00+x, Y
CODE_04EA:
	RET

;---------------------------------------------------------------------------

CODE_spc_port_read_edge:
	MOV A, $04+x
	MOV!Page0 $00F4+x, A
CODE_04F0:
	MOV!Page0 A, $00F4+x
	CMP!Page0 A, $00F4+x
	BNE CODE_04F0
	MOV Y, A
	MOV A, $08+x
	MOV $08+x, Y
	CBNE $08+x, CODE_spc_port_read_commit
	MOV Y, #$00
CODE_spc_port_read_commit:
	MOV $00+x, Y
	RET

;---------------------------------------------------------------------------

CODE_spc_channel_note_decode:
	CMP Y, #$CA
	BCC CODE_050E
	CALL CODE_voice_set_instrument
	MOV Y, #$A4
CODE_050E:
	CMP Y, #$C8
	BCS CODE_04EA
	MOV A, $1A
	AND A, $47
	BNE CODE_04EA
	MOV A, Y
	AND A, #$7F
	CLRC
	ADC A, $50
	CLRC
	ADC A, $02F0+x
	MOV $0361+x, A
	MOV A, $0381+x
	MOV $0360+x, A
	MOV A, $02B1+x
	LSR A
	MOV A, #$00
	ROR A
	MOV $02A0+x, A
	MOV A, #$00
	MOV $B0+x, A
	MOV $0100+x, A
	MOV $02D0+x, A
	MOV $C0+x, A
	OR $5E, $47
	OR $45, $47
	MOV A, $0280+x
	MOV $A0+x, A
	BEQ CODE_056C
	MOV A, $0281+x
	MOV $A1+x, A
	MOV A, $0290+x
	BNE CODE_0562
	MOV A, $0361+x
	SETC
	SBC A, $0291+x
	MOV $0361+x, A
CODE_0562:
	MOV A, $0291+x
	CLRC
	ADC A, $0361+x
	CALL CODE_voice_portamento_kon_step
CODE_056C:
	CALL CODE_voice_pitch_load_working
CODE_spc_pitch_table_interpolate:
	MOV Y, #$00
	MOV A, $11
	SETC
	SBC A, #$34
	BCS CODE_0581
	MOV A, $11
	SETC
	SBC A, #$13
	BCS CODE_0585
	DEC Y
	ASL A
CODE_0581:
	ADDW YA, $10
	MOVW $10, YA
CODE_0585:
	PUSH X
	MOV A, $11
	ASL A
	MOV Y, #$00
	MOV X, #$18
	DIV YA, X
	MOV X, A
	MOV A, DATA_spc_pitch_table_row_bases+$01+y
	MOV $15, A
	MOV A, DATA_spc_pitch_table_row_bases+y
	MOV $14, A
	MOV A, DATA_spc_pitch_table_row_bases+$03+y
	PUSH A
	MOV A, DATA_spc_pitch_table_row_bases+$02+y
	POP Y
	SUBW YA, $14
	MOV Y, $10
	MUL YA
	MOV A, Y
	MOV Y, #$00
	ADDW YA, $14
	MOV $15, Y
	ASL A
	ROL $15
	MOV $14, A
	BRA CODE_05B8

CODE_05B4:
	LSR $15
	ROR A
	INC X
CODE_05B8:
	CMP X, #$06
	BNE CODE_05B4
	MOV $14, A
	POP X
	MOV A, $0220+x
	MOV Y, $15
	MUL YA
	MOVW $16, YA
	MOV A, $0220+x
	MOV Y, $14
	MUL YA
	PUSH Y
	MOV A, $0221+x
	MOV Y, $14
	MUL YA
	ADDW YA, $16
	MOVW $16, YA
	MOV A, $0221+x
	MOV Y, $15
	MUL YA
	MOV Y, A
	POP A
	ADDW YA, $16
	MOVW $16, YA
	MOV A, X
	XCN A
	LSR A
	OR A, #$02
	MOV Y, A
	MOV A, $16
	CALL CODE_spc_dsp_write_if_unlocked
	INC Y
	MOV A, $17
CODE_spc_dsp_write_if_unlocked:
	PUSH A
	MOV A, $47
	AND A, $1A
	POP A
	BNE CODE_0600
CODE_spc_dsp_write:
	MOV!Page0 $00F2, Y
	MOV!Page0 $00F3, A
CODE_0600:
	RET

;---------------------------------------------------------------------------

CODE_music_engine_reset:
	MOV A, #$00
	MOV Y, #$2C
	CALL CODE_spc_dsp_write
	MOV Y, #$3C
	CALL CODE_spc_dsp_write
	MOV A, #$FF
	MOV Y, #$5C
	CALL CODE_spc_dsp_write
if !Define_YI_Feature_CustomAudio == !TRUE
	SET5 $48						; echo writes off, so a buffer over what the upload
	MOV A, $48						; writes leaves it alone; the next song with echo
	MOV Y, #$6C						; turns them on again
	CALL CODE_spc_dsp_write
endif
	CALL CODE_ipl_upload_handshake
	MOV A, #$00
	MOV $03CA, A
	MOV $04, A
	MOV!Page0 $0005, A
	MOV!Page0 $0006, A
	MOV!Page0 $0007, A
	MOV $1A, A
	MOV Y, #$10
CODE_062B:
	MOV $039F+y, A
	DBNZ Y, CODE_062B
	RET

CODE_music_fade_to_silence:
	CMP $04, #$11
	BEQ CODE_0649
	MOV X, #$40
	MOV $5A, X
	MOV $03CA, X
	MOV A, #$00
	MOV $5B, A
	SETC
	SBC A, $59
	CALL CODE_signed_divide_step
	MOVW $5C, YA
CODE_0649:
	JMP CODE_music_tick_song_gate

CODE_music_pause_snap_volume:
	MOV A, $03F1
	BNE CODE_066F
	MOV A, $59
	MOV $03F1, A
	MOV A, #$70
	MOV $59, A
	JMP CODE_music_tick_song_gate

CODE_music_resume_restore_volume:
	MOV A, $03F1
	BEQ CODE_066F
	MOV A, $03F1
	MOV $59, A
	MOV A, #$00
	MOV $03F1, A
	JMP CODE_music_tick_song_gate

CODE_066F:
	RET

CODE_music_global_opcode_dispatch:
	CMP A, #$FF
	BEQ CODE_music_engine_reset
	CMP A, #$F1
	BEQ CODE_music_fade_to_silence
	CMP A, #$F2
	BEQ CODE_music_pause_snap_volume
	CMP A, #$F3
	BEQ CODE_music_resume_restore_volume
	CMP A, #$F4
	BEQ CODE_music_tempo_fade_slow
	CMP A, #$F5
	BEQ CODE_music_tempo_fade_fast
	CMP A, #$F6
	BEQ CODE_music_tempo_restore
	CMP A, #$F0
	BEQ CODE_music_stop_and_unmute
	CMP A, #$14
	BCC CODE_music_load_song
	RET

; Port-0 commands $F4 and $F5 fade the tempo ($53) to $16 or $44; $F6 restores the tempo
; the song's last $E7 set ($03CF).
CODE_music_tempo_restore:
	MOV A, $03CF
	MOV $53, A
	MOV $54, #$00
	JMP CODE_music_tick_song_gate

CODE_music_tempo_fade_fast:
	MOV $54, #$EF
	MOV A, #$44
	BNE CODE_06AC
CODE_music_tempo_fade_slow:
	MOV $54, #$8F
	MOV A, #$16
CODE_06AC:
	MOV $55, A
	SETC
	SBC A, $53
	MOV X, $54
	CALL CODE_signed_divide_step
	MOVW $56, YA
	JMP CODE_music_tick_song_gate

;---------------------------------------------------------------------------

CODE_music_pause_countdown:
	DEC $03CA
	BEQ CODE_music_stop_and_unmute
	JMP CODE_music_tick_after_pause

CODE_music_stop_and_unmute:
	MOV A, $1A
	EOR A, #$FF
	TSET $0046, A
	MOV $04, #$00
	MOV $47, #$00
	MOV $59, #$C0
	MOV $53, #$20
	RET

;---------------------------------------------------------------------------

CODE_seq_global_read_word:
	MOV Y, #$00
	MOV A, ($40)+y
	INCW $40
	PUSH A
	MOV A, ($40)+y
	INCW $40
	MOV Y, A
	POP A
	RET

;---------------------------------------------------------------------------

CODE_music_load_song:
	CLRC
	MOV X, #$00
	MOV $03CA, X
	MOV $03F1, X
	MOV $04, A
	ASL A
	MOV X, A
	MOV A, DATA_title_screen_song_pointers-$01+x
	MOV Y, A
	BNE CODE_06FB
	MOV $04, A
	RET

CODE_06FB:
	MOV A, DATA_title_screen_song_pointers-$02+x
	MOVW $40, YA
	MOV $0C, #$02
	MOV A, $1A
	EOR A, #$FF
	TSET $0046, A
	RET

;---------------------------------------------------------------------------

CODE_music_song_start_voice_reset:
	MOV X, #$0E
	MOV $47, #$80
CODE_music_song_start_voice_loop:
	MOV A, $47
	AND A, $1A
	AND A, #$C0
	BNE CODE_073B
	MOV A, #$FF
	MOV $0301+x, A
	MOV A, #$0A
	CALL CODE_voice_pan_set
	MOV $0211+x, A
	MOV $0381+x, A
	MOV $02F0+x, A
	MOV $0280+x, A
	MOV $03E1+x, A
	MOV $03E0+x, A
	MOV $03D0+x, A
	MOV $B1+x, A
	MOV $C1+x, A
CODE_073B:
	DEC X
	DEC X
	LSR $47
	BNE CODE_music_song_start_voice_loop
	MOV $5A, A
	MOV $68, A
	MOV $54, A
	MOV $50, A
	MOV $42, A
	MOV $5F, A
if !Define_YI_Feature_CustomAudio == !TRUE
CODE_custom_song_start_echo_end:					; yi_tools.audio reads the page from its operand
	MOV !ARAM_SPC_CustomEchoEndPage, #!ARAM_SPC_StockEchoEnd	; the stock songs' echo buffer,
	MOV !ARAM_SPC_CustomKeyOffTick, #$02			; light staccato off, and every voice's legato
	MOV X, #$0F						; and amplify cleared (A = 0): its envelope
CODE_custom_song_start_clear:					; stands in only once $FE sets bit 7 again
	MOV !ARAM_SPC_ChCustomFlags+x, A
	DEC X
	BPL CODE_custom_song_start_clear
endif
	MOV $59, #$C0
	MOV $53, #$20
CODE_0753:
	RET

;---------------------------------------------------------------------------

CODE_music_tick_entry:
	MOV A, $00
	BEQ CODE_music_tick_song_gate
	JMP CODE_music_global_opcode_dispatch

CODE_music_tick_song_gate:
	MOV A, $04
	BEQ CODE_0753
	MOV A, $03CA
	BEQ CODE_music_tick_after_pause
	JMP CODE_music_pause_countdown

CODE_music_tick_after_pause:
	MOV A, $0C
	BEQ CODE_music_voice_walk_init
	DBNZ $0C, CODE_music_song_start_voice_reset
CODE_music_voice_block_load:
	CALL CODE_seq_global_read_word
	BNE CODE_music_voice_header_apply
	MOV Y, A
	BNE CODE_music_global_loop_dbnz
	JMP CODE_music_stop_and_unmute

CODE_music_global_loop_dbnz:
	DEC $42
	BPL CODE_077F
	MOV $42, A
CODE_077F:
	CALL CODE_seq_global_read_word
	MOV X, $42
	BEQ CODE_music_voice_block_load
	MOVW $40, YA
	BRA CODE_music_voice_block_load

CODE_music_voice_header_apply:
	MOVW $16, YA
	MOV Y, #$0F
CODE_078E:
	MOV A, ($16)+y
	MOV $0030+y, A
	DEC Y
	BPL CODE_078E
	MOV X, #$00
	MOV $47, #$01
CODE_music_voice_header_per_voice:
	MOV A, $31+x
	BEQ CODE_07A9
	MOV A, $0211+x
	BNE CODE_07A9
	MOV A, #$00
	CALL CODE_voice_set_instrument
CODE_07A9:
	MOV A, #$00
	MOV $80+x, A
if !Define_YI_Feature_CustomAudio == !TRUE
	MOV !ARAM_SPC_ChOuterCallCount+x, A			; no subroutine, nested or not, and no
	MOV !ARAM_SPC_ChCustomLegatoHeld+x, A			; legato mark left by another song
endif
	PUSH A
	MOV A, $47
	AND A, $1A
	AND A, #$C0
	POP A
	BNE CODE_07BB
	MOV $91+x, A
	MOV $90+x, A
CODE_07BB:
	INC A
	MOV $70+x, A
	INC X
	INC X
	ASL $47
	BNE CODE_music_voice_header_per_voice
CODE_music_voice_walk_init:
	MOV X, #$00
	MOV $5E, X
	MOV $47, #$01
CODE_music_voice_tick:
	MOV $44, X
	MOV A, $31+x
	BEQ CODE_083F
	DEC $70+x
	BNE CODE_music_voice_active_update
CODE_music_voice_fetch_next_event:
	CALL CODE_seq_voice_fetch_byte
	BNE CODE_music_voice_note_decode
	MOV A, $80+x
	BEQ CODE_music_voice_block_load
	CALL CODE_seq_voice_subroutine_enter
	DEC $80+x
	BNE CODE_music_voice_fetch_next_event
	MOV A, $0230+x
	MOV $30+x, A
	MOV A, $0231+x
	MOV $31+x, A
if !Define_YI_Feature_CustomAudio == !TRUE
	MOV A, !ARAM_SPC_ChOuterCallCount+x
	BNE CODE_custom_outer_subroutine			; back in an outer subroutine
endif
	BRA CODE_music_voice_fetch_next_event

CODE_music_voice_note_decode:
	BMI CODE_music_voice_note_vs_opcode
	MOV $0200+x, A
	CALL CODE_seq_voice_fetch_byte
	BMI CODE_music_voice_note_vs_opcode
	PUSH A
	XCN A
	AND A, #$07
	MOV Y, A
	MOV A, DATA_note_gate_and_velocity_table+y
	MOV $0201+x, A
	POP A
	AND A, #$0F
	MOV Y, A
	MOV A, DATA_note_gate_and_velocity_table+$08+y
	MOV $0210+x, A
	CALL CODE_seq_voice_fetch_byte
CODE_music_voice_note_vs_opcode:
	CMP A, #$E0
	BCC CODE_music_voice_note_dispatch
	CALL CODE_seq_voice_opcode_dispatch
	BRA CODE_music_voice_fetch_next_event

CODE_music_voice_note_dispatch:
	PUSH A
	MOV A, $47
	AND A, $1A
	POP A
	BNE CODE_music_voice_note_kon
	CALL CODE_spc_channel_note_decode
if !Define_YI_Feature_CustomAudio == !TRUE
	MOV A, !ARAM_SPC_ChCustomLegatoHeld+x			; no key-on for a note legato holds over
	TCLR $0045, A
endif
CODE_music_voice_note_kon:
if !Define_YI_Feature_CustomAudio == !TRUE
	MOV A, #$00						; every note, rest and tie spends the mark
	MOV !ARAM_SPC_ChCustomLegatoHeld+x, A
endif
	MOV A, $0200+x
	MOV $70+x, A
	MOV Y, A
	MOV A, $0201+x
	MUL YA
	MOV A, Y
	BNE CODE_0835
	INC A
CODE_0835:
	MOV $71+x, A
	BRA CODE_083C

CODE_music_voice_active_update:
	CALL CODE_voice_sustain_release
CODE_083C:
	CALL CODE_voice_tie_or_portamento_apply
CODE_083F:
	INC X
	INC X
	ASL $47
	BEQ CODE_music_tempo_fade_tick
	JMP CODE_music_voice_tick

if !Define_YI_Feature_CustomAudio == !TRUE
; An inner subroutine played out inside an outer one (A = the outer one's count): the outer one's state back
; where the engine keeps the current subroutine's.
CODE_custom_outer_subroutine:
	MOV $80+x, A
	MOV A, #$00
	MOV !ARAM_SPC_ChOuterCallCount+x, A
	MOV A, !ARAM_SPC_ChOuterCallStartLo+x
	MOV $0240+x, A
	MOV A, !ARAM_SPC_ChOuterCallStartHi+x
	MOV $0241+x, A
	MOV A, !ARAM_SPC_ChOuterCallReturnLo+x
	MOV $0230+x, A
	MOV A, !ARAM_SPC_ChOuterCallReturnHi+x
	MOV $0231+x, A
	JMP CODE_music_voice_fetch_next_event
endif

CODE_music_tempo_fade_tick:
	MOV A, $54
	BEQ CODE_music_echo_vol_slide_tick
	MOVW YA, $56
	ADDW YA, $52
	DBNZ $54, CODE_0855
	MOVW YA, $54
CODE_0855:
	MOVW $52, YA
CODE_music_echo_vol_slide_tick:
	MOV A, $68
	BEQ CODE_music_master_volume_fade_tick
	MOVW YA, $64
	ADDW YA, $60
	MOVW $60, YA
	MOVW YA, $66
	ADDW YA, $62
	DBNZ $68, CODE_086E
	MOVW YA, $68
	MOVW $60, YA
	MOV Y, $6A
CODE_086E:
	MOVW $62, YA
CODE_music_master_volume_fade_tick:
	MOV A, $5A
	BEQ CODE_music_tick_voice_walk
	MOVW YA, $5C
	ADDW YA, $58
	DBNZ $5A, CODE_087D
	MOVW YA, $5A
CODE_087D:
	MOVW $58, YA
	MOV $5E, #$FF
CODE_music_tick_voice_walk:
	MOV X, #$00
	MOV $47, #$01
CODE_music_tick_voice_loop:
	MOV A, $31+x
	BEQ CODE_088E
	CALL CODE_voice_lfo_apply_tick
CODE_088E:
	INC X
	INC X
	ASL $47
	BNE CODE_music_tick_voice_loop
	RET

;---------------------------------------------------------------------------

; A = a command, $E0-$FF. Y = 2*A, its bit 8 dropped, indexes the handler table from $E0's entry, and
; A AND $7F the operand counts: the handler is entered by RET with its first operand in A and Y, when it
; has one. Under custom-audio both tables are the custom driver's, which run to $FF.
CODE_seq_voice_opcode_dispatch:
	ASL A
	MOV Y, A
	MOV A, DATA_seq_voice_opcode_handlers-$C0+$01+y
	PUSH A
	MOV A, DATA_seq_voice_opcode_handlers-$C0+y
	PUSH A
	MOV A, Y
	LSR A
	MOV Y, A
	MOV A, DATA_seq_voice_opcode_arg_counts-$60+y
	BEQ CODE_seq_voice_dispatch_jump
CODE_seq_voice_fetch_byte:
	MOV A, ($30+x)
CODE_seq_voice_advance_ptr:
	INC $30+x
	BNE CODE_seq_voice_dispatch_jump
	INC $31+x
CODE_seq_voice_dispatch_jump:
	MOV Y, A
	RET

;---------------------------------------------------------------------------

if !Define_YI_Feature_CustomAudio == !TRUE
; Command $E0, entered with the instrument in A and Y: it ends the voice's $FE envelope, which then follows
; the row as before.
CODE_custom_set_instrument:
	MOV A, !ARAM_SPC_ChCustomFlags+x
	AND A, #$7F
	MOV !ARAM_SPC_ChCustomFlags+x, A
	MOV A, Y
endif
CODE_voice_set_instrument:
	MOV $0211+x, A
	MOV Y, A
	BPL CODE_08BD
	SETC
	SBC A, #$CA
	CLRC
	ADC A, $5F
CODE_08BD:
	MOV Y, #$06
	MUL YA
	MOVW $14, YA
	CLRC
	ADC $14, #DATA_title_screen_instrument_table&$FF
	ADC $15, #DATA_title_screen_instrument_table>>8
	MOV A, $1A
	AND A, $47
	BNE CODE_0909
	PUSH X
	MOV A, X
	XCN A
	LSR A
	OR A, #$04
	MOV X, A
	MOV Y, #$00
	MOV A, ($14)+y
	BPL CODE_08EA
	AND A, #$1F
	AND $48, #$20
	TSET $0048, A
	OR $49, $47
	MOV A, Y
	BRA CODE_08F1

CODE_08EA:
	MOV A, $47
	TCLR $0049, A
CODE_voice_dsp_write_instrument_loop:
	MOV A, ($14)+y
CODE_08F1:
	MOV!Page0 $00F2, X
	MOV!Page0 $00F3, A
	INC X
	INC Y
	CMP Y, #$04
	BNE CODE_voice_dsp_write_instrument_loop
	POP X
	MOV A, ($14)+y
	MOV $0221+x, A
	INC Y
	MOV A, ($14)+y
	MOV $0220+x, A
if !Define_YI_Feature_CustomAudio == !TRUE
	MOV A, !ARAM_SPC_ChCustomFlags+x			; a $FE envelope outlives the row's, so a
	BMI CODE_custom_write_envelope				; pattern's row 0 and a sound effect's end
endif								; (CODE_sfx_finalize_arm) keep it
CODE_0909:
	RET

if !Define_YI_Feature_CustomAudio == !TRUE
; The $FE envelope to voice X/2's ADSR1, ADSR2 and GAIN.
CODE_custom_write_envelope:
	MOV A, X
	XCN A
	LSR A
	OR A, #$05
	MOV Y, A
	MOV A, !ARAM_SPC_ChCustomAdsr1+x
	CALL CODE_spc_dsp_write
	INC Y
	MOV A, !ARAM_SPC_ChCustomAdsr2+x
	CALL CODE_spc_dsp_write
	INC Y
	MOV A, !ARAM_SPC_ChCustomGain+x
	JMP CODE_spc_dsp_write
endif

;---------------------------------------------------------------------------

CODE_voice_pan_set:
	MOV $0351+x, A
	AND A, #$1F
	MOV $0331+x, A
	MOV A, #$00
	MOV $0330+x, A
	RET

;---------------------------------------------------------------------------

CODE_voice_pan_fade_set:
	MOV $91+x, A
	PUSH A
	CALL CODE_seq_voice_fetch_byte
	MOV $0350+x, A
	SETC
	SBC A, $0331+x
	POP X
	CALL CODE_signed_divide_step
	MOV $0340+x, A
	MOV A, Y
	MOV $0341+x, A
	RET

;---------------------------------------------------------------------------

CODE_voice_vibrato_set:
	MOV $02B0+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV $02A1+x, A
	CALL CODE_seq_voice_fetch_byte
; Command $E4 enters here with A = 0: the depth set to 0.
CODE_voice_vibrato_off:
	MOV $B1+x, A
	MOV $02C1+x, A
	MOV A, #$00
	MOV $02B1+x, A
	RET

;---------------------------------------------------------------------------

CODE_voice_vibrato_fade_set:
	MOV $02B1+x, A
	PUSH A
	MOV Y, #$00
	MOV A, $B1+x
	POP X
	DIV YA, X
	MOV X, $44
	MOV $02C0+x, A
	RET

;---------------------------------------------------------------------------

CODE_music_master_volume_set:
	MOV A, $03CA
	BNE CODE_0966
	MOV A, $03F1
	BNE CODE_0966
	MOV A, #$00
	MOVW $58, YA
CODE_0966:
	RET

;---------------------------------------------------------------------------

CODE_music_master_volume_fade_set:
	MOV $5A, A
	CALL CODE_seq_voice_fetch_byte
	MOV $5B, A
	SETC
	SBC A, $59
	MOV X, $5A
	CALL CODE_signed_divide_step
	MOVW $5C, YA
	RET

;---------------------------------------------------------------------------

CODE_music_tempo_set:
	MOV A, #$00
	MOVW $52, YA
	MOV $03CF, Y
	RET

;---------------------------------------------------------------------------

CODE_music_tempo_fade_set:
	MOV $54, A
	CALL CODE_seq_voice_fetch_byte
	MOV $55, A
	SETC
	SBC A, $53
	MOV X, $54
	CALL CODE_signed_divide_step
	MOVW $56, YA
	RET

;---------------------------------------------------------------------------

CODE_music_transpose_set:
	MOV $50, A
	RET

;---------------------------------------------------------------------------

CODE_voice_transpose_set:
	MOV $03D0+x, A
	MOV A, $03A0+x
	BNE CODE_09A4
	MOV A, $03D0+x
	MOV $02F0+x, A
CODE_09A4:
	RET

;---------------------------------------------------------------------------

CODE_voice_tremolo_set:
	MOV $02E0+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV $02D1+x, A
	CALL CODE_seq_voice_fetch_byte
; Command $EC enters here with A = 0: the depth set to 0.
CODE_voice_tremolo_off:
	MOV $C1+x, A
	RET

;---------------------------------------------------------------------------

CODE_voice_pitch_envelope_to_set:
	MOV A, #$01
	BRA CODE_09BA

CODE_voice_pitch_envelope_from_set:
	MOV A, #$00
CODE_09BA:
	MOV $0290+x, A
	MOV A, Y
	MOV $0281+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV $03E1+x, A
	PUSH A
	MOV A, $47
	AND A, $1A
	POP A
	BEQ CODE_09D1
	MOV A, #$00
CODE_09D1:
	MOV $0280+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV $0291+x, A
	RET

;---------------------------------------------------------------------------

CODE_voice_pitch_envelope_off:
	MOV $0280+x, A
	MOV $03E1+x, A
	RET

;---------------------------------------------------------------------------

CODE_voice_volume_set:
	MOV $0301+x, A
	MOV A, #$00
	MOV $0300+x, A
	RET

;---------------------------------------------------------------------------

CODE_voice_volume_fade_set:
	MOV $90+x, A
	PUSH A
	CALL CODE_seq_voice_fetch_byte
	MOV $0320+x, A
	SETC
	SBC A, $0301+x
	POP X
	CALL CODE_signed_divide_step
	MOV $0310+x, A
	MOV A, Y
	MOV $0311+x, A
	RET

;---------------------------------------------------------------------------

CODE_voice_fine_tune_set:
	MOV $03E0+x, A
	MOV A, $03A0+x
	BNE CODE_0A12
	MOV A, $03E0+x
	MOV $0381+x, A
CODE_0A12:
	RET

;---------------------------------------------------------------------------

if !Define_YI_Feature_CustomAudio == !TRUE
; Command $EF, entered with its first operand in A and Y: inside a subroutine, the outer one's count, start
; and return are saved, so the call nests two deep. A third level overwrites the second's.
CODE_custom_call_subroutine:
	MOV A, $80+x
	BEQ CODE_custom_call_from_track
	MOV !ARAM_SPC_ChOuterCallCount+x, A
	MOV A, $0240+x
	MOV !ARAM_SPC_ChOuterCallStartLo+x, A
	MOV A, $0241+x
	MOV !ARAM_SPC_ChOuterCallStartHi+x, A
	MOV A, $0230+x
	MOV !ARAM_SPC_ChOuterCallReturnLo+x, A
	MOV A, $0231+x
	MOV !ARAM_SPC_ChOuterCallReturnHi+x, A
CODE_custom_call_from_track:
	MOV A, Y
endif
CODE_seq_voice_call_subroutine:
	MOV $0240+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV $0241+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV $80+x, A
	MOV A, $30+x
	MOV $0230+x, A
	MOV A, $31+x
	MOV $0231+x, A
CODE_seq_voice_subroutine_enter:
	MOV A, $0240+x
	MOV $30+x, A
	MOV A, $0241+x
	MOV $31+x, A
	RET

;---------------------------------------------------------------------------

CODE_music_echo_on:
	MOV $03C3, A
	MOV $4A, A
	CALL CODE_seq_voice_fetch_byte
	MOV A, #$00
	MOVW $60, YA
	CALL CODE_seq_voice_fetch_byte
	MOV A, #$00
	MOVW $62, YA
	CLR5 $48
	RET

;---------------------------------------------------------------------------

CODE_music_echo_vol_slide_set:
	MOV $68, A
	CALL CODE_seq_voice_fetch_byte
	MOV $69, A
	SETC
	SBC A, $61
	MOV X, $68
	CALL CODE_signed_divide_step
	MOVW $64, YA
	CALL CODE_seq_voice_fetch_byte
	MOV $6A, A
	SETC
	SBC A, $63
	MOV X, $68
	CALL CODE_signed_divide_step
	MOVW $66, YA
	RET

;---------------------------------------------------------------------------

CODE_music_echo_off:
	MOVW $60, YA
	MOVW $62, YA
	SET5 $48
	RET

;---------------------------------------------------------------------------

CODE_music_echo_params_set:
	CALL CODE_music_dsp_echo_commit
	CALL CODE_seq_voice_fetch_byte
	MOV $4E, A
	CALL CODE_seq_voice_fetch_byte
	MOV Y, #$08
	MUL YA
	MOV X, A
	MOV Y, #$0F
CODE_0A85:
	MOV A, DATA_fir_coefficient_banks+x
	CALL CODE_spc_dsp_write
	INC X
	MOV A, Y
	CLRC
	ADC A, #$10
	MOV Y, A
	BPL CODE_0A85
	MOV X, $44
	RET

;---------------------------------------------------------------------------

; A = the echo delay (EDL). A change zeroes the echo volumes, feedback and EON, turns echo
; writes off and starts the settle count in $4C, which the main loop steps up to $4D before
; flushing the echo shadows again. ESA = $3C - 8*EDL: the buffer ends at $3BFF, the sample
; directory's page; under custom-audio it ends at DATA_custom_echo_end_page's.
CODE_music_dsp_echo_commit:
	MOV $4D, A
	MOV Y, #$7D
	MOV!Page0 $00F2, Y
	MOV!Page0 A, $00F3
	CMP A, $4D
	BEQ CODE_0ACF
	AND A, #$0F
	EOR A, #$FF
	BBC7 $4C, CODE_0AAE
	CLRC
	ADC A, $4C
CODE_0AAE:
	MOV $4C, A
	MOV Y, #$04
CODE_0AB2:
	MOV A, DATA_spc_dsp_shadow_indices+y
	MOV!Page0 $00F2, A
	MOV A, #$00
	MOV!Page0 $00F3, A
	DBNZ Y, CODE_0AB2
	MOV A, $48
	OR A, #$20
	MOV Y, #$6C
	CALL CODE_spc_dsp_write
	MOV A, $4D
	MOV Y, #$7D
	CALL CODE_spc_dsp_write
CODE_0ACF:
	ASL A
	ASL A
	ASL A
	EOR A, #$FF
	SETC
if !Define_YI_Feature_CustomAudio == !TRUE
	ADC A, !ARAM_SPC_CustomEchoEndPage
else
	ADC A, #DATA_title_screen_sample_directory>>8
endif
	MOV Y, #$6D
	JMP CODE_spc_dsp_write

;---------------------------------------------------------------------------

CODE_voice_set_drum_bank:
	MOV $5F, A
	RET

if !Define_YI_Feature_CustomAudio == !TRUE
;---------------------------------------------------------------------------

; $FB kind value. Kind 0 sets the echo buffer's end page to value, for the $F7 after it; kinds 1-3 toggle,
; their value 0: legato on this voice, light staccato on every voice, echo on this voice. Any other kind
; does nothing.
CODE_custom_option:
	PUSH A
	CALL CODE_seq_voice_fetch_byte
	POP Y
	CMP Y, #$00
	BEQ CODE_custom_option_echo_end
	CMP Y, #$01
	BEQ CODE_custom_option_legato
	CMP Y, #$02
	BEQ CODE_custom_option_light_staccato
	CMP Y, #$03
	BNE CODE_custom_option_done
; The song's echo voices ($03C3, which a sound effect's end restores from) and, when no sound effect holds
; the voice, EON's shadow.
	MOV A, $03C3
	EOR A, $47
	MOV $03C3, A
	MOV A, $47
	AND A, $1A
	BNE CODE_custom_option_done
	MOV A, $47
	TCLR $004A, A
	AND A, $03C3
	TSET $004A, A
CODE_custom_option_done:
	RET

CODE_custom_option_echo_end:
	MOV !ARAM_SPC_CustomEchoEndPage, A
	RET

CODE_custom_option_legato:
	MOV A, !ARAM_SPC_ChCustomFlags+x
	EOR A, #$01
	MOV !ARAM_SPC_ChCustomFlags+x, A
	RET

CODE_custom_option_light_staccato:
	EOR !ARAM_SPC_CustomKeyOffTick, #$03
	RET

; $FC amplify: the voice's volume times 1 + amplify/256 from the next time it is worked out
; (CODE_voice_volume_to_dsp), at most $FF.
CODE_custom_amplify:
	MOV !ARAM_SPC_ChCustomAmplify+x, A
	RET

; $FD c0 ... c7: the echo FIR coefficients, C0-C7, written as they come. A later $F7 writes its FIR set
; over them.
CODE_custom_fir:
	MOV Y, #$0F
CODE_custom_fir_loop:
	CALL CODE_spc_dsp_write
	CMP Y, #$7F
	BEQ CODE_custom_option_done
	MOV A, Y
	CLRC
	ADC A, #$10
	PUSH A
	CALL CODE_seq_voice_fetch_byte
	POP Y
	BRA CODE_custom_fir_loop

; $FE adsr1 adsr2 gain: the voice's envelope until its next $E0. ADSR1 bit 7 picks ADSR over GAIN, as the
; DSP reads it; a sound effect holding the voice leaves it to the effect's end.
CODE_custom_envelope:
	MOV !ARAM_SPC_ChCustomAdsr1+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV !ARAM_SPC_ChCustomAdsr2+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV !ARAM_SPC_ChCustomGain+x, A
	MOV A, !ARAM_SPC_ChCustomFlags+x
	OR A, #$80
	MOV !ARAM_SPC_ChCustomFlags+x, A
	MOV A, $47
	AND A, $1A
	BNE CODE_custom_option_done
	JMP CODE_custom_write_envelope
endif

;---------------------------------------------------------------------------

CODE_voice_pitch_slide_set:
	PUSH A
	MOV A, $47
	AND A, $1A
	POP A
	BEQ CODE_voice_portamento_step_compute
	MOV $10, #$02
	BRA CODE_0AFF

CODE_voice_tie_or_portamento_apply:
	MOV A, $A0+x
	BNE CODE_0B34
	MOV A, ($30+x)
	CMP A, #$F9
	BNE CODE_0B34
	MOV A, $47
	AND A, $1A
	BEQ CODE_0B07
	MOV $10, #$04
CODE_0AFF:
	CALL CODE_seq_voice_advance_ptr
	DBNZ $10, CODE_0AFF
	BRA CODE_0B34

CODE_0B07:
	CALL CODE_seq_voice_advance_ptr
	CALL CODE_seq_voice_fetch_byte
CODE_voice_portamento_step_compute:
	MOV $A1+x, A
	CALL CODE_seq_voice_fetch_byte
	MOV $A0+x, A
	CALL CODE_seq_voice_fetch_byte
	CLRC
	ADC A, $50
	ADC A, $02F0+x
CODE_voice_portamento_kon_step:
	AND A, #$7F
	MOV $0380+x, A
	SETC
	SBC A, $0361+x
	MOV Y, $A0+x
	PUSH Y
	POP X
	CALL CODE_signed_divide_step
	MOV $0370+x, A
	MOV A, Y
	MOV $0371+x, A
CODE_0B34:
	RET

;---------------------------------------------------------------------------

CODE_voice_pitch_load_working:
	MOV A, $0361+x
	MOV $11, A
	MOV A, $0360+x
	MOV $10, A
	RET

;---------------------------------------------------------------------------

CODE_signed_divide_step:
	NOTC
	ROR $12
	BPL CODE_0B48
	EOR A, #$FF
	INC A
CODE_0B48:
	MOV Y, #$00
	DIV YA, X
	PUSH A
	MOV A, #$00
	DIV YA, X
	POP Y
	MOV X, $44
CODE_signed_divide_apply_sign:
	BBC7 $12, CODE_0B5B
	MOVW $14, YA
	MOVW YA, $0E
	SUBW YA, $14
CODE_0B5B:
	RET

;---------------------------------------------------------------------------

; The voice commands' handlers, $E0-$FA in order (yi_tools.audio's HANDLERS), then each command's
; operand count. Commands $FB-$FF read past both tables, into the counts and the code after them. Under
; custom-audio both run to $FF (CUSTOM_HANDLERS), $E0 and $EF entering ahead of the stock handlers.
DATA_seq_voice_opcode_handlers:
if !Define_YI_Feature_CustomAudio == !TRUE
	dw CODE_custom_set_instrument				; $E0
else
	dw CODE_voice_set_instrument				; $E0
endif
	dw CODE_voice_pan_set					; $E1
	dw CODE_voice_pan_fade_set				; $E2
	dw CODE_voice_vibrato_set				; $E3
	dw CODE_voice_vibrato_off				; $E4
	dw CODE_music_master_volume_set				; $E5
	dw CODE_music_master_volume_fade_set			; $E6
	dw CODE_music_tempo_set					; $E7
	dw CODE_music_tempo_fade_set				; $E8
	dw CODE_music_transpose_set				; $E9
	dw CODE_voice_transpose_set				; $EA
	dw CODE_voice_tremolo_set				; $EB
	dw CODE_voice_tremolo_off				; $EC
	dw CODE_voice_volume_set				; $ED
	dw CODE_voice_volume_fade_set				; $EE
if !Define_YI_Feature_CustomAudio == !TRUE
	dw CODE_custom_call_subroutine				; $EF
else
	dw CODE_seq_voice_call_subroutine			; $EF
endif
	dw CODE_voice_vibrato_fade_set				; $F0
	dw CODE_voice_pitch_envelope_to_set			; $F1
	dw CODE_voice_pitch_envelope_from_set			; $F2
	dw CODE_voice_pitch_envelope_off			; $F3
	dw CODE_voice_fine_tune_set				; $F4
	dw CODE_music_echo_on					; $F5
	dw CODE_music_echo_off					; $F6
	dw CODE_music_echo_params_set				; $F7
	dw CODE_music_echo_vol_slide_set			; $F8
	dw CODE_voice_pitch_slide_set				; $F9
	dw CODE_voice_set_drum_bank				; $FA
if !Define_YI_Feature_CustomAudio == !TRUE
	dw CODE_custom_option					; $FB
	dw CODE_custom_amplify					; $FC
	dw CODE_custom_fir					; $FD
	dw CODE_custom_envelope					; $FE
	dw CODE_0909						; $FF: free, a RET
endif

DATA_seq_voice_opcode_arg_counts:
	db $01,$01,$02,$03,$00,$01,$02,$01,$02,$01,$01,$03,$00,$01,$02,$03
	db $01,$03,$03,$00,$01,$03,$00,$03,$03,$03,$01
if !Define_YI_Feature_CustomAudio == !TRUE
	db $02,$01,$08,$03,$00
endif

;---------------------------------------------------------------------------

CODE_voice_lfo_apply_tick:
	MOV A, $90+x
	BEQ CODE_voice_tremolo_tick
	MOV A, #$00
	MOV Y, #$03
	DEC $90+x
	CALL CODE_voice_lfo_pre_kon_init
CODE_voice_tremolo_tick:
	MOV Y, $C1+x
	BEQ CODE_0BE1
	MOV A, $02E0+x
	CBNE $C0+x, CODE_0BDF
	OR $5E, $47
	MOV A, $02D0+x
	BPL CODE_0BD3
	INC Y
	BNE CODE_0BD3
	MOV A, #$80
	BRA CODE_0BD7

CODE_0BD3:
	CLRC
	ADC A, $02D1+x
CODE_0BD7:
	MOV $02D0+x, A
	CALL CODE_voice_volume_post_multiplies
	BRA CODE_0BE6

CODE_0BDF:
	INC $C0+x
CODE_0BE1:
	MOV A, #$FF
	CALL CODE_voice_volume_to_dsp
CODE_0BE6:
	MOV A, $91+x
	BEQ CODE_0BF3
	MOV A, #$30
	MOV Y, #$03
	DEC $91+x
	CALL CODE_voice_lfo_pre_kon_init
CODE_0BF3:
	MOV A, $47
	AND A, $5E
	BEQ CODE_0C42
	MOV A, $0331+x
	MOV Y, A
	MOV A, $0330+x
	MOVW $10, YA
CODE_voice_volume_pan_write:
	MOV A, X
	XCN A
	LSR A
	MOV $12, A
CODE_0C07:
	MOV Y, $11
	MOV A, DATA_pan_table+$01+y
	SETC
	SBC A, DATA_pan_table+y
	MOV Y, $10
	MUL YA
	MOV A, Y
	MOV Y, $11
	CLRC
	ADC A, DATA_pan_table+y
	MOV Y, A
	MOV $0250+x, A
	MOV A, $0321+x
	MUL YA
	MOV A, $0351+x
	ASL A
	BBC0 $12, CODE_0C2A
	ASL A
CODE_0C2A:
	MOV A, Y
	BCC CODE_0C30
	EOR A, #$FF
	INC A
CODE_0C30:
	MOV Y, $12
	CALL CODE_spc_dsp_write_if_unlocked
	MOV Y, #$14
	MOV A, #$00
	SUBW YA, $10
	MOVW $10, YA
	INC $12
	BBC1 $12, CODE_0C07
CODE_0C42:
	RET

;---------------------------------------------------------------------------

CODE_voice_lfo_pre_kon_init:
	OR $5E, $47
CODE_voice_lfo_init_inner:
	MOVW $14, YA
	MOVW $16, YA
	PUSH X
	POP Y
	CLRC
	BNE CODE_0C59
	ADC $16, #$1F
	MOV A, #$00
	MOV ($14)+y, A
	INC Y
	BRA CODE_0C62

CODE_0C59:
	ADC $16, #$10
	CALL CODE_0C60
	INC Y
CODE_0C60:
	MOV A, ($14)+y
CODE_0C62:
	ADC A, ($16)+y
	MOV ($14)+y, A
	RET

;---------------------------------------------------------------------------

if !Define_YI_Feature_CustomAudio == !TRUE
; The release lookahead met A, a note, drum or rest after the ringing note: a note or drum holds the note
; while the voice has legato on, and marks the next note's key-on skipped (CODE_music_voice_note_dispatch).
; A rest, and a voice a sound effect holds, key off as before.
CODE_custom_lookahead_note:
	CMP A, #$C9
	BEQ CODE_voice_dsp_koff
	MOV A, !ARAM_SPC_ChCustomFlags+x
	LSR A
	BCC CODE_voice_dsp_koff
	MOV A, $47
	AND A, $1A
	BNE CODE_voice_dsp_koff
	MOV A, $47
	MOV !ARAM_SPC_ChCustomLegatoHeld+x, A
	BRA CODE_voice_portamento_tick
endif

CODE_voice_sustain_release:
	MOV A, $71+x
	BEQ CODE_voice_portamento_tick
	DEC $71+x
	BEQ CODE_0C74
if !Define_YI_Feature_CustomAudio == !TRUE
	MOV A, !ARAM_SPC_CustomKeyOffTick			; 2 ticks left, or 1 under light staccato
else
	MOV A, #$02
endif
	CBNE $70+x, CODE_voice_portamento_tick
CODE_0C74:
	MOV A, $80+x
	MOV $17, A
	MOV A, $30+x
	MOV Y, $31+x
CODE_0C7C:
	MOVW $14, YA
	MOV Y, #$00
CODE_0C80:
	MOV A, ($14)+y
	BEQ CODE_0CA2
	BMI CODE_0C8D
CODE_0C86:
	INC Y
	BMI CODE_voice_dsp_koff
	MOV A, ($14)+y
	BPL CODE_0C86
CODE_0C8D:
	CMP A, #$C8
	BEQ CODE_voice_portamento_tick
CODE_voice_lookahead_not_tie:
	CMP A, #$EF
	BEQ CODE_0CBE
	CMP A, #$E0
if !Define_YI_Feature_CustomAudio == !TRUE
	BCC CODE_custom_lookahead_note
else
	BCC CODE_voice_dsp_koff
endif
	PUSH Y
	MOV Y, A
	POP A
	ADC A, DATA_seq_voice_opcode_arg_counts-$E0+y		; the carry the CMP left skips the command byte too
	MOV Y, A
	BRA CODE_0C80

CODE_0CA2:
	MOV A, $17
	BEQ CODE_voice_dsp_koff
	DEC $17
	BNE CODE_0CB4
	MOV A, $0231+x
	PUSH A
	MOV A, $0230+x
	POP Y
	BRA CODE_0C7C

CODE_0CB4:
	MOV A, $0241+x
	PUSH A
	MOV A, $0240+x
	POP Y
	BRA CODE_0C7C

CODE_0CBE:
	INC Y
	MOV A, ($14)+y
	PUSH A
	INC Y
	MOV A, ($14)+y
	MOV Y, A
	POP A
	BRA CODE_0C7C

CODE_voice_dsp_koff:
	MOV A, $47
	MOV Y, #$5C
	CALL CODE_spc_dsp_write_if_unlocked
CODE_voice_portamento_tick:
	CLR7 $13
	MOV A, $A0+x
	BEQ CODE_voice_vibrato_tick
	MOV A, $A1+x
	BEQ CODE_0CDE
	DEC $A1+x
	BRA CODE_voice_vibrato_tick

CODE_0CDE:
	MOV A, $1A
	AND A, $47
	BNE CODE_voice_vibrato_tick
	SET7 $13
	MOV A, #$60
	MOV Y, #$03
	DEC $A0+x
	CALL CODE_voice_lfo_init_inner
CODE_voice_vibrato_tick:
	CALL CODE_voice_pitch_load_working
	MOV A, $B1+x
	BEQ CODE_0D42
	MOV A, $02B0+x
	CBNE $B0+x, CODE_0D40
	MOV A, $0100+x
	CMP A, $02B1+x
	BNE CODE_0D09
	MOV A, $02C1+x
	BRA CODE_0D16

CODE_0D09:
	SETP
	INC $00+x
	CLRP
	MOV Y, A
	BEQ CODE_0D12
	MOV A, $B1+x
CODE_0D12:
	CLRC
	ADC A, $02C0+x
CODE_0D16:
	MOV $B1+x, A
	MOV A, $02A0+x
	CLRC
	ADC A, $02A1+x
	MOV $02A0+x, A
CODE_voice_vibrato_apply:
	MOV $12, A
	ASL A
	ASL A
	BCC CODE_0D2A
	EOR A, #$FF
CODE_0D2A:
	MOV Y, A
	MOV A, $B1+x
	CMP A, #$F1
	BCC CODE_0D36
	AND A, #$0F
	MUL YA
	BRA CODE_0D3A

CODE_0D36:
	MUL YA
	MOV A, Y
	MOV Y, #$00
CODE_0D3A:
	CALL CODE_0DB7
CODE_0D3D:
	JMP CODE_spc_pitch_table_interpolate

CODE_0D40:
	INC $B0+x
CODE_0D42:
	BBS7 $13, CODE_0D3D
	RET

;---------------------------------------------------------------------------

CODE_voice_subtick_update:
	CLR7 $13
	MOV A, $C1+x
	BEQ CODE_0D55
	MOV A, $02E0+x
	CBNE $C0+x, CODE_0D55
	CALL CODE_voice_tremolo_step_compute
CODE_0D55:
	MOV A, $0331+x
	MOV Y, A
	MOV A, $0330+x
	MOVW $10, YA
	MOV A, $91+x
	BEQ CODE_0D6C
	MOV A, $0341+x
	MOV Y, A
	MOV A, $0340+x
	CALL CODE_voice_envelope_step_apply
CODE_0D6C:
	BBC7 $13, CODE_0D72
	CALL CODE_voice_volume_pan_write
CODE_0D72:
	CLR7 $13
	CALL CODE_voice_pitch_load_working
	MOV A, $A0+x
	BEQ CODE_0D89
	MOV A, $A1+x
	BNE CODE_0D89
	MOV A, $0371+x
	MOV Y, A
	MOV A, $0370+x
	CALL CODE_voice_envelope_step_apply
CODE_0D89:
	MOV A, $B1+x
	BEQ CODE_0D42
	MOV A, $02B0+x
	CBNE $B0+x, CODE_0D42
	MOV Y, $51
	MOV A, $02A1+x
	MUL YA
	MOV A, Y
	CLRC
	ADC A, $02A0+x
	JMP CODE_voice_vibrato_apply

CODE_voice_envelope_step_apply:
	SET7 $13
	MOV $12, Y
	CALL CODE_signed_divide_apply_sign
	PUSH Y
	MOV Y, $51
	MUL YA
	MOV $14, Y
	MOV $15, #$00
	MOV Y, $51
	POP A
	MUL YA
	ADDW YA, $14
CODE_0DB7:
	CALL CODE_signed_divide_apply_sign
	ADDW YA, $10
	MOVW $10, YA
	RET

;---------------------------------------------------------------------------

CODE_voice_tremolo_step_compute:
	SET7 $13
	MOV Y, $51
	MOV A, $02D1+x
	MUL YA
	MOV A, Y
	CLRC
	ADC A, $02D0+x
CODE_voice_volume_post_multiplies:
	ASL A
	BCC CODE_0DD1
	EOR A, #$FF
CODE_0DD1:
	MOV Y, $C1+x
	MUL YA
	MOV A, Y
	EOR A, #$FF
CODE_voice_volume_to_dsp:
	MOV Y, $59
	MUL YA
	MOV A, $0210+x
	MUL YA
	MOV A, $0301+x
	MUL YA
	MOV A, Y
	MUL YA
	MOV A, Y
if !Define_YI_Feature_CustomAudio == !TRUE
	MOV Y, !ARAM_SPC_ChCustomAmplify+x			; times 1 + amplify/256, at most $FF
	BEQ CODE_voice_volume_store
	PUSH A
	MUL YA
	MOV !ARAM_SPC_CustomScratch, Y
	POP A
	CLRC
	ADC A, !ARAM_SPC_CustomScratch
	BCC CODE_voice_volume_store
	MOV A, #$FF
CODE_voice_volume_store:
endif
	MOV $0321+x, A
	RET

;---------------------------------------------------------------------------

DATA_pan_table:
	db $00,$01,$03,$07,$0D,$15,$1E,$29,$34,$42,$51,$5E,$67,$6E,$73,$77
	db $7A,$7C,$7D,$7E,$7F

; Four 8-tap FIR sets; the fourth's last byte is DATA_spc_dsp_shadow_indices' first ($EB).
DATA_fir_coefficient_banks:
	db $7F,$00,$00,$00,$00,$00,$00,$00,$58,$BF,$DB,$F0,$FE,$07,$0C,$0C
	db $0C,$21,$2B,$2B,$13,$FE,$F3,$F9,$34,$33,$00,$D9,$E5,$01,$FC

; The flush at CODE_spc_flush_dsp_shadows writes DSP register indices[Y] from DP
; src_addrs[Y] for Y = $0A down to 1: index 0 is never read, and indices[$0A] is
; src_addrs[0] ($5C, KOF). KOF from $46, PMON from $4B, NON from $49, KOF again from $0E
; (always 0), KON from $45; FLG from $48 unless $4C bit 7; EON from $4A, EFB from $4E and
; EVOL R/L from $63/$61 only once $4C = $4D.
DATA_spc_dsp_shadow_indices:
	db $EB,$2C,$3C,$0D,$4D,$6C,$4C,$5C,$3D,$2D

DATA_spc_dsp_shadow_src_addrs:
	db $5C,$61,$63,$4E,$4A,$48,$45,$0E,$49,$4B,$46

DATA_spc_pitch_table_row_bases:
	dw $085F,$08DE,$0965,$09F4,$0A8C,$0B2C,$0BD6,$0C8B
	dw $0D4A,$0E14,$0EEA,$0FCD,$10BE

if !Define_YI_Feature_CustomAudio == !FALSE
DATA_version_string:
	db "*Ver S1.20*"
endif

CODE_ipl_upload_handshake:
	MOV A, #$AA
	MOV!Page0 $00F4, A
	MOV A, #$BB
	MOV!Page0 $00F5, A
CODE_0E61:
	MOV!Page0 A, $00F4
	CMP A, #$CC
	BNE CODE_0E61
	BRA CODE_0E8A

CODE_0E6A:
	MOV!Page0 Y, $00F4
	BNE CODE_0E6A
CODE_0E6F:
	CMP!Page0 Y, $00F4
	BNE CODE_0E83
	MOV!Page0 A, $00F5
	MOV!Page0 $00F4, Y
	MOV ($14)+y, A
	INC Y
	BNE CODE_0E6F
	INC $15
	BRA CODE_0E6F

CODE_0E83:
	BPL CODE_0E6F
	CMP!Page0 Y, $00F4
	BPL CODE_0E6F
CODE_0E8A:
	MOV!Page0 A, $00F6
	MOV!Page0 Y, $00F7
	MOVW $14, YA
	MOV!Page0 Y, $00F4
	MOV!Page0 A, $00F5
	MOV!Page0 $00F4, Y
	BNE CODE_0E6A
	MOV X, #$31
	MOV!Page0 $00F1, X
	RET
CODE_engine_code_end:
%SPCDataBlockEnd()

; The SFX chain: indexed by sound ID $01-$CF, a nonzero entry is a second sound ID that
; CODE_sfx_arm_new_command starts on another voice together with the first.
%SPCDataBlockStart(!ARAM_SPC_TblSfxChain)
DATA_sfx_chain_table:
	db $B3,$B3,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
	db $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$B4
	db $00,$00,$00,$00,$00,$00,$B0,$00,$00,$00,$00,$00,$00,$00,$00,$00
	db $00,$B5,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
	db $BD,$00,$00,$B6,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
	db $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
	db $00,$00,$00,$00,$00,$BC,$B7,$00,$00,$00,$00,$00,$C6,$00,$00,$B8
	db $00,$00,$00,$BB,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
	db $48,$7D,$00,$00,$00,$00,$00,$00,$00,$C1,$00,$00,$00,$00,$B1,$00
	db $C2,$C3,$00,$00,$C4,$00,$C7,$00,$C9,$C6,$00,$BE,$BF,$C0,$00,$00
	db $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
	db $00,$B1,$B2,$00,$00,$00,$00,$B9,$BA,$00,$30,$00,$00,$00,$00,$00
	db $00,$00,$00,$C5,$00,$00,$C8,$00,$CA,$00,$00,$00,$00,$00,$00
%SPCDataBlockEnd()

if !Define_YI_Feature_CustomAudio == !TRUE
%SPCDataBlockStart(CODE_engine_code_end)			; the SFX block follows the longer code
else
%SPCDataBlockStart(!ARAM_SPC_SfxBlock)
	assert CODE_engine_code_end <= !ARAM_SPC_SfxBlock, "The engine code runs into the SFX block."
endif
DATA_sfx_priority_group_table:
	db $6F,$6F,$68,$58,$6D,$68,$58,$4D,$4C,$58,$58,$58,$58,$58,$58,$58
	db $58,$58,$59,$48,$68,$58,$6E,$58,$58,$58,$51,$58,$68,$68,$57,$6E
	db $2F,$2F,$2F,$2F,$58,$51,$4E,$2F,$2F,$2F,$2F,$2F,$2F,$2F,$2F,$5E
	db $6E,$58,$58,$58,$58,$59,$68,$68,$57,$58,$58,$68,$5E,$68,$58,$68
	db $58,$58,$68,$3F,$68,$68,$48,$48,$68,$3E,$68,$68,$68,$68,$68,$68
	db $68,$68,$68,$68,$68,$68,$4F,$4F,$45,$45,$55,$55,$55,$55,$55,$55
	db $55,$55,$55,$59,$55,$59,$58,$57,$57,$58,$58,$58,$58,$48,$41,$6E
	db $3F,$6E,$6D,$6E,$58,$58,$58,$5E,$5E,$5E,$5D,$5E,$5E,$3F,$3F,$3F
	db $3F,$3F,$5F,$5E,$5E,$5E,$5E,$5E,$5E,$5E,$5D,$5D,$5D,$5E,$6E,$6E
	db $5E,$5E,$3E,$3F,$4E,$58,$6E,$45,$5E,$58,$6E,$58,$58,$58,$4E,$48
	db $58,$58,$15,$03,$00,$15,$43,$36,$35,$0E,$49,$35,$36,$2D,$4E,$3F
	db $3F,$4F,$5F,$46,$35,$6D,$46,$5E,$4E,$3E,$4E,$39,$4D,$46,$46,$3F
	db $49,$68,$68,$5E,$6E,$46,$5E,$4E,$67,$4C,$45,$39,$4D

; SFX script pointers by port-3 sound ID: IDs $00-$7F here, $80-$CF in the next table
; (CODE_sfx_load_seq_pointer). The scripts follow them.
DATA_sfx_script_ptrs_00_7F:
	dw $4646				; ID $00: no script, and not an address
	dw DATA_sfx_script_01
	dw DATA_sfx_script_02
	dw DATA_sfx_script_03
	dw DATA_sfx_script_04
	dw DATA_sfx_script_05
	dw DATA_sfx_script_06
	dw DATA_sfx_script_07
	dw DATA_sfx_script_08
	dw DATA_sfx_script_09
	dw DATA_sfx_script_0A
	dw DATA_sfx_script_0B
	dw DATA_sfx_script_0C
	dw DATA_sfx_script_0D
	dw DATA_sfx_script_0E
	dw DATA_sfx_script_0F
	dw DATA_sfx_script_10
	dw DATA_sfx_script_11
	dw DATA_sfx_script_12
	dw DATA_sfx_script_13
	dw DATA_sfx_script_14
	dw DATA_sfx_script_15
	dw DATA_sfx_script_16
	dw DATA_sfx_script_17
	dw DATA_sfx_script_18
	dw DATA_sfx_script_19
	dw DATA_sfx_script_1A
	dw DATA_sfx_script_1B
	dw DATA_sfx_script_1C
	dw DATA_sfx_script_1D
	dw DATA_sfx_script_1E
	dw DATA_sfx_script_1F
	dw DATA_sfx_script_20
	dw DATA_sfx_script_21
	dw DATA_sfx_script_22
	dw DATA_sfx_script_23
	dw DATA_sfx_script_24
	dw DATA_sfx_script_25
	dw DATA_sfx_script_26
	dw DATA_sfx_script_27
	dw DATA_sfx_script_28
	dw DATA_sfx_script_29
	dw DATA_sfx_script_2A
	dw DATA_sfx_script_2B
	dw DATA_sfx_script_2C
	dw DATA_sfx_script_2D
	dw DATA_sfx_script_2E
	dw DATA_sfx_script_2F
	dw DATA_sfx_script_30
	dw DATA_sfx_script_31
	dw DATA_sfx_script_32
	dw DATA_sfx_script_33
	dw DATA_sfx_script_34
	dw DATA_sfx_script_35
	dw DATA_sfx_script_36
	dw DATA_sfx_script_37
	dw DATA_sfx_script_38
	dw DATA_sfx_script_39
	dw DATA_sfx_script_3A
	dw DATA_sfx_script_3B
	dw DATA_sfx_script_3C
	dw DATA_sfx_script_3D
	dw DATA_sfx_script_3E
	dw DATA_sfx_script_3F
	dw DATA_sfx_script_40
	dw DATA_sfx_script_41
	dw DATA_sfx_script_42
	dw DATA_sfx_script_43
	dw DATA_sfx_script_44
	dw DATA_sfx_script_45
	dw DATA_sfx_script_46
	dw DATA_sfx_script_47
	dw DATA_sfx_script_48
	dw DATA_sfx_script_49
	dw DATA_sfx_script_4A
	dw DATA_sfx_script_4B
	dw DATA_sfx_script_4C
	dw DATA_sfx_script_4D
	dw DATA_sfx_script_4E
	dw DATA_sfx_script_4F
	dw DATA_sfx_script_50
	dw DATA_sfx_script_51
	dw DATA_sfx_script_52
	dw DATA_sfx_script_53
	dw DATA_sfx_script_54
	dw DATA_sfx_script_55
	dw DATA_sfx_script_56
	dw DATA_sfx_script_57
	dw DATA_sfx_script_58
	dw DATA_sfx_script_59
	dw DATA_sfx_script_5A
	dw DATA_sfx_script_5B
	dw DATA_sfx_script_5C
	dw DATA_sfx_script_5D
	dw DATA_sfx_script_5E
	dw DATA_sfx_script_5F
	dw DATA_sfx_script_60
	dw DATA_sfx_script_61
	dw DATA_sfx_script_62
	dw DATA_sfx_script_63
	dw DATA_sfx_script_64
	dw DATA_sfx_script_65
	dw DATA_sfx_script_66
	dw DATA_sfx_script_67
	dw DATA_sfx_script_68
	dw DATA_sfx_script_69
	dw DATA_sfx_script_6A
	dw DATA_sfx_script_6B
	dw DATA_sfx_script_6C
	dw DATA_sfx_script_6D
	dw DATA_sfx_script_6E
	dw $0000				; no script
	dw DATA_sfx_script_70
	dw DATA_sfx_script_71
	dw DATA_sfx_script_72
	dw DATA_sfx_script_73
	dw DATA_sfx_script_74
	dw DATA_sfx_script_75
	dw DATA_sfx_script_76
	dw DATA_sfx_script_77
	dw DATA_sfx_script_78
	dw DATA_sfx_script_79
	dw DATA_sfx_script_7A
	dw DATA_sfx_script_7B
	dw DATA_sfx_script_7C
	dw DATA_sfx_script_7D
	dw DATA_sfx_script_7E
	dw DATA_sfx_script_7F

DATA_sfx_script_ptrs_80_CF:
	dw DATA_sfx_script_80
	dw DATA_sfx_script_81
	dw DATA_sfx_script_82
	dw DATA_sfx_script_83
	dw DATA_sfx_script_84
	dw DATA_sfx_script_85
	dw DATA_sfx_script_86
	dw DATA_sfx_script_87
	dw DATA_sfx_script_88
	dw DATA_sfx_script_89
	dw DATA_sfx_script_8A
	dw DATA_sfx_script_8B
	dw DATA_sfx_script_8C
	dw DATA_sfx_script_8D
	dw DATA_sfx_script_8E
	dw DATA_sfx_script_8F
	dw DATA_sfx_script_90
	dw DATA_sfx_script_91
	dw DATA_sfx_script_92
	dw DATA_sfx_script_93
	dw DATA_sfx_script_94
	dw DATA_sfx_script_95
	dw DATA_sfx_script_96
	dw DATA_sfx_script_97
	dw DATA_sfx_script_98
	dw DATA_sfx_script_99
	dw DATA_sfx_script_9A
	dw DATA_sfx_script_9B
	dw DATA_sfx_script_9C
	dw DATA_sfx_script_9D
	dw DATA_sfx_script_9E
	dw DATA_sfx_script_9F
	dw DATA_sfx_script_A0
	dw DATA_sfx_script_A1
	dw DATA_sfx_script_A2
	dw $0000				; no script
	dw $0000				; no script
	dw DATA_sfx_script_A5
	dw $0000				; no script
	dw $0000				; no script
	dw $0000				; no script
	dw $0000				; no script
	dw $0000				; no script
	dw DATA_sfx_script_AB
	dw $0000				; no script
	dw $0000				; no script
	dw $0000				; no script
	dw $0000				; no script
	dw DATA_sfx_script_B0
	dw DATA_sfx_script_B1
	dw DATA_sfx_script_B2
	dw DATA_sfx_script_B3
	dw DATA_sfx_script_B4
	dw DATA_sfx_script_B5
	dw DATA_sfx_script_B6
	dw DATA_sfx_script_B7
	dw DATA_sfx_script_B8
	dw DATA_sfx_script_B9
	dw DATA_sfx_script_BA
	dw DATA_sfx_script_BB
	dw DATA_sfx_script_BC
	dw DATA_sfx_script_BD
	dw DATA_sfx_script_BE
	dw DATA_sfx_script_BF
	dw DATA_sfx_script_C0
	dw DATA_sfx_script_C1
	dw DATA_sfx_script_C2
	dw DATA_sfx_script_C3
	dw DATA_sfx_script_C4
	dw DATA_sfx_script_C5
	dw DATA_sfx_script_C6
	dw DATA_sfx_script_C7
	dw DATA_sfx_script_C8
	dw DATA_sfx_script_C9
	dw DATA_sfx_script_CA
	dw DATA_sfx_script_CB
	dw DATA_sfx_script_CC
	dw DATA_sfx_script_CD
	dw DATA_sfx_script_CE
	dw DATA_sfx_script_CF

DATA_sfx_scripts:
DATA_sfx_script_21:
	db $E0,$0B,$18,$64,$F9,$AD,$00,$18,$AB,$15,$59,$F1,$00,$12,$B5,$18
	db $64,$F9,$B0,$00,$18,$AF,$15,$59,$F1,$00,$12,$B5,$00
DATA_sfx_script_25:
	db $E0,$14,$0C,$50,$F9,$A1,$00,$0C,$A3,$09,$59,$F1,$00,$06,$9F,$0C
	db $46,$F9,$9C,$00,$0C,$9F,$09,$59,$F1,$00,$06,$9A,$0C,$3C,$F9,$98
	db $00,$0C,$9A,$09,$59,$F1,$00,$06,$97,$00
DATA_sfx_script_03:
	db $E0,$01,$0C,$6F,$F9,$A1,$00,$0C,$9F,$15,$77,$F1,$00,$12,$C1,$00
DATA_sfx_script_73:
	db $E0,$01,$0C,$64,$F9,$A9,$00,$0A,$B9,$0C,$F9,$AD,$00,$0A,$BC,$06
	db $F9,$AF,$00,$04,$BE,$06,$46,$F9,$AF,$00,$04,$BE,$06,$28,$F9,$AF
	db $00,$04,$BE,$00
DATA_sfx_script_04:
	db $E0,$01,$03,$59,$A4,$A6,$A7,$A8,$A9,$AA,$AB,$AC,$03,$4D,$A9,$AA
	db $AB,$AC,$03,$46,$A9,$AA,$AB,$AC,$03,$3F,$A9,$AA,$AB,$AC,$03,$38
	db $A9,$AA,$AB,$AC,$00
DATA_sfx_script_06:
	db $E0,$02,$06,$38,$B4,$B7,$12,$00,$C8,$06,$38,$B4,$B7,$B6,$BA,$00
DATA_sfx_script_A0:
	db $E0,$17,$09,$78,$B0,$08,$B3,$07,$B6,$06,$BA,$00
DATA_sfx_script_A1:
	db $E0,$17,$04,$78,$B0,$B5,$B2,$B8,$B3,$B6,$AF,$AE,$B4,$B1,$06,$00
	db $B1,$06,$78,$B1,$00
DATA_sfx_script_07:
	db $E0,$02,$09,$1C,$1C,$B0,$08,$19,$1F,$AE,$07,$1F,$19,$AC,$06,$15
	db $23,$AA,$05,$23,$15,$A8,$04,$0E,$2A,$A6,$00
DATA_sfx_script_08:
	db $E0,$02,$0C,$59,$B4,$B7,$C0,$BC,$BE,$24,$C3,$00
DATA_sfx_script_09:
	db $E0,$02,$08,$50,$5A,$BB,$12,$C0,$12,$14,$0A,$C0,$10,$08,$0F,$C0
	db $00
DATA_sfx_script_05:
	db $E0,$02,$03,$46,$98,$9C,$9F,$A4,$9F,$A4,$A8,$AB,$B0,$AB,$A0,$A4
	db $A7,$AC,$A7,$AC,$B0,$B3,$B8,$B3,$A2,$A6,$A9,$AE,$A9,$AE,$B2,$B5
	db $BA,$B5,$00
DATA_sfx_script_4B:
	db $E0,$02,$06,$64,$00,$A8,$B0,$A8,$B0,$00
DATA_sfx_script_4C:
	db $E0,$02,$06,$50,$28,$A9,$B2,$A9,$B2,$00
DATA_sfx_script_4D:
	db $E0,$02,$06,$3C,$3C,$AB,$B4,$AB,$B4,$00
DATA_sfx_script_4E:
	db $E0,$02,$06,$28,$50,$AD,$B5,$AD,$B5,$00
DATA_sfx_script_4F:
	db $E0,$02,$06,$00,$64,$AF,$B7,$AF,$B7,$00
DATA_sfx_script_50:
	db $E0,$02,$06,$64,$00,$B7,$06,$50,$1E,$B9,$06,$46,$28,$BB,$06,$3C
	db $32,$BC,$06,$32,$3C,$BE,$06,$28,$46,$C0,$06,$1E,$50,$C1,$06,$00
	db $64,$C3,$00
DATA_sfx_script_B5:
	db $0C,$00,$A4
DATA_sfx_script_32:
	db $E0,$02,$08,$32,$B0,$B6,$08,$28,$BA,$0C,$1E,$BC,$18,$14,$08,$BC
	db $30,$08,$00,$BC,$00
DATA_sfx_script_36:
	db $E0,$02,$08,$50,$B7,$BE,$0C,$3C,$C3,$18,$1E,$C3,$00
DATA_sfx_script_0B:
	db $E0,$04,$06,$59,$AE,$B5,$08,$14,$B5,$08,$0A,$B5,$00
DATA_sfx_script_0C:
	db $E0,$04,$06,$59,$B0,$B7,$00
DATA_sfx_script_0D:
	db $E0,$04,$06,$59,$B2,$B9,$00
DATA_sfx_script_0E:
	db $E0,$04,$06,$59,$B4,$BB,$00
DATA_sfx_script_0F:
	db $E0,$04,$06,$59,$B6,$BD,$00
DATA_sfx_script_10:
	db $E0,$04,$06,$59,$B8,$BF,$00
DATA_sfx_script_11:
	db $E0,$04,$06,$59,$BA,$C1,$00
DATA_sfx_script_12:
	db $E0,$04,$06,$59,$BC,$C3,$00
DATA_sfx_script_51:
	db $E0,$01,$18,$50,$F9,$C7,$00,$15,$BB,$00
DATA_sfx_script_52:
	db $E0,$01,$18,$46,$F9,$C3,$00,$15,$B7,$00
DATA_sfx_script_53:
	db $E0,$01,$18,$3C,$F9,$BF,$00,$15,$B3,$00
DATA_sfx_script_54:
	db $E0,$01,$18,$3C,$F9,$BB,$00,$15,$AF,$00
DATA_sfx_script_55:
	db $E0,$01,$18,$46,$F9,$B7,$00,$15,$AB,$00
DATA_sfx_script_56:
	db $E0,$01,$18,$50,$F9,$B3,$00,$15,$A7,$00
DATA_sfx_script_13:
	db $E0,$05,$08,$54,$F9,$9F,$00,$08,$A3,$12,$F1,$00,$12,$AB,$06,$3F
	db $F1,$00,$06,$A8,$11,$31,$F1,$00,$11,$AB,$08,$23,$F1,$00,$08,$A8
	db $0F,$15,$F1,$00,$0C,$AB
DATA_sfx_script_22:
DATA_sfx_script_24:
DATA_sfx_script_42:
DATA_sfx_script_A5:
DATA_sfx_script_B2:
DATA_sfx_script_B3:
	db $00
DATA_sfx_script_14:
	db $E0,$05,$0F,$54,$F9,$8C,$00,$0C,$90,$0C,$00,$8C,$E0,$01,$1B,$59
	db $F9,$96,$00,$18,$93,$00
DATA_sfx_script_15:
	db $E0,$05,$0C,$2A,$0E,$F9,$A1,$00,$0C,$98,$06,$F1,$00,$06,$A3,$0C
	db $0E,$31,$F9,$A4,$00,$0C,$9B,$06,$F1,$00,$06,$A6,$0C,$3F,$15,$F9
	db $A7,$00,$0C,$9E,$09,$F1,$00,$06,$A8,$00
DATA_sfx_script_35:
	db $E0,$03,$0C,$54,$F9,$9C,$00,$0C,$9F,$12,$F1,$00,$12,$A4,$06,$3F
	db $F1,$00,$06,$9C,$11,$31,$F1,$00,$0F,$98,$00
DATA_sfx_script_34:
	db $E0,$00,$08,$54,$F9,$9C,$00,$08,$9F,$12,$F1,$00,$12,$A8,$0C,$3F
	db $F1,$00,$09,$A4,$00
DATA_sfx_script_16:
	db $E0,$06,$1B,$46,$F9,$90,$00,$18,$9F,$00
DATA_sfx_script_17:
	db $E0,$06,$06,$74,$F9,$98,$00,$06,$AD,$0F,$F1,$00,$0C,$A4,$00
DATA_sfx_script_18:
	db $E0,$06,$03,$54,$B5,$B4,$B5,$B4,$03,$46,$B5,$B4,$03,$38,$B5,$B4
	db $03,$2A,$B5,$B4,$04,$0A,$15,$B5,$B4,$05,$05,$0A,$B5,$B4,$06,$08
	db $05,$B5,$B4,$00
DATA_sfx_script_19:
	db $E0,$06,$0C,$38,$0E,$F9,$A4,$00,$0C,$B7,$18,$1C,$1C,$F1,$00,$18
	db $B0,$34,$0E,$38,$F1,$00,$30,$A4,$00
DATA_sfx_script_1A:
	db $E0,$06,$0F,$64,$F9,$98,$00,$0C,$93,$0F,$F9,$9C,$00,$0C,$9E,$00
DATA_sfx_script_1B:
	db $E0,$13,$06,$1E,$B5,$06,$00,$B5,$06,$14,$B5,$00
DATA_sfx_script_26:
	db $E0,$09,$06,$5A,$C1,$06,$00,$B5,$06,$5A,$C0,$00
DATA_sfx_script_7E:
	db $E0,$17,$0A,$7F,$78,$BB,$BB,$0A,$BA,$B6,$14,$B9,$0A,$AE,$AE,$AE
	db $AE,$00
DATA_sfx_script_7F:
	db $E0,$17,$06,$7F,$78,$BB,$06,$BB,$06,$BB,$06,$BB,$06,$BB,$06,$BB
	db $06,$BB,$06,$BB,$06,$BB,$06,$BB,$06,$BB,$18,$BB,$00
DATA_sfx_script_1C:
	db $E0,$16,$09,$4F,$F9,$A4,$00,$06,$AB,$E0,$08,$1B,$72,$F9,$B7,$00
	db $0C,$A4,$00
DATA_sfx_script_0A:
	db $E0,$13,$04,$3E,$3E,$BB,$C0,$04,$45,$37,$AB,$A6,$04,$37,$45,$98
	db $9A,$04,$4C,$30,$9C,$91,$04,$30,$4C,$95,$97,$04,$53,$29,$90,$8C
	db $04,$29,$53,$8B,$82,$04,$5A,$22,$85,$87,$00
DATA_sfx_script_33:
	db $E0,$0C,$06,$78,$A9,$E0,$08,$0C,$7A,$BB,$E0,$12,$0C,$7A,$BB,$E0
	db $17,$0C,$7A,$A3,$00
DATA_sfx_script_1D:
	db $E0,$08,$0F,$54,$F9,$A4,$00,$0C,$9F,$00
DATA_sfx_script_1E:
	db $E0,$10,$06,$64,$B0,$E0,$02,$06,$B7,$06,$50,$C3,$06,$28,$C3,$06
	db $14,$C3,$00
DATA_sfx_script_64:
	db $E0,$0C,$09,$78,$B0,$0B,$78,$B7,$E0,$02,$0C,$28,$C0,$00
DATA_sfx_script_84:
	db $E0,$13,$09,$78,$F9,$9F,$00,$06,$93,$09,$78,$F9,$9F,$00,$06,$93
	db $E0,$17,$04,$78,$95,$30,$78,$AD,$00
DATA_sfx_script_1F:
	db $E0,$08,$07,$6E,$F9,$9C,$00,$04,$B4,$00
DATA_sfx_script_40:
	db $E0,$1A,$03,$78,$A1,$A1,$A1,$A1,$A1,$A1,$05,$A1,$A1,$A1,$07,$A1
	db $A1,$A1,$09,$A1,$A1,$A1,$00
DATA_sfx_script_41:
	db $E0,$0C,$06,$78,$A8,$06,$00,$9A,$1B,$78,$F9,$AF,$00,$18,$A8,$00
DATA_sfx_script_AB:
DATA_sfx_script_BD:
DATA_sfx_script_CD:
	db $E0,$0C,$06,$78,$9C,$06,$00,$8E,$1B,$78,$F9,$A3,$00,$18,$9C,$00
DATA_sfx_script_43:
	db $E0,$0A,$0F,$64,$F9,$9A,$00,$0C,$AB,$0F,$00,$8C,$1B,$64,$F9,$A4
	db $00,$18,$A1,$00
DATA_sfx_script_4A:
	db $E0,$0A,$0C,$32,$F9,$9F,$00,$0C,$A4,$1B,$32,$F1,$00,$18,$95,$00
DATA_sfx_script_37:
	db $E0,$0E,$12,$78,$F9,$A4,$00,$0F,$B4,$00
DATA_sfx_script_9A:
	db $E0,$13,$30,$64,$3C,$F9,$C7,$00,$30,$C3,$30,$50,$50,$F1,$00,$30
	db $BE,$30,$3C,$64,$F1,$00,$2E,$BB,$00
DATA_sfx_script_6D:
	db $E0,$20,$30,$50,$F9,$BB,$00,$30,$B7,$30,$64,$F1,$00,$30,$B2,$30
	db $78,$F1,$00,$2E,$AB,$00
DATA_sfx_script_C6:
	db $E0,$20,$30,$50,$F9,$B5,$00,$30,$B2,$30,$64,$F1,$00,$30,$AD,$30
	db $78,$F1,$00,$2E,$A6,$00
DATA_sfx_script_89:
	db $E0,$1F,$60,$50,$F9,$C7,$00,$60,$C3,$60,$64,$F1,$00,$60,$BE,$60
	db $64,$F1,$00,$60,$B7,$60,$78,$F1,$00,$5E,$B0,$00
DATA_sfx_script_20:
	db $E0,$0D,$60,$78,$F9,$A6,$00,$5D,$B4,$00
DATA_sfx_script_B4:
	db $E0,$0D,$60,$5A,$F9,$BB,$00,$5D,$C7,$00
DATA_sfx_script_82:
	db $E0,$1F,$60,$78,$F9,$C7,$00,$60,$BB,$60,$F1,$00,$5D,$AF,$00
DATA_sfx_script_74:
	db $E0,$1F,$24,$78,$F9,$9A,$00,$24,$B2,$60,$F1,$00,$5D,$AB,$00
DATA_sfx_script_BB:
DATA_sfx_script_CB:
	db $E0,$1F,$24,$78,$F9,$A9,$00,$24,$C1,$60,$F1,$00,$5D,$B0,$00
DATA_sfx_script_46:
DATA_sfx_script_CA:
	db $E0,$1C,$0C,$00,$54,$9C,$08,$1C,$0E,$9C,$0C,$46,$38,$9C,$12,$38
	db $54,$9D,$0C,$0E,$1C,$9A,$12,$2A,$1C,$98,$18,$1C,$0E,$97,$08,$0E
	db $1C,$9C,$0C,$1C,$0E,$98,$06,$2A,$15,$9A,$08,$0E,$1C,$9C,$30,$1C
	db $1C,$9A,$00
DATA_sfx_script_81:
	db $E0,$14,$12,$78,$F9,$90,$00,$10,$9A
DATA_sfx_script_47:
DATA_sfx_script_99:
	db $E0,$0C,$60,$64,$F9,$9C,$00,$60,$98,$60,$F1,$00,$5E,$95,$00
DATA_sfx_script_23:
	db $E0,$1C,$30,$78,$98,$00
DATA_sfx_script_45:
	db $E0,$0C,$0C,$32,$BE,$00
DATA_sfx_script_68:
	db $E0,$14,$0C,$64,$F9,$9A,$00,$0A,$9C,$0C,$00,$A4,$0C,$64,$F9,$9D
	db $00,$0A,$9F,$0C,$F9,$9A,$00,$0A,$9C,$0C,$00,$A4,$0C,$64,$F9,$9D
	db $00,$0A,$9F,$0C,$F9,$9A,$00,$0A,$9C,$00
DATA_sfx_script_69:
	db $E0,$14,$0C,$64,$F9,$95,$00,$0A,$98,$0C,$00,$A4,$0C,$64,$F9,$95
	db $00,$0A,$98,$0C,$00,$A4,$12,$64,$F9,$91,$00,$10,$94,$0C,$00,$A4
	db $0C,$64,$F9,$95,$00,$0A,$98,$00
DATA_sfx_script_6E:
	db $E0,$14,$0A,$64,$A9,$A9,$A9,$00
DATA_sfx_script_44:
	db $E0,$14,$48,$64,$A5,$00
DATA_sfx_script_B6:
	db $E0,$14,$0C,$00,$A5,$48,$0A,$28,$A5,$00
DATA_sfx_script_92:
	db $E0,$14,$06,$78,$F9,$89,$00,$06,$93,$12,$F1,$00,$10,$8B,$0C,$F9
	db $85,$00,$0C,$90,$18,$F1,$00,$16,$89,$0C,$F9,$82,$00,$0C,$8C,$30
	db $F1,$00,$2E,$87,$00
DATA_sfx_script_C3:
	db $E0,$14,$12,$00,$A4,$06,$28,$50,$F9,$89,$00,$06,$93,$12,$F1,$00
	db $10,$8B,$0C,$F9,$85,$00,$0C,$90,$18,$F1,$00,$16,$89,$0C,$F9,$82
	db $00,$0C,$8C,$30,$F1,$00,$2E,$87,$00
DATA_sfx_script_91:
	db $E0,$14,$30,$6E,$3C,$F9,$82,$00,$30,$8C,$48,$F1,$00,$48,$8E,$5A
	db $F1,$00,$58,$8B,$00
DATA_sfx_script_C2:
	db $E0,$14,$12,$00,$8B,$30,$3C,$50,$F9,$82,$00,$30,$8C,$48,$F1,$00
	db $48,$8E,$5A,$F1,$00,$58,$8B,$00
DATA_sfx_script_8D:
	db $E0,$14,$18,$3C,$F9,$89,$00,$24,$8E,$24,$64,$F1,$00,$24,$9A,$30
	db $F1,$00,$2E,$95,$00
DATA_sfx_script_8B:
	db $E0,$14,$06,$64,$F9,$91,$00,$06,$AD,$06,$F1,$00,$04,$A9,$06,$00
	db $A4,$12,$64,$F9,$A9,$00,$10,$A1,$00
DATA_sfx_script_8C:
	db $E0,$14,$06,$64,$F9,$91,$00,$06,$A9,$06,$F1,$00,$04,$A6,$06,$64
	db $F9,$91,$00,$06,$A4,$06,$F1,$00,$04,$A1,$00
DATA_sfx_script_8A:
	db $E0,$14,$0C,$64,$F9,$91,$00,$0C,$A9,$18,$F1,$00,$16,$9D,$00
DATA_sfx_script_C1:
	db $E0,$14,$0C,$00,$AA,$0C,$0A,$28,$F9,$91,$00,$0C,$A9,$18,$F1,$00
	db $16,$9D,$00
DATA_sfx_script_8E:
	db $E0,$14,$0C,$64,$F9,$95,$00,$0C,$AD,$18,$F1,$00,$16,$A1,$0C,$64
	db $F9,$91,$00,$0C,$A9,$18,$F1,$00,$16,$9D,$0C,$64,$F9,$8E,$00,$0C
	db $A6,$18,$F1,$00,$16,$9A,$00
DATA_sfx_script_5A:
	db $E0,$14,$06,$32,$BD,$04,$00,$BD,$06,$32,$BE,$BE,$00
DATA_sfx_script_98:
	db $E0,$14,$06,$78,$F9,$9D,$00,$03,$85,$04,$00,$A4,$0C,$78,$F9,$A1
	db $00,$09,$89,$00
DATA_sfx_script_57:
	db $E0,$05,$06,$64,$BE,$0C,$50,$BE,$00
DATA_sfx_script_58:
	db $E0,$05,$06,$64,$C7,$06,$50,$C7,$C7,$C7,$08,$00,$A4,$06,$64,$C7
	db $C7,$C7,$C7,$00
DATA_sfx_script_48:
DATA_sfx_script_C9:
	db $E0,$0C,$0C,$46,$B0,$06,$30,$AF,$06,$18,$AD,$0C,$2A,$A9,$12,$38
	db $A6,$18,$3F,$A5,$0C,$46,$A6,$12,$54,$A3,$18,$59,$A1,$0C,$54,$A0
	db $24,$1C,$9F,$18,$0E,$9E,$06,$1D,$A1,$0C,$18,$A0,$12,$1C,$9F,$30
	db $0E,$9E,$00
DATA_sfx_script_49:
	db $E0,$03,$30,$50,$A4,$00
DATA_sfx_script_38:
	db $E0,$1E,$08,$54,$F9,$B9,$00,$08,$B2,$06,$F1,$00,$06,$B4,$0C,$3F
	db $F1,$00,$09,$BC,$00
DATA_sfx_script_39:
	db $E0,$10,$30,$50,$A4,$00
DATA_sfx_script_3A:
	db $E0,$11,$30,$50,$A4,$00
DATA_sfx_script_85:
	db $E0,$12,$30,$78,$98,$00
DATA_sfx_script_86:
	db $E0,$12,$30,$78,$9C,$00
DATA_sfx_script_88:
	db $E0,$12,$30,$78,$9F,$00
DATA_sfx_script_3B:
	db $E0,$12,$30,$50,$A4,$00
DATA_sfx_script_59:
	db $E0,$13,$48,$78,$91,$00
DATA_sfx_script_3C:
	db $E0,$14,$0C,$78,$9F,$00
DATA_sfx_script_75:
	db $E0,$14,$06,$50,$BB,$06,$00,$BB,$0C,$50,$F9,$BB,$00,$0A,$BE,$00
DATA_sfx_script_3D:
	db $E0,$15,$0C,$50,$A4,$A4,$A4,$A4,$A4,$00
DATA_sfx_script_7D:
	db $E0,$0B,$0C,$00,$A4,$12,$50,$F9,$A9,$00,$12,$B0,$18,$F1,$00,$16
	db $A1,$12,$3C,$F9,$A4,$00,$12,$AD,$18,$F1,$00,$16,$9D,$12,$28,$F9
	db $9D,$00,$12,$A4,$18,$F1,$00,$16,$95,$12,$1E,$F9,$98,$00,$12,$A1
	db $18,$F1,$00,$16,$91,$00
DATA_sfx_script_9B:
	db $E0,$14,$06,$78,$F9,$A8,$00,$04,$9A,$06,$F9,$AB,$00,$04,$9D,$00
DATA_sfx_script_78:
	db $E0,$14,$12,$78,$F9,$90,$00,$10,$9A,$06,$00,$A4,$12,$78,$F9,$90
	db $00,$12,$93,$18,$F1,$00,$16,$87,$00
DATA_sfx_script_80:
	db $E0,$14,$12,$64,$F9,$90,$00,$12,$93,$18,$F1,$00,$16,$87,$12,$64
	db $F9,$8C,$00,$12,$90,$18,$F1,$00,$16,$84,$12,$64,$F9,$89,$00,$12
	db $8C,$30,$F1,$00,$2E,$80,$00
DATA_sfx_script_79:
	db $E0,$15,$30,$64,$95,$00
DATA_sfx_script_76:
	db $E0,$15,$08,$64,$A1,$A2,$A3,$00
DATA_sfx_script_77:
	db $E0,$15,$08,$64,$A1,$A2,$A3,$08,$50,$A6,$08,$3C,$A6,$08,$28,$A6
	db $08,$14,$A6,$08,$0A,$A6,$00
DATA_sfx_script_7A:
	db $E0,$15,$12,$64,$F9,$90,$00,$12,$93,$18,$F1,$00,$16,$87,$0C,$64
	db $F9,$8C,$00,$0C,$91,$12,$F1,$00,$10,$85,$0C,$64,$F9,$89,$00,$0C
	db $8E,$12,$F1,$00,$10,$82,$00
DATA_sfx_script_87:
	db $E0,$1F,$14,$78,$F9,$A4,$00,$14,$A8,$1A,$F1,$00,$18,$9C,$13,$F9
	db $A6,$00,$13,$A9,$19,$F1,$00,$17,$9D,$12,$F9,$A8,$00,$12,$AB,$18
	db $F1,$00,$16,$9F,$11,$F9,$A9,$00,$11,$AD,$17,$F1,$00,$15,$A1,$10
	db $F9,$AB,$00,$10,$AF,$16,$F1,$00,$14,$A3,$15,$F9,$AD,$00,$15,$B0
	db $0F,$F1,$00,$0D,$A4,$0E,$F9,$AF,$00,$0E,$B2,$14,$F1,$00,$12,$A6
	db $0D,$F9,$B0,$00,$0D,$B4,$13,$F1,$00,$11,$A8,$00
DATA_sfx_script_A2:
	db $E0,$13,$12,$5A,$F9,$90,$00,$10,$87,$00
DATA_sfx_script_83:
	db $E0,$13,$0C,$78,$F9,$84,$00,$0C,$AB,$0C,$F1,$00,$0C,$93,$18,$F1
	db $00,$16,$87,$00
DATA_sfx_script_7C:
	db $E0,$16,$0C,$78,$F9,$8C,$00,$0C,$90,$24,$F1,$00,$22,$87,$00
DATA_sfx_script_7B:
	db $E0,$13,$08,$78,$F9,$8C,$00,$08,$A8,$12,$F1,$00,$10,$87,$00
DATA_sfx_script_5B:
	db $E0,$14,$06,$50,$AB,$AB,$A9,$B0,$0C,$A6,$9F,$00
DATA_sfx_script_3E:
	db $E0,$16,$30,$50,$98,$00
DATA_sfx_script_3F:
	db $E0,$14,$18,$50,$F9,$8C,$00,$16,$91,$00
DATA_sfx_script_28:
	db $E0,$17,$30,$78,$98,$00
DATA_sfx_script_29:
	db $E0,$17,$30,$78,$A1,$00
DATA_sfx_script_2A:
	db $E0,$17,$30,$78,$9D,$00
DATA_sfx_script_2B:
	db $E0,$17,$30,$78,$A6,$00
DATA_sfx_script_2C:
	db $E0,$17,$30,$78,$AB,$00
DATA_sfx_script_2D:
	db $E0,$17,$30,$78,$91,$00
DATA_sfx_script_2E:
	db $E0,$17,$30,$78,$97,$00
DATA_sfx_script_2F:
	db $E0,$17,$30,$78,$95,$00
DATA_sfx_script_5F:
	db $E0,$1B,$24,$78,$98,$00
DATA_sfx_script_60:
	db $E0,$1B,$18,$78,$9D,$00
DATA_sfx_script_61:
	db $E0,$1B,$18,$78,$A9,$00
DATA_sfx_script_62:
	db $E0,$1B,$18,$78,$F9,$8C,$00,$16,$89,$00,$E0,$1B,$0C,$78,$F9,$98
	db $00,$0A,$89,$0C,$F9,$98,$00,$0A,$89,$00
DATA_sfx_script_63:
	db $E0,$06,$06,$78,$B2,$B2,$B2,$00
DATA_sfx_script_5C:
	db $E0,$01,$06,$3C,$F9,$B9,$00,$06,$BC,$06,$F9,$B9,$00,$04,$BC,$00
DATA_sfx_script_5D:
	db $E0,$12,$08,$78,$B0,$B1,$B2,$B3,$08,$64,$B2,$B3,$B4,$B5,$08,$50
	db $B4,$B5,$B6,$B7,$08,$3C,$B6,$B7,$B8,$B9,$08,$28,$B8,$B9,$BA,$BB
	db $00
DATA_sfx_script_5E:
	db $E0,$03,$06,$78,$98,$99,$9A,$9B,$06,$64,$9A,$9B,$9C,$9D,$06,$78
	db $98,$99,$9A,$9B,$06,$64,$9A,$9B,$9C,$9D,$00
DATA_sfx_script_65:
	db $E0,$03,$04,$78,$98,$99,$9A,$04,$00,$9A,$04,$64,$9C,$9D,$9E,$00
DATA_sfx_script_66:
	db $E0,$17,$06,$78,$AF,$E0,$0C,$08,$AF,$A3,$E0,$17,$06,$A9,$E0,$12
	db $06,$BB,$06,$5A,$BB,$06,$46,$BB,$06,$28,$BB,$00
DATA_sfx_script_BC:
DATA_sfx_script_CC:
	db $E0,$0C,$0C,$78,$9D,$E0,$17,$04,$78,$A9,$BB,$B7,$BE,$AF,$04,$5A
	db $B2,$04,$46,$98,$04,$28,$A8,$00,$00
DATA_sfx_script_B7:
	db $06,$00,$A4
DATA_sfx_script_67:
	db $E0,$12,$08,$78,$AB,$12,$B8,$10,$14,$28,$B8,$00
DATA_sfx_script_BE:
DATA_sfx_script_CE:
	db $06,$00,$A4
DATA_sfx_script_9C:
	db $E0,$12,$08,$78,$AF,$12,$BC,$10,$14,$28,$BC,$00
DATA_sfx_script_BF:
DATA_sfx_script_CF:
	db $06,$00,$A4
DATA_sfx_script_9D:
	db $E0,$12,$08,$78,$B2,$12,$BF,$10,$14,$28,$BF,$00
DATA_sfx_script_C0:
	db $06,$00,$A4
DATA_sfx_script_9E:
	db $E0,$12,$08,$78,$B5,$12,$C2,$10,$14,$28,$C2,$00
DATA_sfx_script_27:
	db $E0,$1D,$06,$5A,$B0,$B1,$B2,$B3,$06,$64,$B4,$B6,$B7,$BA,$06,$78
	db $BC,$BD,$BE,$BF,$06,$64,$C0,$24,$28,$C0,$00
DATA_sfx_script_B0:
	db $E0,$1D,$04,$00,$A4,$06,$5A,$A9,$AA,$AB,$AC,$06,$64,$AD,$AE,$B0
	db $B1,$06,$78,$B2,$B3,$B4,$B6,$06,$64,$B7,$24,$28,$B7,$00
DATA_sfx_script_30:
	db $E0,$1D,$06,$78,$BC,$BF,$BC,$BF,$BC,$BF,$BC,$BF,$06,$64,$BC,$BF
	db $BC,$BF,$12,$3C,$BF,$24,$28,$BF,$00
DATA_sfx_script_6A:
	db $E0,$02,$0C,$50,$B0,$B7,$00
DATA_sfx_script_6B:
	db $E0,$02,$0C,$50,$B4,$B7,$00
DATA_sfx_script_6C:
	db $E0,$02,$0C,$50,$BC,$B7,$00
DATA_sfx_script_31:
	db $E0,$05,$03,$00,$4C,$AD,$AB,$03,$18,$37,$A8,$A4,$03,$1F,$29,$A3
	db $9F,$03,$26,$00,$9D,$9A,$03,$4C,$00,$AD,$AB,$03,$37,$22,$A8,$A4
	db $03,$33,$29,$A3,$9F,$03,$00,$30,$9D,$9A,$03,$00,$4C,$AD,$AB,$03
	db $22,$37,$A8,$A4,$03,$33,$29,$A3,$9F,$03,$30,$00,$9D,$9A,$00,$12
	db $64,$F9,$90,$00,$12,$93,$18,$F1,$00,$16,$87
DATA_sfx_script_97:
	db $E0,$19,$24,$64,$B2,$12,$B2,$B2,$B2,$18,$B7,$B5,$B5,$B9,$60,$F9
	db $BB,$00,$60,$BB,$30,$F1,$00,$2E,$BB,$00
DATA_sfx_script_C7:
	db $E0,$19,$24,$64,$A3,$12,$A3,$A3,$A3,$18,$A6,$A4,$A4,$A9,$60,$F9
	db $AB,$00,$60,$AB,$30,$F1,$00,$2E,$AB,$00
DATA_sfx_script_C8:
	db $E0,$19,$24,$64,$AB,$12,$AB,$AB,$AB,$18,$AF,$AD,$AD,$B0,$60,$F9
	db $B2,$00,$60,$B2,$30,$F1,$00,$2E,$B2,$00
DATA_sfx_script_95:
	db $E0,$19,$18,$64,$B7,$0C,$B7,$B7,$B7,$10,$B7,$B4,$B5,$60,$B7,$00
DATA_sfx_script_C4:
	db $E0,$19,$18,$64,$B4,$0C,$B4,$B4,$B4,$10,$B4,$B0,$B2,$60,$B4,$00
DATA_sfx_script_C5:
	db $E0,$19,$18,$64,$B0,$0C,$B0,$B0,$B0,$10,$B0,$AB,$AE,$60,$B0,$00
DATA_sfx_script_70:
DATA_sfx_script_71:
DATA_sfx_script_72:
	db $E0,$0F,$1C,$00,$4B,$A4,$1C,$1E,$2D,$A8,$1C,$3C,$0F,$AC,$1C,$00
	db $4B,$A8,$1C,$1E,$2D,$AC,$1C,$3C,$0F,$B0,$E0,$19,$24,$64,$B3,$12
	db $B5,$24,$B7,$12,$BA,$60,$BC,$00
DATA_sfx_script_B8:
	db $E0,$0F,$0E,$00,$A4,$1C,$0F,$3C,$A6,$1C,$2D,$1E,$AA,$1C,$4B,$00
	db $AE,$1C,$0F,$3C,$AA,$1C,$2D,$1E,$AE,$0E,$4B,$00,$B2,$E0,$19,$24
	db $5A,$A4,$12,$A6,$24,$A8,$12,$A9,$60,$AB,$00
DATA_sfx_script_B9:
	db $E0,$0F,$1C,$00,$A4,$1C,$2D,$1E,$A2,$38,$0F,$3C,$A0,$1C,$2D,$1E
	db $A6,$1C,$0F,$3C,$A4,$E0,$19,$24,$5A,$AC,$12,$AE,$24,$B0,$12,$B2
	db $60,$B4,$00
DATA_sfx_script_BA:
	db $E0,$0F,$70,$00,$A4,$38,$00,$AC,$E0,$19,$24,$46,$9B,$12,$9D,$24
	db $9F,$12,$A2,$60,$A4,$00
DATA_sfx_script_90:
	db $E0,$05,$08,$6E,$95,$06,$00,$95,$18,$6E,$95,$00
DATA_sfx_script_93:
	db $E0,$05,$08,$78,$B5,$B9,$BC,$00
DATA_sfx_script_94:
	db $E0,$05,$08,$78,$B5,$B9,$BC,$C1,$BC,$B9,$18,$B5,$00
DATA_sfx_script_96:
	db $E0,$10,$08,$78,$B5,$B5,$C1,$08,$64,$B5,$B5,$C1,$08,$50,$B5,$B5
	db $C1,$08,$46,$B5,$B5,$C1,$00
DATA_sfx_script_9F:
	db $E0,$18,$06,$78,$9D,$06,$00,$A9,$06,$78,$9C,$00
DATA_sfx_script_01:
DATA_sfx_script_02:
DATA_sfx_script_8F:
	db $E0,$02,$10,$3C,$B4,$30,$B4,$00
DATA_sfx_script_B1:
	db $E0,$02,$08,$00,$B0,$10,$3C,$B0,$30,$B0,$00

; SFX instruments, in the format of DATA_title_screen_instrument_table's records; CODE_sfx_script_op_e0_set_instrument
; indexes them.
DATA_sfx_instrument_table:
	db $03,$FE,$F5,$B8,$03,$02
	db $10,$FE,$0A,$B8,$03,$00,$03,$FE,$11,$B8,$04,$00,$0B,$FE,$E0,$B8
	db $01,$E0,$10,$FE,$11,$B8,$03,$00,$06,$FE,$6A,$B8,$03,$00,$0E,$FE
	db $6A,$B8,$06,$00,$18,$FE,$6A,$B8,$05,$00,$11,$FE,$6A,$B8,$02,$00
	db $11,$FE,$00,$7F,$05,$00,$0F,$0E,$6A,$70,$03,$00,$0A,$FE,$E0,$70
	db $03,$74,$0D,$0E,$16,$7F,$01,$80,$0A,$B7,$10,$70,$01,$00,$0F,$F7
	db $6A,$70,$03,$00,$13,$FE,$94,$B8,$04,$F0,$14,$FF,$E0,$B8,$02,$70
	db $15,$FF,$E0,$B8,$02,$80,$16,$FF,$E0,$B8,$02,$30,$00,$FF,$E0,$B8
	db $02,$D6,$01,$FE,$E0,$B8,$03,$E0,$05,$FF,$E0,$B8,$03,$C0,$0C,$FF
	db $E0,$B8,$03,$D0,$07,$FF,$E0,$B8,$05,$40,$19,$F9,$E0,$B8,$03,$00
	db $0A,$BD,$40,$B8,$03,$74,$02,$FE,$E0,$B8,$04,$00,$17,$FE,$E0,$B8
	db $03,$00,$0D,$FE,$F3,$7F,$03,$00,$0E,$FE,$F5,$B8,$06,$00,$10,$CA
	db $D7,$B8,$04,$00,$0A,$BA,$4A,$70,$01,$00,$0A,$B8,$E0,$70,$02,$00

;---------------------------------------------------------------------------

CODE_voice14_fade_init:
	MOV A, #$80
	MOV Y, #$5C
	CALL CODE_spc_dsp_write
	MOV A, $03C3
	AND A, #$80
	BEQ CODE_1E72
	SET7 $4A
	MOV Y, #$4D
	CALL CODE_spc_dsp_write
CODE_1E72:
	MOV $05, #$00
	CLR7 $1A
	MOV X, #$0E
	MOV A, $021F
	CALL CODE_voice_set_instrument
	MOV A, #$00
	MOV $03C9, A
	MOV $D1, A
	MOV $AE, A
	MOV $9E, A
	MOV A, $03EE
	MOV $038F, A
	MOV A, $03EF
	MOV $028E, A
	RET

CODE_voice14_fade_start_envelope:
	MOV X, #$40
	MOV $9E, X
	MOV $03C9, X
	MOV A, #$00
	MOV $032E, A
	MOV X, $9E
	SETC
	SBC A, $030F
	CALL CODE_signed_divide_step
	MOV $031E, A
	MOV A, Y
	MOV $031F, A
CODE_voice14_fade_tick:
	MOV A, $9E
	BEQ CODE_voice14_fade_init
	CMP A, #$01
	BEQ CODE_voice14_fade_init
	MOV A, #$00
	MOV Y, #$03
	MOV X, #$0E
	DEC $9E
	CALL CODE_voice_lfo_init_inner
	MOV A, $030F
	MOV $032F, A
	MOV A, #$0A
	MOV $035F, A
	MOV $11, A
	MOV $10, #$00
	MOV X, #$0E
	CALL CODE_voice_volume_pan_write
	RET

;---------------------------------------------------------------------------

CODE_music_command_dispatch:
	MOV A, $03F8
	BEQ CODE_1EE4
	MOV $01, #$00
CODE_1EE4:
	MOV Y, $09
	CMP Y, $01
	BEQ CODE_1F01
	MOV A, $01
	MOV $05, A
	MOV $09, A
	BEQ CODE_voice14_fade_start_envelope
	MOV A, Y
	BEQ CODE_music_begin_fade_stop
	EOR A, $01
	AND A, #$E0
	BNE CODE_music_begin_fade_stop
	MOV A, $D1
	BNE CODE_music_start_new_song
	BRA CODE_music_start_set_instrument

CODE_1F01:
	MOV A, $01
	BNE CODE_1F0C
	MOV X, $03C9
	BEQ CODE_1F14
	BRA CODE_voice14_fade_tick

CODE_1F0C:
	MOV A, $D1
	BNE CODE_music_start_new_song
	MOV A, $05
	BNE CODE_music_stop_or_fadeout
CODE_1F14:
	RET

CODE_music_begin_fade_stop:
	MOV $D1, #$02
	MOV A, #$80
	MOV Y, #$5C
	CALL CODE_spc_dsp_write
	SET7 $1A
	MOV A, #$00
	MOV $028E, A
	MOV $AE, A
	MOV $038F, A
CODE_1F2B:
	RET

CODE_music_start_new_song:
	DBNZ $D1, CODE_1F2B
	CALL CODE_apply_voice7_instrument_preset
	MOV A, #$80
	CALL CODE_dsp_key_on_voice
	CLR7 $4A
	MOV A, $4A
	MOV Y, #$4D
	CALL CODE_spc_dsp_write
	MOV A, #$01
	BNE CODE_1F46
CODE_music_start_set_instrument:
	MOV A, #$30
CODE_1F46:
	MOV $AE, A
	MOV $AF, #$00
	MOV A, $05
	AND A, #$0F
	MOV X, A
	MOV A, DATA_voice7_preset_notes+x
	MOV $03CD, A
	MOV X, #$0E
	MOV $44, X
	CALL CODE_voice_portamento_kon_step
	RET

CODE_music_stop_or_fadeout:
	CLR7 $13
	MOV A, $AE
	BEQ CODE_music_alarm_alternating
	MOV X, #$0E
	CALL CODE_music_voice_engage_release
	MOV A, #$FF
	MOV $032F, A
	MOV $030F, A
	MOV A, #$0A
	MOV $035F, A
	MOV $033F, A
	MOV X, #$0E
	MOV A, $0331+x
	MOV Y, A
	MOV A, $0330+x
	MOVW $10, YA
	MOV A, #$0E
	CALL CODE_voice_volume_pan_write
	RET

CODE_music_alarm_alternating:
	MOV A, $05
	BPL CODE_1FA2
	MOV A, #$20
	MOV $AE, A
	MOV $AF, #$00
	INC $D4
	BBS0 $D4, CODE_1F9E
	MOV A, #$9F
	BNE CODE_1FB0
CODE_1F9E:
	MOV A, #$A3
	BNE CODE_1FB0
CODE_1FA2:
	MOV A, #$70
	MOV $AE, A
	MOV $AF, #$00
	MOV A, $18
	AND A, #$03
	OR A, $03CD
CODE_1FB0:
	MOV X, #$0E
	MOV $44, X
	CALL CODE_voice_portamento_kon_step
	RET

;---------------------------------------------------------------------------

CODE_apply_voice7_instrument_preset:
	MOV A, $05
	AND A, #$E0
	CLRC
	ROL A
	ROL A
	ROL A
	ROL A
	MOV X, A
	MOV Y, #$06
	MUL YA
	MOV X, A
	MOV Y, #$74
	MOV $12, #$04
CODE_1FCB:
	MOV A, DATA_voice7_instrument_preset_table+x
	CALL CODE_spc_dsp_write
	INC X
	INC Y
	DBNZ $12, CODE_1FCB
	MOV A, DATA_voice7_instrument_preset_table+x
	MOV $022F, A
	INC X
	MOV A, DATA_voice7_instrument_preset_table+x
	MOV $022E, A
	RET

; Voice 7's instruments: eight records as DATA_title_screen_instrument_table's, by port 1's top three bits
; (CODE_apply_voice7_instrument_preset); then the notes, by its low four (CODE_music_start_set_instrument).
DATA_voice7_instrument_preset_table:
	db $09,$00,$00,$E8,$03,$00,$17,$00,$00,$E8,$00,$70,$00,$00,$00,$E8
	db $08,$C0,$09,$00,$00,$E5,$01,$00,$00,$00,$00,$E8,$02,$C0,$17,$00
	db $00,$E8,$0C,$C0,$0A,$00,$00,$E8,$01,$40,$09,$00,$00,$20,$06,$C0
DATA_voice7_preset_notes:
	db $A4,$A6,$A7,$A8,$A6,$A7,$A8,$A9,$B0,$B0,$B0,$B0,$98,$98,$98,$98

;---------------------------------------------------------------------------

CODE_sfx_dispatch_with_priority:
	MOV X, $03
	MOV $11, X
	MOV A, DATA_sfx_priority_group_table-$01+x
	MOV $10, A
	XCN A
	AND A, #$0F
	ASL A
	MOV Y, A
	MOV A, $03A0+y
	BEQ CODE_2045
	MOV X, A
	MOV A, DATA_sfx_priority_group_table-$01+x
	SETC
	CMP A, $10
	BEQ CODE_2045
	BCC CODE_2045
	JMP CODE_music_return

CODE_2045:
	MOV A, $11
	MOV $03A0+y, A
	MOV $10, Y
	MOV A, #$01
	LSR $10
	BEQ CODE_2056
CODE_2052:
	ASL A
	DBNZ $10, CODE_2052
CODE_2056:
	MOV $03C1, A
	MOV $03C0, Y
	MOV A, $03C1
	OR A, $1A
	MOV $1A, A
	JMP CODE_sfx_arm_new_command

;---------------------------------------------------------------------------

CODE_sfx_mailbox_poll:
	MOV!Page0 A, $00F7
	CMP!Page0 A, $00F7
	BNE CODE_sfx_mailbox_poll
	MOV!Page0 $00F7, A
	MOV Y, A
	MOV A, $0B
	MOV $0B, Y
	CBNE $0B, CODE_207B
	MOV Y, #$00
CODE_207B:
	MOV $03, Y
	MOV A, $03
	BEQ CODE_2085
	CMP A, #$C0
	BCC CODE_20D5
CODE_2085:
	RET

CODE_sfx_cmd_enter_fade_mode:
	MOV A, #$00
	MOV $02B0, A
	MOV A, #$01
	MOV $02A1, A
	MOV A, #$FF
	MOV $B1, A
	MOV $02C1, A
	MOV A, #$F4
	MOV!Page0 $0000, A
	RET

CODE_sfx_cmd_leave_fade_mode:
	MOV A, #$00
	MOV $02B0, A
	MOV A, #$00
	MOV $02A1, A
	MOV A, #$00
	MOV $B1, A
	MOV $02C1, A
	MOV A, #$F6
	MOV!Page0 $0000, A
	RET

CODE_sfx_cmd_resume:
	MOV A, $03F8
	BEQ CODE_20D1
	MOV A, #$00
	MOV $03F8, A
	CALL CODE_music_volume_pop
	BRA CODE_20D1

CODE_sfx_cmd_pause:
	MOV A, $1A
	AND A, #$80
	EOR A, #$FF
	MOV $03F8, A
	MOV Y, #$5C
	CALL CODE_spc_dsp_write
CODE_20D1:
	MOV A, $03
	BRA CODE_sfx_arm_inner

CODE_20D5:
	JMP CODE_sfx_dispatch_with_priority

CODE_sfx_arm_new_command:
	CALL CODE_music_voice_release_echo_slot
	MOV X, $03C0
	MOV A, $03
	CMP A, #$01
	BEQ CODE_sfx_cmd_resume
	CMP A, #$02
	BEQ CODE_sfx_cmd_pause
CODE_sfx_arm_inner:
	MOV $03A0+x, A
	CMP A, #$70
	BCC CODE_20FA
	CMP A, #$72
	BCS CODE_20FA
	MOV A, #$F2
	MOV!Page0 $0000, A
	BRA CODE_2108

CODE_20FA:
	CMP A, #$21
	BNE CODE_2101
	CALL CODE_sfx_cmd_enter_fade_mode
CODE_2101:
	CMP A, #$22
	BNE CODE_2108
	CALL CODE_sfx_cmd_leave_fade_mode
CODE_2108:
	MOV A, #$03
	MOV $03A1+x, A
	MOV A, #$00
	MOV $0280+x, A
	MOV $A0+x, A
	MOV $0381+x, A
	MOV $02F0+x, A
	MOV A, $03C1
	OR!Page0 A, $0007
	MOV!Page0 $0007, A
	MOV A, $03C1
	MOV Y, #$5C
	CALL CODE_spc_dsp_write
	MOV A, $03A0+x
	MOV X, A
	MOV A, DATA_sfx_chain_table-$01+x
	MOV $03, A
	BNE CODE_20D5
	RET

;---------------------------------------------------------------------------

CODE_sfx_decode_dispatch:
	MOV!Page0 A, $0007
	MOV $03CE, A
	BEQ CODE_216B
	MOV X, #$0C
	MOV A, #$40
	MOV $03C1, A
	ASL $03CE
CODE_2149:
	ASL $03CE
	BCC CODE_2164
	MOV $03C0, X
	MOV A, X
	XCN A
	LSR A
	MOV $03C2, A
	MOV A, $03A1+x
	BNE CODE_216C
	MOV A, $03A0+x
	BEQ CODE_2164
	JMP CODE_sfx_script_step

CODE_2164:
	LSR $03C1
	DEC X
	DEC X
	BPL CODE_2149
CODE_216B:
	RET

CODE_216C:
	MOV $03C0, X
	MOV A, $03A1+x
	DEC A
	MOV $03A1+x, A
	BEQ CODE_sfx_load_seq_pointer
	JMP CODE_2164

CODE_sfx_load_seq_pointer:
	MOV A, $03A0+x
	ASL A
	MOV Y, A
	BCS CODE_sfx_load_seq_pointer_high
	MOV A, DATA_sfx_script_ptrs_00_7F+$01+y
	MOV $0391+x, A
	MOV $2D, A
	MOV A, DATA_sfx_script_ptrs_00_7F+y
	MOV $0390+x, A
	MOV $2C, A
	JMP CODE_2238

CODE_sfx_load_seq_pointer_high:
	MOV A, DATA_sfx_script_ptrs_80_CF+$01+y
	MOV $0391+x, A
	MOV $2D, A
	MOV A, DATA_sfx_script_ptrs_80_CF+y
	MOV $0390+x, A
	MOV $2C, A
	JMP CODE_2238

CODE_sfx_finalize_arm:
	MOV X, $03C0
	MOV A, $03A0+x
	CMP A, #$70
	BCC CODE_21BB
	CMP A, #$72
	BCS CODE_21BB
	MOV A, #$F3
	MOV!Page0 $0000, A
CODE_21BB:
	MOV A, #$00
	MOV $03A0+x, A
	MOV $A0+x, A
	MOV A, $03D0+x
	MOV $02F0+x, A
	MOV A, $03E0+x
	MOV $0381+x, A
	MOV A, $03E1+x
	MOV $0280+x, A
	MOV A, $1A
	SETC
	SBC A, $03C1
	MOV $1A, A
	MOV!Page0 A, $0007
	SETC
	SBC A, $03C1
	MOV!Page0 $0007, A
	MOV $44, X
	MOV A, $0211+x
	CALL CODE_voice_set_instrument
	MOV A, $03C1
	AND A, $03C3
	BEQ CODE_2211
	AND A, $4A
	BNE CODE_2211
	MOV A, $4A
	CLRC
	ADC A, $03C1
	MOV $4A, A
	MOV Y, #$4D
	CALL CODE_spc_dsp_write
if !Define_YI_Feature_CustomAudio == !FALSE
	MOV A, $03F3                               ; \ nothing else reads $03F3
	SETC                                      ; |
	SBC A, $03C1                              ; |
	MOV $03F3, A                              ; /
endif
CODE_2211:
	MOV X, $03C0
	RET

;---------------------------------------------------------------------------

CODE_sfx_finish_and_next_voice:
	CALL CODE_sfx_finalize_arm
	JMP CODE_2164

CODE_sfx_script_step:
	CALL CODE_music_voice_release_echo_slot
	MOV $03C0, X
	MOV A, $0391+x
	MOV Y, A
	MOV A, $0390+x
	MOVW $2C, YA
	MOV A, $03B0+x
	DEC A
	MOV $03B0+x, A
	BEQ CODE_sfx_script_step_after_advance
	JMP CODE_sfx_script_post_step

CODE_sfx_script_step_after_advance:
	INCW $2C
CODE_2238:
	MOV A, $03C0
	XCN A
	LSR A
	MOV $03C2, A
	MOV X, #$00
	MOV A, ($2C+x)
	BEQ CODE_sfx_finish_and_next_voice
	BMI CODE_sfx_script_dispatch_opcode
	MOV Y, $03C0
	MOV $03B1+y, A
	INCW $2C
	MOV A, ($2C+x)
	MOV $10, A
	BMI CODE_sfx_script_dispatch_opcode
	MOV Y, $03C2
	CALL CODE_spc_dsp_write
	MOV X, #$00
	INCW $2C
	MOV A, ($2C+x)
	BPL CODE_sfx_script_op_note_with_duration
	MOV X, A
	MOV A, $10
	MOV Y, $03C2
	INC Y
	CALL CODE_spc_dsp_write
	MOV A, X
	BRA CODE_sfx_script_dispatch_opcode

CODE_sfx_script_op_note_with_duration:
	MOV Y, $03C2
	INC Y
	CALL CODE_spc_dsp_write
	MOV X, #$00
	INCW $2C
	MOV A, ($2C+x)
CODE_sfx_script_dispatch_opcode:
	CMP A, #$E0
	BNE CODE_2285
	JMP CODE_sfx_script_op_e0_set_instrument

CODE_2285:
	CMP A, #$F9
	BEQ CODE_sfx_script_op_f9_key_on_pitched
	CMP A, #$F1
	BEQ CODE_sfx_script_op_f1_pitch_slide
	MOV X, $03C0
	MOV Y, A
	CALL CODE_spc_channel_note_decode
	MOV A, $03C1
	CALL CODE_dsp_key_on_voice
CODE_sfx_script_note_played:
	MOV X, $03C0
	MOV A, $03B1+x
	MOV $03B0+x, A
CODE_sfx_script_post_step:
	CLR7 $13
	MOV X, $03C0
	MOV A, $A0+x
	BEQ CODE_22B1
	CALL CODE_music_voice_engage_release
	BRA CODE_22C0

CODE_22B1:
	MOV A, #$02
	CMP A, $03B0+x
	BNE CODE_22C0
	MOV A, $03C1
	MOV Y, #$5C
	CALL CODE_spc_dsp_write
CODE_22C0:
	MOV X, $03C0
	MOV A, $2D
	MOV $0391+x, A
	MOV A, $2C
	MOV $0390+x, A
	JMP CODE_2164

CODE_sfx_script_op_f9_key_on_pitched:
	MOV X, #$00
	INCW $2C
	MOV A, ($2C+x)
	MOV X, $03C0
	MOV $44, X
	MOV Y, A
	CALL CODE_spc_channel_note_decode
	MOV A, $03C1
	CALL CODE_dsp_key_on_voice
CODE_sfx_script_op_f1_pitch_slide:
	MOV X, #$00
	INCW $2C
	MOV A, ($2C+x)
	MOV X, $03C0
	MOV $A1+x, A
	MOV X, #$00
	INCW $2C
	MOV A, ($2C+x)
	MOV X, $03C0
	MOV $A0+x, A
	PUSH A
	MOV X, #$00
	INCW $2C
	MOV A, ($2C+x)
	POP Y
	MOV X, $03C0
	MOV $44, X
	CALL CODE_voice_portamento_kon_step
	JMP CODE_sfx_script_note_played
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SfxCode)
CODE_sfx_script_op_e0_set_instrument:
	MOV X, #$00
	INCW $2C
	MOV A, ($2C+x)
	MOV Y, #$06
	MUL YA
	MOV $D2, #DATA_sfx_instrument_table&$FF
	MOV $D3, #DATA_sfx_instrument_table>>8
	ADDW YA, $D2
	MOVW $D2, YA
	MOV Y, #$00
	MOV A, $03C2
	OR A, #$04
	MOV X, A
	MOV $12, #$04
CODE_3E3E:
	MOV A, ($D2)+y
	PUSH Y
	PUSH X
	POP Y
	CALL CODE_spc_dsp_write
	PUSH Y
	POP X
	POP Y
	INC X
	INC Y
	DBNZ $12, CODE_3E3E
	MOV A, ($D2)+y
	MOV X, $03C0
	MOV $0221+x, A
	INC Y
	MOV A, ($D2)+y
	MOV $0220+x, A
	JMP CODE_sfx_script_step_after_advance

;---------------------------------------------------------------------------

CODE_music_voice_engage_release:
	SET7 $13
	MOV A, #$60
	MOV Y, #$03
	DEC $A0+x
	CALL CODE_voice_lfo_init_inner
	MOV A, $0361+x
	MOV Y, A
	MOV A, $0360+x
	MOVW $10, YA
	MOV $47, #$00
	JMP CODE_spc_pitch_table_interpolate

;---------------------------------------------------------------------------

CODE_dsp_key_on_voice:
	PUSH A
	MOV Y, #$5C
	MOV A, #$00
	CALL CODE_spc_dsp_write
	POP A
	MOV Y, #$4C
	JMP CODE_spc_dsp_write

;---------------------------------------------------------------------------

if !Define_YI_Feature_CustomAudio == !FALSE
; No caller: nothing calls CODE_music_volume_push_and_duck by label or address.
CODE_music_volume_push_and_duck:
	MOV A, $03F1
	BNE CODE_3EA5
	MOV A, $59
	MOV $03F1, A
	MOV A, #$88
	MOV $59, A
	RET

;---------------------------------------------------------------------------

endif
CODE_music_volume_pop:
	MOV A, $03F1
	BEQ CODE_3EA5
	MOV A, $03F1
	MOV $59, A
	MOV A, #$00
	MOV $03F1, A
CODE_3EA5:
	RET

;---------------------------------------------------------------------------

CODE_music_voice_release_echo_slot:
	MOV A, $03C1
	AND A, $4A
	BEQ CODE_music_return
	MOV A, $4A
	SETC
	SBC A, $03C1
	MOV $4A, A
	MOV Y, #$4D
	CALL CODE_spc_dsp_write
CODE_music_return:
	RET
%SPCDataBlockEnd()

if !Define_YI_Feature_CustomAudio == !TRUE
	%EndSPCUploadAndJumpToEngine(CODE_spc_engine_boot)	; the engine's stream ends: the title's follows
	%TitleInstrumentTable()
endif

%SPCDataBlockStart(!ARAM_SPC_TitleSongData)
	incsrc "Music/TitleSong.asm"
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_SongPointers)
DATA_title_screen_song_pointers:
	dw DATA_title_song_01,DATA_title_song_02,DATA_title_song_03
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_TblSampleDir)
DATA_title_screen_sample_directory:
	dw DATA_4000	:	dw DATA_4000+$0024
	dw DATA_title_screen_sample_01	:	dw DATA_title_screen_sample_01+$001B
	dw DATA_title_screen_sample_02	:	dw DATA_title_screen_sample_02+$09AB
	dw DATA_title_screen_sample_03	:	dw DATA_title_screen_sample_03+$0171
	dw DATA_title_screen_sample_04	:	dw DATA_title_screen_sample_04+$041D
	dw DATA_title_screen_sample_05	:	dw DATA_title_screen_sample_05+$001B
	dw DATA_title_screen_sample_06	:	dw DATA_title_screen_sample_06+$0120
	dw DATA_title_screen_sample_07	:	dw DATA_title_screen_sample_07+$0B91
	dw DATA_title_screen_sample_08	:	dw DATA_title_screen_sample_08+$0345
	dw DATA_title_screen_sample_09	:	dw DATA_title_screen_sample_09+$041D
	dw DATA_title_screen_sample_0_a	:	dw DATA_title_screen_sample_0_a+$03D5

	%FREE_BYTES(DATA_title_screen_sample_directory+$2C, 4, $FF)
%SPCDataBlockEnd()

%SPCDataBlockStart(!ARAM_SPC_TitleSamples)
DATA_4000:
	incbin "Samples/TitleScreen/00.brr"

DATA_title_screen_sample_01:
	incbin "Samples/TitleScreen/01.brr"

DATA_title_screen_sample_02:
	incbin "Samples/TitleScreen/02.brr"

DATA_title_screen_sample_03:
	incbin "Samples/TitleScreen/03.brr"

DATA_title_screen_sample_04:
	incbin "Samples/TitleScreen/04.brr"

DATA_title_screen_sample_05:
	incbin "Samples/TitleScreen/05.brr"

DATA_title_screen_sample_06:
	incbin "Samples/TitleScreen/06.brr"

DATA_title_screen_sample_07:
	incbin "Samples/TitleScreen/07.brr"

DATA_title_screen_sample_08:
	incbin "Samples/TitleScreen/08.brr"

DATA_title_screen_sample_09:
	incbin "Samples/TitleScreen/09.brr"

DATA_title_screen_sample_0_a:
	incbin "Samples/TitleScreen/0A.brr"
%SPCDataBlockEnd()

%EndSPCUploadAndJumpToEngine(CODE_spc_engine_boot)
