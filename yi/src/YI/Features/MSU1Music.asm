;#############################################################################################################
;# MSU1Music.asm -- MSU-1 music: one song ID of a setting played as an audio track of the MSU-1 device, in the
;# sound chip's song's place (docs/yi/msu1.md#tracks).
;#
;# Included by Banks/Bank00.asm when !Define_YI_Feature_MSU1Music is on, as the last !MSU1Music_ReservedBytes of
;# bank $00's free bytes before UNK_00FFA0: inside the block CODE_yi_reset copies to work RAM ($00:C000-$FFFF to
;# $7E:C000), so the NMI's tail runs this code from its copy while the SuperFX holds the ROM, as it runs its own.
;# Code there is assembled at its bank $00 address and runs at the same 16-bit address in bank $7E: a JMP.w or
;# JSR.w from the tail reaches it, and the data it reads and writes is addressed long, in bank $7E
;# (!MSU1Music_WRAM). The device's registers are addressed long too: in interrupt mode $06 with $098E set the
;# tail runs with data bank $7E, where an absolute $2000 is work RAM.
;#
;# The track table (MSU1Music/Tracks.asm on the include path: the build's own, written by yi_tools/msu_music.py,
;# or the source's, in Features/Defaults/, with no track) has a column per music setting $00-$3F: the song ID the
;# track of the setting's song set plays in place of, and that track. The key is the setting the game holds when
;# it asks, !RAM_YI_Global_MusicHeaderMirrorLo less one, with the song's ID, the one its level starts with or one
;# asked for later. A song set of a track alone on $0E, $0F or an added music ID, $14-$3F, plays among a stock
;# setting's songs: MSU1Music/Settings.asm (Features_YI.asm) gives its setting that one's row and entry song, and
;# the item flag the song set says.
;#
;# The hooks, each over stock instructions with NOP padding, so nothing in bank $00 moves:
;# - CODE_play_music_track (a JMP.w to CODE_MSU1Music_Play): every song and command the game sends to port 0.
;# - CODE_handle_sound (a JMP.w to CODE_MSU1Music_Frame): once a frame, the track's load, fade and duck.
;# - CODE_00C067, the port 3 write (a JMP.w to CODE_MSU1Music_Sound): pause, unpause and the transform's duck.
;# - CODE_upload_music_data's port clear (a JSL.l to CODE_MSU1Music_Upload, which runs from the ROM, in the
;#   main thread): a new setting stops the track and clears the state.
;#
;# The state is bytes of this block in its work RAM copy: CODE_0082D0 clears below $7E:C000 only, so they keep
;# their value across its clears, and the copy at reset starts them at 0. Nothing else writes the block's copy.
;#############################################################################################################

incsrc "../../Global/HardwareRegisters/MSU1.asm"

; The settings the table has a column for, $00-$3F: a level header's, the game's own, which have no track, and
; the added music IDs (yi_tools.msu_music.COLUMNS). At most $40: CODE_MSU1Music_Play doubles an index into
; MSU1Music_Levels, two columns of them, in 8 bits.
!MSU1Music_Settings = $40
assert !MSU1Music_Settings <= $40, "MSU-1 music's columns are over the 64 its 8-bit indexes reach."

; What a block address adds to be its work RAM copy's.
!MSU1Music_WRAM = $7E0000-(YI_MainRAMCodeBlock&$FF0000)

; The phases of the track.
!MSU1Music_Idle = $00						; none, or one the chip plays in its place
!MSU1Music_Loading = $01					; its track written; waiting on audio busy
!MSU1Music_Playing = $02
!MSU1Music_Fading = $03

; The transform's sound (!Define_YI_SoundID70_Transforming, !Define_YI_SoundID71_TransformingCh1) ducks the
; chip's music for the sound's length; a track is ducked for as many frames, to the share of its volume the
; table gives (yi_tools.msu_music.DUCK_LEVEL). A fade's steps take yi_tools.msu_music.FADE_FRAMES frames.
!MSU1Music_DuckFrames = 208

; The state, in work RAM.
!RAM_MSU1Music_Phase = MSU1Music_Phase+!MSU1Music_WRAM
!RAM_MSU1Music_Paused = MSU1Music_Paused+!MSU1Music_WRAM
!RAM_MSU1Music_Request = MSU1Music_Request+!MSU1Music_WRAM
!RAM_MSU1Music_Sent = MSU1Music_Sent+!MSU1Music_WRAM
!RAM_MSU1Music_Setting = MSU1Music_Setting+!MSU1Music_WRAM
!RAM_MSU1Music_DuckTimer = MSU1Music_DuckTimer+!MSU1Music_WRAM
!RAM_MSU1Music_Volume = MSU1Music_Volume+!MSU1Music_WRAM
!RAM_MSU1Music_Step = MSU1Music_Step+!MSU1Music_WRAM

MSU1Music_Block:

;---------------------------------------------------------------------------
; CODE_MSU1Music_Upload -- stops the track and clears the state: JSLed from
; CODE_upload_music_data where it clears the ports for a new setting, in place
; of its REP #$20 : STZ.w !RAM_YI_Global_PlayMusicLo, which it runs. Runs
; from the ROM, in the main thread, the reset's before the block is copied
; included (the copy then starts the state at 0 again).
;
; INPUTS:   M 8-bit.
; OUTPUTS:  M 16-bit; !RAM_YI_Global_PlayMusicLo cleared.
; MODIFIES: A.
;---------------------------------------------------------------------------
CODE_MSU1Music_Upload:
	LDA.b #$00
	STA.l !REGISTER_MSU1_Write_AudioFlags
	STA.l !RAM_MSU1Music_Phase
	STA.l !RAM_MSU1Music_Paused
	STA.l !RAM_MSU1Music_Request
	STA.l !RAM_MSU1Music_Sent
	STA.l !RAM_MSU1Music_DuckTimer
	REP.b #$20
	STZ.w !RAM_YI_Global_PlayMusicLo
	RTL

;---------------------------------------------------------------------------
; CODE_MSU1Music_Play -- what goes to port 0: JMPed from
; CODE_play_music_track in the NMI's tail, in place of its stores, which it
; ends with before it jumps on to CODE_handle_sound.
;
; Acts on a new value only, as the sound engine does: the value held over
; frames is the one request, and 0 between two counts them as two. A song
; the table maps for the setting writes its track, and the chip is sent
; $F0 in its place, which stops its music and leaves its sound effects;
; the track starts once loaded (CODE_MSU1Music_Frame). The same song asked
; again restarts it. $F1 fades a playing track; any other value stops the
; track. Every value but a mapped song goes to the chip as it is. What was
; sent for a request is kept, so the request held sends it again.
;
; INPUTS:   A = the value: !RAM_YI_Global_PlayMusicLo, or 0 once the engine
;           echoes the last; M, X 8-bit; D $0000.
; OUTPUTS:  port 0 and !RAM_YI_Global_PreviousMusicLo the value sent;
;           !RAM_YI_Global_PlayMusicLo cleared.
; MODIFIES: A, X, Y.
;---------------------------------------------------------------------------
CODE_MSU1Music_Play:
	CMP.b #$00
	BEQ.b .Zero
	CMP.l !RAM_MSU1Music_Request
	BNE.b .New
	LDA.l !RAM_MSU1Music_Sent			; the request held: what was sent for it
	BRA.b .Send

.Zero:
	STA.l !RAM_MSU1Music_Request
	BRA.b .Pass

.New:
	STA.l !RAM_MSU1Music_Request
	TAY
	LDX.w !RAM_YI_Global_MusicHeaderMirrorLo
	DEX						; the setting; 0 in the mirror, none
	CPX.b #!MSU1Music_Settings
	BCS.b .Other
	CMP.l MSU1Music_Songs+!MSU1Music_WRAM,x
	BEQ.b .Track
.Other:
	LDA.l !RAM_MSU1Music_Phase
	BEQ.b .PassY
	CPY.b #!Define_YI_MusicID_FadeMusicCommand
	BNE.b .Stop
	CMP.b #!MSU1Music_Fading
	BEQ.b .PassY					; already fading
	CMP.b #!MSU1Music_Playing
	BEQ.b .Fade
.Stop:
	LDA.b #$00
	STA.l !REGISTER_MSU1_Write_AudioFlags
	STA.l !RAM_MSU1Music_Phase
	STA.l !RAM_MSU1Music_Paused
	STA.l !RAM_MSU1Music_DuckTimer
.PassY:
	TYA
.Pass:
	STA.l !RAM_MSU1Music_Sent
.Send:
	STA.w !REGISTER_APUPort0
	STA.b !RAM_YI_Global_PreviousMusicLo
	STZ.b !RAM_YI_Global_PlayMusicLo
	JMP.w CODE_handle_sound

.Track:
	TXA
	STA.l !RAM_MSU1Music_Setting
	LDA.l MSU1Music_Tracks+!MSU1Music_WRAM,x
	STA.l !REGISTER_MSU1_Write_AudioTrackLo
	LDA.b #$00
	STA.l !REGISTER_MSU1_Write_AudioTrackHi		; loads it; a playing track stops, the same one restarts
	STA.l !RAM_MSU1Music_Paused
	STA.l !RAM_MSU1Music_DuckTimer
	LDA.b #!MSU1Music_Loading
	STA.l !RAM_MSU1Music_Phase
	LDA.b #!Define_YI_MusicID_StopMusicCommand
	BRA.b .Pass

; A fade from the volume heard, ducked or not, over yi_tools.msu_music.FADE_FRAMES frames.
.Fade:
	LDA.l !RAM_MSU1Music_Setting
	TAX
	LDA.l !RAM_MSU1Music_DuckTimer
	BEQ.b .Full
	TXA
	CLC
	ADC.b #!MSU1Music_Settings			; the ducked column
	TAX
	LDA.b #$00
	STA.l !RAM_MSU1Music_DuckTimer
.Full:
	LDA.l MSU1Music_Levels+!MSU1Music_WRAM,x
	XBA
	LDA.b #$00
	REP.b #$20
	STA.l !RAM_MSU1Music_Volume			; 8.8: the level, no fraction
	TXA
	ASL
	TAX
	LDA.l MSU1Music_Steps+!MSU1Music_WRAM,x
	STA.l !RAM_MSU1Music_Step
	SEP.b #$20
	LDA.b #!MSU1Music_Fading
	STA.l !RAM_MSU1Music_Phase
	BRA.b .PassY

;---------------------------------------------------------------------------
; CODE_MSU1Music_Frame -- once a frame: JMPed from CODE_handle_sound in the
; NMI's tail, in place of its port 1 write, which it runs first; then, with
; a track loading, fading or ducked, a step of it; it jumps on to
; CODE_00C032. With none, the cost is a load and a branch.
;
; Loading: once audio busy is clear, a missing track has the chip sent the
; song after all (the set has it), and a present one its volume and control
; written. Fading: the volume steps down, and at 0 the track stops. Ducked:
; the volume is restored when the timer runs out. A paused track waits.
;
; INPUTS:   M, X 8-bit; D $0000.
; OUTPUTS:  port 1 the voice-7 preset; $51 cleared.
; MODIFIES: A, X.
;---------------------------------------------------------------------------
CODE_MSU1Music_Frame:
	LDA.b $51
	STA.w !REGISTER_APUPort1
	STZ.b $51
	LDA.l !RAM_MSU1Music_Phase
	BNE.b .Work
.Done:
	JMP.w CODE_00C032

.Work:
	CMP.b #!MSU1Music_Loading
	BEQ.b .Loading
	LDA.l !RAM_MSU1Music_Paused
	BNE.b .Done
	LDA.l !RAM_MSU1Music_Setting
	TAX
	LDA.l !RAM_MSU1Music_Phase
	CMP.b #!MSU1Music_Fading
	BEQ.b .Fading
	LDA.l !RAM_MSU1Music_DuckTimer
	BEQ.b .Done
	DEC
	STA.l !RAM_MSU1Music_DuckTimer
	BNE.b .Done
	LDA.l MSU1Music_Levels+!MSU1Music_WRAM,x	; the duck's end
	STA.l !REGISTER_MSU1_Write_AudioVolume
	BRA.b .Done

.Loading:
	LDA.l !REGISTER_MSU1_Read_StatusPort
	BIT.b #!MSU1_AudioBusyFlag
	BNE.b .Done
	TAY
	LDA.l !RAM_MSU1Music_Setting
	TAX
	TYA
	BIT.b #!MSU1_TrackMissingFlag
	BNE.b .Missing
	LDA.l MSU1Music_Levels+!MSU1Music_WRAM,x
	STA.l !REGISTER_MSU1_Write_AudioVolume
	LDA.l MSU1Music_Controls+!MSU1Music_WRAM,x
	STA.l !REGISTER_MSU1_Write_AudioFlags
	LDA.b #!MSU1Music_Playing
	STA.l !RAM_MSU1Music_Phase
	BRA.b .Done

.Missing:
	LDA.l MSU1Music_Songs+!MSU1Music_WRAM,x		; the song after all
	STA.w !REGISTER_APUPort0
	STA.b !RAM_YI_Global_PreviousMusicLo
	STA.l !RAM_MSU1Music_Sent
	LDA.b #!MSU1Music_Idle
	STA.l !RAM_MSU1Music_Phase
	BRA.b .Done

.Fading:
	REP.b #$20
	LDA.l !RAM_MSU1Music_Volume
	SEC
	SBC.l !RAM_MSU1Music_Step
	BCC.b .Faded
	BEQ.b .Faded
	STA.l !RAM_MSU1Music_Volume
	SEP.b #$20
	XBA
	STA.l !REGISTER_MSU1_Write_AudioVolume
	JMP.w CODE_00C032

.Faded:
	SEP.b #$20
	LDA.b #$00
	STA.l !REGISTER_MSU1_Write_AudioFlags
	STA.l !RAM_MSU1Music_Phase
	JMP.w CODE_00C032

;---------------------------------------------------------------------------
; CODE_MSU1Music_Sound -- the sound engine's port 3: JMPed from
; CODE_00C067 in the NMI's tail, in place of its stores, which it ends with
; before it jumps on to CODE_00C06C. A new sound while a track plays or
; fades: pause writes control 0, unpause the control it had, and the
; transform's sounds duck it to the chip's share for !MSU1Music_DuckFrames
; (not while it fades: the fade wins).
;
; INPUTS:   Y = the sound, or 0; M, X 8-bit; D $0000.
; OUTPUTS:  port 3 and !RAM_YI_Global_PreviousHighPrioritySoundLo the sound.
; MODIFIES: A, X.
;---------------------------------------------------------------------------
CODE_MSU1Music_Sound:
	CPY.b !RAM_YI_Global_PreviousHighPrioritySoundLo
	BEQ.b .Store					; the one sent last
	LDA.l !RAM_MSU1Music_Phase
	CMP.b #!MSU1Music_Playing
	BCC.b .Store					; none playing, or loading
	LDA.l !RAM_MSU1Music_Setting
	TAX
	CPY.b #!Define_YI_SoundID02_Pause
	BEQ.b .Pause
	CPY.b #!Define_YI_SoundID01_Unpause
	BEQ.b .Unpause
	CPY.b #!Define_YI_SoundID70_Transforming
	BEQ.b .Duck
	CPY.b #!Define_YI_SoundID71_TransformingCh1
	BNE.b .Store
.Duck:
	LDA.l !RAM_MSU1Music_Phase
	CMP.b #!MSU1Music_Playing
	BNE.b .Store
	LDA.l MSU1Music_Levels+!MSU1Music_Settings+!MSU1Music_WRAM,x
	STA.l !REGISTER_MSU1_Write_AudioVolume
	LDA.b #!MSU1Music_DuckFrames
	STA.l !RAM_MSU1Music_DuckTimer
	BRA.b .Store

.Pause:
	LDA.b #$00
	STA.l !REGISTER_MSU1_Write_AudioFlags		; holds its place
	INC
	STA.l !RAM_MSU1Music_Paused
	BRA.b .Store

.Unpause:
	LDA.l !RAM_MSU1Music_Paused
	BEQ.b .Store
	LDA.l MSU1Music_Controls+!MSU1Music_WRAM,x	; on from there
	STA.l !REGISTER_MSU1_Write_AudioFlags
	LDA.b #$00
	STA.l !RAM_MSU1Music_Paused
.Store:
	STY.w !REGISTER_APUPort3
	STY.b !RAM_YI_Global_PreviousHighPrioritySoundLo
	JMP.w CODE_00C06C

;---------------------------------------------------------------------------
; The track table, a column per setting $00-$3F (MSU1Music/Tracks.asm):
; MSU1Music_Songs, the song ID its track plays in place of, 0 for none; MSU1Music_Tracks,
; its track number; MSU1Music_Controls, play with or without repeat;
; MSU1Music_Levels, its volume, then the ducked volume; MSU1Music_Steps, a
; fade's step a frame from each, 8.8.
;---------------------------------------------------------------------------
	incsrc "MSU1Music/Tracks.asm"
assert MSU1Music_Tracks-MSU1Music_Songs == !MSU1Music_Settings, "MSU1Music/Tracks.asm's songs are not a column per setting."
assert MSU1Music_Controls-MSU1Music_Tracks == !MSU1Music_Settings, "MSU1Music/Tracks.asm's tracks are not a column per setting."
assert MSU1Music_Levels-MSU1Music_Controls == !MSU1Music_Settings, "MSU1Music/Tracks.asm's controls are not a column per setting."
assert MSU1Music_Steps-MSU1Music_Levels == 2*!MSU1Music_Settings, "MSU1Music/Tracks.asm's levels are not two columns."
assert pc()-MSU1Music_Steps == 4*!MSU1Music_Settings, "MSU1Music/Tracks.asm's steps are not two columns of words."

;---------------------------------------------------------------------------
; The state, its bytes in the work RAM copy (!RAM_MSU1Music_*): the block's
; last !MSU1Music_StateBytes, after the bytes the code and the table leave of
; !MSU1Music_ReservedBytes.
;---------------------------------------------------------------------------
!MSU1Music_StateBytes = 10
assert pc()-MSU1Music_Block+!MSU1Music_StateBytes <= !MSU1Music_ReservedBytes, "MSU-1 music's code, table and state are over !MSU1Music_ReservedBytes bytes (Features/Features_YI.asm)."
	fillbyte $FF : fill !MSU1Music_ReservedBytes-!MSU1Music_StateBytes-(pc()-MSU1Music_Block)
MSU1Music_Phase:	db $00				; !MSU1Music_Idle, _Loading, _Playing or _Fading
MSU1Music_Paused:	db $00				; set by the pause while a track plays
MSU1Music_Request:	db $00				; the last value asked of port 0, 0 after a 0
MSU1Music_Sent:		db $00				; what was sent to port 0 for it
MSU1Music_Setting:	db $00				; the playing track's setting, its column
MSU1Music_DuckTimer:	db $00				; the frames the duck has left, 0 for none
MSU1Music_Volume:	dw $0000			; a fade's volume, 8.8
MSU1Music_Step:		dw $0000			; a fade's step a frame, 8.8

assert pc()-MSU1Music_Block == !MSU1Music_ReservedBytes, "MSU-1 music's state is not !MSU1Music_StateBytes bytes."
