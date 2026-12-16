;#############################################################################################################
;# AddedGraphics.asm -- the macros and the code of added files the cartridge does not ship, of three kinds:
;# LZ16 files $BB-$FE, LZ2 graphics files $BE-$FE and LZ2 tilemaps from $0109.
;#
;# AddedGraphics/Files.asm, on the include path, declares them, a line a file, the LZ16 files, then the LZ2
;# files, then the tilemaps, each ascending by number: %ADDED_GRAPHICS(<number>, <raw length>) an LZ16 file,
;# %ADDED_LZ2_GRAPHICS(<number>, <raw length>) an LZ2 file, %ADDED_TILEMAP(<number>, <raw length>) a
;# tilemap. Two sites read it (docs/yi/added-graphics.md):
;#
;#	%ADDED_GRAPHICS_ROWS()		after DATA_lz16_compressed_gfx_ptrs's last row (Banks/Bank06.asm): the LZ16
;#					rows, $BB up to the highest declared, then DATA_added_lz2_gfx_ptrs, the LZ2
;#					rows, $BE up, then DATA_added_tilemap_ptrs, the tilemaps' rows, $0109 up;
;#					a number no line declares names its kind's gap stream. The patch freespace
;#					region after the table gives way.
;#	%ADDED_GRAPHICS_STREAMS()	after the last stream of the run of compressed streams (Banks/Bank57.asm):
;#					each file's stream, DATA_added_lz16_<number>, DATA_added_lz2_<number> or
;#					DATA_added_tilemap_<number>, compiled by yi_tools/packed.py.
;#
;# The LZ2 branch of CODE_decompress_gfx_file reads an added LZ2 file's row through the hook
;# CODE_AddedGraphics_LZ2Source, and CODE_lz2_decompress_to_sram an added tilemap's through
;# CODE_AddedGraphics_TilemapSource, which %ADDED_GRAPHICS_CODE() places in the default patch freespace
;# (%YI_InsertFeatureCode()).
;#
;# With MSU-1 data on too, the LZ16 and LZ2 graphics files are in the MSU-1 data file, stored decoded, and
;# none of their streams is placed: such a file's row is a file row, bit 23 set over the file's offset in
;# the data file, which AddedGraphics/Offsets.asm on the include path gives (yi_tools/added_graphics.py
;# writes it; the source's, in Features/Defaults/, gives none). CODE_decompress_gfx_file sends a file row's
;# bytes from the data file to VRAM through the hook CODE_AddedGraphics_FileRow, which
;# %ADDED_GRAPHICS_FILE_CODE() places after MSU1.asm's readers. A tilemap is a stream in the ROM either way.
;#
;# Only a build with !Define_YI_Feature_ExpandableGraphics places them; without it a declared file fails the
;# assembly. Banks/Bank06.asm includes this file with the feature on or off, and it places nothing itself.
;#############################################################################################################

; The digits a file's number is written with in its label and its stream's path.
!AddedGraphics_Digit_0 = 0
!AddedGraphics_Digit_1 = 1
!AddedGraphics_Digit_2 = 2
!AddedGraphics_Digit_3 = 3
!AddedGraphics_Digit_4 = 4
!AddedGraphics_Digit_5 = 5
!AddedGraphics_Digit_6 = 6
!AddedGraphics_Digit_7 = 7
!AddedGraphics_Digit_8 = 8
!AddedGraphics_Digit_9 = 9
!AddedGraphics_Digit_10 = A
!AddedGraphics_Digit_11 = B
!AddedGraphics_Digit_12 = C
!AddedGraphics_Digit_13 = D
!AddedGraphics_Digit_14 = E
!AddedGraphics_Digit_15 = F

; What the line of AddedGraphics/Files.asm being read does: counts its kind's rows, writes the LZ16 rows, the
; LZ2 rows, the tilemaps' rows, the streams.
!AddedGraphics_Count = 0
!AddedGraphics_LZ16Rows = 1
!AddedGraphics_LZ2Rows = 2
!AddedGraphics_TilemapRows = 3
!AddedGraphics_Streams = 4

; Each kind, by the key its macro passes: its first number, which its rows start at; the hex digits its
; number is spelled with; its label after DATA_added_; its stream's path before the number and its
; extension; the stream a row no line declares names; whether it is a stream in the ROM with MSU-1 data on
; too, and if not, its offset define's stem after AddedGraphics_Offset_; and what an error calls a file of it.
!AddedGraphics_LZ16First = $BB
!AddedGraphics_LZ16Digits = 2
!AddedGraphics_LZ16Label = lz16
!AddedGraphics_LZ16Path = Graphics/GFX_LZ16_
!AddedGraphics_LZ16Suffix = lz16
!AddedGraphics_LZ16Offset = LZ16_
!AddedGraphics_LZ16Gap = DATA_5CBA89
!AddedGraphics_LZ16Streamed = 0
!AddedGraphics_LZ16Noun = "LZ16 file"

!AddedGraphics_LZ2First = $BE
!AddedGraphics_LZ2Digits = 2
!AddedGraphics_LZ2Label = lz2
!AddedGraphics_LZ2Path = Graphics/GFX_LZ2_ADDED_
!AddedGraphics_LZ2Suffix = lz2
!AddedGraphics_LZ2Offset = LZ2_ADDED_
!AddedGraphics_LZ2Gap = DATA_573C00
!AddedGraphics_LZ2Streamed = 0
!AddedGraphics_LZ2Noun = "LZ2 file"

; The tilemaps continue DATA_lz2_compressed_gfx_ptrs's 265 rows, which CODE_lz2_decompress_to_sram reads a
; 16-bit number from.
!AddedGraphics_TilemapFirst = $0109
!AddedGraphics_TilemapDigits = 4
!AddedGraphics_TilemapLabel = tilemap
!AddedGraphics_TilemapPath = Tilemaps/TILEMAP_ADDED_
!AddedGraphics_TilemapSuffix = lz2
!AddedGraphics_TilemapGap = DATA_573C00
!AddedGraphics_TilemapStreamed = 1
!AddedGraphics_TilemapNoun = "added tilemap"

; Bit 23 of a row: set, the row is a file row, its low 23 bits an offset into the MSU-1 data file; clear, a
; ROM address. No ROM address the rows name has it: the run of streams is in banks $40-$5F
; (yi_tools.added_graphics.FILE_ROW).
!AddedGraphics_FileRow = $800000

; The rows the three kinds together may take: the 342 bytes of the patch freespace after the LZ16 table,
; which gives way to them (yi_tools.added_graphics.ROWS_ROOM).
!AddedGraphics_RowsRoom #= 342/3

; One added LZ16 file: its number, $BB-$FE, and its raw length in bytes, whole rows of tiles ($200-$2000 in
; steps of $200).
macro ADDED_GRAPHICS(Number, Length)
	%AddedGraphics_File(<Number>, LZ16)
endmacro

; One added LZ2 file: its number, $BE-$FE, and its raw length in bytes, $1000 (Layer 1's 4bpp tiles) or $0800
; (Layer 3's 2bpp tiles).
macro ADDED_LZ2_GRAPHICS(Number, Length)
	%AddedGraphics_File(<Number>, LZ2)
endmacro

; One added tilemap: its number, $0109 up, and its raw length in bytes, $1000 (Layer 2's 32x64 words) or
; $0800 (Layer 3's 32x32 words).
macro ADDED_TILEMAP(Number, Length)
	%AddedGraphics_File(<Number>, Tilemap)
endmacro

; Sets !AddedGraphics_Name to <Number> in <Digits> hex digits, 2 or 4, as a label and a path spell it.
macro AddedGraphics_Spell(Number, Digits)
	!AddedGraphics_Nibble3 #= (<Number>>>12)&$0F
	!AddedGraphics_Nibble2 #= (<Number>>>8)&$0F
	!AddedGraphics_Nibble1 #= (<Number>>>4)&$0F
	!AddedGraphics_Nibble0 #= <Number>&$0F
	if <Digits> == 4
		!AddedGraphics_Name = !{AddedGraphics_Digit_!{AddedGraphics_Nibble3}}!{AddedGraphics_Digit_!{AddedGraphics_Nibble2}}!{AddedGraphics_Digit_!{AddedGraphics_Nibble1}}!{AddedGraphics_Digit_!{AddedGraphics_Nibble0}}
	else
		!AddedGraphics_Name = !{AddedGraphics_Digit_!{AddedGraphics_Nibble1}}!{AddedGraphics_Digit_!{AddedGraphics_Nibble0}}
	endif
endmacro

; One file's row or stream, as the reading asks, <Kind> the key of its kind's defines. The counting also
; defines !AddedGraphics_Declared_<Kind>_<number>, which %LEVEL_TILEMAPS asks for (AdvancedLevelSettings.asm).
; The compile step reads the file first and refuses any other line (yi_tools/added_graphics.py), so only what
; it cannot see is checked here: the feature off, and USA V1.1, whose garbage block at $06FEAA would
; overwrite the rows.
macro AddedGraphics_File(Number, Kind)
	if !Define_YI_Feature_ExpandableGraphics != !TRUE
		error "AddedGraphics/Files.asm declares !{AddedGraphics_<Kind>Noun} <Number>, which only a build with Expandable graphics carries."
	endif
	%AddedGraphics_Spell(<Number>, !{AddedGraphics_<Kind>Digits})
	if !AddedGraphics_Reading == !AddedGraphics_Count
		!{AddedGraphics_<Kind>Rows_Count} #= <Number>-!AddedGraphics_<Kind>First+1
		!{AddedGraphics_Declared_<Kind>_!{AddedGraphics_Name}} = 1
	elseif !AddedGraphics_Reading == !AddedGraphics_<Kind>Rows
		%FEATURE_USA_V10_ONLY("Expandable graphics with added files")
		while !AddedGraphics_Row < <Number>
			dl !AddedGraphics_<Kind>Gap				; no file: the kind's gap stream
			!AddedGraphics_Row #= !AddedGraphics_Row+1
		endwhile
		!AddedGraphics_Row #= <Number>+1
		if !Define_YI_Feature_MSU1 == !TRUE && !AddedGraphics_<Kind>Streamed == 0
			if not(defined("AddedGraphics_Offset_!{AddedGraphics_<Kind>Offset}!{AddedGraphics_Name}"))
				error "AddedGraphics/Offsets.asm gives no offset in the MSU-1 data file for !{AddedGraphics_<Kind>Noun} <Number>."
			endif
			assert !{AddedGraphics_Offset_!{AddedGraphics_<Kind>Offset}!{AddedGraphics_Name}} < !AddedGraphics_FileRow, "!{AddedGraphics_<Kind>Noun} <Number>'s offset in the MSU-1 data file passes the 23 bits a file row holds."
			dl !AddedGraphics_FileRow|!{AddedGraphics_Offset_!{AddedGraphics_<Kind>Offset}!{AddedGraphics_Name}}	; a file row
		else
			dl DATA_added_!{AddedGraphics_<Kind>Label}_!{AddedGraphics_Name}
		endif
	elseif !AddedGraphics_Reading == !AddedGraphics_Streams
		if !Define_YI_Feature_MSU1 != !TRUE || !AddedGraphics_<Kind>Streamed == 1
			; The path is a define so that yi_tools.packed.registry, which reads the incbins of the source,
			; does not take it for a file of the cartridge.
			!AddedGraphics_Stream = "!{AddedGraphics_<Kind>Path}!{AddedGraphics_Name}.!{AddedGraphics_<Kind>Suffix}"
DATA_added_!{AddedGraphics_<Kind>Label}_!{AddedGraphics_Name}:
			incbin !AddedGraphics_Stream
		endif
	endif
endmacro

; The rows of the added files, written right after DATA_lz16_compressed_gfx_ptrs's last: the LZ16 rows, then
; DATA_added_lz2_gfx_ptrs and the LZ2 rows, then DATA_added_tilemap_ptrs and the tilemaps' rows. With the
; feature off, only the check that none is declared.
macro ADDED_GRAPHICS_ROWS()
	; The tilemaps' numbers continue the LZ2 table's rows.
	assert DATA_lz16_compressed_gfx_ptrs-DATA_lz2_compressed_gfx_ptrs == 3*!AddedGraphics_TilemapFirst, "DATA_lz2_compressed_gfx_ptrs is not the ", dec(!AddedGraphics_TilemapFirst), " rows the added tilemaps' numbers continue."
	!AddedGraphics_LZ16Rows_Count = 0
	!AddedGraphics_LZ2Rows_Count = 0
	!AddedGraphics_TilemapRows_Count = 0
	!AddedGraphics_Reading = !AddedGraphics_Count
	incsrc "AddedGraphics/Files.asm"
	!AddedGraphics_RowsTaken #= !AddedGraphics_LZ16Rows_Count+!AddedGraphics_LZ2Rows_Count+!AddedGraphics_TilemapRows_Count
	; Rows past the room are not written, so that this fails rather than the bank border the region ends at.
	assert !AddedGraphics_RowsTaken <= !AddedGraphics_RowsRoom, "The added files take ", dec(!AddedGraphics_RowsTaken), " rows, ", dec(!AddedGraphics_LZ16Rows_Count), " LZ16, ", dec(!AddedGraphics_LZ2Rows_Count), " LZ2 and ", dec(!AddedGraphics_TilemapRows_Count), " tilemap; the freespace after the LZ16 table holds ", dec(!AddedGraphics_RowsRoom), "."
	if !Define_YI_Feature_ExpandableGraphics == !TRUE && !AddedGraphics_RowsTaken <= !AddedGraphics_RowsRoom
		if !Define_YI_Feature_MSU1 == !TRUE
			incsrc "AddedGraphics/Offsets.asm"
		endif
		!AddedGraphics_Reading = !AddedGraphics_LZ16Rows
		!AddedGraphics_Row #= !AddedGraphics_LZ16First
		incsrc "AddedGraphics/Files.asm"
DATA_added_lz2_gfx_ptrs:
		!AddedGraphics_Reading = !AddedGraphics_LZ2Rows
		!AddedGraphics_Row #= !AddedGraphics_LZ2First
		incsrc "AddedGraphics/Files.asm"
DATA_added_tilemap_ptrs:
		!AddedGraphics_Reading = !AddedGraphics_TilemapRows
		!AddedGraphics_Row #= !AddedGraphics_TilemapFirst
		incsrc "AddedGraphics/Files.asm"
	endif
endmacro

; The streams of the added files, inside the run of compressed streams. With MSU-1 data on, which keeps the
; LZ16 and LZ2 files in its data file, only the tilemaps'.
macro ADDED_GRAPHICS_STREAMS()
	if !Define_YI_Feature_ExpandableGraphics == !TRUE
		!AddedGraphics_Reading = !AddedGraphics_Streams
		incsrc "AddedGraphics/Files.asm"
	endif
endmacro

; The hooks' code, in the default patch freespace: %YI_InsertFeatureCode() runs it with the feature on, whether
; or not a file is declared.
macro ADDED_GRAPHICS_CODE()
	%patchcode()

;---------------------------------------------------------------------------
; CODE_AddedGraphics_LZ2Source -- the stream of the LZ2 file being loaded,
; for the SuperFX LZ2 decompressor. JSLed from CODE_decompress_lc_lz2 in
; place of its loads of R9 and R4 from DATA_lz2_compressed_gfx_ptrs, which it
; runs for a stock number. An added number, $BE up, reads its row of
; DATA_added_lz2_gfx_ptrs instead and clears direct page $0C, the number,
; so the Mode 7 test after (CMP.b #$B1) takes the plain DMA to VRAM.
;
; INPUTS:   A and X 16-bit; X = the file number times three; DBR $00.
; OUTPUTS:  R9 = the stream's address, R4 = its bank.
; MODIFIES: A; $0C-$0D for an added number.
;---------------------------------------------------------------------------
CODE_AddedGraphics_LZ2Source:
	CPX.w #!AddedGraphics_LZ2First*3
	BCS.b .Added
	LDA.l DATA_lz2_compressed_gfx_ptrs,x
	STA.w !REGISTER_SuperFX_R9_GeneralPurpose3Lo
	LDA.l DATA_lz2_compressed_gfx_ptrs+$02,x
	AND.w #$00FF
	STA.w !REGISTER_SuperFX_R4_LMULTResultLo
	RTL

.Added:
	LDA.l DATA_added_lz2_gfx_ptrs-(!AddedGraphics_LZ2First*3),x
	STA.w !REGISTER_SuperFX_R9_GeneralPurpose3Lo
	LDA.l DATA_added_lz2_gfx_ptrs-(!AddedGraphics_LZ2First*3)+$02,x
	AND.w #$00FF
	STA.w !REGISTER_SuperFX_R4_LMULTResultLo
	STZ.b $0C
	RTL

;---------------------------------------------------------------------------
; CODE_AddedGraphics_TilemapSource -- the stream of the LZ2 file
; CODE_lz2_decompress_to_sram decodes, for the SuperFX LZ2 decompressor.
; JSLed from it in place of its loads of R9 and R4 from
; DATA_lz2_compressed_gfx_ptrs, which it runs for a stock number. An added
; tilemap's number, $0109 up, reads its row of DATA_added_tilemap_ptrs
; instead.
;
; INPUTS:   A and X 16-bit; X = the file number times three; a data bank in
;           which the SuperFX registers are, as the stock loads need.
; OUTPUTS:  R9 = the stream's address, R4 = its bank.
; MODIFIES: A.
;---------------------------------------------------------------------------
CODE_AddedGraphics_TilemapSource:
	CPX.w #!AddedGraphics_TilemapFirst*3
	BCS.b .Added
	LDA.l DATA_lz2_compressed_gfx_ptrs,x
	STA.w !REGISTER_SuperFX_R9_GeneralPurpose3Lo
	LDA.l DATA_lz2_compressed_gfx_ptrs+$02,x
	AND.w #$00FF
	STA.w !REGISTER_SuperFX_R4_LMULTResultLo
	RTL

.Added:
	LDA.l DATA_added_tilemap_ptrs-(!AddedGraphics_TilemapFirst*3),x
	STA.w !REGISTER_SuperFX_R9_GeneralPurpose3Lo
	LDA.l DATA_added_tilemap_ptrs-(!AddedGraphics_TilemapFirst*3)+$02,x
	AND.w #$00FF
	STA.w !REGISTER_SuperFX_R4_LMULTResultLo
	RTL

	%endpatchcode()
endmacro

; The file rows' hook, in the default patch freespace after MSU1.asm's code: %YI_InsertFeatureCode() runs it
; with Expandable graphics and MSU-1 data both on, whether or not a file is declared.
macro ADDED_GRAPHICS_FILE_CODE()
	%patchcode()

;---------------------------------------------------------------------------
; CODE_AddedGraphics_FileRow -- an added file whose row is a file row goes
; from the MSU-1 data file straight to VRAM, where the stock path decodes it
; to the cartridge RAM's buffer and sends that. JMLed to from
; CODE_decompress_gfx_file in place of the six instructions it opens with,
; which it runs. A ROM row, and every stock number, goes on with the stock
; path at CODE_decompress_gfx_file_format. For a file row it seeks to the
; file's part (its length, a word, then its bytes), sends to the slot's VRAM
; address what the stock DMA would -- an LZ2 file's length, which the
; decoder returns; for an LZ16 file the scene program's size, past the
; part's length word -- and returns from CODE_decompress_gfx_file by its
; RTS, CODE_decompress_gfx_file_return, with Y as the stock path leaves it:
; past an LZ16 entry's size word.
;
; An added number reaches it only from a level's graphics setting, through
; CODE_load_level_gfx, which runs in forced blank with the NMI, the IRQ and
; HDMA off, as CODE_MSU1_DmaToVram needs (docs/yi/added-graphics.md).
;
; INPUTS:   M 8-bit, X 16-bit; A = the file number; $0E = the VRAM word
;           address, bit 15 set for an LZ16 file; Y = the entry of
;           DATA_scene_gfx_layout; DBR $00.
; OUTPUTS:  a ROM row: at CODE_decompress_gfx_file_format, M 16-bit,
;           $0C = the number, X = the number times three, as the displaced
;           instructions leave them. A file row: returns from
;           CODE_decompress_gfx_file, M 8-bit.
; MODIFIES: A; $0C-$0D; for a file row, $0A-$0B (LZ16), X, DMA channel 0
;           and the VRAM address.
;---------------------------------------------------------------------------
CODE_AddedGraphics_FileRow:
	REP.b #$20
	AND.w #$00FF
	STA.b $0C
	ASL
	ADC.b $0C
	TAX
	BIT.b $0E
	BMI.b .LZ16
	CPX.w #!AddedGraphics_LZ2First*3
	BCC.b .Rom
	LDA.l DATA_added_lz2_gfx_ptrs-(!AddedGraphics_LZ2First*3)+$01,x
	BPL.b .Rom					; bit 23 clear: a ROM row
	AND.w #$7F00
	XBA
	PHA
	LDA.l DATA_added_lz2_gfx_ptrs-(!AddedGraphics_LZ2First*3),x
	PLX
	JSL.l CODE_MSU1_Seek
	SEP.b #$20
	LDA.w !REGISTER_MSU1_Read_DataReadPort
	XBA
	LDA.w !REGISTER_MSU1_Read_DataReadPort
	XBA
	REP.b #$20					; A = the part's length: the bytes the decoder returns
	BRA.b .Send

.Rom:
	JML.l CODE_decompress_gfx_file_format		; the stock path

.LZ16:
	CPX.w #!AddedGraphics_LZ16First*3
	BCC.b .Rom
	LDA.l DATA_lz16_compressed_gfx_ptrs+$01,x
	BPL.b .Rom					; bit 23 clear: a ROM row
	AND.w #$7F00
	XBA
	PHA
	LDA.l DATA_lz16_compressed_gfx_ptrs,x
	PLX
	JSL.l CODE_MSU1_Seek
	SEP.b #$20
	LDA.w !REGISTER_MSU1_Read_DataReadPort
	LDA.w !REGISTER_MSU1_Read_DataReadPort		; past the part's length
	REP.b #$20
	LDA.w DATA_scene_gfx_layout+$03,y		; the entry's size, which the stock DMA sends
	STA.b $0A
	INY
	INY
.Send:
	LDX.b $0E
	JSL.l CODE_MSU1_DmaToVram
	SEP.b #$20
	JML.l CODE_decompress_gfx_file_return

	%endpatchcode()
endmacro
