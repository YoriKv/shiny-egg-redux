; The graphics files and the palette each Graphic/Palette Changer loads
; (docs/yi/layer1-changer.md): a row for each command sprite $1BA-$1C9, a word for
; each of Layer 1's three slots, then one for its palette. A slot's is the number of
; an LZ2 file, $0000-$00B0 or an added one, $00BE-$00FE; the palette's is a BG1
; Palette of the level header's, $0000-$001F. $FFFF keeps what is there, $FFFE puts
; back the level's own. The last word is the BG1 Tileset of the header's that has
; the row's three files, which sprites read; it is derived from them, $FFFE where all
; are the level's own and $FFFF where no tileset has them. In the source's table
; row N has tileset N's files and palette N, as the cartridge's load. Every row is
; always here, so a change moves no byte.
; Read with Custom sprites on; included by
; Features/Layer1Changer.asm. yi_tools/layer1_changer.py reads and
; writes this file and refuses a line it would not write.

DATA_layer1_changers:
	dw $0000,$0001,$0040,$0000,$0000	; $1BA
	dw $0002,$0003,$0041,$0001,$0001	; $1BB
	dw $0008,$0009,$0044,$0002,$0002	; $1BC
	dw $000A,$000B,$0045,$0003,$0003	; $1BD
	dw $0004,$0005,$0042,$0004,$0004	; $1BE
	dw $0006,$0007,$0043,$0005,$0005	; $1BF
	dw $000C,$000D,$0046,$0006,$0006	; $1C0
	dw $000E,$000F,$0047,$0007,$0007	; $1C1
	dw $0030,$0031,$0040,$0008,$0008	; $1C2
	dw $0032,$0033,$0041,$0009,$0009	; $1C3
	dw $0038,$0039,$0046,$000A,$000A	; $1C4
	dw $003A,$003B,$0045,$000B,$000B	; $1C5
	dw $0034,$0035,$0042,$000C,$000C	; $1C6
	dw $0036,$0037,$0047,$000D,$000D	; $1C7
	dw $003C,$003D,$0046,$000E,$000E	; $1C8
	dw $003E,$003F,$0047,$000F,$000F	; $1C9
