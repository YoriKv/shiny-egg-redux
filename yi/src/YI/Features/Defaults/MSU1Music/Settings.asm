;#############################################################################################################
;# MSU1Music/Settings.asm -- the row and entry song of settings $0E and $0F with MSU-1 music on:
;# for a song set of a track alone on one, a stock setting's row and entry song; the cartridge's
;# otherwise (the title's row, no song).
;#
;# Features_YI.asm includes this from the include path: a build with such a song set writes its own into its
;# output directory (yi_tools/msu_music.py); Features/Defaults/ holds this one with none. One on an added music
;# ID, $14-$3F, has its entries defined too, which the tables' copies of a custom-audio build read
;# (CustomAudio/Songs.asm).
;# DATA_spc_block_set_indexes (Banks/Bank00.asm) and DATA_01B24B (Banks/Bank01.asm) read these for the two
;# settings' entries.
;#############################################################################################################

!MSU1Music_BlockSetIndex0E = $00
!MSU1Music_BlockSetIndex0F = $00
!MSU1Music_EntrySong0E = $00
!MSU1Music_EntrySong0F = $00
