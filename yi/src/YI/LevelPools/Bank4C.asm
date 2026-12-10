;# LevelPools/Bank4C.asm -- a run of level files, back to back, in the cartridge's order.
;#
;# Included by %LEVEL_DATA_POOL(Bank4C) in Banks/Bank4C.asm. The room is the run as the
;# cartridge has it and the free bytes after it, which the stock build asserts at
;# %LEVEL_DATA_POOL_END(Bank4C); yi_tools/level_layout.py reads the files, their order and
;# the room from here. Labels and incbins only.

!LevelPool_Bank4C_Room = 8030

DATA_level_01_obj:
	incbin "LevelData/DATA_level_01_obj.bin"

DATA_level_3B_obj:
	incbin "LevelData/DATA_level_3B_obj.bin"

DATA_level_01_spr:
	incbin "LevelData/DATA_level_01_spr.bin"

DATA_level_3B_spr:
	incbin "LevelData/DATA_level_3B_spr.bin"

DATA_level_23_obj:
	incbin "LevelData/DATA_level_23_obj.bin"

DATA_level_5A_obj:
	incbin "LevelData/DATA_level_5A_obj.bin"

DATA_level_23_spr:
	incbin "LevelData/DATA_level_23_spr.bin"

DATA_level_5A_spr:
	incbin "LevelData/DATA_level_5A_spr.bin"

DATA_level_2A_obj:
	incbin "LevelData/DATA_level_2A_obj.bin"

DATA_level_61_obj:
	incbin "LevelData/DATA_level_61_obj.bin"

DATA_level_8D_obj:
	incbin "LevelData/DATA_level_8D_obj.bin"

DATA_level_B2_obj:
	incbin "LevelData/DATA_level_B2_obj.bin"

DATA_level_2A_spr:
	incbin "LevelData/DATA_level_2A_spr.bin"

DATA_level_61_spr:
	incbin "LevelData/DATA_level_61_spr.bin"

DATA_level_8D_spr:
	incbin "LevelData/DATA_level_8D_spr.bin"

DATA_level_B2_spr:
	incbin "LevelData/DATA_level_B2_spr.bin"
