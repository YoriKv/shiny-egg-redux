; The graphics files and the sprite palette each Sprite Graphics Changer loads
; (docs/yi/sprite-graphics-changer.md): a row for each command sprite $1F5-$1FF, a
; word for each of the level's six sprite slots
; (!EXRAM_YI_Level_SpritesetFile1-6), then one for its sprite palette. A slot's is
; the number of an LZ16 file, $0000-$00FE; the palette's is a Sprite Palette of the
; level header's, $0000-$000F. $FFFF keeps what is there, $FFFE puts back the
; level's own, and a row of seven $FFFD is a command sprite that is no changer.
; $1F5's is never that: it is one until a sprite patch has its ID. Every row is
; always here, so a change moves no byte.
; Read with Custom sprites on; included by
; Features/SpriteGraphicsChanger.asm. yi_tools/sprite_graphics_changer.py reads and
; writes this file and refuses a line it would not write.

DATA_sprite_graphics_changers:
	dw $FFFF,$FFFF,$FFFF,$FFFF,$FFFF,$FFFF,$FFFF	; $1F5
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1F6
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1F7
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1F8
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1F9
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1FA
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1FB
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1FC
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1FD
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1FE
	dw $FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD,$FFFD	; $1FF
