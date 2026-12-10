; @name Unlock All Worlds and Levels
; @description Every save file, when loaded, is filled out with every item and every level unlocked, so any
; @description world and level can be walked to on the map. A new file still plays the prologue first.
; @author Shiny Egg
; @category Cheats
;
; The file-load path keeps the game's unused debug fill, which grants the pause-menu items, sets every
; level-cleared flag and writes every world's level tiles. The retail build jumps over it at CODE_179897;
; this jumps into it, at ADDR_1798B4, for every file and with no button held.

org CODE_179897
	JMP.w ADDR_1798B4
