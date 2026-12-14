;#############################################################################################################
;# CustomAudio/Songs.asm -- a build's custom songs and the tables that send them: none, so the tables are
;# the cartridge's own.
;#
;# Features_YI.asm includes this from the include path. A build with custom-audio and songs writes its own
;# into its output directory (yi_tools/audio_songs.py), which the include path searches first;
;# Features/Defaults/, this one's folder, is searched last. CODE_upload_music_data and CODE_01B25E read
;# the five tables through these defines, and Banks/Bank50.asm runs %CustomAudioSongs() after the sound
;# engine's stream. A build with songs places there each song's upload stream and a copy of the five tables
;# with the songs' streams, rows and settings in it, and points the defines at the copies
;# (docs/yi/audio-songs.md).
;#############################################################################################################

!AudioTable_StreamPointers = DATA_SPC_ptr
!AudioTable_BlockSets = DATA_spc_data_blocks
!AudioTable_ItemDenial = DATA_item_denial_table
!AudioTable_BlockSetIndexes = DATA_spc_block_set_indexes
!AudioTable_EntrySongs = DATA_01B24B

macro CustomAudioSongs()
endmacro
