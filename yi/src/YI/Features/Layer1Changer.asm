;#############################################################################################################
;# Layer1Changer.asm -- the Graphic/Palette Changers, command sprites $1BA-$1C9, with files and a palette of
;# their own: what each loads is its row of DATA_layer1_changers. As on the cartridge, one in an even column
;# loads Layer 1's three graphics files and one in an odd column its palette.
;#
;# Assembled by %YI_InsertFeatureCode() (Features_YI.asm) in the default patch freespace, the special sprite
;# tables' bank, when !Define_YI_Feature_CustomSprites is on. Those tables (CustomSprites/Rows.asm,
;# yi_tools/custom_sprites.py) send the Init and Main of every one of the sixteen that no sprite patch codes
;# here, so that a row edited in a built ROM works without a build.
;#
;# A file is loaded only into a slot that holds another, and the rows of the source name what the cartridge's
;# changers load. The color copy, the LZ2 decoder and the send of $800 bytes a frame are the stock routines', and
;# what it shares with the Sprite Graphics Changer, CODE_Changers_*, is in Features/SpriteGraphicsChanger.asm.
;# How it behaves and its limits: docs/yi/layer1-changer.md.
;#############################################################################################################

!Layer1Changer_IDs = 16						; $1BA-$1C9
; A row's words, as offsets: a file a slot, the palette, the BG1 tileset its files are.
!Layer1Changer_PaletteWord #= !Layer1Changer_Slots*2
!Layer1Changer_TilesetWord #= !Layer1Changer_PaletteWord+2
!Layer1Changer_RowBytes #= !Layer1Changer_TilesetWord+2

!Layer1Changer_FileBytes = $1000			; a slot's characters: 128
!Layer1Changer_ChunkBytes = $0800			; the bytes a tick sends, as the stock Main does
!Layer1Changer_Staging = $6800				; where the stock Main decodes a file, in bank $70

; The state of the stock Main, whose send this uses, beside !Layer1Changer_BytesLeft: the VRAM word of the file
; being loaded; its place in the staging, or the low word of its place in the MSU-1 data file; and, in the stock
; index of the slot being loaded, that place's high word, $FFFF for a file in the staging.
!Layer1Changer_VRAMWord = $0C18
!Layer1Changer_Source = $0C1A
!Layer1Changer_DataFileHigh = $0C14

; Goes on at a routine of bank $03 that ends in RTS, which then returns from this one.
macro Layer1Changer_Into(Routine)
	PEA.w init_unused_rtl_stub-1
	JML.l <Routine>
endmacro

%patchcode()

;---------------------------------------------------------------------------
; CODE_Layer1Changer_LoadGraphics -- the level's graphics load, then the files
; it put in Layer 1's three slots, kept: the header's tileset's, World 6's
; dark ones and Advanced level settings' over them alike. JSLed from
; CODE_01B0F8 in place of JSL.l CODE_load_level_gfx.
;
; INPUTS:   as CODE_load_level_gfx's; D $0000.
; OUTPUTS:  its; !RAM_YI_Level_LoadedLayer1Files. M and X 8-bit, as it leaves
;           them.
; MODIFIES: what it does.
;---------------------------------------------------------------------------
CODE_Layer1Changer_LoadGraphics:
	JSL.l CODE_load_level_gfx
	LDX.b #!Layer1Changer_Slots-1
.File:
	LDA.b $10,x					; the loader's files, still there
	STA.l !RAM_YI_Level_LoadedLayer1Files,x
	DEX
	BPL.b .File
	RTL

;---------------------------------------------------------------------------
; CODE_Layer1Changer_Init -- every changer's Init. In an even column it writes
; its BG1 tileset to the header field in RAM, which sprites read, and its files
; over what is wanted, by CODE_Changers_Want, which it goes on to. In an odd
; one it writes its palette, by the stock copy, and ends. A palette whose
; number the header field has is there already: World 6's dark one too, which a
; level's load picks by the same number.
;
; INPUTS:   as a special sprite's Init (docs/yi/custom-sprites.md): M and X
;           16-bit, DBR $03, D $7960, A = (ID-$1B9)*2, Y = its slot's offset,
;           direct page $00 = the record's column.
; OUTPUTS:  the header's tileset and CODE_Changers_Want's, or the palette
;           written and the sprite ended.
; MODIFIES: A, X; Y and DBR are kept.
;---------------------------------------------------------------------------
CODE_Layer1Changer_Init:
	PHA
	ASL
	ASL
	ADC.b $01,s
	TAX						; X = its row's offset, and a row more
	PLA
	LDA.b $00
	LSR
	BCS.b .Palette
	LDA.l DATA_layer1_changers-!Layer1Changer_RowBytes+!Layer1Changer_TilesetWord,x
	CMP.w #!Changers_Own
	BCC.b .Tileset
	BNE.b .Files					; it keeps the field
	LDA.l !RAM_YI_Level_LoadedLayer1Tileset
.Tileset:
	STA.w !RAM_YI_Level_LevelHeaderBG1TilesetLo
.Files:
	TXA
	CLC
	ADC.w #DATA_layer1_changers-!Layer1Changer_RowBytes-DATA_sprite_graphics_changers
	TAX
	PHY
	LDY.w #!Changers_Layer1
	JMP.w CODE_Changers_Want

.Palette:
	LDA.l DATA_layer1_changers-!Layer1Changer_RowBytes+!Layer1Changer_PaletteWord,x
	CMP.w #!Changers_Own
	BCC.b .Number
	BNE.b .End					; it keeps the palette
	LDA.l !RAM_YI_Level_LoadedLayer1Palette
	STA.w !RAM_YI_Level_LevelHeaderBG1PaletteLo
	LDA.l !RAM_YI_Level_LoadedLayer1Colors		; by its colors: World 6's number is a regular palette's too
	CMP.l !RAM_YI_Level_Layer1Colors
	BNE.b .Colors
.End:
	JMP.w CODE_Changers_End

.Number:
	CMP.w !RAM_YI_Level_LevelHeaderBG1PaletteLo
	BEQ.b .End
	STA.w !RAM_YI_Level_LevelHeaderBG1PaletteLo
	ASL
	TAX
	LDA.l DATA_bg1_palette_ptrs,x
.Colors:
	STA.l !RAM_YI_Level_Layer1Colors
	TAX						; the palette's offset in the blob
	%Layer1Changer_Into(CODE_init_palette_spr_colors)

;---------------------------------------------------------------------------
; CODE_Layer1Changer_Main -- the Main of the changer at work, the one whose
; Init stayed. A tick, it sends the next $800 bytes of the file being loaded,
; or begins the first of the three slots whose file is not the wanted one; with
; none, it ends itself.
;
; The sprites keep their dynamic tiles, which the stock Init takes. A tick that
; sends drops the request for their flush, $0CF9 (CODE_dynamic_tile_buffer_flush), and
; the tick that ends the sprite makes one: in one blank with a file's $800
; bytes and a new tile column, the transfers run past the blank and the next
; frame is black. The special sprites run after the others, so the tick's
; requests are all there to drop.
;
; A file is decoded to the staging by the stock decoder, an added LZ2 file,
; $BE up, from its row of DATA_added_lz2_gfx_ptrs (Features/AddedGraphics.asm).
; With MSU-1 data on an added file is not decoded: its row is its place in the
; data file.
;
; INPUTS:   as a special sprite's Main (docs/yi/custom-sprites.md): M and X
;           16-bit, DBR $03, D $7960, Y = its slot's offset.
; OUTPUTS:  a DMA of $800 bytes queued and no flush requested, or the sprite
;           ended and a flush requested.
; MODIFIES: A, X, direct page $00-$01 and $0C-$0D, $0001-$0002, $6000; Y and
;           DBR are kept.
;---------------------------------------------------------------------------
CODE_Layer1Changer_Main:
	LDA.w !Layer1Changer_BytesLeft
	BNE.b .Send
	TAX						; X = one of the three slots
	SEP.b #$20
.Slot:
	LDA.l !RAM_YI_Level_WantedLayer1Files,x
	CMP.l !RAM_YI_Level_Layer1Files,x
	BNE.b .Load
	INX
	CPX.w #!Layer1Changer_Slots
	BCC.b .Slot
	LDA.b #$00
	STA.l !RAM_YI_Level_Layer1ChangerWorking
	INC.w $0CF9
	JMP.w CODE_Changers_End

.Load:							; A = the file, X = the slot
	STA.l !RAM_YI_Level_Layer1Files,x
	REP.b #$20
	AND.w #$00FF
	STA.b $00
	TXA
	ASL
	TAX
	LDA.w DATA_03D60F,x
	STA.w !Layer1Changer_VRAMWord
	LDA.w #!Layer1Changer_Staging
	STA.w !Layer1Changer_Source
if !Define_YI_Feature_ExpandableGraphics == !TRUE && !Define_YI_Feature_MSU1 == !TRUE
	LDA.w #$FFFF
	STA.w !Layer1Changer_DataFileHigh
	LDA.b $00
	CMP.w #!AddedGraphics_LZ2First
	BCS.b .Added
	PHY
	JSL.l CODE_lz2_decompress_to_sram_6800
	PLY
.Length:
elseif !Define_YI_Feature_ExpandableGraphics == !TRUE
	STA.w $6000					; as CODE_lz2_decompress_to_sram does, but for the row's table
	STA.w !REGISTER_SuperFX_R10_GeneralPurpose4Lo
	LDA.b $00
	ASL
	ADC.b $00
	TAX
	JSL.l CODE_AddedGraphics_LZ2Source
	PHY
	JSL.l CODE_lz2_decompress_to_sram_run
	PLY
else
	LDA.b $00
	PHY
	JSL.l CODE_lz2_decompress_to_sram_6800
	PLY
endif
	STA.w !Layer1Changer_BytesLeft
.Send:
	STZ.w $0CF9
if !Define_YI_Feature_ExpandableGraphics == !TRUE && !Define_YI_Feature_MSU1 == !TRUE
	LDA.w !Layer1Changer_DataFileHigh
	BPL.b .SendFromFile
endif
	%Layer1Changer_Into(CODE_main_palette_spr)	; with bytes left, it sends the next of them

if !Define_YI_Feature_ExpandableGraphics == !TRUE && !Define_YI_Feature_MSU1 == !TRUE
.SendFromFile:
	TAX
	LDA.w !Layer1Changer_Source
	JSL.l CODE_MSU1_Seek
	REP.b #$20
	PHY
	LDY.w !Layer1Changer_VRAMWord
	LDA.w #!Layer1Changer_ChunkBytes
	JSR.w CODE_Changers_QueueFromDataFile
	PLY
	LDA.w !Layer1Changer_VRAMWord
	ADC.w #!Layer1Changer_ChunkBytes/2		; the carry is clear
	STA.w !Layer1Changer_VRAMWord
	LDA.w !Layer1Changer_BytesLeft
	SBC.w #!Layer1Changer_ChunkBytes-1		; still clear, which takes 1 more
	STA.w !Layer1Changer_BytesLeft
	LDA.w !Layer1Changer_Source
	ADC.w #!Layer1Changer_ChunkBytes-1		; and set, which adds 1 more
	STA.w !Layer1Changer_Source
	BCC.b .Sent
	INC.w !Layer1Changer_DataFileHigh
.Sent:
	RTL

.Added:							; A = the file
	ASL
	ADC.b $00
	TAX
	LDA.l DATA_added_lz2_gfx_ptrs-(!AddedGraphics_LZ2First*3),x
	ADC.w #$0002					; past its length word: the carry is clear
	STA.w !Layer1Changer_Source
	LDA.l DATA_added_lz2_gfx_ptrs-(!AddedGraphics_LZ2First*3)+$02,x
	AND.w #$007F
	ADC.w #$0000
	STA.w !Layer1Changer_DataFileHigh
	LDA.w #!Layer1Changer_FileBytes
	BRA.b .Length

endif
incsrc "Tables/Sprites/Layer1Changers.asm"
DATA_layer1_changers_end:
assert pc()-DATA_layer1_changers == !Layer1Changer_IDs*!Layer1Changer_RowBytes, "Tables/Sprites/Layer1Changers.asm is not a row of five words for each of $1BA-$1C9."

%endpatchcode()
