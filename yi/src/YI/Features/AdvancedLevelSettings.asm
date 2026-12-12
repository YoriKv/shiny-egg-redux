;#############################################################################################################
;# AdvancedLevelSettings.asm -- Advanced level settings: what a level may have beyond its header.
;#
;# The entry macros and the code, assembled at the end of the main pass by %YI_InsertFeatureCode()
;# (Features_YI.asm) when !Define_YI_Feature_AdvancedLevelSettings is on, into the default patch freespace,
;# before a build's patches, which get what is left and may name these labels. The list itself is
;# AdvancedLevelSettings_Records.asm, placed after the patches. docs/yi/advanced-level-settings.md has the
;# format and the hooks.
;#############################################################################################################

;---------------------------------------------------------------------------
; The entry macros. The list is one entry a setting a level has:
;
;	%LEVEL_SETTING($1F, $7E)		; db <level>, <tag>, <length>
;		db ...				; <length> bytes of payload
;	%LEVEL_SETTING_END()
;	%LEVEL_GRAPHICS($1F, $FF, ...)		; the graphics setting, the same around its thirteen bytes
;	%LEVEL_MAP_ARRIVAL($1F, $02)		; the map arrival, the same around its one byte
;	%LEVEL_TILEMAPS($1F, $00E5, $FFFF)	; the tilemaps, the same around their two words
;
; <length> is counted by the assembler: written as a placeholder and filled in where the setting closes.

; The tag of each setting.
!AdvancedLevelSettings_Tag_Graphics = $01
!AdvancedLevelSettings_Tag_MapArrival = $02
!AdvancedLevelSettings_Tag_Tilemaps = $03

; The bit of !RAM_YI_Level_AdvancedSettingsLevelIDHi set while the level loaded from the map is given a map
; arrival; the capture of the next load clears it.
!AdvancedLevelSettings_MapArrived = $80

; Opens <Level>'s setting <Tag>: a level-data ID, $00-$DD, and a tag, each pair at most once in the list.
; The lines up to %LEVEL_SETTING_END() place its payload. A tag no lookup asks for is skipped.
macro LEVEL_SETTING(Level, Tag)
	assert not(defined("AdvancedLevelSettings_SettingStart")), "%LEVEL_SETTING(<Level>, <Tag>): the setting before it has no %LEVEL_SETTING_END()."
	assert <Level> >= $00 && <Level> <= $DD, "%LEVEL_SETTING(<Level>, <Tag>): a level is a level-data ID, $00-$DD."
	assert <Tag> >= $00 && <Tag> <= $FF, "%LEVEL_SETTING(<Level>, <Tag>): a tag is a byte."
	!AdvancedLevelSettings_Level #= <Level>
	!AdvancedLevelSettings_Tag #= <Tag>
	assert not(defined("AdvancedLevelSettings_Seen_!{AdvancedLevelSettings_Level}x!{AdvancedLevelSettings_Tag}")), "%LEVEL_SETTING(<Level>, <Tag>): the level has that setting already."
	!{AdvancedLevelSettings_Seen_!{AdvancedLevelSettings_Level}x!{AdvancedLevelSettings_Tag}} = 1
	!AdvancedLevelSettings_SettingStart #= pc()
	db <Level>, <Tag>, $00
endmacro

; Closes the open setting and writes its <length>, the bytes of its payload, at most 255.
macro LEVEL_SETTING_END()
	assert defined("AdvancedLevelSettings_SettingStart"), "%LEVEL_SETTING_END() has no %LEVEL_SETTING() before it."
	!AdvancedLevelSettings_Length #= pc()-!AdvancedLevelSettings_SettingStart-3
	assert !AdvancedLevelSettings_Length <= 255, "Level $", hex(!AdvancedLevelSettings_Level, 2), "'s setting $", hex(!AdvancedLevelSettings_Tag, 2), " is ", dec(!AdvancedLevelSettings_Length), " bytes; a payload holds at most 255."
	pushpc
	org !AdvancedLevelSettings_SettingStart+2
		db !AdvancedLevelSettings_Length
	pullpc
	undef "AdvancedLevelSettings_SettingStart"
endmacro

; <Level>'s graphics setting: thirteen bytes, one a slot of direct page $10-$1C in CODE_load_level_gfx's
; order (BG1's three files, BG2's two, BG3's two, the sprite set's six), each a graphics file number or $FF
; for the file the level's header gives.
macro LEVEL_GRAPHICS(Level, ...)
	assert sizeof(...) == 13, "%LEVEL_GRAPHICS(<Level>, ...) takes thirteen files, one a slot; it was given ", dec(sizeof(...)), "."
	%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_Graphics)
	!AdvancedLevelSettings_Slot = 0
	while !AdvancedLevelSettings_Slot < 13
		assert <...[!AdvancedLevelSettings_Slot]> >= $00 && <...[!AdvancedLevelSettings_Slot]> <= $FF, "%LEVEL_GRAPHICS(<Level>, ...): slot !AdvancedLevelSettings_Slot is not a byte."
		db <...[!AdvancedLevelSettings_Slot]>
		!AdvancedLevelSettings_Slot #= !AdvancedLevelSettings_Slot+1
	endwhile
	%LEVEL_SETTING_END()
endmacro

; <Level>'s map arrival: how the player arrives when the level is entered from the world map, in place of
; the level intro. One byte, an arrival state as a screen exit's last byte gives it, $00-$09; $0A is
; Raphael's room's alone, which does not load from the map.
macro LEVEL_MAP_ARRIVAL(Level, Arrival)
	assert <Arrival> >= $00 && <Arrival> <= $09, "%LEVEL_MAP_ARRIVAL(<Level>, <Arrival>): an arrival is $00-$09."
	%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_MapArrival)
	db <Arrival>
	%LEVEL_SETTING_END()
endmacro

; <Level>'s tilemaps: the file Layer 2's tilemap and Layer 3's decompress, two words, each a row of
; DATA_lz2_compressed_gfx_ptrs or $FFFF for the file the level's BG2 or BG3 tileset gives.
macro LEVEL_TILEMAPS(Level, BG2, BG3)
	if <BG2> != $FFFF
		assert <BG2> >= $0000 && <BG2> < (DATA_lz16_compressed_gfx_ptrs-DATA_lz2_compressed_gfx_ptrs)/3, "%LEVEL_TILEMAPS(<Level>, <BG2>, <BG3>): Layer 2's file is not a row of DATA_lz2_compressed_gfx_ptrs, nor $FFFF."
	endif
	if <BG3> != $FFFF
		assert <BG3> >= $0000 && <BG3> < (DATA_lz16_compressed_gfx_ptrs-DATA_lz2_compressed_gfx_ptrs)/3, "%LEVEL_TILEMAPS(<Level>, <BG2>, <BG3>): Layer 3's file is not a row of DATA_lz2_compressed_gfx_ptrs, nor $FFFF."
	endif
	%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_Tilemaps)
	dw <BG2>, <BG3>
	%LEVEL_SETTING_END()
endmacro

%patchcode()

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_KeepLevel -- keeps the level-data ID for the
; lookup. JSLed from CODE_load_level_data_pointers in place of its first two
; instructions, AND.w #$00FF : ASL, which it runs.
;
; INPUTS:   A (16-bit) = the level-data ID in its low byte.
; OUTPUTS:  A = the ID times two, the flags as that ASL leaves them;
;           !RAM_YI_Level_AdvancedSettingsLevelIDLo = the ID, high byte zero.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_KeepLevel:
	AND.w #$00FF
	STA.l !RAM_YI_Level_AdvancedSettingsLevelIDLo
	ASL
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_Find -- the setting <tag> of the level being
; loaded. Walks YI_AdvancedLevelSettings_Records entry by entry, skipping each
; by its length, to the one whose level and tag are
; the low byte of !RAM_YI_Level_AdvancedSettingsLevelIDLo and <tag>, compared
; as one word.
; JSL it.
;
; INPUTS:   A's low byte = the tag. Any M and X widths, any DBR and D.
; OUTPUTS:  Carry set when found, X = the offset of its payload in
;           YI_AdvancedLevelSettings_Records (LDA.l YI_AdvancedLevelSettings_Records,x
;           reads its first byte). Carry clear when the level has no setting
;           <tag>; X is then undefined.
; MODIFIES: X, and the X flag: clear on return, so X and Y are 16-bit whatever
;           they were. A, Y, the M flag, DBR and D are kept.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_Find:
	PHP
	REP.b #$30
	PHA
	PHY
	XBA
	AND.w #$FF00
	PHA
	LDA.l !RAM_YI_Level_AdvancedSettingsLevelIDLo
	AND.w #$00FF					; the level, without the flags of its high byte
	ORA.b $01,s
	STA.b $01,s					; $01,s = the key: the level, then the tag
	LDX.w #$0000
.Entry:
	LDA.l YI_AdvancedLevelSettings_Records,x	; db <level>, <tag>, <length>
	CMP.b $01,s
	BEQ.b .Found
	AND.w #$00FF
	CMP.w #$00FF
	BEQ.b .Absent					; the end of the list
	LDA.l YI_AdvancedLevelSettings_Records+$02,x
	AND.w #$00FF
	CLC
	ADC.w #$0003
	PHA
	TXA
	CLC
	ADC.b $01,s					; X += <length>+3: the next entry
	TAX
	PLA
	BRA.b .Entry

.Found:
	INX
	INX
	INX						; X = the payload
	PLA
	SEP.b #$20
	LDA.b $05,s
	ORA.b #$01					; carry set and the X flag clear in the P that PLP restores
	AND.b #$EF
	BRA.b .Return

.Absent:
	PLA
	SEP.b #$20
	LDA.b $05,s
	AND.b #$EE					; carry and the X flag clear in the P that PLP restores
.Return:
	STA.b $05,s
	REP.b #$20
	PLY
	PLA
	PLP
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_LoadGraphics -- the graphics setting. JSLed from
; CODE_load_level_gfx once it has put the files of the level's tilesets and
; sprite set in direct page $10-$1C and the sprite set's in
; !EXRAM_YI_Level_SpritesetFile1-6, in place of SEP.b #$20 : LDY.w #$0000,
; which it ends with. Each byte of the payload that is not $FF replaces its
; slot's file, and a sprite slot's byte of !EXRAM_YI_Level_SpritesetFile1-6
; too, where a sprite that spawns later finds its file.
;
; INPUTS:   M and X 16-bit, DBR and D as CODE_load_level_gfx has them.
; OUTPUTS:  M 8-bit, Y = 0, as the displaced instructions leave them.
; MODIFIES: A, X; direct page $10-$1C; !EXRAM_YI_Level_SpritesetFile1-6.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_LoadGraphics:
	LDA.w #!AdvancedLevelSettings_Tag_Graphics
	JSL.l CODE_AdvancedLevelSettings_Find
	BCC.b .Done
	PHB
	PHK
	PLB						; the list's bank
	TXY						; Y = the payload
	SEP.b #$20
	LDX.w #$0000					; X = the slot
.Slot:
	LDA.w YI_AdvancedLevelSettings_Records,y
	CMP.b #$FF
	BEQ.b .Next					; the header's file
	STA.b $10,x
	CPX.w #7
	BCC.b .Next
	STA.l !EXRAM_YI_Level_SpritesetFile1-7,x	; the sprite set's six slots
.Next:
	INY
	INX
	CPX.w #13
	BNE.b .Slot
	PLB
.Done:
	SEP.b #$20
	LDY.w #$0000
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_BG2Tilemap -- Layer 2's file of the tilemaps
; setting. JSLed from CODE_load_bg2_tilemap (CODE_01E84F), whose plain and
; wavy entries both reach it, in place of
; LDA.w DATA_bg2_tilemap_gfx_entries+$01,y : AND.w #$00FF, the tileset's
; file, which it runs without the setting's.
;
; INPUTS:   M and X 16-bit, Y = the tileset's entry in
;           DATA_bg2_tilemap_gfx_entries.
; OUTPUTS:  A = the file for CODE_lz2_decompress_to_sram, 16-bit.
; MODIFIES: X, which the loader sets next.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_BG2Tilemap:
	LDA.w #!AdvancedLevelSettings_Tag_Tilemaps
	JSL.l CODE_AdvancedLevelSettings_Find
	BCC.b .Tileset
	LDA.l YI_AdvancedLevelSettings_Records,x
	CMP.w #$FFFF
	BNE.b .Done
.Tileset:
	TYX
	LDA.l DATA_bg2_tilemap_gfx_entries+$01,x
	AND.w #$00FF
.Done:
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_BG3Tilemap -- Layer 3's file of the tilemaps
; setting. JSLed from CODE_load_bg3_tilemap, once the BG3 tileset is known
; not to be $00, in place of REP.b #$20 : LDA.w DATA_bg3_tilemap_table-$03,y,
; the tileset's file, which it runs without the setting's. A file of 0 loads
; nothing, the setting's as the tileset's: the loader's BEQ skips the load and
; the tileset's action byte.
;
; INPUTS:   M and X 8-bit, Y = the tileset's row of DATA_bg3_tilemap_table
;           plus 3.
; OUTPUTS:  M 16-bit, X 8-bit, A = the file, Z set for file 0, as the
;           displaced LDA leaves them; Y kept.
; MODIFIES: X.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_BG3Tilemap:
	REP.b #$20
	LDA.w #!AdvancedLevelSettings_Tag_Tilemaps
	JSL.l CODE_AdvancedLevelSettings_Find
	BCC.b .Tileset
	LDA.l YI_AdvancedLevelSettings_Records+$02,x
	CMP.w #$FFFF
	BNE.b .Done
.Tileset:
	TYX
	LDA.l DATA_bg3_tilemap_table-$03,x
.Done:
	SEP.b #$10					; X 8-bit, as given
	ORA.w #$0000					; Z for the file, as the LDA sets it
	RTL

;---------------------------------------------------------------------------
; The map arrival: how the player arrives when the level is entered from the
; world map. That entrance places him $90 pixels left of the entrance's cell
; in the level intro's state and spawns Baby Mario, then loads the object
; stream while the title card shows, and only then is there ground to stand
; on. So with a map arrival the player is held off screen through the title
; card (CODE_AdvancedLevelSettings_MapArrivalHold) and arrives once the stream
; is loaded (CODE_AdvancedLevelSettings_MapArrival), as a screen exit's
; arrival does after its own load, which sets !AdvancedLevelSettings_MapArrived.
; The end of game mode $0E clears the player's state, which ends the intro's;
; on that load it keeps the arrival's (CODE_AdvancedLevelSettings_MapArrivalKeep),
; so an arrival still running then plays to its end.
;
; CODE_AdvancedLevelSettings_MapArrivalHold -- JSLed from the entrance from
; the map (CODE_01B139) in place of JSL.l CODE_04DC28, once the player is
; moved $90 pixels left, the camera set for the intro and $60C0 incremented.
;
; Without the setting it tails into CODE_04DC28, which returns to the
; entrance: the level intro, as stock. With it, it undoes the increment, holds
; the player where he is in !Define_YI_PlayerState1A_DisableInput, spawns no
; Baby Mario, and drops its own return to go on at
; CODE_map_entrance_after_player, past the intro's speeds and state.
;
; INPUTS:   M 16-bit, X 8-bit, DBR as the entrance has them.
; OUTPUTS:  M and X 8-bit, either way.
; MODIFIES: A, X, Y; without the setting what CODE_04DC28 writes; with it
;           $60C0 and !EXRAM_YI_Player_CurrentStateLo.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_MapArrivalHold:
	LDA.w #!AdvancedLevelSettings_Tag_MapArrival
	JSL.l CODE_AdvancedLevelSettings_Find
	BCS.b .Hold
	SEP.b #$10					; X 8-bit, as CODE_04DC28 is entered
	JML.l CODE_04DC28				; which returns to the entrance

.Hold:
	DEC.w $60C0					; as the entrance's INC found it
	LDA.w #!Define_YI_PlayerState1A_DisableInput
	STA.w !EXRAM_YI_Player_CurrentStateLo|!EXRAMBankMirror
	SEP.b #$30
	PLA
	PLA
	PLA						; the return to the entrance
	JML.l CODE_map_entrance_after_player

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_MapArrival -- JSLed from the entrance from the
; map (CODE_map_entrance_title_card_done) once the title card is done and the
; object stream loaded, in place of SEP.b #$20 : STZ.w $0121, which it ends
; with.
;
; With the setting it puts the player back on the entrance's cell, gives him
; the arrival as a screen exit's last byte does and runs CODE_04DB68 as a
; screen exit's arrival does: the player's state, a pipe's or the skis'
; setup, the camera and the layers from the player, Baby Mario. It sets
; !AdvancedLevelSettings_MapArrived for CODE_AdvancedLevelSettings_MapArrivalKeep.
;
; INPUTS:   M 16-bit, DBR as the entrance has them.
; OUTPUTS:  M 8-bit, the X flag as given.
; MODIFIES: A, X; with the setting Y, the player, the camera, what
;           CODE_04DB68 writes and !RAM_YI_Level_AdvancedSettingsLevelIDHi.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_MapArrival:
	PHP
	LDA.w #!AdvancedLevelSettings_Tag_MapArrival
	JSL.l CODE_AdvancedLevelSettings_Find
	BCC.b .Done
	LDA.l YI_AdvancedLevelSettings_Records,x
	AND.w #$00FF
	STA.w !EXRAM_YI_Player_CurrentStateLo|!EXRAMBankMirror	; the arrival, as a screen exit leaves it
	LDA.w !EXRAM_YI_Player_XPosLo|!EXRAMBankMirror
	CLC
	ADC.w #$0090
	STA.w !EXRAM_YI_Player_XPosLo|!EXRAMBankMirror	; back on the entrance's cell
	LDA.l !RAM_YI_Level_AdvancedSettingsLevelIDLo
	ORA.w #!AdvancedLevelSettings_MapArrived<<8
	STA.l !RAM_YI_Level_AdvancedSettingsLevelIDLo
	JSL.l CODE_04DB68				; returns with M and X 8-bit
.Done:
	PLP						; the X flag as given
	SEP.b #$20
	STZ.w $0121
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_MapArrivalKeep -- JSLed from the end of game
; mode $0E (CODE_108DB5), which every load reaches, in place of
; INC.w !RAM_YI_Global_CurrentGameMode : STZ.w !EXRAM_YI_Player_CurrentStateLo:
; on a load from the map the STZ ends the level intro's state as the player
; gets control. It runs the INC, and the STZ unless this load gave the player
; a map arrival (!AdvancedLevelSettings_MapArrived).
;
; INPUTS:   M 8-bit, DBR as game mode $0E has them.
; OUTPUTS:  M and X as given.
; MODIFIES: A; !RAM_YI_Global_CurrentGameMode; without the arrival the low
;           byte of !EXRAM_YI_Player_CurrentStateLo.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_MapArrivalKeep:
	INC.w !RAM_YI_Global_CurrentGameMode
	LDA.l !RAM_YI_Level_AdvancedSettingsLevelIDHi
	BMI.b .Keep					; !AdvancedLevelSettings_MapArrived
	STZ.w !EXRAM_YI_Player_CurrentStateLo|!EXRAMBankMirror
.Keep:
	RTL

%endpatchcode()
