; @name Red Coins
; @description Red coins always look red. In the original game they pass for yellow coins until
; @description hidden items are revealed.
; @author Trisma
; @category Cosmetic
;
; From Trisma's No Crying, Improved SFX and Red Coins.
; https://www.romhacking.net/hacks/3945/
;
; A red coin's init, CODE_0CEA10, takes its OAM palette from DATA_0CE9FE (the palette << 1) by two
; switches: hidden items revealed (!EXRAM_YI_Level_ShowHiddenItemsFlag) and the level's sprite palette 2
; (!RAM_YI_Level_LevelHeaderSpritePaletteLo), which gives palette 2, 1, 7 or 6. In a sprite palette 2
; level a floating coin's init, CODE_0CE96B, moves it to palette 7 too. This skips both sprite-palette moves
; and gives an unrevealed red coin the revealed one's palette.

!RedCoins_Palette = $01							; a red coin's OAM palette, 0-7

org CODE_0CE96B+$06							; a floating coin keeps its palette
	BRA.b CODE_0CE97C

org DATA_0CE9FE								; a red coin's palette, hidden items not revealed
	db !RedCoins_Palette<<1

org CODE_0CEA10+$0B							; a red coin ignores the sprite palette
	BRA.b CODE_0CEA1F
