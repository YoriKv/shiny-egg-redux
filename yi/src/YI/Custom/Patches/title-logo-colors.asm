; @name Title Logo Colors
; @description Recolours the small "SUPER MARIO" line of the title-screen logo in red, yellow and green.
; @description Only each cell's colour changes; the letters stay. Edit the palette digit of each line to
; @description recolour it: 0 green, 2 red, 3 yellow.
; @author Shiny Egg
; @category Cosmetic
;
; The line is rows 2 and 3, columns 4 to 14, of DATA_title_screen_logo_tilemap, a 32-column BG2 tilemap.
; Each word is $2000 (priority) | the character | the palette << 10; the logo's palettes have three usable
; fill colours, 0, 2 and 3. A row is 64 bytes, so row r, column c is at +(r*32+c)*2.

!TitleLogoColors_Green = $00
!TitleLogoColors_Red = $02
!TitleLogoColors_Yellow = $03

org DATA_title_screen_logo_tilemap+$88						; row 2, columns 4 to 14
	dw $2000|$300|(!TitleLogoColors_Red<<10)
	dw $2000|$301|(!TitleLogoColors_Yellow<<10)
	dw $2000|$302|(!TitleLogoColors_Green<<10)
	dw $2000|$303|(!TitleLogoColors_Green<<10)
	dw $2000|$304|(!TitleLogoColors_Green<<10)
	dw $2000|$305|(!TitleLogoColors_Red<<10)
	dw $2000|$306|(!TitleLogoColors_Yellow<<10)
	dw $2000|$307|(!TitleLogoColors_Yellow<<10)
	dw $2000|$308|(!TitleLogoColors_Green<<10)
	dw $2000|$309|(!TitleLogoColors_Red<<10)
	dw $2000|$30A|(!TitleLogoColors_Yellow<<10)

org DATA_title_screen_logo_tilemap+$C8						; row 3, columns 4 to 14
	dw $2000|$310|(!TitleLogoColors_Red<<10)
	dw $2000|$311|(!TitleLogoColors_Yellow<<10)
	dw $2000|$312|(!TitleLogoColors_Green<<10)
	dw $2000|$313|(!TitleLogoColors_Green<<10)
	dw $2000|$314|(!TitleLogoColors_Green<<10)
	dw $2000|$315|(!TitleLogoColors_Red<<10)
	dw $2000|$316|(!TitleLogoColors_Yellow<<10)
	dw $2000|$317|(!TitleLogoColors_Yellow<<10)
	dw $2000|$318|(!TitleLogoColors_Green<<10)
	dw $2000|$319|(!TitleLogoColors_Red<<10)
	dw $2000|$31A|(!TitleLogoColors_Yellow<<10)
