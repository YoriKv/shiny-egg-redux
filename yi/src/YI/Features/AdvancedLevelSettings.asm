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
;	%LEVEL_CHECKPOINTS($1F, $42, $50, $1F, $40, $50, $00)	; the checkpoints, six bytes a middle ring
;	%LEVEL_MUSIC($1F, $14)			; the music, the same around its one byte
;	%LEVEL_PAUSE_ITEMS($1F, $01)		; the pause items, the same around their one byte
;	%LEVEL_DOORS($1F, $B8, $05, $77, $00, ...)	; the Rotating Doors' warps, the same around their sixteen bytes
;	%LEVEL_YOSHI_MODE($1F, $01)		; the Yoshi mode, the same around its one byte, with Advanced level
;						; Yoshi settings on (YoshiModes_Load.asm)
;
; <length> is counted by the assembler: written as a placeholder and filled in where the setting closes.

; The tag of each setting.
!AdvancedLevelSettings_Tag_Graphics = $01
!AdvancedLevelSettings_Tag_MapArrival = $02
!AdvancedLevelSettings_Tag_Tilemaps = $03
!AdvancedLevelSettings_Tag_Checkpoints = $04
!AdvancedLevelSettings_Tag_Music = $05
!AdvancedLevelSettings_Tag_PauseItems = $06
!AdvancedLevelSettings_Tag_Doors = $07
; $08 is Advanced level Yoshi settings' (YoshiModes_Load.asm).

; Sets !AdvancedLevelSettings_IsLevel to 1 when <ID> is a level-data ID of this build: $00-$DD, and with
; Additional level IDs the IDs from !AdditionalLevelIDs_First up; to 0 otherwise. Two ifs: an assert's
; condition takes && or ||, not both.
macro ADVANCED_LEVEL_SETTINGS_IS_LEVEL(ID)
	!AdvancedLevelSettings_IsLevel = 0
	if <ID> >= $00 && <ID> <= $DD
		!AdvancedLevelSettings_IsLevel = 1
	endif
	if !Define_YI_Feature_AdditionalLevelIDs == !TRUE && <ID> >= !AdditionalLevelIDs_First && <ID> <= $FF
		!AdvancedLevelSettings_IsLevel = 1
	endif
endmacro

; Opens <Level>'s setting <Tag>: a level-data ID of the build, $FF aside, which is the list's end, and a
; tag, each pair at most once in the list. The lines up to %LEVEL_SETTING_END() place its payload. A tag
; no lookup asks for is skipped.
macro LEVEL_SETTING(Level, Tag)
	assert not(defined("AdvancedLevelSettings_SettingStart")), "%LEVEL_SETTING(<Level>, <Tag>): the setting before it has no %LEVEL_SETTING_END()."
	%ADVANCED_LEVEL_SETTINGS_IS_LEVEL(<Level>)
	assert !AdvancedLevelSettings_IsLevel == 1 && <Level> != $FF, "%LEVEL_SETTING(<Level>, <Tag>): a level is a level-data ID of the build, and not $FF, the list's end."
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
; DATA_lz2_compressed_gfx_ptrs, an added tilemap AddedGraphics/Files.asm declares (Features/AddedGraphics.asm)
; or $FFFF for the file the level's BG2 or BG3 tileset gives.
macro LEVEL_TILEMAPS(Level, BG2, BG3)
	assert <BG3> != $0000, "%LEVEL_TILEMAPS(<Level>, <BG2>, <BG3>): file $0000 is no Layer 3 tilemap."
	%AdvancedLevelSettings_TilemapFile(<Level>, <BG2>, <BG3>, <BG2>, 2)
	%AdvancedLevelSettings_TilemapFile(<Level>, <BG2>, <BG3>, <BG3>, 3)
	%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_Tilemaps)
	dw <BG2>, <BG3>
	%LEVEL_SETTING_END()
endmacro

; Asserts that %LEVEL_TILEMAPS(<Level>, <BG2>, <BG3>)'s Layer <Layer> file, <File>, is $FFFF, a row of
; DATA_lz2_compressed_gfx_ptrs, or an added tilemap the records declare, which a build without Expandable
; graphics has none of.
macro AdvancedLevelSettings_TilemapFile(Level, BG2, BG3, File, Layer)
	if <File> != $FFFF
		if <File> >= $0000 && <File> < !AddedGraphics_TilemapFirst
			!AdvancedLevelSettings_TilemapKnown = 1
		else
			%AddedGraphics_Spell(<File>, 4)
			!AdvancedLevelSettings_TilemapKnown = 0
			if defined("AddedGraphics_Declared_Tilemap_!{AddedGraphics_Name}") && <File> <= $FFFF
				!AdvancedLevelSettings_TilemapKnown = 1
			endif
		endif
		assert !AdvancedLevelSettings_TilemapKnown == 1, "%LEVEL_TILEMAPS(<Level>, <BG2>, <BG3>): Layer <Layer>'s file is not a row of DATA_lz2_compressed_gfx_ptrs, an added tilemap AddedGraphics/Files.asm declares, nor $FFFF."
	endif
endmacro

; <Level>'s checkpoints: six bytes a middle ring of the level, at most 42. The ring's X and Y cell, as its
; sprite record gives them, then where a restart after touching it enters: a level-data ID, the X and Y
; cell and the arrival state, a midway record's four bytes, which a screen exit's record holds too.
macro LEVEL_CHECKPOINTS(Level, ...)
	if sizeof(...) == 0 || sizeof(...)%6 != 0 || sizeof(...) > 42*6
		error "%LEVEL_CHECKPOINTS(<Level>, ...) takes six bytes a ring, one to 42 rings."
	else
		%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_Checkpoints)
		!AdvancedLevelSettings_Slot = 0
		while !AdvancedLevelSettings_Slot < sizeof(...)
			!AdvancedLevelSettings_Ring #= !AdvancedLevelSettings_Slot/6
			assert <...[!AdvancedLevelSettings_Slot]> >= $00 && <...[!AdvancedLevelSettings_Slot]> <= $FF, "%LEVEL_CHECKPOINTS(<Level>, ...): ring !AdvancedLevelSettings_Ring's X cell is not a byte."
			assert <...[!AdvancedLevelSettings_Slot+1]> >= $00 && <...[!AdvancedLevelSettings_Slot+1]> <= $7F, "%LEVEL_CHECKPOINTS(<Level>, ...): ring !AdvancedLevelSettings_Ring's Y cell is not $00-$7F."
			%ADVANCED_LEVEL_SETTINGS_IS_LEVEL(<...[!AdvancedLevelSettings_Slot+2]>)
			assert !AdvancedLevelSettings_IsLevel == 1, "%LEVEL_CHECKPOINTS(<Level>, ...): ring !AdvancedLevelSettings_Ring's level is not a level-data ID of the build."
			assert <...[!AdvancedLevelSettings_Slot+3]> >= $00 && <...[!AdvancedLevelSettings_Slot+3]> <= $FF, "%LEVEL_CHECKPOINTS(<Level>, ...): ring !AdvancedLevelSettings_Ring's restart X cell is not a byte."
			assert <...[!AdvancedLevelSettings_Slot+4]> >= $00 && <...[!AdvancedLevelSettings_Slot+4]> <= $7F, "%LEVEL_CHECKPOINTS(<Level>, ...): ring !AdvancedLevelSettings_Ring's restart Y cell is not $00-$7F."
			assert <...[!AdvancedLevelSettings_Slot+5]> >= $00 && <...[!AdvancedLevelSettings_Slot+5]> <= $0A, "%LEVEL_CHECKPOINTS(<Level>, ...): ring !AdvancedLevelSettings_Ring's arrival is not $00-$0A."
			db <...[!AdvancedLevelSettings_Slot]>, <...[!AdvancedLevelSettings_Slot+1]>, <...[!AdvancedLevelSettings_Slot+2]>, <...[!AdvancedLevelSettings_Slot+3]>, <...[!AdvancedLevelSettings_Slot+4]>, <...[!AdvancedLevelSettings_Slot+5]>
			!AdvancedLevelSettings_Slot #= !AdvancedLevelSettings_Slot+6
		endwhile
		%LEVEL_SETTING_END()
	endif
endmacro

; <Level>'s music: the added music ID, $14-$3F, it loads in place of its header's. $10-$13 are the game's own.
; Only a custom-audio build's copies of the audio tables have the added IDs' entries
; (Features/Defaults/CustomAudio/Songs.asm).
macro LEVEL_MUSIC(Level, ID)
	assert !Define_YI_Feature_CustomAudio == !TRUE, "%LEVEL_MUSIC(<Level>, <ID>): only a build with Custom audio has the added music IDs."
	assert <ID> >= $14 && <ID> <= $3F, "%LEVEL_MUSIC(<Level>, <ID>): an added music ID is $14-$3F."
	%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_Music)
	db <ID>
	%LEVEL_SETTING_END()
endmacro

; <Level>'s pause items: $00 the pause menu's items are unlocked in the level, $01 locked, in place of its
; music ID's entry in DATA_item_denial_table.
macro LEVEL_PAUSE_ITEMS(Level, Locked)
	assert <Locked> >= $00 && <Locked> <= $01, "%LEVEL_PAUSE_ITEMS(<Level>, <Locked>): the pause items are $00, unlocked, or $01, locked."
	%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_PauseItems)
	db <Locked>
	%LEVEL_SETTING_END()
endmacro

; <Level>'s doors: where its Rotating Doors lead in place of DATA_rotating_door_warps, four bytes a door in
; that table's order: a level-data ID, the X and Y cell and the arrival state, as a screen exit's record.
macro LEVEL_DOORS(Level, ...)
	if sizeof(...) != 16
		error "%LEVEL_DOORS(<Level>, ...) takes four bytes a door, four doors."
	else
		%LEVEL_SETTING(<Level>, !AdvancedLevelSettings_Tag_Doors)
		!AdvancedLevelSettings_Slot = 0
		while !AdvancedLevelSettings_Slot < 16
			!AdvancedLevelSettings_Door #= !AdvancedLevelSettings_Slot/4+1
			%ADVANCED_LEVEL_SETTINGS_IS_LEVEL(<...[!AdvancedLevelSettings_Slot]>)
			assert !AdvancedLevelSettings_IsLevel == 1, "%LEVEL_DOORS(<Level>, ...): door !AdvancedLevelSettings_Door's level is not a level-data ID of the build."
			assert <...[!AdvancedLevelSettings_Slot+1]> >= $00 && <...[!AdvancedLevelSettings_Slot+1]> <= $FF, "%LEVEL_DOORS(<Level>, ...): door !AdvancedLevelSettings_Door's X cell is not a byte."
			assert <...[!AdvancedLevelSettings_Slot+2]> >= $00 && <...[!AdvancedLevelSettings_Slot+2]> <= $7F, "%LEVEL_DOORS(<Level>, ...): door !AdvancedLevelSettings_Door's Y cell is not $00-$7F."
			assert <...[!AdvancedLevelSettings_Slot+3]> >= $00 && <...[!AdvancedLevelSettings_Slot+3]> <= $0A, "%LEVEL_DOORS(<Level>, ...): door !AdvancedLevelSettings_Door's arrival is not $00-$0A."
			db <...[!AdvancedLevelSettings_Slot]>, <...[!AdvancedLevelSettings_Slot+1]>, <...[!AdvancedLevelSettings_Slot+2]>, <...[!AdvancedLevelSettings_Slot+3]>
			!AdvancedLevelSettings_Slot #= !AdvancedLevelSettings_Slot+4
		endwhile
		%LEVEL_SETTING_END()
	endif
endmacro

%patchcode()

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_Find -- the setting <tag> of the level being
; loaded. Walks YI_AdvancedLevelSettings_Records entry by entry, skipping each
; by its length, to the one whose level and tag are
; !RAM_YI_Level_KeptLevelID and <tag>, compared as one word.
; JSL it.
;
; INPUTS:   M 16-bit; A = the tag. Any X width, any DBR and D.
; OUTPUTS:  Carry set when found, X = the offset of its payload in
;           YI_AdvancedLevelSettings_Records (LDA.l YI_AdvancedLevelSettings_Records,x
;           reads its first byte). Carry clear when the level has no setting
;           <tag>; X is then undefined.
; MODIFIES: A, X, and the X flag: clear on return, so X and Y are 16-bit
;           whatever they were. Y, the M flag, DBR and D are kept.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_Find:
	REP.b #$10
	XBA
	PHA
	LDA.l !RAM_YI_Level_KeptLevelID		; the level, high byte zero
	ORA.b $01,s
	STA.b $01,s					; $01,s = the key: the level, then the tag
	LDX.w #$0000
.Entry:
	LDA.l YI_AdvancedLevelSettings_Records,x	; db <level>, <tag>, <length>
	CMP.b $01,s
	BEQ.b .Found					; carry set by the equal compare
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
	RTL

.Absent:
	PLA
	CLC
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
	LDA.w DATA_bg2_tilemap_gfx_entries+$01,y
	AND.w #$00FF
.Done:
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_BG3Tilemap -- Layer 3's file of the tilemaps
; setting. JSLed from CODE_load_bg3_tilemap, once the BG3 tileset is known
; not to be $00, in place of REP.b #$20 : LDA.w DATA_bg3_tilemap_table-$03,y,
; the tileset's file, which it runs without the setting's. A tileset's file of
; 0 loads nothing: the loader's BEQ skips the load and the tileset's action
; byte. The setting's is never 0, which %LEVEL_TILEMAPS refuses.
;
; INPUTS:   M and X 8-bit, Y = the tileset's row of DATA_bg3_tilemap_table
;           plus 3.
; OUTPUTS:  M 16-bit, X 8-bit, A = the file, Z set for the tileset's file 0,
;           as the displaced LDA leaves them; Y kept.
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
	LDA.w DATA_bg3_tilemap_table-$03,y
.Done:
	SEP.b #$10					; X 8-bit, as given
	RTL

;---------------------------------------------------------------------------
; The map arrival: how the player arrives when the level is entered from the
; world map. That entrance places him $90 pixels left of the entrance's cell
; in the level intro's state and spawns Baby Mario, then loads the object
; stream while the title card shows, and only then is there ground to stand
; on. So with a map arrival the player is held off screen through the title
; card (CODE_AdvancedLevelSettings_MapArrivalHold) and arrives once the stream
; is loaded (CODE_AdvancedLevelSettings_MapArrival), as a screen exit's
; arrival does after its own load. The end of game mode $0E clears the
; player's state, which ends the intro's; for a level with a map arrival it
; keeps the arrival's (CODE_AdvancedLevelSettings_MapArrivalKeep), so an
; arrival still running then plays to its end.
;
; CODE_AdvancedLevelSettings_MapArrivalHold -- JMLed to from the entrance
; from the map (CODE_01B139) in place of JSL.l CODE_04DC28, once the player
; is moved $90 pixels left, the camera set for the intro and $60C0
; incremented.
;
; Without the setting it calls CODE_04DC28 and jumps back to the entrance at
; CODE_map_entrance_intro_state: the level intro, as stock. With it, it
; undoes the increment, holds the player where he is in
; !Define_YI_PlayerState1A_DisableInput, spawns no Baby Mario, and jumps to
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
	JSL.l CODE_04DC28
	JML.l CODE_map_entrance_intro_state

.Hold:
	DEC.w $60C0					; as the entrance's INC found it
	LDA.w #!Define_YI_PlayerState1A_DisableInput
	STA.w !EXRAM_YI_Player_CurrentStateLo|!EXRAMBankMirror
	SEP.b #$30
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
; setup, the camera and the layers from the player, Baby Mario.
;
; INPUTS:   M 16-bit, DBR as the entrance has them.
; OUTPUTS:  M 8-bit, X of either width: the entrance sets it next.
; MODIFIES: A, X; with the setting Y, the player, the camera and what
;           CODE_04DB68 writes.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_MapArrival:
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
	JSL.l CODE_04DB68				; returns with M and X 8-bit
.Done:
	SEP.b #$20
	STZ.w $0121
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_MapArrivalKeep -- JSLed from the end of game
; mode $0E (CODE_108DB5), which a load from the map reaches and a screen exit
; or a middle-ring restart does not, in place of
; INC.w !RAM_YI_Global_CurrentGameMode : STZ.w !EXRAM_YI_Player_CurrentStateLo:
; on a load from the map the STZ ends the level intro's state as the player
; gets control. It runs the INC, and the STZ unless the level has a map
; arrival, which CODE_AdvancedLevelSettings_MapArrival gave the player on
; this load. With Advanced level Yoshi settings on, it then loads the level's
; Yoshi mode, which the intro does not run on.
;
; INPUTS:   M and X 8-bit, DBR as game mode $0E has them.
; OUTPUTS:  M and X 8-bit.
; MODIFIES: A, X; !RAM_YI_Global_CurrentGameMode; without the arrival the low
;           byte of !EXRAM_YI_Player_CurrentStateLo; with the Yoshi mode Y and
;           !EXRAM_YI_YoshiMode_*.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_MapArrivalKeep:
	INC.w !RAM_YI_Global_CurrentGameMode
	REP.b #$20
	LDA.w #!AdvancedLevelSettings_Tag_MapArrival
	JSL.l CODE_AdvancedLevelSettings_Find
	SEP.b #$30
	BCS.b .Keep
	STZ.w !EXRAM_YI_Player_CurrentStateLo|!EXRAMBankMirror
.Keep:
if !Define_YI_Feature_AdvancedLevelYoshiSettings == !TRUE
	REP.b #$20
	JSR.w CODE_YoshiModes_LoadLevel			; the intro is over (YoshiModes_Load.asm)
	SEP.b #$30
endif
	RTL

;---------------------------------------------------------------------------
; The checkpoints: a restart after touching a middle ring enters where the
; ring's entry says. The ring's touch keeps the offset of its four bytes in
; !RAM_YI_Level_MiddleRingCheckpointLo for the length of CODE_029507, which
; keeps it with the level state; the restart puts that back
; (CODE_restore_midring_inventory) and CODE_AdvancedLevelSettings_Checkpoint
; reads it. The word is 0 the rest of the time, so the Bowser room's Kamek,
; which runs CODE_029507 itself, keeps 0: its restart is stock's.
;
; CODE_AdvancedLevelSettings_MiddleRing -- JSLed from the middle ring once
; its sparkle is done (CODE_02949D), in place of JSL.l CODE_029507, which it
; calls. It looks the ring's cell up in the level's entry, comparing its
; first two bytes as a word with the cell its position gives: a level-data
; sprite is placed at its cell's pixel and the ring does not move. Every
; level with a ring must have an entry of every ring it has: a ring without
; one is looked for from the list's end, one its entry lacks past the entry.
;
; INPUTS:   M 16-bit, X 8-bit, X = the ring's slot, DBR as the sprite's.
; OUTPUTS:  M 16-bit, X 8-bit, X = the slot, as CODE_029507 leaves them.
; MODIFIES: A, Y; what CODE_029507 writes.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_MiddleRing:
	LDA.w !EXRAM_YI_Level_NorSpr_XPosLo|!EXRAMBankMirror,x
	LSR
	LSR
	LSR
	LSR
	STA.w !RAM_YI_Level_MiddleRingCheckpointLo
	LDA.w !EXRAM_YI_Level_NorSpr_YPosLo|!EXRAMBankMirror,x
	ASL
	ASL
	ASL
	ASL
	TSB.w !RAM_YI_Level_MiddleRingCheckpointLo	; the ring's cell: X, then Y
	LDA.w #!AdvancedLevelSettings_Tag_Checkpoints
	JSL.l CODE_AdvancedLevelSettings_Find
.Ring:
	LDA.l YI_AdvancedLevelSettings_Records,x
	CMP.w !RAM_YI_Level_MiddleRingCheckpointLo
	BEQ.b .Found
	INX
	INX
	INX
	INX
	INX
	INX
	BRA.b .Ring

.Found:
	INX
	INX
	STX.w !RAM_YI_Level_MiddleRingCheckpointLo	; the ring's four bytes
	JSL.l CODE_029507
	STZ.w !RAM_YI_Level_MiddleRingCheckpointLo
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_Checkpoint -- JSLed from the restart from a
; middle ring (CODE_01E652) in place of STA.l !RAM_YI_Level_ScreenExitTable+$03,
; the last byte of the stock midway record it has written to exit record 0,
; which it runs. With an offset kept by the touch it writes the ring's four
; bytes over the record and clears the offset.
;
; INPUTS:   M 8-bit, X 16-bit, A = the midway record's arrival, DBR the
;           midway table's bank, which mirrors low work RAM.
; OUTPUTS:  M 8-bit, X 16-bit.
; MODIFIES: A, X; !RAM_YI_Level_ScreenExitTable to +$03,
;           !RAM_YI_Level_MiddleRingCheckpointLo.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_Checkpoint:
	STA.l !RAM_YI_Level_ScreenExitTable+$03
	LDX.w !RAM_YI_Level_MiddleRingCheckpointLo
	BEQ.b .Done					; the stock midway record
	REP.b #$20
	STZ.w !RAM_YI_Level_MiddleRingCheckpointLo
	LDA.l YI_AdvancedLevelSettings_Records,x
	STA.l !RAM_YI_Level_ScreenExitTable
	LDA.l YI_AdvancedLevelSettings_Records+$02,x
	STA.l !RAM_YI_Level_ScreenExitTable+$02
	SEP.b #$20
.Done:
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_Music -- the music setting. JSLed from the level
; load (CODE_01B0DA) once the header is unpacked, in place of
; JSL.l CODE_upload_music_data, which it ends in. With the setting the
; level's music ID is the setting's in place of the header's, and of the $11
; that CODE_01B0CC gives Welcome to Yoshi's Island.
;
; INPUTS:   M and X 8-bit, DBR a bank that mirrors low work RAM.
; OUTPUTS:  M and X 8-bit, as CODE_upload_music_data leaves them.
; MODIFIES: with the setting !RAM_YI_Level_LevelHeaderMusicSettingLo; what
;           CODE_upload_music_data does.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_Music:
	REP.b #$20
	LDA.w #!AdvancedLevelSettings_Tag_Music
	JSL.l CODE_AdvancedLevelSettings_Find
	SEP.b #$20
	BCC.b .Header
	LDA.l YI_AdvancedLevelSettings_Records,x
	STA.w !RAM_YI_Level_LevelHeaderMusicSettingLo
.Header:
	SEP.b #$10
	JML.l CODE_upload_music_data

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_PauseItems -- the pause items setting. JSLed from
; the level load (CODE_01B0DA) right after the music's upload, in place of
; LDA.w !RAM_YI_Level_LevelHeaderLevelModeLo : CMP.b #$09, which it ends with.
; With the setting its byte replaces the flag the upload has written from the
; music ID's entry in DATA_item_denial_table.
;
; INPUTS:   M and X 8-bit, DBR a bank that mirrors low work RAM.
; OUTPUTS:  M and X 8-bit, A = the level mode, the flags of its compare with
;           $09, as the displaced instructions leave them.
; MODIFIES: X; with the setting !RAM_YI_Level_CantUseItemsFlagLo.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_PauseItems:
	REP.b #$20
	LDA.w #!AdvancedLevelSettings_Tag_PauseItems
	JSL.l CODE_AdvancedLevelSettings_Find
	SEP.b #$20
	BCC.b .MusicIDs
	LDA.l YI_AdvancedLevelSettings_Records,x
	STA.w !RAM_YI_Level_CantUseItemsFlagLo
.MusicIDs:
	SEP.b #$10
	LDA.w !RAM_YI_Level_LevelHeaderLevelModeLo
	CMP.b #$09
	RTL

;---------------------------------------------------------------------------
; CODE_AdvancedLevelSettings_Doors -- the doors setting. JSLed from
; CODE_rotating_door_set_exit in place of
; STA.l !RAM_YI_Level_ScreenExitTable+$02,x, the second word of the stock warp
; it has written to the center's screen exit, which it runs. With the setting
; the door's own four bytes replace the record.
;
; INPUTS:   M and X 16-bit, A = the stock warp's second word, X = the exit's
;           offset in !RAM_YI_Level_ScreenExitTable, $105C = the door's
;           number, 2, 4, 6 or 8, DBR a bank that mirrors low work RAM.
; OUTPUTS:  M and X 16-bit.
; MODIFIES: A, X, Y; direct page $00; the exit's record.
;---------------------------------------------------------------------------
CODE_AdvancedLevelSettings_Doors:
	STA.l !RAM_YI_Level_ScreenExitTable+$02,x
	TXY						; Y = the exit's offset, which Find keeps
	LDA.w #!AdvancedLevelSettings_Tag_Doors
	JSL.l CODE_AdvancedLevelSettings_Find
	BCC.b .Done					; DATA_rotating_door_warps' stands
	LDA.w $105C
	ASL						; 4 for the first door; carry clear
	STA.b $00
	TXA
	ADC.b $00
	TAX						; X = the door's four bytes + 4
	LDA.l YI_AdvancedLevelSettings_Records-$02,x
	PHA
	LDA.l YI_AdvancedLevelSettings_Records-$04,x
	TYX
	STA.l !RAM_YI_Level_ScreenExitTable,x
	PLA
	STA.l !RAM_YI_Level_ScreenExitTable+$02,x
.Done:
	RTL

%endpatchcode()
