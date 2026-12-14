;#############################################################################################################
;# ARAM_Map_YI.asm -- SPC700 sound-engine ARAM ($00:0000-$00:FFFF) memory map.
;#
;# This file documents the ARAM layout used by the YI sound engine at
;# `yi/src/YI/SPC700/SPC700_Engine_YI.asm`. ARAM is the 64 KB working memory of
;# the S-SMP (Sony SPC700 CPU + S-DSP). The engine + active song + samples
;# all live here; the SNES side fills it via the IPL-ROM upload protocol
;# (see `yi/src/YI/Banks/Bank50.asm` for `YI_SPCEngine` + the per-bank upload
;# code in `yi/src/YI/SPC700/*SampleBank.asm`).
;#
;# Region map at a glance:
;#   $0000-$00DF   Engine zero-page (work registers + per-channel state head).
;#   $00E0-$00EF   Not used by the stock engine (boot clears $00-$DF only); custom-audio's.
;#   $00F0-$00FF   S-SMP hardware regs (TEST/CONTROL/DSPADDR/DSPDATA/CPUIO/TIMER/COUNTER).
;#                 Already defined in global/HardwareRegisters/SPC700.asm; not duplicated here.
;#   $0100-$01FF   Engine stack (from $01CF down) + page-1 channel state (vibrato fade count).
;#   $0200-$02FF   Per-channel state table 1 (16 fields x 8 voices x 2 bytes).
;#   $0300-$03FF   Per-channel state table 2 (more per-voice state + engine flags).
;#   $0400-$0EA2   Engine code.
;#   $0EB0-$230D   SFX: priorities, script pointers, scripts, DATA_sfx_instrument_table,
;#                 DATA_voice7_instrument_preset_table, then the sound code. Under
;#                 custom-audio the block follows the engine code, which is longer.
;#   $230E-$264B   Never written.
;#   $264C-$2BFA   Overworld songs (music blocks $1C and $2E).
;#   $2BFB-$2BFF   Never written.
;#   $2C00-$3BFF   Echo buffer: ESA = $3C - 8*EDL (CODE_music_dsp_echo_commit), and every
;#                 stock song that turns echo on sets EDL 2. Boot sets EDL 1 ($3400-$3BFF)
;#                 with echo writes off.
;#   $3C00-$3C6F   DSP sample directory (BRR start/loop pointers, 4 bytes per entry).
;#   $3D00-$3DA7   N-SPC instrument table, 6-byte records (SRCN, ADSR1, ADSR2, GAIN, pitch
;#                 multiplier hi, lo); each music block uploads its own.
;#   $3E20-$3EBA   More engine code (the SFX instrument opcode).
;#   $3EBB-$3F89   SFX chain table (207 bytes).
;#   $3FE8-$3FFF   Note gate lengths ($3FE8, 8) and velocities ($3FF0, 16).
;#   $4000-$CFDF   BRR samples: the global pack to $B95F, a level pack from $B960.
;#   $D000-$FF8F   Song data.
;#   $FF90-$FFB5   Song pointers, a word per music ID $01-$13.
;#   That is the stock layout. Under custom-audio the build plans its own (AudioLayout/Layout.asm, from
;#   yi_tools/audio_plan.py): everything after the SFX block moves. docs/yi/audio-layout.md has both.
;#   What each upload writes, and how ARAM builds up over the route, is in
;#   docs/yi/engine-core.md (SPC700 upload protocol).
;#
;# Lookup conventions in this file:
;#   !ARAM_SPC_*    SPC engine zero-page work bytes, page-0 ($00-$FF) scratch
;#   !ARAM_SPC_Ch*  Per-channel state (indexed with X = 2*voice; X = 0..$E)
;#   !ARAM_SPC_Tbl* ARAM data tables (sample directory, instruments, SFX chain, note tables)
;#
;# Every pass sees these defines (they come in through the ROM map). The engine
;# addresses its state by number (`MOV $43, A`), which these defines name for
;# the reader; the layout defines at the end are what the sound passes place
;# their chunks by, and the custom-audio state is addressed by its defines.
;#############################################################################################################

;-------------------------------------------------------------------------
; Page 0: engine zero-page work registers ($0000-$00DF).
;-------------------------------------------------------------------------

; $0000-$0003: previously-seen value of SNES->SPC ports 0-3 (echoed back as ACK).
!ARAM_SPC_PortInPrev0 = $0000
!ARAM_SPC_PortInPrev1 = $0001
!ARAM_SPC_PortInPrev2 = $0002
!ARAM_SPC_PortInPrev3 = $0003

; $0004-$0007: current shadow of SNES->SPC ports 0-3 ($04 = music command,
; $05/$06 = SFX low/priority, $07 = volume / aux).
!ARAM_SPC_PortInCurr0 = $0004
!ARAM_SPC_PortInCurr1 = $0005
!ARAM_SPC_PortInCurr2 = $0006
!ARAM_SPC_PortInCurr3 = $0007

; $0008-$000B: last-dispatched snapshot of ports 0-3 (used for edge-detect
; on port 0 music-command mailbox in CODE_spc_port_read_edge).
!ARAM_SPC_PortInLastDispatched0 = $0008
!ARAM_SPC_PortInLastDispatched1 = $0009
!ARAM_SPC_PortInLastDispatched2 = $000A
!ARAM_SPC_PortInLastDispatched3 = $000B

!ARAM_SPC_SongStartCountdown   = $000C
!ARAM_SPC_PitchWorkLo          = $0010
!ARAM_SPC_PitchWorkHi          = $0011
!ARAM_SPC_BitFlagScratch_12    = $0012
!ARAM_SPC_BitFlagScratch_13    = $0013
!ARAM_SPC_DspWriteScratch_14   = $0014
!ARAM_SPC_DspWriteScratch_15   = $0015
!ARAM_SPC_DspWriteScratch_16   = $0016
!ARAM_SPC_DspWriteScratch_17   = $0017
!ARAM_SPC_FadeResidualLo       = $0018
!ARAM_SPC_FadeResidualHi       = $0019
!ARAM_SPC_SfxLockMask          = $001A    ; bitmask of channels currently locked by SFX

!ARAM_SPC_GlobalSeqPtrLo       = $0040
!ARAM_SPC_GlobalSeqPtrHi       = $0041
!ARAM_SPC_GlobalLoopCount      = $0042
!ARAM_SPC_SubTickAccum         = $0043    ; +=  $38 * Y each loop; overflow drives music-tick
!ARAM_SPC_XSave                = $0044
; $45-$4E: DSP register shadows, written to the DSP each main-loop pass through
; DATA_spc_dsp_shadow_indices / DATA_spc_dsp_shadow_src_addrs.
!ARAM_SPC_DspKonShadow         = $0045    ; KON; cleared after each flush
!ARAM_SPC_DspKofShadow         = $0046    ; KOF; cleared after each flush
!ARAM_SPC_CurrentChannelBit    = $0047    ; rotating ($01, $02, ..., $80) inside 8-voice walk
!ARAM_SPC_DspFlgShadow         = $0048    ; FLG: bit 5 echo writes off, bits 0-4 noise clock
!ARAM_SPC_DspNonShadow         = $0049    ; NON
!ARAM_SPC_DspEonShadow         = $004A    ; EON (see CODE_music_voice_release_echo_slot)
!ARAM_SPC_DspPmonShadow        = $004B    ; PMON; no code writes it, so it stays 0
!ARAM_SPC_EchoSettleCount      = $004C    ; counts up to $4D after an EDL change; the echo
                                          ; shadows flush only once it equals $4D, FLG only
                                          ; while bit 7 is clear
!ARAM_SPC_DspEdlShadow         = $004D    ; EDL, set by $F7 (CODE_music_dsp_echo_commit)
!ARAM_SPC_DspEfbShadow         = $004E    ; EFB, set by $F7

!ARAM_SPC_GlobalTranspose      = $0050
!ARAM_SPC_TempoAccum           = $0051    ; $51 += $53 * Y per loop
!ARAM_SPC_TempoAccumHi         = $0052
!ARAM_SPC_TempoMaster          = $0053    ; $10 at boot

; $0054-$0057: tempo fade ($E8, port-0 $F4/$F5), ticked by CODE_music_tempo_fade_tick.
!ARAM_SPC_TempoFadeCounter = $0054
!ARAM_SPC_TempoFadeTarget = $0055
!ARAM_SPC_TempoFadeStepLo = $0056
!ARAM_SPC_TempoFadeStepHi = $0057

; $0058-$005D: master volume ($E5) and its fade ($E6), ticked by
; CODE_music_master_volume_fade_tick.
!ARAM_SPC_MasterVolumeLo = $0058
!ARAM_SPC_MasterVolume = $0059
!ARAM_SPC_MasterVolumeFadeCounter = $005A
!ARAM_SPC_MasterVolumeFadeTarget = $005B
!ARAM_SPC_MasterVolumeFadeStepLo = $005C
!ARAM_SPC_MasterVolumeFadeStepHi = $005D
!ARAM_SPC_KonEdgeFiredAny = $005E
!ARAM_SPC_DrumInstBase = $005F          ; added to instruments >= $CA

!ARAM_SPC_EchoVolLLo = $0060
!ARAM_SPC_EchoVolLHi = $0061
!ARAM_SPC_EchoVolRLo = $0062
!ARAM_SPC_EchoVolRHi = $0063
!ARAM_SPC_EchoVolSlideStepLo = $0064
!ARAM_SPC_EchoVolSlideStepHi = $0065
!ARAM_SPC_EchoVolSlideCounter = $0068

; Custom-audio's page-0 state, which the stock engine never reads or writes (docs/yi/audio-custom-driver.md),
; written with two digits so the engine addresses it as direct page.
!ARAM_SPC_ChCustomAdsr1            = $1C      ; per voice (X = 2*voice): $FE's ADSR1, ADSR2 at $1D+x
!ARAM_SPC_ChCustomAdsr2            = $1D
!ARAM_SPC_CustomEchoEndPage        = $D5      ; the page the echo buffer ends at ($FB $00)
!ARAM_SPC_CustomKeyOffTick         = $D6      ; a ringing note keys off with this many ticks left
!ARAM_SPC_CustomScratch            = $D7
!ARAM_SPC_ChCustomLegatoHeld       = $81      ; per voice: its bit when legato holds the ringing note
                                          ; over the next, whose key-on is then dropped
!ARAM_SPC_ChCustomFlags            = $E0      ; per voice: bit 0 legato, bit 7 the $FE envelope stands in
!ARAM_SPC_ChCustomAmplify          = $E1      ; per voice: $FC's amplify, 0 for none

; -- Per-channel state head -- $30..$C1 (X = 0..$E for voices 0..7).
;
;   $30+x, $31+x   sequence pointer (lo/hi)
;   $70+x          duration remaining (ticks)
;   $71+x          gate remaining (MUL YA hi byte; KOFF when 0)
;   $80+x          track-loop DBNZ counter
;   $90+x          volume fade counter ($EE)
;   $91+x          pan fade counter ($E2)
;   $A0+x, $A1+x   pitch slide state (steps remaining + pre-delay)
;   $B0+x, $B1+x   vibrato delay count / depth ($E3)
;   $C0+x, $C1+x   tremolo delay count / depth ($EB)
;   $0100+x        vibrato fade count ($F0; page-1, indexed via SETP/CLRP)
;
; (These are not given individual !-defines to keep the file readable; the
; engine asm uses `$30+x`-style direct indexing.)

;-------------------------------------------------------------------------
; Page 2 ($0200-$02FF): per-channel state table 1.
;
; Each row holds one field across all 8 voices (X = 0..$E in stride 2).
; Cleared by CODE_spc_clear_shadow_table_0200_loop at boot.
;-------------------------------------------------------------------------

!ARAM_SPC_ChNoteDurLo              = $0200
!ARAM_SPC_ChGateFactor             = $0201
!ARAM_SPC_ChNoteVolume             = $0210
!ARAM_SPC_ChInstrument             = $0211
!ARAM_SPC_ChPitchMultiplierLo      = $0220    ; the instrument record's last byte
!ARAM_SPC_ChPitchMultiplierHi      = $0221
!ARAM_SPC_ChTrackLoopTargetPtrLo   = $0230
!ARAM_SPC_ChTrackLoopTargetPtrHi   = $0231
!ARAM_SPC_ChSubroutineReturnPtrLo  = $0240
!ARAM_SPC_ChSubroutineReturnPtrHi  = $0241
!ARAM_SPC_ChPanLevel               = $0250    ; DATA_pan_table value last written
!ARAM_SPC_ChOuterCallCount         = $0251    ; custom-audio: a nested call's outer subroutine,
!ARAM_SPC_ChOuterCallStartLo       = $0260    ; its remaining count (0 for none), start
!ARAM_SPC_ChOuterCallStartHi       = $0261
!ARAM_SPC_ChOuterCallReturnLo      = $0270    ; and return
!ARAM_SPC_ChOuterCallReturnHi      = $0271
!ARAM_SPC_ChPitchEnvelopeLength    = $0280    ; $F1/$F2
!ARAM_SPC_ChPitchEnvelopeDelay     = $0281
!ARAM_SPC_ChPitchEnvelopeMode      = $0290    ; $00 = from ($F2), $01 = to ($F1)
!ARAM_SPC_ChPitchEnvelopeSemitones = $0291
!ARAM_SPC_ChVibratoPhase           = $02A0
!ARAM_SPC_ChVibratoRate            = $02A1
!ARAM_SPC_ChVibratoDelay           = $02B0
!ARAM_SPC_ChVibratoFadeLength      = $02B1
!ARAM_SPC_ChVibratoFadeStep        = $02C0
!ARAM_SPC_ChVibratoDepth           = $02C1
!ARAM_SPC_ChTremoloPhase           = $02D0
!ARAM_SPC_ChTremoloRate            = $02D1
!ARAM_SPC_ChTremoloDelay           = $02E0
!ARAM_SPC_ChCustomGain             = $02E1    ; custom-audio: $FE's GAIN
!ARAM_SPC_ChTranspose              = $02F0    ; $EA, in semitones

;-------------------------------------------------------------------------
; Page 3 ($0300-$03FF): per-channel state table 2 + engine flags.
;
; Cleared by CODE_spc_clear_shadow_table_0300_loop at boot.
;-------------------------------------------------------------------------

!ARAM_SPC_ChBasePitchLo            = $0360
!ARAM_SPC_ChBasePitchHi            = $0361
!ARAM_SPC_ChPitchInterpLo          = $0370
!ARAM_SPC_ChPitchInterpHi          = $0371
!ARAM_SPC_ChPendingBasePitchLo     = $0380
!ARAM_SPC_ChPendingBasePitchHi     = $0381
!ARAM_SPC_EchoSettleToggle         = $03C7    ; $4C steps on every second tick
!ARAM_SPC_EngineFadeOutCount       = $03CA    ; port-0 $F1: the song stops at 0
!ARAM_SPC_EngineQueuedSfxBitmap    = $03CE
!ARAM_SPC_EngineSavedTempo         = $03CF    ; the last $E7's tempo, restored by port-0 $F6
!ARAM_SPC_EngineSavedMasterVolume  = $03F1    ; port-0 $F2 saves it, $F3 restores it
!ARAM_SPC_EnginePaused             = $03F8    ; sound $02 sets it and the music halts; $01 clears it

;-------------------------------------------------------------------------
; The layout: where the sound passes put what another pass, the engine's code or a music block finds by
; address. Each pass's chunks start at these. What may move is in AudioLayout/Layout.asm, from the include
; path: the cartridge's in Features/Defaults/, or a custom-audio build's own (docs/yi/audio-layout.md).
;-------------------------------------------------------------------------

!ARAM_SPC_EngineCode = $0400       ; the engine's code from its boot, where every stream's end word jumps
!ARAM_SPC_SfxBlock = $0EB0         ; the SFX tables, scripts and code (DATA_sfx_priority_group_table);
                                   ; under custom-audio they follow the engine's code
!ARAM_SPC_BowserDirEntry = $14     ; the Bowser pack's first entry, over the global pack's from there
!ARAM_SPC_LevelDirEntry = $18      ; a level pack's first entry, the global pack's last plus one

incsrc "AudioLayout/Layout.asm"

assert !ARAM_SPC_TblSampleDir&$FF == 0, "The sample directory must start a page: DSP register DIR is its page."
assert !ARAM_SPC_TblSampleDir+4*!ARAM_SPC_LevelDirEntry <= !ARAM_SPC_TblInstruments, "The level pack's directory entries run into the instrument table."
assert !ARAM_SPC_TblInstruments < !ARAM_SPC_TblInstrumentsEnd, "The instrument table has no room."
