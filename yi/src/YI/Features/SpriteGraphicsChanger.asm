;#############################################################################################################
;# SpriteGraphicsChanger.asm -- the Sprite Graphics Changer: command sprite $1F5, and its clones among
;# $1F6-$1FF, load the graphics files their rows of DATA_sprite_graphics_changers name into the level's six
;# sprite slots, and the sprite palette they name into CGRAM, when the camera reaches them, for the rest of the
;# level. And, as CODE_Changers_*, what they share with the Graphic/Palette Changers (Features/Layer1Changer.asm).
;#
;# Assembled by %YI_InsertFeatureCode() (Features_YI.asm) in the default patch freespace, the special sprite
;# tables' bank, when !Define_YI_Feature_CustomSprites is on. Those tables (CustomSprites/Rows.asm,
;# yi_tools/custom_sprites.py) send the Init and Main of every ID of $1F5-$1FF that no sprite patch codes here,
;# clone or not, so that a row edited in a built ROM works without a build.
;#
;# A changer's Init writes what its row names over what is wanted (the wanted record, Memory/WRAM_Buffers.asm), so
;# the later spawned wins, word by word. One changer of each kind stays to load it; one spawned meanwhile ends in
;# its Init. How it behaves and its limits: docs/yi/sprite-graphics-changer.md.
;#############################################################################################################

!SpriteGraphicsChanger_FirstID = $1F5
!SpriteGraphicsChanger_IDs = 11				; $1F5-$1FF
!SpriteGraphicsChanger_Slots = 6
!SpriteGraphicsChanger_RowBytes = (!SpriteGraphicsChanger_Slots+1)*2	; a file a slot, the palette
; The words of either kind's row that are no file's or palette's number: no changer, in a whole row; the level's
; own; and keep what is there, $FFFF.
!SpriteGraphicsChanger_NoChanger = $FFFD
!Changers_Own = $FFFE

; Each kind's entries in a record, as offsets: the first, and the word past them.
!Changers_Sprite #= 0
!Changers_SpriteWorking #= !RAM_YI_Level_SpriteGraphicsChangerWorking-!RAM_YI_Level_WantedSpritesetFiles
!Changers_Layer1 #= !RAM_YI_Level_WantedLayer1Files-!RAM_YI_Level_WantedSpritesetFiles
!Changers_Layer1Working #= !RAM_YI_Level_Layer1ChangerWorking-!RAM_YI_Level_WantedSpritesetFiles
!Layer1Changer_Slots = 3
; The bytes left to send of the Layer 1 file being loaded, the stock Main's.
!Layer1Changer_BytesLeft = $0C16

!SpriteGraphicsChanger_FileBytes = $0400			; a slot's characters: 32, two rows of 16
!SpriteGraphicsChanger_FileRows = $0010			; as pixel rows, for CODE_lz16_decompress's R3
!SpriteGraphicsChanger_FirstVRAMWord = $5000

; Where a file is decompressed: the 1 KB after the shared buffer, exactly a file's, which nothing in a level
; uses. The shared buffer's first 2 KB keep the dynamic tiles' pixels from frame to frame.
!SpriteGraphicsChanger_Staging = !EXRAM_YI_Global_SceneScratch1K
!SpriteGraphicsChanger_ScreenBase = (!SpriteGraphicsChanger_Staging&$00FFFF)/$0400
!SpriteGraphicsChanger_ScreenMode = !SuperFX_ScreenMode_ScreenHeight_160pixels|!SuperFX_ScreenMode_ColorMode_16Colors|!SuperFX_ScreenMode_SuperFXHasWRAMAccess|!SuperFX_ScreenMode_SuperFXHasROMAccess|!SuperFX_ScreenMode_ColorMode_Unused
; The GSU RAM CODE_lz16_decompress works in, from its start: its row buffer and the stream's bank. In a level it
; also holds the frame's controller words and Layer 1's tileset.
!SpriteGraphicsChanger_SavedBytes = $0082
assert !RAM_YI_Level_SpriteGraphicsChangerSavedRAM+!SpriteGraphicsChanger_SavedBytes <= !RAM_YI_Level_LoadedSpritesetFiles, "The SpriteGraphicsChanger_SavedBytes bytes at RAM_YI_Level_SpriteGraphicsChangerSavedRAM run into RAM_YI_Level_LoadedSpritesetFiles (Memory/WRAM_Buffers.asm)."

; A sprite palette: colors 1-15 of CGRAM rows 14 and 15, in the CGRAM mirror and in the fade base after it.
!SpriteGraphicsChanger_PaletteRowBytes = 15*2
!SpriteGraphicsChanger_Row14 = !EXRAM_YI_Global_PaletteMirror+($E1*2)
!SpriteGraphicsChanger_Row15 = !EXRAM_YI_Global_PaletteMirror+($F1*2)
!SpriteGraphicsChanger_FadeBase = $702D6C-!EXRAM_YI_Global_PaletteMirror	; from a color in the mirror to its fade base

%patchcode()

;---------------------------------------------------------------------------
; CODE_Changers_KeepLoaded -- keeps what the level's load gave, for both
; kinds of changer, as what is wanted and what is there, and with no changer
; working. The sprite slots' files are kept whichever way the load chose
; them: the header's sprite set, Advanced level settings' over it, or the set
; of level mode $09 or $0A. Those two modes do not run CODE_load_level_gfx, so
; Layer 1's files there are the last other level's. JSLed from CODE_01B118 in
; place of CODE_hdma_and_gradient_init, which it ends with.
;
; INPUTS:   M and X 8-bit, D $0000, a data bank with low RAM and the $6000
;           window; !EXRAM_YI_Level_SpritesetFile1-6; the header's fields,
;           which CODE_unpack_level_header has set; and
;           !RAM_YI_Level_LoadedLayer1Files from
;           CODE_Layer1Changer_LoadGraphics.
; OUTPUTS:  the three records, !RAM_YI_Level_LoadedLayer1Tileset and
;           !RAM_YI_Level_LoadedLayer1Palette (Memory/WRAM_Buffers.asm). A
;           file whose send the load cut off is not gone on with either:
;           CODE_clear_basic_states has cleared !Layer1Changer_BytesLeft.
; MODIFIES: what CODE_hdma_and_gradient_init does.
;---------------------------------------------------------------------------
CODE_Changers_KeepLoaded:
	LDX.b #!SpriteGraphicsChanger_Slots-1
.SpriteFile:
	LDA.w !EXRAM_YI_Level_SpritesetFile1|!EXRAMBankMirror,x
	STA.l !RAM_YI_Level_LoadedSpritesetFiles,x
	DEX
	BPL.b .SpriteFile
	REP.b #$30
	LDA.w !RAM_YI_Level_LevelHeaderSpritePaletteLo
	STA.l !RAM_YI_Level_LoadedSpritePalette		; its high byte, $00, is the next word's
	LDA.w !RAM_YI_Level_LevelHeaderBG1TilesetLo
	STA.l !RAM_YI_Level_LoadedLayer1Tileset
	LDA.w !RAM_YI_Level_LevelHeaderBG1PaletteLo
	STA.l !RAM_YI_Level_LoadedLayer1Palette
	ASL
	TAX
	LDA.w !RAM_YI_Level_CurrentWorldLo		; the palette's table, as CODE_load_level_palettes picks it
	CMP.w #!Define_YI_WorldID_World6
	BEQ.b .Dark
	LDA.l DATA_bg1_palette_ptrs,x
	BRA.b .Colors

.Dark:
	LDA.l DATA_bg1_dark_world_palette_ptrs,x
.Colors:
	STA.l !RAM_YI_Level_LoadedLayer1Colors
	PHB
	LDX.w #!RAM_YI_Level_LoadedSpritesetFiles	; a record on, the copy reads what it wrote: the second goes over the third
	LDY.w #!RAM_YI_Level_WantedSpritesetFiles
	LDA.w #!Changers_RecordBytes*2-1
	MVN !RAM_YI_Level_WantedSpritesetFiles>>16,!RAM_YI_Level_LoadedSpritesetFiles>>16
	PLB
	SEP.b #$30
	JML.l CODE_hdma_and_gradient_init

;---------------------------------------------------------------------------
; CODE_SpriteGraphicsChanger_Init -- every ID's Init: its row over what is
; wanted, by CODE_Changers_Want, which it goes on to. One whose row says it is
; no changer ends itself.
;
; INPUTS:   as a special sprite's Init (docs/yi/custom-sprites.md): M and X
;           16-bit, D $7960, A = (ID-$1B9)*2, Y = its slot's offset.
; OUTPUTS:  CODE_Changers_Want's, or the sprite ended.
; MODIFIES: A, X; Y and DBR are kept.
;---------------------------------------------------------------------------
CODE_SpriteGraphicsChanger_Init:
	PHA
	ASL
	ASL
	ASL
	SBC.b $01,s					; times !SpriteGraphicsChanger_RowBytes, less 1: the carry is clear
	ADC.w #($1B9-!SpriteGraphicsChanger_FirstID)*!SpriteGraphicsChanger_RowBytes	; and set, which adds that 1
	TAX
	PLA
	LDA.l DATA_sprite_graphics_changers,x
	CMP.w #!SpriteGraphicsChanger_NoChanger
	BEQ.b CODE_Changers_End
	PHY
	LDY.w #!Changers_Sprite

;---------------------------------------------------------------------------
; CODE_Changers_Want -- the end of either kind's Init: writes the words of a
; row over the kind's entries of the wanted record, the level's own for
; !Changers_Own, and leaves an entry whose word keeps. Then, with a changer of
; the kind at work, which goes by the new entries from its next tick, the
; sprite ends itself; else it is the one at work.
;
; INPUTS:   M and X 16-bit; X = the row's offset from
;           DATA_sprite_graphics_changers, for either kind; Y = the kind's
;           first entry; the sprite's slot offset on the stack.
; OUTPUTS:  the wanted record; Y = the slot offset, off the stack. Returns by
;           RTL.
; MODIFIES: A, X.
;---------------------------------------------------------------------------
CODE_Changers_Want:
	PHB
	PEA.w !RAM_YI_Level_WantedSpritesetFiles>>8
	PLB
	PLB
.Word:
	LDA.l DATA_sprite_graphics_changers,x
	CMP.w #!Changers_Own
	SEP.b #$20
	BCC.b .Store
	BNE.b .Next
	LDA.w !RAM_YI_Level_LoadedSpritesetFiles,y
.Store:
	STA.w !RAM_YI_Level_WantedSpritesetFiles,y
.Next:
	REP.b #$20
	INX
	INX
	INY
	CPY.w #!Changers_SpriteWorking
	BEQ.b .Wanted
	CPY.w #!Changers_Layer1Working
	BCC.b .Word
.Wanted:						; Y = the word that says one of the kind works
	LDA.w !RAM_YI_Level_WantedSpritesetFiles,y
	BNE.b .End
	INC
	STA.w !RAM_YI_Level_WantedSpritesetFiles,y
	PLB
	PLY
	RTL

.End:
	PLB
	PLY

;---------------------------------------------------------------------------
; CODE_Changers_End -- ends a special sprite and returns from its Init or
; Main: CODE_remove_special_spr's RTS returns to an RTL of its bank.
;
; INPUTS:   Y = its slot's offset, DBR $03.
; OUTPUTS:  M and X 16-bit. Returns by RTL.
; MODIFIES: A, X.
;---------------------------------------------------------------------------
CODE_Changers_End:
	PEA.w init_unused_rtl_stub-1
	JML.l CODE_remove_special_spr

;---------------------------------------------------------------------------
; CODE_SpriteGraphicsChanger_Main -- the Main of the changer at work, the one
; whose Init stayed. Each tick it writes the wanted sprite palette if it is
; not the current one, as the stock palette swap (CODE_init_palette_spr) does
; BG1's: the header field in RAM, then the colors to the CGRAM mirror and its
; fade base. In the same tick it loads one file, the first of the six slots
; whose file is not the wanted one; with none to load, it ends itself. It
; waits while a Graphic/Palette Changer works (Features/Layer1Changer.asm).
;
; INPUTS:   as a special sprite's Main (docs/yi/custom-sprites.md): M and X
;           16-bit, DBR $03, D $7960, Y = its slot's offset.
; OUTPUTS:  the sprite palette written, or nothing; and the DMA of one file
;           queued, or the sprite ended, or nothing.
; MODIFIES: A, X, direct page $00-$01, $0001-$0002; Y and DBR are kept.
;---------------------------------------------------------------------------
CODE_SpriteGraphicsChanger_Main:
	LDA.l !RAM_YI_Level_Layer1ChangerWorking
	BNE.b .Wait
	LDA.l !RAM_YI_Level_WantedSpritePalette
	AND.w #$00FF
	CMP.w !RAM_YI_Level_LevelHeaderSpritePaletteLo
	BEQ.b .Files
	STA.w !RAM_YI_Level_LevelHeaderSpritePaletteLo
	ASL
	TAX
	LDA.l DATA_sprite_palette_ptrs,x
	TAX						; X = the palette in the blob, row 14's colors, then row 15's
	PHY
	PHB
	PEA.w !EXRAM_YI_Global_PaletteMirror>>8
	PLB
	PLB
	LDY.w #!SpriteGraphicsChanger_PaletteRowBytes-2
.Color:
	LDA.l DATA_master_palette_rom_blob+!SpriteGraphicsChanger_PaletteRowBytes-2,x
	STA.w !SpriteGraphicsChanger_Row14,y
	STA.w !SpriteGraphicsChanger_Row14+!SpriteGraphicsChanger_FadeBase,y
	LDA.l DATA_master_palette_rom_blob+(!SpriteGraphicsChanger_PaletteRowBytes*2)-2,x
	STA.w !SpriteGraphicsChanger_Row15,y
	STA.w !SpriteGraphicsChanger_Row15+!SpriteGraphicsChanger_FadeBase,y
	DEX
	DEX
	DEY
	DEY
	BPL.b .Color
	PLB
	PLY
.Files:
	LDX.w #$0000					; X = one of the six sprite slots
	SEP.b #$20
.Slot:
	LDA.l !RAM_YI_Level_WantedSpritesetFiles,x
	CMP.w !EXRAM_YI_Level_SpritesetFile1|!EXRAMBankMirror,x
	BNE.b .Load
	INX
	CPX.w #!SpriteGraphicsChanger_Slots
	BCC.b .Slot
	LDA.b #$00
	STA.l !RAM_YI_Level_SpriteGraphicsChangerWorking
	BRA.b CODE_Changers_End

.Wait:
	RTL

.Load:							; A = the file, X = its sprite slot
	STA.w !EXRAM_YI_Level_SpritesetFile1|!EXRAMBankMirror,x
	REP.b #$20
	AND.w #$00FF
	STA.b $00
	ASL
	ADC.b $00
	STA.b $00					; the file's row
	PHY
	TXA
	XBA
	ASL
	ADC.w #!SpriteGraphicsChanger_FirstVRAMWord	; + slot * $0200, a file's VRAM words
	PHA						; $01,s = the slot's VRAM word
if !Define_YI_Feature_ExpandableGraphics == !TRUE && !Define_YI_Feature_MSU1 == !TRUE
	LDX.b $00
	LDA.l DATA_lz16_compressed_gfx_ptrs+$01,x
	BPL.b .Stream
	AND.w #$7F00					; a file row (Features/AddedGraphics.asm): in the MSU-1 data file
	XBA
	PHA
	LDA.l DATA_lz16_compressed_gfx_ptrs,x
	ADC.w #$0002					; past its length word: the carry is clear since the VRAM word
	PLX
	BCC.b .Seek
	INX
.Seek:
	JSL.l CODE_MSU1_Seek
	REP.b #$20
	PLY
	LDA.w #!SpriteGraphicsChanger_FileBytes
	JSR.w CODE_Changers_QueueFromDataFile
	PLY
	RTL

endif
.Stream:
	PHB
	LDX.w #$0000
	LDY.w #!RAM_YI_Level_SpriteGraphicsChangerSavedRAM
	LDA.w #!SpriteGraphicsChanger_SavedBytes-1
	MVN !RAM_YI_Level_SpriteGraphicsChangerSavedRAM>>16,!SRAMBankBaseAddress>>16
	PLB
	LDX.b $00
	LDA.w !RAM_YI_Global_SuperFX_SCBRMirror
	PHA						; the frame's screen base and, the next byte, its screen mode
	LDA.w #((!SpriteGraphicsChanger_ScreenMode)<<8)+!SpriteGraphicsChanger_ScreenBase
	STA.w !RAM_YI_Global_SuperFX_SCBRMirror
	LDA.w #!SpriteGraphicsChanger_FileRows
	STA.w !REGISTER_SuperFX_R3_GeneralPurposeLo
	LDA.l DATA_lz16_compressed_gfx_ptrs,x
	STA.w !REGISTER_SuperFX_R1_PLOTXCoordinateLo
	LDA.l DATA_lz16_compressed_gfx_ptrs+$02,x
	AND.w #$00FF
	STA.w !REGISTER_SuperFX_R0_DefaultSourceOrDestinationLo
	SEP.b #$10
	LDX.b #FXCODE_0A8000>>16
	LDA.w #FXCODE_0A8000
	JSL.l !RAM_YI_Global_BeginSuperFXProcessingRt
	REP.b #$10
	PLA
	STA.w !RAM_YI_Global_SuperFX_SCBRMirror
	PHB
	LDX.w #!RAM_YI_Level_SpriteGraphicsChangerSavedRAM
	LDY.w #$0000
	LDA.w #!SpriteGraphicsChanger_SavedBytes-1
	MVN !SRAMBankBaseAddress>>16,!RAM_YI_Level_SpriteGraphicsChangerSavedRAM>>16
	PLB
	LDA.w #!SpriteGraphicsChanger_Staging>>16
	STA.w $0001					; the source's bank
	LDX.w #!SpriteGraphicsChanger_Staging
	LDA.w #!SpriteGraphicsChanger_FileBytes
	PLY
	JSL.l CODE_vram_dma_queue_add_180_2118
	PLY
	RTL

if !Define_YI_Feature_ExpandableGraphics == !TRUE && !Define_YI_Feature_MSU1 == !TRUE
;---------------------------------------------------------------------------
; CODE_Changers_QueueFromDataFile -- queues a DMA to VRAM of the next bytes
; of the MSU-1 data file: the vertical blank's DMA reads the data port itself,
; one fixed source, a word a VRAM address. JSR it.
;
; INPUTS:   M and X 16-bit, DBR $03; A = the bytes, Y = the VRAM word; the
;           data port at the first (CODE_MSU1_Seek).
; OUTPUTS:  the DMA queued; the carry clear.
; MODIFIES: A, X, $0001-$0002.
;---------------------------------------------------------------------------
CODE_Changers_QueueFromDataFile:
	STZ.w $0001					; the source's bank
	LDX.w #!REGISTER_MSU1_Read_DataReadPort
	JSL.l CODE_vram_dma_queue_add_180_2118		; X = the entry
	LDA.w #((!DMAParams_TransferMode_2Regs1Write+$08)<<8)+$80
	STA.l $7E0002,x					; its increment and DMA parameters
	RTS

endif
incsrc "Tables/Sprites/SpriteGraphicsChangers.asm"
DATA_sprite_graphics_changers_end:
assert pc()-DATA_sprite_graphics_changers == !SpriteGraphicsChanger_IDs*!SpriteGraphicsChanger_RowBytes, "Tables/Sprites/SpriteGraphicsChangers.asm is not a row of seven words for each of $1F5-$1FF."

%endpatchcode()
