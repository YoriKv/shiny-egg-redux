;#############################################################################################################
;# Bank56.asm -- SNES bank $56 (HiROM-mirrored full 64 KB SuperFX bank, original cart bank $26).
;#
;# Contents at a glance: uncompressed graphics end to end -- no GSU code in this bank.
;#   $560000-$567FFF -- two raw graphics files ($56:0000 24 KB + $56:6000 8 KB). Emitted via
;#                      %InsertNextPreCompiledCodeBlock, but that macro only streams the next
;#                      chunk of SuperFXCode_YI.bin, which is a contiguous dump rather than a
;#                      code-only blob -- see the Bank52.asm header.
;#   $568000-$56E7FF -- DATA_568000, Graphics/GFX_568000.bin: uncompressed 2bpp BG3 characters
;#                      (the CODE_tile_animation_* pages, then the pause and score screens' text
;#                      from +$5000).
;#   $56E800-$56FFFF -- DATA_56E800, Graphics/GFX_56E800.bin: uncompressed 4bpp characters (the
;#                      pause screen's sprites, CODE_pause_upload_sprite_gfx; from +$0400 BG1
;#                      tileset $0A's animated pages, CODE_tile_animation_07; zeros from +$1400).
;#                      DATA_noncompressed_gfx_ptrs tiles the two as nine files, $56:8000
;#                      through $56:FC00; the last runs to the LZ2 region at $57:3C00.
;#
;# Cross-references:
;#   DATA_noncompressed_gfx_ptrs                                 -- the raw graphics file directory.
;#   Bank4D.asm header                                -- HiROM/SuperFX bank scheme.
;#   yi/assets/Graphics/GFX_568000.bin, GFX_56E800.bin -- the included graphics.
;#   yoshisisland-disassembly/disassembly/bank26.asm -- Raidenthequick's view of the same bank.
;#############################################################################################################
macro YIBank56Macros(StartBank, EndBank)
%BANK_START(<StartBank>)
%EnableSuperFXHiROMMirroring(<StartBank>)
	%InsertNextPreCompiledCodeBlock($560000, YI_SuperFXCode, "SuperFX/SuperFXCode_YI.bin")	; first 32 KB: raw graphics

DATA_568000:							; 2bpp BG3 characters ($568000-$56E7FF)
	incbin "Graphics/GFX_568000.bin"
DATA_56E800:							; 4bpp sprite and BG1 characters ($56E800-$56FFFF)
	incbin "Graphics/GFX_56E800.bin"

%BANK_END(<EndBank>)
endmacro
