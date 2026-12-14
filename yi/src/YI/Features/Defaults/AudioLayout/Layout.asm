;#############################################################################################################
;# AudioLayout/Layout.asm -- where the sound passes put each movable piece of audio RAM: the cartridge's.
;#
;# ARAM_Map_YI.asm includes this from the include path. A build with custom-audio on writes its own into its
;# output directory (yi_tools/audio_plan.py), which the include path searches first; Features/Defaults/,
;# this one's folder, is searched last. Each define is where a stream's chunk starts, or a table every block
;# indexes; docs/yi/audio-layout.md has what each holds and what the planner may move.
;#############################################################################################################

!ARAM_SPC_SfxCode = $3E20          ; more engine code (CODE_sfx_script_op_e0_set_instrument)
!ARAM_SPC_TblSfxChain = $3EBB      ; 207 bytes (DATA_sfx_chain_table): sound ID -> the sound started
                                   ; with it on another voice
!ARAM_SPC_TblNoteGateVelocity = $3FE8 ; 24 bytes (DATA_note_gate_and_velocity_table): 8 gate
                                   ; lengths, then 16 velocities

!ARAM_SPC_TblSampleDir = $3C00     ; DSP sample directory: 4 bytes per entry (start, loop). DIR names
                                   ; a page; its entries run to the instrument table.
!ARAM_SPC_TblInstruments = $3D00   ; N-SPC instrument table, 6 bytes a record (SRCN, ADSR1, ADSR2, GAIN,
                                   ; pitch multiplier hi, lo): the title's, then each music block's own
!ARAM_SPC_TblInstrumentsEnd = $3E20 ; the rows a song may have end here
!ARAM_SPC_SongPointers = $FF90     ; a word per music ID $01-$13

!ARAM_SPC_GlobalSamples = $4000    ; the global pack
!ARAM_SPC_TitleSamples = $4000     ; the title's samples, in the engine stream
!ARAM_SPC_EndingSamples = $4000    ; the credits' samples, which take the global pack's place
!ARAM_SPC_BowserSamples = $A480    ; the Bowser pack, over the global pack's last three samples
!ARAM_SPC_LevelSamples = $B960     ; a level pack, where the global pack ends

!ARAM_SPC_TitleSongData = $D000    ; the title song (Music/TitleSong.asm)
!ARAM_SPC_KeptSongsLow = $264C     ; the songs every level keeps, block $1C's first chunk (and the intro's $2E)
!ARAM_SPC_KeptSongs = $D000        ; their second chunk, the world map's own songs after them
!ARAM_SPC_LevelSongData = $DC7F    ; a level's music block, where the songs every level keeps end
!ARAM_SPC_EndingSongData = $D000   ; the credits' music block

!ARAM_SPC_StockEchoEnd = !ARAM_SPC_TblSampleDir>>8 ; custom-audio: the page a stock song's echo buffer
                                   ; ends at, as the cartridge's ends at the directory's
