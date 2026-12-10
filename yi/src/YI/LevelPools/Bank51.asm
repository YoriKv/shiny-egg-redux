;# LevelPools/Bank51.asm -- a run of level files, back to back, in the cartridge's order.
;#
;# Included by %LEVEL_DATA_POOL(Bank51) in Banks/Bank51.asm. The room is the run as the
;# cartridge has it and the free bytes after it, which the stock build asserts at
;# %LEVEL_DATA_POOL_END(Bank51); yi_tools/level_layout.py reads the files, their order and
;# the room from here. Labels and incbins only.

!LevelPool_Bank51_Room = 4315

DATA_level_32_obj:
	incbin "LevelData/DATA_level_32_obj.bin"

DATA_level_69_obj:
	incbin "LevelData/DATA_level_69_obj.bin"

DATA_level_95_obj:
	incbin "LevelData/DATA_level_95_obj.bin"

DATA_level_32_spr:
	incbin "LevelData/DATA_level_32_spr.bin"

DATA_level_69_spr:
	incbin "LevelData/DATA_level_69_spr.bin"

DATA_level_95_spr:
	incbin "LevelData/DATA_level_95_spr.bin"
