;# LevelPools/Bank15_B.asm -- a run of level files, back to back, in the cartridge's order.
;#
;# Included by %LEVEL_DATA_POOL(Bank15_B) in Banks/Bank15.asm. The room is the run as the
;# cartridge has it and the free bytes after it, which the stock build asserts at
;# %LEVEL_DATA_POOL_END(Bank15_B); yi_tools/level_layout.py reads the files, their order and
;# the room from here. Labels and incbins only.

!LevelPool_Bank15_B_Room = 697

DATA_level_34_spr:
	incbin "LevelData/DATA_level_34_spr.bin"

DATA_level_6B_spr:
	incbin "LevelData/DATA_level_6B_spr.bin"

DATA_level_97_spr:
	incbin "LevelData/DATA_level_97_spr.bin"

DATA_level_B8_spr:
	incbin "LevelData/DATA_level_B8_spr.bin"

DATA_level_C6_spr:
	incbin "LevelData/DATA_level_C6_spr.bin"

DATA_level_D8_spr:
	incbin "LevelData/DATA_level_D8_spr.bin"

DATA_level_D9_spr:
	incbin "LevelData/DATA_level_D9_spr.bin"

DATA_level_CD_spr:
	incbin "LevelData/DATA_level_CD_spr.bin"

DATA_level_D3_spr:
	incbin "LevelData/DATA_level_D3_spr.bin"

DATA_level_D6_spr:
	incbin "LevelData/DATA_level_D6_spr.bin"

DATA_level_DC_spr:
	incbin "LevelData/DATA_level_DC_spr.bin"

DATA_level_DD_spr:
	incbin "LevelData/DATA_level_DD_spr.bin"
