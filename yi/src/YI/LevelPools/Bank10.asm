;# LevelPools/Bank10.asm -- a run of level files, back to back, in the cartridge's order.
;#
;# Included by %LEVEL_DATA_POOL(Bank10) in Banks/Bank10.asm. The room counts from the title
;# screen's block before the run (DATA_10EE9A: its list pointers and object and slot lists) to
;# the end of the free bytes after the run, which the stock build asserts at
;# %LEVEL_DATA_POOL_END(Bank10); yi_tools/level_layout.py reads the files, their order and the
;# room from here, and takes the title block's size off the room. Labels and incbins only.

!LevelPool_Bank10_Room = 4454

DATA_level_04_obj:
	incbin "LevelData/DATA_level_04_obj.bin"

DATA_level_04_spr:
	incbin "LevelData/DATA_level_04_spr.bin"

DATA_level_30_obj:
	incbin "LevelData/DATA_level_30_obj.bin"

DATA_level_67_obj:
	incbin "LevelData/DATA_level_67_obj.bin"

DATA_level_93_obj:
	incbin "LevelData/DATA_level_93_obj.bin"

DATA_level_B6_obj:
	incbin "LevelData/DATA_level_B6_obj.bin"

DATA_level_C5_obj:
	incbin "LevelData/DATA_level_C5_obj.bin"

DATA_level_CC_obj:
	incbin "LevelData/DATA_level_CC_obj.bin"

DATA_level_30_spr:
	incbin "LevelData/DATA_level_30_spr.bin"

DATA_level_67_spr:
	incbin "LevelData/DATA_level_67_spr.bin"

DATA_level_93_spr:
	incbin "LevelData/DATA_level_93_spr.bin"

DATA_level_B6_spr:
	incbin "LevelData/DATA_level_B6_spr.bin"

DATA_level_C5_spr:
	incbin "LevelData/DATA_level_C5_spr.bin"

DATA_level_CC_spr:
	incbin "LevelData/DATA_level_CC_spr.bin"
