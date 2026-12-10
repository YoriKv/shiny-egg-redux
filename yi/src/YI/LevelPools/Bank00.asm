;# LevelPools/Bank00.asm -- a run of level files, back to back, in the cartridge's order.
;#
;# Included by %LEVEL_DATA_POOL(Bank00) in Banks/Bank00.asm. The room is the run as the
;# cartridge has it and the free bytes after it, which the stock build asserts at
;# %LEVEL_DATA_POOL_END(Bank00); yi_tools/level_layout.py reads the files, their order and
;# the room from here. Labels and incbins only.

!LevelPool_Bank00_Room = 5068

DATA_level_10_obj:
	incbin "LevelData/DATA_level_10_obj.bin"

DATA_level_48_obj:
	incbin "LevelData/DATA_level_48_obj.bin"

DATA_level_78_obj:
	incbin "LevelData/DATA_level_78_obj.bin"

DATA_level_A1_obj:
	incbin "LevelData/DATA_level_A1_obj.bin"

DATA_level_BE_obj:
	incbin "LevelData/DATA_level_BE_obj.bin"

DATA_level_C8_obj:
	incbin "LevelData/DATA_level_C8_obj.bin"

DATA_level_CF_obj:
	incbin "LevelData/DATA_level_CF_obj.bin"

DATA_level_D4_obj:
	incbin "LevelData/DATA_level_D4_obj.bin"

DATA_level_10_spr:
	incbin "LevelData/DATA_level_10_spr.bin"

DATA_level_48_spr:
	incbin "LevelData/DATA_level_48_spr.bin"

DATA_level_78_spr:
	incbin "LevelData/DATA_level_78_spr.bin"

DATA_level_A1_spr:
	incbin "LevelData/DATA_level_A1_spr.bin"

DATA_level_BE_spr:
	incbin "LevelData/DATA_level_BE_spr.bin"

DATA_level_C8_spr:
	incbin "LevelData/DATA_level_C8_spr.bin"

DATA_level_CF_spr:
	incbin "LevelData/DATA_level_CF_spr.bin"

DATA_level_D4_spr:
	incbin "LevelData/DATA_level_D4_spr.bin"
