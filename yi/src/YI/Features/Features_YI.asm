;#############################################################################################################
;# Features_YI.asm -- the switch of every feature, off by default.
;#
;# A feature is asm this disassembly carries and assembles only when a build asks for it
;# (yi_tools/features.py declares each one). Its switch is a define, !Define_YI_Feature_<Name>, whose
;# default is declared here by %FEATURE_SWITCH(<Name>), which sets it !FALSE only where it is not defined
;# yet, so that a --define on asar's command line wins.
;#
;# The feature's own code sits behind "if !Define_YI_Feature_<Name> == !TRUE", at the place it changes when
;# it is a few lines and in a file of this folder when it is more. With every switch off the build is the
;# shipped cartridge. Where a feature replaces stock instructions in place with a JSL or JMP to its code, the
;# site is %HOOK_START(<stock bytes>) before the if, %HOOK_PAD() last in the feature's arm and %HOOK_END()
;# after the endif, the macros below, which pad the arm to the stock arm's bytes and check both.
;#############################################################################################################

macro FEATURE_SWITCH(Name)
	if defined("Define_YI_Feature_<Name>") == !FALSE
		!Define_YI_Feature_<Name> = !FALSE
	endif
endmacro

; A hook site: stock instructions a feature replaces in place with a call to its own code, padded with NOPs to
; the same bytes, so nothing after it moves. <Bytes> is the stock arm's size, stated once:
;
;	%HOOK_START(<Bytes>)
;	if !Define_YI_Feature_<Name> == !TRUE
;		JSL.l <the feature's routine>
;		%HOOK_PAD()
;	else
;		<the stock instructions>
;	endif
;	%HOOK_END()
;
; %HOOK_START() emits nothing; %HOOK_PAD() emits NOPs up to the site's end and refuses an arm already past it;
; %HOOK_END() refuses a site whose arm is not <Bytes>. Every build runs %HOOK_END(), the stock one included,
; so the byte gate checks the stated size against the stock arm. One site is open at a time.

macro HOOK_START(Bytes)
	assert not(defined("HookSiteEnd")), "A hook site is open; close it with %HOOK_END() first."
	!HookSiteBytes #= <Bytes>
	!HookSiteEnd #= pc()+<Bytes>
endmacro

macro HOOK_PAD()
	assert defined("HookSiteEnd"), "%HOOK_PAD() has no %HOOK_START() before it."
	assert pc() <= !HookSiteEnd, "The hook at $", hex(!HookSiteEnd-!HookSiteBytes, 6), " runs ", dec(pc()-!HookSiteEnd), " bytes past the ", dec(!HookSiteBytes), " its site states."
	!HookSitePad #= !HookSiteEnd-pc()
	if !HookSitePad > 0
		rep !HookSitePad : NOP
	endif
endmacro

macro HOOK_END()
	assert defined("HookSiteEnd"), "%HOOK_END() has no %HOOK_START() before it."
	assert pc() == !HookSiteEnd, "The hook site at $", hex(!HookSiteEnd-!HookSiteBytes, 6), " is ", dec(pc()-(!HookSiteEnd-!HookSiteBytes)), " bytes where %HOOK_START() states ", dec(!HookSiteBytes), "."
	undef "HookSiteEnd"
	undef "HookSiteBytes"
endmacro

; Expandable graphics: the compressed streams of Banks/Bank57.asm may end anywhere in the free bytes after
; them instead of exactly where those begin (DATA_compressed_streams_end), and a build may add graphics files
; (Features/AddedGraphics.asm).
%FEATURE_SWITCH(ExpandableGraphics)

; Expandable levels: the level data of a bank that outgrows its room moves into the free bytes of banks
; $51 and $50, as yi_tools/level_layout.py places it, and every level has its own object and sprite
; file (LevelPools/ and the pointer table say how).
%FEATURE_SWITCH(ExpandableLevels)

; Additional level IDs, on Expandable levels: the level-data IDs from !AdditionalLevelIDs_First to $FF, past
; the mini-battles' $DE up, are levels too (Features/AdditionalLevelIDs.asm), each with a row of the pointer
; table, which then has 256 rows, naming files Expandable levels' layout places; yi_tools.level_data's
; ADDED_LEVELS starts at the same ID.
%FEATURE_SWITCH(AdditionalLevelIDs)
!AdditionalLevelIDs_First = $EA
if !Define_YI_Feature_AdditionalLevelIDs == !TRUE && !Define_YI_Feature_ExpandableLevels != !TRUE
	error "Additional level IDs is built on Expandable levels, which is not switched on."
endif

; Expandable strings: the intro story, the ending, the file select's text and the boot screens move to the
; free bytes of bank $51, and the credits pages that outgrow their home move to the end of bank $00's level
; data, as yi_tools/strings_layout.py places them (%MOVED_TEXT); each home keeps its bytes as a fill
; (%TEXT_FILL).
%FEATURE_SWITCH(ExpandableStrings)

; Advanced title screen settings (Features/AdvancedTitleScreenSettings.asm, docs/yi/title-screen.md): each
; world's title version from DATA_title_versions, and two extra tile slots, DATA_title_graphics, loaded after
; the title's scene program; two hooks in CODE_load_title_screen_gfx, the slots' programs in bank $00.
%FEATURE_SWITCH(AdvancedTitleScreenSettings)

; Remove unused assets: the files yi_tools/unused_assets.py declares are not assembled. The build shadows
; each with a file of no bytes on the include path, so its incbin places nothing, and writes
; RemoveUnusedAssets/StandIns.asm, which points each removed compressed file's row at its stand-in
; (Banks/Bank06.asm includes it).
%FEATURE_SWITCH(RemoveUnusedAssets)

; Advanced level settings: a level may name settings beyond its header, kept in a list last in the default
; patch freespace (Features/AdvancedLevelSettings_Records.asm), read by the code of
; Features/AdvancedLevelSettings.asm from its hooks (docs/yi/advanced-level-settings.md): the graphics file
; each of the level's thirteen slots loads, how the player arrives from the world map, Layer 2's and Layer 3's
; tilemaps, its middle rings' checkpoints, an added music ID, its pause items and its Rotating Doors.
%FEATURE_SWITCH(AdvancedLevelSettings)

; Advanced level Yoshi settings, on Advanced level settings: a build may add Yoshi modes, sets of the numbers
; Yoshi's movement runs on, and an entry of a level's in that list names the one it is played in
; (docs/yi/yoshi-movement.md#yoshi-modes). The code is Features/YoshiModes_Load.asm and, in the SuperFX pass, in
; SuperFX/Banks/Bank0B.asm, which moves SuperFX/Routines/YoshiAirborne.asm to its patch freespace. The mode is kept
; in added cartridge RAM (Memory/SRAM_Added.asm), so it needs 64 KB, which YoshiModes_Load.asm asserts.
%FEATURE_SWITCH(AdvancedLevelYoshiSettings)
if !Define_YI_Feature_AdvancedLevelYoshiSettings == !TRUE && !Define_YI_Feature_AdvancedLevelSettings != !TRUE
	error "Advanced level Yoshi settings is built on Advanced level settings, which is not switched on."
endif

; Custom tiles: Map16 pages $A8-$FF past the cartridge's, each with a collision entry and its tiles, declared by
; CustomTiles/Tiles.asm (Features/CustomTiles.asm), and standard objects $F7, which places one cell word over a
; rectangle, and $F8, which tiles it with a pattern of cell words (Features/CustomTiles_Objects.asm, which
; Banks/Bank12.asm includes at UNK_standard_object_padding). The tiles and the 256-entry page offset table take
; DATA_per_tileset_template_table's bytes in bank $4C, and that table moves to bank $01's patch freespace
; (docs/yi/custom-tiles.md).
%FEATURE_SWITCH(CustomTiles)

; Custom audio (docs/yi/audio-custom-driver.md): the sound engine adds the commands $FB-$FE and a second
; subroutine level in SPC700/SPC700_Engine_YI.asm itself, and the build lays audio RAM out again from the
; stand-in Defaults/AudioLayout/Layout.asm (docs/yi/audio-layout.md). The engine stream grows by the longer
; code, which bank $50's free tail absorbs, and the title's song and samples are a stream of their own after it.
%FEATURE_SWITCH(CustomAudio)

; MSU-1 data (docs/yi/msu1.md#the-builds-file): the ROM reads a data file beside it, whose stamp
; yi_tools/msu.py writes as MSU1/Stamp.asm on the include path, ahead of the source's in Features/Defaults/.
; Features/MSU1.asm checks the file at boot, from a hook in CODE_yi_reset, and holds the readers the loaders use.
; With Expandable graphics on too, the added graphics files are in the file, and %ADDED_GRAPHICS_FILE_CODE()
; (Features/AddedGraphics.asm) loads them from it; with Custom audio on too, the streams of a build's songs are,
; and Features/CustomAudioMSU1.asm uploads them from it.
%FEATURE_SWITCH(MSU1)

; MSU-1 music (docs/yi/msu1.md#tracks), on MSU-1 data: one song ID of a setting may be an audio track the
; device plays in the sound chip's song's place. Features/MSU1Music.asm is the code and its track table, which take
; the last !MSU1Music_ReservedBytes of bank $00's free bytes (Banks/Bank00.asm), inside the block copied to
; work RAM, where the NMI's tail reaches them; yi_tools/msu_music.py takes the same bytes off bank $00's level
; data pool. MSU1Music/Settings.asm, from the include path, holds what settings $0E and $0F upload and start:
; the cartridge's, or what a song set of a track alone on one of them gives it; and that of one on an added music
; ID.
%FEATURE_SWITCH(MSU1Music)
!MSU1Music_ReservedBytes = 810
if !Define_YI_Feature_MSU1Music == !TRUE
	incsrc "MSU1Music/Settings.asm"
endif

; Each music ID's entry in DATA_item_denial_table (docs/yi/audio-songs.md#item-locks), whether it locks the pause
; menu's items, from the include path: the build's own MusicIDs/ItemDenial.asm (yi_tools/item_locks.py), or the
; source's, in Features/Defaults/, the cartridge's. Not a feature: a project's choices are in every build.
incsrc "MusicIDs/ItemDenial.asm"

; A custom-audio build's songs (docs/yi/audio-songs.md): their upload streams after the sound engine's in bank
; $50 (%CustomAudioSongs), and the defines CODE_upload_music_data and CODE_01B25E read the audio tables by, from
; the include path: the build's own CustomAudio/Songs.asm (yi_tools/audio_songs.py), or the source's, in
; Features/Defaults/, with none: copies of the cartridge's tables with the title's stream added. Not a feature:
; a build's songs switch it.
incsrc "CustomAudio/Songs.asm"

; The hooks of level and game-mode patches (Features/PatchHooks.asm): a switch a kind's entry point, on where
; one of a build's patches declares it, from the include path: the build's own PatchHooks/Hooks.asm, or the
; source's, in Features/Defaults/, with every switch off. Not features: a build's patches switch them.
incsrc "PatchHooks/Hooks.asm"
!PatchHooks_Level #= !PatchHooks_LevelInit|!PatchHooks_LevelMain
!PatchHooks_GameMode #= !PatchHooks_GameModeInit|!PatchHooks_GameModeMain|!PatchHooks_GameModeEnd

; Custom sprites (docs/yi/custom-sprites.md): a build's sprites take their IDs' rows in the thirteen tables a
; normal sprite's ID indexes. Each table is followed, in its bank and so in its pass, by
; %CUSTOM_SPRITE_ROWS(<table>), which runs the macro of that table's rows from the include path: the
; build's own CustomSprites/Rows.asm (yi_tools/custom_sprites.py), or the source's, in Features/Defaults/,
; with none. A build's sprite patches write rows there too, with the feature off. With it on, every stock
; Init call site runs its ID's Init row (%CUSTOM_SPRITE_INIT), and command sprite $1F5 and the clones of it that
; Tables/Sprites/SpriteGraphicsChangers.asm gives rows are Sprite Graphics Changers
; (docs/yi/sprite-graphics-changer.md): Rows.asm sends each of $1F5-$1FF that no sprite patch codes to
; Features/SpriteGraphicsChanger.asm, and one hook in Banks/Bank01.asm keeps the level's own files and sprite palette,
; and Layer 1's tileset and palette.
; It sends each of $1BA-$1C9 that no sprite patch codes to Features/Layer1Changer.asm, where a Graphic/Palette
; Changer loads what its row of Tables/Sprites/Layer1Changers.asm names (docs/yi/layer1-changer.md), and a second
; hook there keeps the files the load put in Layer 1's slots.
%FEATURE_SWITCH(CustomSprites)
incsrc "CustomSprites/Rows.asm"

macro CUSTOM_SPRITE_ROWS(Table)
	%CustomSpriteRows_<Table>()
endmacro

; One row: <Directive> <Value> over row <ID> of <Table>, whose <Rows> rows are <Width> bytes, written from
; the table's end by stepping back to the row and forward again. A skip moves the address and the image
; position together, so this holds under the SuperFX pass's base as under the main pass's map; the steps are
; numbers, as the SuperFX pass's labels move between passes and a define may not take them.
macro CUSTOM_SPRITE_ROW(Table, Width, Rows, ID, Directive, Value)
	assert pc() == <Table>+((<Rows>)*(<Width>)), "<Table> is not <Rows> rows."
	skip -(((<Rows>)-(<ID>))*(<Width>))
	<Directive> <Value>
	skip ((((<Rows>)-(<ID>))*(<Width>))-(<Width>))
endmacro

; A site that spawns sprite <ID> (three hex digits, no $) and then calls its stock Init by name. With
; Custom sprites on, or where the build's CustomSprites/Rows.asm defines !CustomSprite_<ID> (for each sprite
; it writes pointer rows of, a sprite patch's stand-in among them), the site is a JSL of the same size to
; Features/CustomSpriteInit.asm, which runs the ID's Init row; otherwise it is the cartridge's JSL <Init>.
; The _THEN_MAIN form is for a site whose code after the call is the stock sprite's Main: its wrapper also
; runs the ID's Main row and returns from the site's routine.
macro CUSTOM_SPRITE_INIT(ID, Init)
	if !Define_YI_Feature_CustomSprites == !TRUE || defined("CustomSprite_<ID>")
		!CustomSprites_InitRowUsed = 1
		JSL.l CustomSprites_InitRow
	else
		JSL.l <Init>
	endif
endmacro

macro CUSTOM_SPRITE_INIT_THEN_MAIN(ID, Init)
	if !Define_YI_Feature_CustomSprites == !TRUE || defined("CustomSprite_<ID>")
		!CustomSprites_InitRowUsed = 1
		JSL.l CustomSprites_InitRowThenMain
	else
		JSL.l <Init>
	endif
endmacro

; What the features place first in patch freespace: the level-data ID's keeper, Additional level IDs' test
; of a screen exit's destination, Custom tiles' moved table, Advanced level settings' code, the Yoshi modes
; and their code, the patch hooks' dispatch, the command sprites' bridge, the Init wrapper the stock Init
; call sites call (all eight with Custom sprites on), Expandable graphics' hook for added LZ2 files,
; MSU-1 data's boot check, its screen and its readers, the hooks that read added graphics files and
; songs' streams from its file, the Sprite Graphics Changer and the Graphic/Palette Changers.
; EndofROM runs it at the end of the main pass, after every %PATCH_FREESPACE region is declared and before a
; build's patches, which get what is left and may name its labels. With every switch off it places nothing.
macro YI_InsertFeatureCode()
	if !Define_YI_Feature_AdvancedLevelSettings == !TRUE || !PatchHooks_Level == !TRUE
		incsrc "Features/KeepLevelID.asm"
	endif
	if !Define_YI_Feature_AdditionalLevelIDs == !TRUE
		incsrc "Features/AdditionalLevelIDs.asm"
	endif
	if !Define_YI_Feature_AdvancedTitleScreenSettings == !TRUE
		incsrc "Features/AdvancedTitleScreenSettings.asm"
	endif
	if !Define_YI_Feature_CustomTiles == !TRUE
		%patchcode_in($01)
		!CustomTiles_TemplateTableStart #= pc()
		incsrc "Tables/PerTilesetTemplateTable.asm"
		assert pc()-!CustomTiles_TemplateTableStart == !CustomTiles_RegionBytes, "DATA_per_tileset_template_table is not the custom region's bytes, so the level data after the region would move."
		%endpatchcode()
	endif
	if !PatchHooks_Level == !TRUE || !PatchHooks_GameMode == !TRUE
		incsrc "Features/PatchHooks.asm"
	endif
	%CustomSpriteSpecial()
	if defined("CustomSprites_InitRowUsed")
		incsrc "Features/CustomSpriteInit.asm"
	endif
	if !Define_YI_Feature_AdvancedLevelSettings == !TRUE
		incsrc "Features/AdvancedLevelSettings.asm"
	endif
	if !Define_YI_Feature_AdvancedLevelYoshiSettings == !TRUE
		incsrc "Features/YoshiModes_Load.asm"
	endif
	if !Define_YI_Feature_ExpandableGraphics == !TRUE
		%ADDED_GRAPHICS_CODE()
	endif
	if !Define_YI_Feature_MSU1 == !TRUE
		incsrc "Features/MSU1.asm"
	endif
	if !Define_YI_Feature_ExpandableGraphics == !TRUE && !Define_YI_Feature_MSU1 == !TRUE
		%ADDED_GRAPHICS_FILE_CODE()
	endif
	if !Define_YI_Feature_CustomSprites == !TRUE
		incsrc "Features/SpriteGraphicsChanger.asm"
		incsrc "Features/Layer1Changer.asm"
	endif
	if !Define_YI_Feature_CustomAudio == !TRUE && !Define_YI_Feature_MSU1 == !TRUE
		incsrc "Features/CustomAudioMSU1.asm"
	endif
endmacro

; What a feature places after a build's patches, last in its freespace region: EndofROM runs it after the
; patch hook, with patches on or off. With every switch off it places nothing.
macro YI_InsertFeatureData()
	if !Define_YI_Feature_AdvancedLevelSettings == !TRUE
		incsrc "Features/AdvancedLevelSettings_Records.asm"
	endif
endmacro
