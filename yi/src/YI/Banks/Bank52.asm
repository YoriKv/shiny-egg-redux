;#############################################################################################################
;# Bank52.asm -- SNES bank $52 (HiROM-mirrored full 64 KB SuperFX bank, original cart bank $22).
;#
;# Full 64 KB of UNCOMPRESSED graphics; no 65816 code or data, and despite the emit mechanism
;# below, no GSU code either. %InsertNextPreCompiledCodeBlock just streams the next chunk of
;# SuperFXCode_YI.bin -- that .bin is a straight dump of everything the extractor pulls out in
;# one contiguous run, so "next chunk of the blob" does NOT imply "code". Banks $52-$56 hold
;# uncompressed graphics: planar 4bpp tiles in this bank, at $53:C000 and from $56:8000, and
;# SuperFX chunky bitmaps in the rest. The game addresses them by literal pointers.
;# DATA_noncompressed_gfx_ptrs lists 21 start addresses across them, three of which
;# ($52:0000/$52:8000/$52:C000) fall in this bank; nothing in the game reads that table.
;#
;# Cross-references:
;#   DATA_noncompressed_gfx_ptrs -- the 21 addresses, a directory left for external tools.
;#   Bank4D.asm header -- HiROM/SuperFX bank scheme (and a bank that really is GSU code).
;#############################################################################################################
macro YIBank52Macros(StartBank, EndBank)
%BANK_START(<StartBank>)
%EnableSuperFXHiROMMirroring(<StartBank>)
	%InsertNextPreCompiledCodeBlock($520000, YI_SuperFXCode, "SuperFX/SuperFXCode_YI.bin")	; full bank of raw graphics
%BANK_END(<EndBank>)
endmacro
