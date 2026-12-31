;#############################################################################################################
;# CustomSpriteInit.asm -- the Init a custom sprite gets where code spawns its ID and calls the stock Init by
;# name (docs/yi/custom-sprites.md#what-refers-to-a-stock-id).
;#
;# Each such site is %CUSTOM_SPRITE_INIT(<ID>, <Init>) (Features_YI.asm), a JSL here in a build with Custom
;# sprites on, or with a sprite patch's stand-in in <ID>. Assembled by %YI_InsertFeatureCode() into the
;# default patch freespace when a site calls it, as every one does with the feature on.
;#
;# A site calls with M 16-bit, X 8-bit, X the new slot's index, D = $7960 and a data bank in $00-$3F. The
;# Init row is entered as CODE_spr_state_init enters it: the data bank and Y the routine's bank, X the slot,
;# also in direct page $12, whose high byte is 0 as the sprite loop leaves it. The slot's status is left as the
;# site has it. On return the site has its data bank and $12 as it called, and X the slot; $00-$03 are the Init
;# row's and scratch, Y, the carry and the overflow are the Init's, A is the site's $12-$13 and N and Z are the
;# restore's.
;#############################################################################################################

%patchcode()

CustomSprites_InitRow:
	PHB
	PEI.b ($12)
	STX.b $12
	JSL.l CustomSprites_InitRowRun
	PLA
	STA.b $12
	PLB
	RTL

; CODE_spr_state_init without its store of status $10: the slot's ID's DATA_sprite_inits row into $00-$02,
; the data bank and Y its bank, and a jump to it, which returns by RTL to the caller. The Init is entered with
; the site's flags, as the stock JSL enters it: an Init that leaves the carry returns the site's, which the
; sprite loop (CODE_0398C5) adds into the random number after the spawning sprite's routine returns.
CustomSprites_InitRowRun:
	PHP
	LDA.w !EXRAM_YI_Level_NorSpr_SpriteID|!EXRAMBankMirror,x
	ASL						; an ID is under $200: the carry is clear
	ADC.w !EXRAM_YI_Level_NorSpr_SpriteID|!EXRAMBankMirror,x
	REP.b #$10
	PHX
	TAX
	LDA.l DATA_sprite_inits,x
	STA.b $00
	LDA.l DATA_sprite_inits+$02,x
	STA.b $02
	PLX
	SEP.b #$10
	TAY
	PHY
	PLB
	PLP
	JMP.w [$7960]

; For a site whose next byte is the stock sprite's Main (main_nipper_spore): the Init row, then, past the
; site's return, the Main row through CODE_spr_state_main, whose RTL returns to the site's routine's caller.
CustomSprites_InitRowThenMain:
	JSL.l CustomSprites_InitRow
	PLA
	PLY						; the site's return
	JML.l CODE_spr_state_main

%endpatchcode()
