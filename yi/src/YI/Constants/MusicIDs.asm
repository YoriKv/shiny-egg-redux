;#############################################################################################################
;# MusicIDs.asm -- Music engine command bytes + song-slot IDs.
;#
;# The low byte written to !RAM_YI_Global_PlayMusicLo ($00:004D) is consumed by the SPC700 music engine
;# (CODE_music_global_opcode_dispatch). Values $01-$13 load a song; values $F0-$F6 / $FF are control opcodes.
;# Only $01-$0F have song pointers in any music block: $10-$13 are accepted and play nothing.
;#
;# Song IDs are *slot selectors* into whatever song/sample bank set is currently resident in ARAM.
;# The level-header music setting drives CODE_set_level_music (Bank00) to upload the matching sample/song
;# blocks (DATA_spc_block_set_indexes -> DATA_spc_data_blocks), and then a song ID selects the sequence to
;# play. Because the resident blocks change with context, the SAME song ID can play different actual tracks
;# in different game modes (e.g. $01 is used for both the world map and several level/cutscene starts).
;# The names below therefore describe each ID by its dominant in-game ROLE, not by one fixed melody.
;# See also: Bank00.asm (CODE_set_level_music / DATA_spc_block_set_indexes), SPC700_Engine_YI.asm,
;# docs/yi/engine-core.md 7.0.
;#############################################################################################################

; --- Song-slot IDs ($01-$0F) ----------------------------------------------------------------------------
!Define_YI_MusicID01_MapAndLevelTheme = $0001          ; the title screen (Bank17 CODE_1785FC); also most level / cutscene starts (Bank0D, Bank10)
!Define_YI_MusicID02_StoryAndLevelTheme = $0002        ; story/load cutscene (gm05, Bank0F); level/minigame starts (Bank02, Bank10, Bank11)
!Define_YI_MusicID03_CastleAndIntroTheme = $0003       ; castle/level-intro cutscene (Bank01, PlayerState16_LevelIntro); the title screen's World 6 version (Bank17 CODE_1785FC)
!Define_YI_MusicID04_GameOver = $0004                  ; Game Over screen (gm40, Bank10 CODE_gm40_game_over)
!Define_YI_MusicID05_BonusAndVictoryTheme = $0005      ; bonus minigames (FlipCards etc, Bank10/Bank11 tables); boss-cleared level-exit (Bank0F Raphael)
!Define_YI_MusicID06_BonusAndBossTheme = $0006         ; bonus minigame + mid-fight cues (Bank10, Bank11; bonus table DATA_1192B3)
!Define_YI_MusicID07_BonusAndDefeatTheme = $0007       ; bonus minigame (bonus tables); player-defeat cutscene (Bank04). Its sequence data lives in SPC blocks $1C and $2E, uploaded only by the overworld's and the intro's music sets -> relies on having passed through either; a cold warp that skips both hangs the driver on this song (see Bank00 set_level_music NOTE; docs/yi/engine-core.md 7.0)
!Define_YI_MusicID08_CutsceneAndBossTheme = $0008      ; cutscene (gm07, Bank0F)
!Define_YI_MusicID09_BossBattle = $0009                ; world map with 1 world unlocked (block $1C); main boss battle theme -- kicked by ~8 boss sprites at fight start (Hookbill, Sluggy/Naval, Bigger Boo, Raphael, etc.) and the Kamek ending cutscene
!Define_YI_MusicID0A_BossArenaThemeA = $000A           ; world map with 2 worlds unlocked (block $1C); boss-arena music for most battles (per-battle table DATA_boss_music_per_battle, Bank0C)
!Define_YI_MusicID0B_BabyBowserBattlePhase1 = $000B    ; world map with 3 worlds unlocked (block $1C); Baby Bowser final battle, phase cue (Bank0D YI_NorSpr134_BabyBowser)
!Define_YI_MusicID0C_BabyBowserAndCastleBossTheme = $000C ; world map with 4 worlds unlocked (block $1C); Baby Bowser final battle, second phase cue (Bank0D); also a boss-arena value in DATA_boss_music_per_battle
!Define_YI_MusicID0D_WorldMap5Worlds = $000D           ; world map with 5 worlds unlocked (block $1C)
!Define_YI_MusicID0E_WorldMap6Worlds = $000E           ; world map with 6 worlds unlocked (block $1C)
!Define_YI_MusicID0F_WorldMapAfter6_8 = $000F          ; world map with 6 worlds unlocked and 6-8 cleared (block $1C)

; The world map's song: this plus the worlds unlocked, plus one once 6-8 is cleared (CODE_gm20_prepare_overworld).
!Define_YI_MusicID_WorldMapBase = $0008

; --- Control opcodes ($F0-$F6 / $FF) --------------------------------------------------------------------
!Define_YI_MusicID_StopMusicCommand = $F0
!Define_YI_MusicID_FadeMusicCommand = $F1
