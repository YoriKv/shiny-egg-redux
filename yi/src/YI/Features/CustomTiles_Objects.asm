;#############################################################################################################
;# CustomTiles_Objects.asm -- Custom tiles' standard objects $F7, the direct tile, and $F8, the tile pattern.
;#
;# Banks/Bank12.asm includes it at UNK_standard_object_padding when Custom tiles is on: the init entries of
;# $F7 and $F8 after DATA_standard_object_init_ptrs' last, $F9-$FE's left $0000, the two objects' code, then
;# $00 up to the padding's 256 bytes, so DATA_object_property_table does not move. Bank12 gives the two
;# objects their property bytes after that table (docs/yi/custom-tiles.md).
;#############################################################################################################

	dw CODE_CustomTiles_DirectTileInit-$01		; standard object $F7
	dw CODE_CustomTiles_TilePatternInit-$01		; standard object $F8
	dw $0000,$0000,$0000,$0000,$0000,$0000		; $F9-$FE: none

;---------------------------------------------------------------------------
; CODE_CustomTiles_DirectTileInit -- standard object $F7, the direct tile:
; F7, screen, cell, width, height, then the cell word it places on every cell
; of the rectangle, low byte first. Bank10 has read the size bytes and left
; !RAM_YI_Level_ObjectStreamOffsetLo just past them, and its record loop
; resumes from it, so the init takes the word and steps the offset over it;
; the walker then calls CODE_CustomTiles_DirectTileStamp once a cell.
;
; INPUTS:   !RAM_YI_Level_ObjectStreamOffsetLo = the cell word's offset.
; OUTPUTS:  !RAM_YI_Level_ObjectIDLo = the cell word, in place of the object
;           ID; !RAM_YI_Level_ObjectStreamOffsetLo stepped over the word.
;---------------------------------------------------------------------------
CODE_CustomTiles_DirectTileInit:
	REP.b #$30
	LDY.b !RAM_YI_Level_ObjectStreamOffsetLo
	LDA.b [!RAM_YI_Level_LevelDataPtrLo],y
	STA.b !RAM_YI_Level_ObjectIDLo			; the cell word, in place of the object ID
	INY
	INY
	STY.b !RAM_YI_Level_ObjectStreamOffsetLo
	SEP.b #$10
	LDX.b #(CODE_CustomTiles_DirectTileStamp-$01)>>16
	LDA.w #CODE_CustomTiles_DirectTileStamp-$01
	JMP.w CODE_walker_setup_trampoline

;---------------------------------------------------------------------------
; CODE_CustomTiles_DirectTileStamp -- the direct tile's stamp, once a cell:
; the cell word to the cell.
;
; INPUTS:   $1D = the cell's offset in the level buffer;
;           !RAM_YI_Level_ObjectIDLo = the cell word.
; OUTPUTS:  the word at the cell of !RAM_YI_Level_LevelDataBuffer; M and X
;           8-bit.
;---------------------------------------------------------------------------
CODE_CustomTiles_DirectTileStamp:
	REP.b #$30
	LDX.b $1D					; the cell's offset in the level buffer
	LDA.b !RAM_YI_Level_ObjectIDLo
	STA.l !RAM_YI_Level_LevelDataBuffer,x
	SEP.b #$30
	RTL

;---------------------------------------------------------------------------
; CODE_CustomTiles_TilePatternInit -- standard object $F8, the tile pattern:
; F8, screen, cell, width, height, dims, then the pattern's cell words, low
; byte first, row by row from the top. dims is hhhhwwww, the pattern's height
; less one and width less one. The walked cell column c, row r, each counted
; from the record's cell in the direction the object grows ($28 and $2C,
; negative when it grows left or up), gets word (	r| mod height) * width +
; (							c| mod width), so a rectangle the pattern's size is the pattern and a
; larger one tiles it. The init keeps where dims is, the one value the stamp
; needs, in !RAM_YI_Level_ObjectIDLo as the direct tile keeps its word, and
; steps the stream offset over dims and the words; the walker then calls
; CODE_CustomTiles_TilePatternStamp once a cell.
;
; INPUTS:   !RAM_YI_Level_ObjectStreamOffsetLo = dims's offset.
; OUTPUTS:  !RAM_YI_Level_ObjectIDLo = dims's offset, in place of the object
;           ID; !RAM_YI_Level_ObjectStreamOffsetLo stepped over dims and the
;           words.
;---------------------------------------------------------------------------
CODE_CustomTiles_TilePatternInit:
	REP.b #$30
	LDY.b !RAM_YI_Level_ObjectStreamOffsetLo
	STY.b !RAM_YI_Level_ObjectIDLo			; where dims is, in place of the object ID
	LDA.b [!RAM_YI_Level_LevelDataPtrLo],y
	AND.w #$000F
	INC
	PHA						; the pattern's width
	LDA.b [!RAM_YI_Level_LevelDataPtrLo],y
	AND.w #$00F0
	LSR
	LSR
	LSR
	LSR
	TAX						; its height less one
	LDA.b $01,s
.Words:
	DEX
	BMI.b .Counted
	CLC
	ADC.b $01,s
	BRA.b .Words

.Counted:
	ASL						; the words' bytes
	SEC						; and dims's
	ADC.b !RAM_YI_Level_ObjectIDLo
	STA.b !RAM_YI_Level_ObjectStreamOffsetLo
	PLA
	SEP.b #$10
	LDX.b #(CODE_CustomTiles_TilePatternStamp-$01)>>16
	LDA.w #CODE_CustomTiles_TilePatternStamp-$01
	JMP.w CODE_walker_setup_trampoline

;---------------------------------------------------------------------------
; CODE_CustomTiles_TilePatternStamp -- the tile pattern's stamp, once a cell:
; the pattern's word for the cell, as CODE_CustomTiles_TilePatternInit
; describes, to the cell. !RAM_YI_Level_ObjectWalkScratchLo and
; !RAM_YI_Level_ObjectWalkScratch2Lo are the walker's scratch: every path of
; the walker writes them before it reads them, so they hold nothing between
; two calls of a stamp.
;
; INPUTS:   !RAM_YI_Level_ObjectIDLo = dims's offset; $28 and $2C = the cell's
;           column and row from the record's cell; $1D = the cell's offset
;           in the level buffer.
; OUTPUTS:  the word at the cell of !RAM_YI_Level_LevelDataBuffer; M and X
;           8-bit.
; MODIFIES: !RAM_YI_Level_ObjectWalkScratchLo, !RAM_YI_Level_ObjectWalkScratch2Lo.
;---------------------------------------------------------------------------
CODE_CustomTiles_TilePatternStamp:
	REP.b #$30
	LDY.b !RAM_YI_Level_ObjectIDLo
	LDA.b [!RAM_YI_Level_LevelDataPtrLo],y
	AND.w #$000F
	INC
	STA.b !RAM_YI_Level_ObjectWalkScratch2Lo	; the pattern's width
	LDA.b $28
	BPL.b .Column
	EOR.w #$FFFF
	INC
.Column:
	JSR.w CODE_CustomTiles_PatternRemainder
	PHA						; the pattern's column
	LDA.b [!RAM_YI_Level_LevelDataPtrLo],y
	AND.w #$00F0
	LSR
	LSR
	LSR
	LSR
	INC
	STA.b !RAM_YI_Level_ObjectWalkScratch2Lo	; the pattern's height
	LDA.b $2C
	BPL.b .Row
	EOR.w #$FFFF
	INC
.Row:
	JSR.w CODE_CustomTiles_PatternRemainder
	TAX						; the pattern's row
	LDA.b [!RAM_YI_Level_LevelDataPtrLo],y
	AND.w #$000F
	INC
	STA.b !RAM_YI_Level_ObjectWalkScratch2Lo	; the width again
	PLA
.RowWords:
	DEX
	BMI.b .Word
	CLC
	ADC.b !RAM_YI_Level_ObjectWalkScratch2Lo
	BRA.b .RowWords

.Word:
	ASL						; the word's offset past dims
	SEC
	ADC.b !RAM_YI_Level_ObjectIDLo
	TAY
	LDA.b [!RAM_YI_Level_LevelDataPtrLo],y
	LDX.b $1D					; the cell's offset in the level buffer
	STA.l !RAM_YI_Level_LevelDataBuffer,x
	SEP.b #$30
	RTL

;---------------------------------------------------------------------------
; CODE_CustomTiles_PatternRemainder -- A modulo the divisor: nine steps of
; long division, the divisor shifted in !RAM_YI_Level_ObjectWalkScratchLo
; from 256 times down to once.
;
; INPUTS:   A and X 16-bit; A = at most 511;
;           !RAM_YI_Level_ObjectWalkScratch2Lo = the divisor, 1 to 16.
; OUTPUTS:  A = the remainder.
; MODIFIES: X; !RAM_YI_Level_ObjectWalkScratchLo.
;---------------------------------------------------------------------------
CODE_CustomTiles_PatternRemainder:
	PHA
	LDA.b !RAM_YI_Level_ObjectWalkScratch2Lo
	XBA
	STA.b !RAM_YI_Level_ObjectWalkScratchLo
	PLA
	LDX.w #$0009
.Step:
	CMP.b !RAM_YI_Level_ObjectWalkScratchLo
	BCC.b .Halve
	SBC.b !RAM_YI_Level_ObjectWalkScratchLo
.Halve:
	LSR.b !RAM_YI_Level_ObjectWalkScratchLo
	DEX
	BNE.b .Step
	RTS

	fillbyte $00 : fill UNK_standard_object_padding+$0100-pc()
