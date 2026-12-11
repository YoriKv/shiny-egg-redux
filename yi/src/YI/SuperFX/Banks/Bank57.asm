; yi/src/YI/SuperFX/Banks/Bank57.asm -- SuperFX GFX-only bank $57: one chunky bitmap, $3C00 bytes.
; Pure data. The French and German file-select and world-map icons (MONDE/WELT, CARTE/KARTE,
; KOPIEREN, ENDE and the rest), the counterparts of DATA_530000/DATA_538000's English ones.
; Nothing in this version reads it: no pointer, FXDATA_ literal or ROMB #$57 reaches it, and the
; title screen and the world maps plot their icons from bank $53.
; With !Define_YI_Feature_RemoveUnusedAssets the build shadows the file with one of no bytes
; (yi_tools/unused_assets.py), so this bank is empty and the main pass's block for it places nothing.

%SuperFXBankStart(!FXBank57)

DATA_570000:
DATA_gfx_bank57:                         ; SuperFX bitmap; nothing reads it (header)
	incbin "Graphics/SuperFX/DATA_570000.bin"

%SuperFXBankEnd(!FXBank57)
