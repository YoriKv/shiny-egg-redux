;#############################################################################################################
;# MSU1Music/Settings.asm -- the row, entry song and item flag of settings $0E and $0F with MSU-1 music on:
;# for a song set of a track alone on one, a stock setting's row and entry song and the flag the song set says;
;# the cartridge's otherwise (the title's row, no song, items allowed).
;#
;# Features_YI.asm includes this from the include path: a build with such a song set writes its own into its
;# output directory (yi_tools/msu_music.py); Features/Defaults/ holds this one with none. One on an added music
;# ID, $14-$3F, has its entries defined too, which the tables' copies of a custom-audio build read
;# (CustomAudio/Songs.asm).
;# DATA_item_denial_table, DATA_spc_block_set_indexes (Banks/Bank00.asm) and DATA_01B24B (Banks/Bank01.asm)
;# read these for the two settings' entries.
;#############################################################################################################

!MSU1Music_BlockSetIndex0E = $00
!MSU1Music_BlockSetIndex0F = $00
!MSU1Music_EntrySong0E = $00
!MSU1Music_EntrySong0F = $00
!MSU1Music_ItemDenial0E = $00
!MSU1Music_ItemDenial0F = $00
