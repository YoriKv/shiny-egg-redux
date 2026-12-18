; The title island's object slots, four bytes a slot: slot i moves object record i
; (Objects.asm) by its behavior in byte 0; a byte with bit 7 set ends the list.
; Included by Banks/Bank10.asm.

DATA_title_object_slots:
	db $08,$00,$00,$00
	db $00,$00,$00,$00
	db $00,$00,$00,$00
	db $00,$00,$00,$00
	db $00,$00,$00,$00
	db $00,$00,$00,$00
	db $00,$60,$00,$00
	db $00,$40,$00,$00
	db $00,$20,$00,$00
	db $02,$00,$00,$00
	db $02,$55,$00,$00
	db $02,$AA,$00,$00
	db $04,$00,$00,$00
	db $04,$04,$00,$00
	db $04,$08,$00,$00
	db $06,$00,$00,$00
	db $FF
