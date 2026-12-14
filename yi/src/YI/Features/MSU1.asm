;#############################################################################################################
;# MSU1.asm -- MSU-1 data: the boot check of the data file beside the ROM, the screen it stops on, and the
;# readers of the file.
;#
;# Assembled by %YI_InsertFeatureCode() (Features_YI.asm) into the default patch freespace when
;# !Define_YI_Feature_MSU1 is on; the hook in CODE_yi_reset is planted under the same condition. The file
;# starts with a stamp the ROM also holds, DATA_MSU1_Stamp, from MSU1/Stamp.asm on the include path: the
;# build's own (yi_tools/msu.py), or the source's, in Features/Defaults/, the stamp of a file of no parts.
;# docs/yi/msu1.md has the file and the rules a reader keeps: seek before the first read and wait on data
;# busy, and nothing in an interrupt reads the file.
;#############################################################################################################

incsrc "../../Global/HardwareRegisters/MSU1.asm"

; The bytes of the stamp (yi_tools.msu.STAMP_BYTES).
!MSU1_StampBytes = 16

; The screen: BG1 in mode 0, its characters at VRAM word $0000, two for each of the font's 256 glyphs,
; and its 32x32 tilemap after them; a message's first line on tilemap row !MSU1_FirstRow, each line two
; rows below the last, from column !MSU1_Column.
!MSU1_TilemapVRAM #= 256*2*8
!MSU1_FirstRow = 7
!MSU1_Column = 2

%patchcode()

assert (pc()>>16)&$7F < $40, "MSU-1 data's code writes the PPU's registers with its own bank as the data bank, which maps them only below $40."

;---------------------------------------------------------------------------
; CODE_MSU1_BootCheck -- checks the data file at boot, before anything is
; shown. JSLed from CODE_yi_reset in place of its JSL to CODE_0082D0, which
; it ends by jumping to. A file passes when the device's ID reads S-MSU1 and
; the file's first !MSU1_StampBytes bytes are DATA_MSU1_Stamp; otherwise
; CODE_MSU1_Stop shows why and never returns.
;
; INPUTS:   the reset's state: A and X 8-bit, DBR $00, D $0000, interrupts
;           masked, the screen in forced blank.
; OUTPUTS:  P as it entered; then CODE_0082D0's.
; MODIFIES: A, X, Y.
;---------------------------------------------------------------------------
CODE_MSU1_BootCheck:
	PHP
	SEP.b #$30
	LDX.b #$05
.ID:
	LDA.l !REGISTER_MSU1_Read_ID1,x
	CMP.l DATA_MSU1_ID,x
	BNE.b .Missing
	DEX
	BPL.b .ID
	REP.b #$30
	LDA.w #$0000
	TAX
	JSL.l CODE_MSU1_Seek
	SEP.b #$30
	LDX.b #$00
.Stamp:
	LDA.l !REGISTER_MSU1_Read_DataReadPort
	CMP.l DATA_MSU1_Stamp,x
	BNE.b .Foreign
	INX
	CPX.b #!MSU1_StampBytes
	BNE.b .Stamp
	PLP
	JML.l CODE_0082D0

.Missing:
	REP.b #$10
	LDX.w #DATA_MSU1_MissingMessage
	JMP.w CODE_MSU1_Stop

.Foreign:
	REP.b #$10
	LDX.w #DATA_MSU1_ForeignMessage
	JMP.w CODE_MSU1_Stop

;---------------------------------------------------------------------------
; CODE_MSU1_Seek -- points the data port at a byte of the file, and waits
; until it can be read. The first read of the port after power-on must
; follow one.
;
; INPUTS:   A and X 16-bit; A = the offset's low word, X = its high word.
; OUTPUTS:  the data port reads the file from that offset.
; MODIFIES: A; P is kept.
;---------------------------------------------------------------------------
CODE_MSU1_Seek:
	PHP
	REP.b #$20
	STA.l !REGISTER_MSU1_Write_DataSeekPortLo	; the low word to $2000, $2001
	TXA
	STA.l !REGISTER_MSU1_Write_DataSeekPortMidHi	; the high word to $2002, then $2003, which starts the seek
	SEP.b #$20
.Busy:
	LDA.l !REGISTER_MSU1_Read_StatusPort
	BMI.b .Busy					; !MSU1_DataBusyFlag
	PLP
	RTL

;---------------------------------------------------------------------------
; CODE_MSU1_DmaToVram -- sends the next bytes of the file to VRAM by DMA
; channel 0, a word a VRAM address. The NMI and the IRQ program channel 0
; too, so both are off while this runs, as VRAM takes it only in forced
; blank.
;
; INPUTS:   A and X 16-bit; A = the bytes, even, $0000 for 65,536; X = the
;           VRAM word address; the data port at the first byte
;           (CODE_MSU1_Seek).
; OUTPUTS:  the data port past the last byte sent.
; MODIFIES: A; DMA channel 0's registers; the VRAM address and its
;           increment ($80, after the high byte). P is kept.
;---------------------------------------------------------------------------
CODE_MSU1_DmaToVram:
	PHP
	REP.b #$20
	STA.l DMA[$00].SizeLo
	TXA
	STA.l !REGISTER_VRAMAddressLo
	LDA.w #!REGISTER_MSU1_Read_DataReadPort
	STA.l DMA[$00].SourceLo
	LDA.w #((!REGISTER_WriteToVRAMPortLo&$0000FF)<<8)+!DMAParams_TransferMode_2Regs1Write+$08
	STA.l DMA[$00].Parameters			; one fixed source, to $2118 and $2119
	SEP.b #$20
	LDA.b #$80
	STA.l !REGISTER_VRAMAddressIncrementValue
	LDA.b #!REGISTER_MSU1_Read_DataReadPort>>16
	STA.l DMA[$00].SourceBank
	LDA.b #$01
	STA.l !REGISTER_DMAEnable
	PLP
	RTL

;---------------------------------------------------------------------------
; CODE_MSU1_CopyLong -- copies the next bytes of the file to a long address
; by a loop of reads of the data port: the way to the cartridge RAM, which
; DMA cannot reach from the port.
;
; INPUTS:   A, X and Y 16-bit; A = the destination's bank in its low byte;
;           X = its address in the bank; Y = the bytes, $0000 for 65,536;
;           the data port at the first byte (CODE_MSU1_Seek).
; OUTPUTS:  the data port past the last byte copied.
; MODIFIES: A, X, Y. P and DBR are kept.
;---------------------------------------------------------------------------
CODE_MSU1_CopyLong:
	PHP
	PHB
	SEP.b #$20
	PHA
	PLB
.Next:
	LDA.l !REGISTER_MSU1_Read_DataReadPort
	STA.w $0000,x
	INX
	DEY
	BNE.b .Next
	PLB
	PLP
	RTL

;---------------------------------------------------------------------------
; The device's ID, as $2002-$2007 read it.
;---------------------------------------------------------------------------
DATA_MSU1_ID:
	db "S-MSU1"

;---------------------------------------------------------------------------
; The stamp the data file must start with (yi_tools.msu).
;---------------------------------------------------------------------------
DATA_MSU1_Stamp:
	incsrc "MSU1/Stamp.asm"
assert pc()-DATA_MSU1_Stamp == !MSU1_StampBytes, "MSU1/Stamp.asm is not !MSU1_StampBytes bytes."

; The screen and its messages write the game's font codes (docs/yi/text.md).
pushtable
table "Tables/Fonts/Main.txt"

;---------------------------------------------------------------------------
; CODE_MSU1_Stop -- shows a message on a screen of its own and stops: every
; PPU register it reads is set, interrupts, DMA and HDMA are off, and the CPU
; loops at CODE_MSU1_Halt. The letters are the game's message font, read
; from FXDATA_09BD2F as it draws: glyph n, 12 rows, is characters 2n (rows
; 0-7) and 2n+1 (rows 8-11, then four blank), a letter one above the other
; in fixed 8-pixel cells.
;
; INPUTS:   X 16-bit = the message's address in this bank: lines, each a VRAM
;           word address, its font codes and $FF, then a word $0000.
; OUTPUTS:  none -- it never returns.
;---------------------------------------------------------------------------
CODE_MSU1_Stop:
	SEI
	SEP.b #$20
	PHK
	PLB
	STZ.w !REGISTER_IRQNMIAndJoypadEnableFlags
	STZ.w !REGISTER_HDMAEnable
	STZ.w !REGISTER_DMAEnable
	LDA.b #$80
	STA.w !REGISTER_ScreenDisplayRegister		; forced blank
	PHX
	LDY.w #$0002					; twice, for the registers written twice
.Clear:
	LDX.w #!REGISTER_OAMSizeAndDataAreaDesignation
.Register:
	STZ.w $0000,x					; $2101-$2133: mode 0, no layer, scroll 0, no window, no color math
	INX
	CPX.w #!REGISTER_PPUMultiplicationProductLo
	BNE.b .Register
	DEY
	BNE.b .Clear
	LDA.b #(!MSU1_TilemapVRAM>>10)<<2
	STA.w !REGISTER_BG1AddressAndSize		; 32x32 at !MSU1_TilemapVRAM; characters at $0000
	LDA.b #$01
	STA.w !REGISTER_MainScreenLayers		; BG1 alone
	STZ.w !REGISTER_CGRAMAddress
	STZ.w !REGISTER_WriteToCGRAMPort
	STZ.w !REGISTER_WriteToCGRAMPort		; color 0, the backdrop: black
	LDA.b #$FF
	STA.w !REGISTER_WriteToCGRAMPort
	LDA.b #$7F
	STA.w !REGISTER_WriteToCGRAMPort		; color 1, the letters: white
	LDA.b #$80
	STA.w !REGISTER_VRAMAddressIncrementValue	; a word after the high byte
	LDX.w #!MSU1_TilemapVRAM
	STX.w !REGISTER_VRAMAddressLo
	REP.b #$20
	LDA.w #' '*2
	LDX.w #32*32
.Blank:
	STA.w !REGISTER_WriteToVRAMPortLo		; a space's top half
	DEX
	BNE.b .Blank
	SEP.b #$20
	STX.w !REGISTER_VRAMAddressLo			; the characters at $0000, 2 bits a pixel: plane 1 empty
.Glyph:
	LDY.w #12
.Row:
	LDA.l FXDATA_09BD2F,x
	STA.w !REGISTER_WriteToVRAMPortLo
	STZ.w !REGISTER_WriteToVRAMPortHi
	INX
	DEY
	BNE.b .Row
	LDY.w #4
.Pad:
	STZ.w !REGISTER_WriteToVRAMPortLo
	STZ.w !REGISTER_WriteToVRAMPortHi
	DEY
	BNE.b .Pad
	CPX.w #256*12
	BNE.b .Glyph
	LDA.b #$81
	STA.w !REGISTER_VRAMAddressIncrementValue	; 32 words after the high byte: a tilemap row down
	PLX
	REP.b #$20
.Line:
	LDY.w $0000,x
	BEQ.b .Shown
	INX
	INX
.Character:
	LDA.w $0000,x
	INX
	AND.w #$00FF
	CMP.w #$00FF
	BEQ.b .Line
	ASL
	STY.w !REGISTER_VRAMAddressLo
	STA.w !REGISTER_WriteToVRAMPortLo		; the top half
	INC
	STA.w !REGISTER_WriteToVRAMPortLo		; the bottom half, a row below
	INY
	BRA.b .Character

.Shown:
	SEP.b #$20
	LDA.b #$0F
	STA.w !REGISTER_ScreenDisplayRegister		; full brightness
CODE_MSU1_Halt:
	BRA.b CODE_MSU1_Halt

; Where line <Line> of a message starts: two tilemap rows a line.
macro MSU1_LINE(Line)
	dw !MSU1_TilemapVRAM+((!MSU1_FirstRow+(<Line>)*2)*32)+!MSU1_Column
endmacro

; No MSU-1, or no data file: the device's ID does not read S-MSU1.
DATA_MSU1_MissingMessage:
	%MSU1_LINE(0)
	db "THIS GAME NEEDS ITS MSU-1", $FF
	%MSU1_LINE(1)
	db "DATA FILE.", $FF
	%MSU1_LINE(3)
	db "KEEP THE .MSU FILE BESIDE", $FF
	%MSU1_LINE(4)
	db "THE ROM, UNDER THE SAME", $FF
	%MSU1_LINE(5)
	db "NAME, AND PLAY IT IN AN", $FF
	%MSU1_LINE(6)
	db "EMULATOR WITH MSU-1.", $FF
	dw $0000

; Another build's data file: its stamp is not DATA_MSU1_Stamp.
DATA_MSU1_ForeignMessage:
	%MSU1_LINE(0)
	db "THE .MSU FILE BESIDE THE", $FF
	%MSU1_LINE(1)
	db "ROM IS NOT THIS BUILD'S.", $FF
	%MSU1_LINE(3)
	db "PUT THE .MSU FILE BUILT", $FF
	%MSU1_LINE(4)
	db "WITH THIS ROM BESIDE IT,", $FF
	%MSU1_LINE(5)
	db "UNDER THE SAME NAME.", $FF
	dw $0000
.end:
pulltable

%endpatchcode()
