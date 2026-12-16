;#############################################################################################################
;# MSU1Music/Settings.asm -- the row, entry song and item flag of settings $0E and $0F with MSU-1 music on:
;# a track's set's for a track on one, the cartridge's otherwise (the title's row, no song, items allowed).
;#
;# Features_YI.asm includes this from the include path: a build with a track on $0E or $0F writes its own
;# into its output directory (yi_tools/msu_music.py); Features/Defaults/ holds this one with none.
;# DATA_item_denial_table, DATA_spc_block_set_indexes (Banks/Bank00.asm) and DATA_01B24B (Banks/Bank01.asm)
;# read these for the two settings' entries.
;#############################################################################################################

!MSU1Music_BlockSetIndex0E = $00
!MSU1Music_BlockSetIndex0F = $00
!MSU1Music_EntrySong0E = $00
!MSU1Music_EntrySong0F = $00
!MSU1Music_ItemDenial0E = $00
!MSU1Music_ItemDenial0F = $00
