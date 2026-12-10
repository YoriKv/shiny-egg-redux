;#############################################################################################################
;# CustomTiles/Tiles.asm -- the Map16 pages and tiles a build with Custom tiles adds, none.
;#
;# SuperFX/Banks/Bank0A.asm and Banks/Bank4C.asm include this from the include path, through the macros of
;# Features/CustomTiles.asm: the first writes the pages' DATA_bg_type_table entries, the second their tiles and
;# offsets. Features/Defaults/, this one's folder, is searched last; an editor project's overlay holds its own at
;# this path, written by yi_tools.custom_tiles.fragment, which is also the one reader of it
;# (docs/yi/custom-tiles.md). A page, its tiles ascending after it, pages ascending:
;#
;#	%CUSTOM_TILES_PAGE($A8, $02, $00, $00)
;#	%CUSTOM_TILE($A8, $00, $0080, $0081, $0090, $0091)
;#############################################################################################################
