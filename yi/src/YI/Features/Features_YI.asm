;#############################################################################################################
;# Features_YI.asm -- the switch of every feature, off by default.
;#
;# A feature is asm this disassembly carries and assembles only when a build asks for it
;# (yi_tools/features.py declares each one). Its switch is a define, !Define_YI_Feature_<Name>, whose
;# default is declared here, guarded so that a --define on asar's command line wins:
;#
;#	if defined("Define_YI_Feature_<Name>") == !FALSE
;#		!Define_YI_Feature_<Name> = !FALSE
;#	endif
;#
;# The feature's own code sits behind "if !Define_YI_Feature_<Name> == !TRUE", at the place it changes when
;# it is a few lines and in a file of this folder when it is more. With every switch off the build is the
;# shipped cartridge.
;#############################################################################################################

; Expandable graphics: the compressed streams of Banks/Bank57.asm may end anywhere in the free bytes after
; them instead of exactly where those begin (DATA_compressed_streams_end), and a build may add graphics files
; (Features/AddedGraphics.asm).
if defined("Define_YI_Feature_ExpandableGraphics") == !FALSE
	!Define_YI_Feature_ExpandableGraphics = !FALSE
endif

; Expandable levels: the level data of a bank that outgrows its room moves into the free bytes of banks
; $51 and $50, as yi_tools/level_layout.py places it, and every level has its own object and sprite
; file (LevelPools/ and the pointer table say how).
if defined("Define_YI_Feature_ExpandableLevels") == !FALSE
	!Define_YI_Feature_ExpandableLevels = !FALSE
endif

; Expandable strings: the intro story and the ending move to the free bytes of bank $51, and the credits
; pages that outgrow their home move to the end of bank $00's level data, as yi_tools/strings_layout.py
; places them (%MOVED_TEXT); each home keeps its bytes as a fill (%TEXT_FILL).
if defined("Define_YI_Feature_ExpandableStrings") == !FALSE
	!Define_YI_Feature_ExpandableStrings = !FALSE
endif

; Remove unused assets: the files yi_tools/unused_assets.py declares are not assembled. The build shadows
; each with a file of no bytes on the include path, so its incbin places nothing, and writes
; RemoveUnusedAssets/StandIns.asm, which points each removed compressed file's row at its stand-in
; (Banks/Bank06.asm includes it).
if defined("Define_YI_Feature_RemoveUnusedAssets") == !FALSE
	!Define_YI_Feature_RemoveUnusedAssets = !FALSE
endif

; Advanced level settings: a level may name settings beyond its header, kept in a list last in the default
; patch freespace (Features/AdvancedLevelSettings_Records.asm), read by the code of
; Features/AdvancedLevelSettings.asm from its hooks (docs/yi/advanced-level-settings.md): the graphics file
; each of the level's thirteen slots loads, and how the player arrives from the world map.
if defined("Define_YI_Feature_AdvancedLevelSettings") == !FALSE
	!Define_YI_Feature_AdvancedLevelSettings = !FALSE
endif

; Custom tiles: Map16 pages $A8-$FF past the cartridge's, each with a collision entry and its tiles, declared by
; CustomTiles/Tiles.asm (Features/CustomTiles.asm), and standard object $F7, which places one cell word over a
; rectangle. The tiles and the 256-entry page offset table take DATA_per_tileset_template_table's bytes in bank
; $4C, and that table moves to bank $01's patch freespace (docs/yi/custom-tiles.md).
if defined("Define_YI_Feature_CustomTiles") == !FALSE
	!Define_YI_Feature_CustomTiles = !FALSE
endif

; What the features place first in patch freespace: Custom tiles' moved table, Advanced level settings' code,
; Expandable graphics' hook for added LZ2 files.
; EndofROM runs it at the end of the main pass, after every %PATCH_FREESPACE region is declared and before a
; build's patches, which get what is left and may name its labels. With every switch off it places nothing.
macro YI_InsertFeatureCode()
	if !Define_YI_Feature_CustomTiles == !TRUE
		%patchcode_in($01)
		!CustomTiles_TemplateTableStart #= pc()
		incsrc "Tables/PerTilesetTemplateTable.asm"
		assert pc()-!CustomTiles_TemplateTableStart == !CustomTiles_RegionBytes, "DATA_per_tileset_template_table is not the custom region's bytes, so the level data after the region would move."
		%endpatchcode()
	endif
	if !Define_YI_Feature_AdvancedLevelSettings == !TRUE
		incsrc "Features/AdvancedLevelSettings.asm"
	endif
	if !Define_YI_Feature_ExpandableGraphics == !TRUE
		%ADDED_GRAPHICS_CODE()
	endif
endmacro

; What a feature places after a build's patches, last in its freespace region: EndofROM runs it after the
; patch hook, with patches on or off. With every switch off it places nothing.
macro YI_InsertFeatureData()
	if !Define_YI_Feature_AdvancedLevelSettings == !TRUE
		incsrc "Features/AdvancedLevelSettings_Records.asm"
	endif
endmacro
