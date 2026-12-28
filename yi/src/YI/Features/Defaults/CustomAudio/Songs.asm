;#############################################################################################################
;# CustomAudio/Songs.asm -- a build's song sets and the tables that send them: none. The cartridge reads its
;# own tables; a custom-audio build reads copies with the title's own stream added.
;#
;# Features_YI.asm includes this from the include path. A build with custom-audio and song sets writes its own
;# into its output directory (yi_tools/audio_songs.py), which the include path searches first;
;# Features/Defaults/, this one's folder, is searched last. CODE_upload_music_data and CODE_01B25E read
;# the five tables through these defines, and Banks/Bank50.asm runs %CustomAudioSongs() after the sound
;# engine's streams. Under custom-audio the engine's stream leaves the title's data to a stream of its own,
;# YI_SPCTitle, which Bank50.asm places when !CustomAudio_StockTitle says so; the copies here (the tables'
;# macros, Banks/Bank00.asm and Bank01.asm) add it as block $3D, sent after the engine by row 0. A build with
;# song sets places each set's upload stream and a copy of the five tables with the sets' streams, rows and
;# settings in it, and points the defines at the copies (docs/yi/audio-songs.md).
;#
;# The copies of the three tables a setting indexes also have entries for the added music IDs, $14-$3F, which a
;# level names by Advanced level settings' music (%LEVEL_MUSIC): one nothing plays has the title's row and no
;# song, as the cartridge's $0E and $0F. Their item flags are MusicIDs/ItemDenial.asm's.
;#############################################################################################################

!CustomAudio_StockTitle = !TRUE

if !Define_YI_Feature_CustomAudio == !TRUE
	!AudioTable_StreamPointers = CustomAudio_StreamPointers
	!AudioTable_BlockSets = CustomAudio_BlockSets
	!AudioTable_ItemDenial = CustomAudio_ItemDenial
	!AudioTable_BlockSetIndexes = CustomAudio_BlockSetIndexes
	!AudioTable_EntrySongs = CustomAudio_EntrySongs
else
	!AudioTable_StreamPointers = DATA_SPC_ptr
	!AudioTable_BlockSets = DATA_spc_data_blocks
	!AudioTable_ItemDenial = DATA_item_denial_table
	!AudioTable_BlockSetIndexes = DATA_spc_block_set_indexes
	!AudioTable_EntrySongs = DATA_01B24B
endif

; The entry of the added music ID <Setting>, two hex digits, in a table: the define <Name><Setting>, else $00.
; A song set of an MSU-1 track alone on it defines its row and entry song (MSU1Music/Settings.asm).
macro CustomAudio_AddedEntry(Name, Setting)
	if defined("<Name><Setting>")
		db !{<Name><Setting>}
	else
		db $00
	endif
endmacro

macro CustomAudio_AddedEntries(Name)
	%CustomAudio_AddedEntry(<Name>, 14) : %CustomAudio_AddedEntry(<Name>, 15) : %CustomAudio_AddedEntry(<Name>, 16) : %CustomAudio_AddedEntry(<Name>, 17)
	%CustomAudio_AddedEntry(<Name>, 18) : %CustomAudio_AddedEntry(<Name>, 19) : %CustomAudio_AddedEntry(<Name>, 1A) : %CustomAudio_AddedEntry(<Name>, 1B)
	%CustomAudio_AddedEntry(<Name>, 1C) : %CustomAudio_AddedEntry(<Name>, 1D) : %CustomAudio_AddedEntry(<Name>, 1E) : %CustomAudio_AddedEntry(<Name>, 1F)
	%CustomAudio_AddedEntry(<Name>, 20) : %CustomAudio_AddedEntry(<Name>, 21) : %CustomAudio_AddedEntry(<Name>, 22) : %CustomAudio_AddedEntry(<Name>, 23)
	%CustomAudio_AddedEntry(<Name>, 24) : %CustomAudio_AddedEntry(<Name>, 25) : %CustomAudio_AddedEntry(<Name>, 26) : %CustomAudio_AddedEntry(<Name>, 27)
	%CustomAudio_AddedEntry(<Name>, 28) : %CustomAudio_AddedEntry(<Name>, 29) : %CustomAudio_AddedEntry(<Name>, 2A) : %CustomAudio_AddedEntry(<Name>, 2B)
	%CustomAudio_AddedEntry(<Name>, 2C) : %CustomAudio_AddedEntry(<Name>, 2D) : %CustomAudio_AddedEntry(<Name>, 2E) : %CustomAudio_AddedEntry(<Name>, 2F)
	%CustomAudio_AddedEntry(<Name>, 30) : %CustomAudio_AddedEntry(<Name>, 31) : %CustomAudio_AddedEntry(<Name>, 32) : %CustomAudio_AddedEntry(<Name>, 33)
	%CustomAudio_AddedEntry(<Name>, 34) : %CustomAudio_AddedEntry(<Name>, 35) : %CustomAudio_AddedEntry(<Name>, 36) : %CustomAudio_AddedEntry(<Name>, 37)
	%CustomAudio_AddedEntry(<Name>, 38) : %CustomAudio_AddedEntry(<Name>, 39) : %CustomAudio_AddedEntry(<Name>, 3A) : %CustomAudio_AddedEntry(<Name>, 3B)
	%CustomAudio_AddedEntry(<Name>, 3C) : %CustomAudio_AddedEntry(<Name>, 3D) : %CustomAudio_AddedEntry(<Name>, 3E) : %CustomAudio_AddedEntry(<Name>, 3F)
endmacro

macro CustomAudioSongs()
if !Define_YI_Feature_CustomAudio == !TRUE
CustomAudio_StreamPointers:
	%AudioTable_StreamPointers()
	dl YI_SPCTitle							; $3D the title's song and samples, after the engine
CustomAudio_BlockSets:
	%AudioTable_BlockSets($3D)
CustomAudio_ItemDenial:
	%AudioTable_ItemDenial()
	db $FF,$0C							; $12 and $13, which the cartridge reads from the next table
	%CustomAudio_AddedEntries(ItemDenial)
CustomAudio_BlockSetIndexes:
	%AudioTable_BlockSetIndexes()
	%CustomAudio_AddedEntries(MSU1Music_BlockSetIndex)
CustomAudio_EntrySongs:
	%AudioTable_EntrySongs()
	db $00								; $13, the credits', which nothing reads
	%CustomAudio_AddedEntries(MSU1Music_EntrySong)
CustomAudio_EntrySongs_End:
endif
endmacro
