;#############################################################################################################
;# AddedGraphics.asm -- the macros and the code of added graphics files: LZ16 files $BB-$FE and LZ2 files
;# $BE-$FE the cartridge does not ship.
;#
;# AddedGraphics/Files.asm, on the include path, declares them, a line a file, the LZ16 files then the LZ2
;# files, each ascending by number: %ADDED_GRAPHICS(<number>, <raw length>) an LZ16 file,
;# %ADDED_LZ2_GRAPHICS(<number>, <raw length>) an LZ2 file. Two sites read it (docs/yi/added-graphics.md):
;#
;#	%ADDED_GRAPHICS_ROWS()		after DATA_lz16_compressed_gfx_ptrs's last row (Banks/Bank06.asm): the LZ16
;#					rows, $BB up to the highest declared, then DATA_added_lz2_gfx_ptrs, the LZ2
;#					rows, $BE up to the highest declared; a number no line declares names its
;#					kind's $00 stream. The patch freespace region after the table gives way.
;#	%ADDED_GRAPHICS_STREAMS()	after the last stream of the run of compressed streams (Banks/Bank57.asm):
;#					each file's stream, DATA_added_lz16_<number> or DATA_added_lz2_<number>,
;#					compiled by yi_tools/packed.py.
;#
;# The LZ2 branch of CODE_decompress_gfx_file reads an added LZ2 file's row through the hook
;# CODE_AddedGraphics_LZ2Source, which %ADDED_GRAPHICS_CODE() places in the default patch freespace
;# (%YI_InsertFeatureCode()).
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
; LZ2 rows, the streams.
!AddedGraphics_Count = 0
!AddedGraphics_LZ16Rows = 1
!AddedGraphics_LZ2Rows = 2
!AddedGraphics_Streams = 3

; The first number of each kind, which its rows start at.
!AddedGraphics_LZ16First = $BB
!AddedGraphics_LZ2First = $BE

; The rows both kinds together may take: the 342 bytes of the patch freespace after the LZ16 table, which
; gives way to them (yi_tools.added_graphics.ROWS_ROOM).
!AddedGraphics_RowsRoom #= 342/3

; One added LZ16 file: its number, $BB-$FE, and its raw length in bytes, whole rows of tiles ($200-$2000 in
; steps of $200).
macro ADDED_GRAPHICS(Number, Length)
	%AddedGraphics_File(<Number>, LZ16, lz16, LZ16_, !AddedGraphics_LZ16Rows, DATA_5CBA89)
endmacro

; One added LZ2 file: its number, $BE-$FE, and its raw length in bytes, $1000 (Layer 1's 4bpp tiles) or $0800
; (Layer 3's 2bpp tiles).
macro ADDED_LZ2_GRAPHICS(Number, Length)
	%AddedGraphics_File(<Number>, LZ2, lz2, LZ2_ADDED_, !AddedGraphics_LZ2Rows, DATA_573C00)
endmacro

; One file's row or stream, as the reading asks: <Kind> as an error names it, <Suffix> its label's and its
; stream's, <Stem> its stream's file name after GFX_, <Reading> the reading that writes its row and <Gap> the
; stream a row no line declares names. The compile step reads the file first and refuses any other line
; (yi_tools/added_graphics.py), so only what it cannot see is checked here: the feature off, and USA V1.1,
; whose garbage block at $06FEAA would overwrite the rows.
macro AddedGraphics_File(Number, Kind, Suffix, Stem, Reading, Gap)
	if !Define_YI_Feature_ExpandableGraphics != !TRUE
		error "AddedGraphics/Files.asm declares <Kind> file <Number>, which only a build with Expandable graphics carries."
	endif
	!AddedGraphics_High #= <Number>>>4
	!AddedGraphics_Low #= <Number>&$0F
	!AddedGraphics_Name = !{AddedGraphics_Digit_!{AddedGraphics_High}}!{AddedGraphics_Digit_!{AddedGraphics_Low}}
	if !AddedGraphics_Reading == !AddedGraphics_Count
		!{AddedGraphics_<Kind>Rows_Count} #= <Number>-!AddedGraphics_<Kind>First+1
	elseif !AddedGraphics_Reading == <Reading>
		if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
			error "Added graphics files build USA V1.0 only."
		endif
		while !AddedGraphics_Row < <Number>
			dl <Gap>						; no file: the kind's $00 stream
			!AddedGraphics_Row #= !AddedGraphics_Row+1
		endwhile
		!AddedGraphics_Row #= <Number>+1
		dl DATA_added_<Suffix>_!{AddedGraphics_Name}
	elseif !AddedGraphics_Reading == !AddedGraphics_Streams
		; The path is a define so that yi_tools.packed.registry, which reads the incbins of the source, does
		; not take it for a file of the cartridge.
		!AddedGraphics_Stream = "Graphics/GFX_<Stem>!{AddedGraphics_Name}.<Suffix>"
DATA_added_<Suffix>_!{AddedGraphics_Name}:
		incbin !AddedGraphics_Stream
	endif
endmacro

; The rows of the added files, written right after DATA_lz16_compressed_gfx_ptrs's last: the LZ16 rows, then
; DATA_added_lz2_gfx_ptrs and the LZ2 rows. With the feature off, only the check that none is declared.
macro ADDED_GRAPHICS_ROWS()
	!AddedGraphics_LZ16Rows_Count = 0
	!AddedGraphics_LZ2Rows_Count = 0
	!AddedGraphics_Reading = !AddedGraphics_Count
	incsrc "AddedGraphics/Files.asm"
	; Rows past the room are not written, so that this fails rather than the bank border the region ends at.
	assert !AddedGraphics_LZ16Rows_Count+!AddedGraphics_LZ2Rows_Count <= !AddedGraphics_RowsRoom, "The added graphics files take ", dec(!AddedGraphics_LZ16Rows_Count+!AddedGraphics_LZ2Rows_Count), " rows, ", dec(!AddedGraphics_LZ16Rows_Count), " LZ16 and ", dec(!AddedGraphics_LZ2Rows_Count), " LZ2; the freespace after the LZ16 table holds ", dec(!AddedGraphics_RowsRoom), "."
	if !Define_YI_Feature_ExpandableGraphics == !TRUE && !AddedGraphics_LZ16Rows_Count+!AddedGraphics_LZ2Rows_Count <= !AddedGraphics_RowsRoom
		!AddedGraphics_Reading = !AddedGraphics_LZ16Rows
		!AddedGraphics_Row #= !AddedGraphics_LZ16First
		incsrc "AddedGraphics/Files.asm"
DATA_added_lz2_gfx_ptrs:
		!AddedGraphics_Reading = !AddedGraphics_LZ2Rows
		!AddedGraphics_Row #= !AddedGraphics_LZ2First
		incsrc "AddedGraphics/Files.asm"
	endif
endmacro

; The streams of the added files, inside the run of compressed streams.
macro ADDED_GRAPHICS_STREAMS()
	if !Define_YI_Feature_ExpandableGraphics == !TRUE
		!AddedGraphics_Reading = !AddedGraphics_Streams
		incsrc "AddedGraphics/Files.asm"
	endif
endmacro

; The hook's code, in the default patch freespace: %YI_InsertFeatureCode() runs it with the feature on, whether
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

	%endpatchcode()
endmacro
