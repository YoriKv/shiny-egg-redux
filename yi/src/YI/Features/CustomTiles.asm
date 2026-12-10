;#############################################################################################################
;# CustomTiles.asm -- the macros of custom tiles: Map16 pages $A8-$FF past the cartridge's, and their tiles.
;#
;# CustomTiles/Tiles.asm, on the include path, declares them: a page line, then the page's tiles ascending,
;# pages ascending (yi_tools/custom_tiles.py writes it and refuses any other line before asar runs):
;#
;#	%CUSTOM_TILES_PAGE(<page>, <byte 0>, <byte 1>, <byte 2>)	; the page's DATA_bg_type_table entry
;#	%CUSTOM_TILE(<page>, <tile>, <word 0>, <word 1>, <word 2>, <word 3>)	; its four tilemap words
;#
;# Both passes read it (docs/yi/custom-tiles.md):
;#
;#	%CUSTOM_TILES_BG_TYPES()	SuperFX pass, after DATA_bg_type_table's 168 stock entries (Bank0A): an
;#					entry for each page $A8-$FF, a declared page's bytes or $00,$00,$00; the
;#					table starts 264 bytes earlier and still ends where it did. With the feature
;#					off it places nothing and only checks that the file declares nothing.
;#	%CUSTOM_TILES_REGION()		main pass, at the end of the stock block data in bank $4C, in place of
;#					DATA_per_tileset_template_table's 2,696 bytes: the declared pages' tiles, a
;#					page after another from its tile 0 to its highest, a hole drawn as cell word
;#					$0000 draws; $FF up to the region's last 512 bytes; then
;#					DATA_CustomTiles_PageOffsets, a page offset from DATA_4C33F2 for every page
;#					$00-$FF: the stock 167 read from the SuperFX blob, $A7 and a page nothing
;#					declares 0, page $00's tile 0.
;#
;# The SuperFX pass names the offset table by DATA_CustomTiles_PageOffsets too, at the same address: the
;# region's start, where the stock block data ends, is the end of SuperFX bank $4C's block both passes see.
;#############################################################################################################

!CustomTiles_RegionBytes = 2696					; DATA_per_tileset_template_table's bytes
!CustomTiles_OffsetTableBytes = $0200				; a word for each of the 256 pages
!CustomTiles_StockPages = $A7					; DATA_4C32A4's entries, pages $00-$A6
!CustomTiles_StockBgTypes = $A8					; DATA_bg_type_table's stock entries, pages $00-$A7
!CustomTiles_FirstPage = $A8
!CustomTiles_HoleWord = $18FF					; each of the four words of stock cell word $0000

; What the line of CustomTiles/Tiles.asm being read writes: 1 the collision entries, 2 the tiles.
!CustomTiles_BgTypes = 1
!CustomTiles_Tiles = 2

; A page: its number, $A8-$FF, and the three bytes of its DATA_bg_type_table entry.
macro CUSTOM_TILES_PAGE(Page, Byte0, Byte1, Byte2)
	if !Define_YI_Feature_CustomTiles != !TRUE
		error "CustomTiles/Tiles.asm declares Map16 page <Page>, which only a build with Custom tiles carries."
	endif
	!CustomTiles_Page #= <Page>
	if !CustomTiles_Reading == !CustomTiles_BgTypes
		!{CustomTiles_Bg0_!{CustomTiles_Page}} #= <Byte0>
		!{CustomTiles_Bg1_!{CustomTiles_Page}} #= <Byte1>
		!{CustomTiles_Bg2_!{CustomTiles_Page}} #= <Byte2>
	else
		!{CustomTiles_Offset_!{CustomTiles_Page}} #= pc()-FXDATA_4C33F2
		!CustomTiles_NextTile #= 0
	endif
endmacro

; A tile of the page declared last: its number in the page and its four tilemap words, top left, top right,
; bottom left, bottom right. The tiles below it the file skips are holes.
macro CUSTOM_TILE(Page, Tile, Word0, Word1, Word2, Word3)
	if !Define_YI_Feature_CustomTiles != !TRUE
		error "CustomTiles/Tiles.asm declares Map16 tile <Page>:<Tile>, which only a build with Custom tiles carries."
	endif
	if !CustomTiles_Reading == !CustomTiles_Tiles
		while !CustomTiles_NextTile < <Tile>
			dw !CustomTiles_HoleWord,!CustomTiles_HoleWord,!CustomTiles_HoleWord,!CustomTiles_HoleWord
			!CustomTiles_NextTile #= !CustomTiles_NextTile+1
		endwhile
		dw <Word0>,<Word1>,<Word2>,<Word3>
		!CustomTiles_NextTile #= <Tile>+1
	endif
endmacro

; The collision entries of pages $A8-$FF, right after the 168 stock ones; with the feature off, only the check
; that the file declares nothing.
macro CUSTOM_TILES_BG_TYPES()
	!CustomTiles_Reading = !CustomTiles_BgTypes
	incsrc "CustomTiles/Tiles.asm"
	if !Define_YI_Feature_CustomTiles == !TRUE
		!CustomTiles_Page #= !CustomTiles_FirstPage
		while !CustomTiles_Page <= $FF
			if defined("CustomTiles_Bg0_!{CustomTiles_Page}")
				db !{CustomTiles_Bg0_!{CustomTiles_Page}},!{CustomTiles_Bg1_!{CustomTiles_Page}},!{CustomTiles_Bg2_!{CustomTiles_Page}}
			else
				db $00,$00,$00
			endif
			!CustomTiles_Page #= !CustomTiles_Page+1
		endwhile
	endif
endmacro

; The custom region, right after SuperFX bank $4C's block (Banks/Bank4C.asm), whose last bytes are the stock
; block data. !YI_SuperFXCodeBlockIndex is then the blob offset of the block's end, so a stock offset is read
; from the blob at that less the bytes from it back to DATA_4C32A4's entry.
macro CUSTOM_TILES_REGION()
	!CustomTiles_Start #= pc()
	!CustomTiles_BlobEnd #= !YI_SuperFXCodeBlockIndex
DATA_CustomTiles_Blocks:
	!CustomTiles_Reading = !CustomTiles_Tiles
	incsrc "CustomTiles/Tiles.asm"
	!CustomTiles_Offsets #= !CustomTiles_Start+!CustomTiles_RegionBytes-!CustomTiles_OffsetTableBytes
	assert pc() <= !CustomTiles_Offsets, "The custom tiles are ", dec(pc()-!CustomTiles_Offsets), " bytes over the ", dec(!CustomTiles_RegionBytes-!CustomTiles_OffsetTableBytes), " their region holds."
	fillbyte $FF : fill !CustomTiles_Offsets-pc()
DATA_CustomTiles_PageOffsets:
	!CustomTiles_Page #= 0
	while !CustomTiles_Page < !CustomTiles_StockPages
		dw readfile2("SuperFX/SuperFXCode_YI.bin", !CustomTiles_BlobEnd-(!CustomTiles_Start-FXDATA_4C32A4)+!CustomTiles_Page*2)
		!CustomTiles_Page #= !CustomTiles_Page+1
	endwhile
	while !CustomTiles_Page <= $FF
		if defined("CustomTiles_Offset_!{CustomTiles_Page}")
			dw !{CustomTiles_Offset_!{CustomTiles_Page}}
		else
			dw $0000					; no tiles: page $00's tile 0
		endif
		!CustomTiles_Page #= !CustomTiles_Page+1
	endwhile
	assert pc() == !CustomTiles_Start+!CustomTiles_RegionBytes, "The custom region is not DATA_per_tileset_template_table's bytes."
endmacro
