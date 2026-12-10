;# LevelPools/Bank11.asm -- a run of level files, back to back, in the cartridge's order.
;#
;# Included by %LEVEL_DATA_POOL(Bank11) in Banks/Bank11.asm. The room is the run as the
;# cartridge has it and the free bytes after it, which the stock build asserts at
;# %LEVEL_DATA_POOL_END(Bank11); yi_tools/level_layout.py reads the files, their order and
;# the room from here. Labels and incbins only.

!LevelPool_Bank11_Room = 13803

DATA_level_05_obj:
	incbin "LevelData/DATA_level_05_obj.bin"

DATA_level_3E_obj:
	incbin "LevelData/DATA_level_3E_obj.bin"

DATA_level_6F_obj:
	incbin "LevelData/DATA_level_6F_obj.bin"

DATA_level_9A_obj:
	incbin "LevelData/DATA_level_9A_obj.bin"

DATA_level_05_spr:
	incbin "LevelData/DATA_level_05_spr.bin"

DATA_level_3E_spr:
	incbin "LevelData/DATA_level_3E_spr.bin"

DATA_level_6F_spr:
	incbin "LevelData/DATA_level_6F_spr.bin"

DATA_level_9A_spr:
	incbin "LevelData/DATA_level_9A_spr.bin"

DATA_level_15_obj:
	incbin "LevelData/DATA_level_15_obj.bin"

DATA_level_4D_obj:
	incbin "LevelData/DATA_level_4D_obj.bin"

DATA_level_7B_obj:
	incbin "LevelData/DATA_level_7B_obj.bin"

DATA_level_A3_obj:
	incbin "LevelData/DATA_level_A3_obj.bin"

DATA_11DC0F:							; the object stream of levels $BF and $D0, which the stock pointer table
								; shares. With Expandable levels on, DATA_level_BF_obj takes its place
								; and DATA_level_D0_obj, a copy, joins this run (yi_tools/level_layout.py).
	incbin "LevelData/DATA_11DC0F.bin"

DATA_level_C9_obj:
	incbin "LevelData/DATA_level_C9_obj.bin"

DATA_level_D5_obj:
	incbin "LevelData/DATA_level_D5_obj.bin"

DATA_level_D7_obj:
	incbin "LevelData/DATA_level_D7_obj.bin"

DATA_level_15_spr:
	incbin "LevelData/DATA_level_15_spr.bin"

DATA_level_4D_spr:
	incbin "LevelData/DATA_level_4D_spr.bin"

DATA_level_7B_spr:
	incbin "LevelData/DATA_level_7B_spr.bin"

DATA_level_A3_spr:
	incbin "LevelData/DATA_level_A3_spr.bin"

DATA_level_BF_spr:
	incbin "LevelData/DATA_level_BF_spr.bin"

DATA_level_C9_spr:
	incbin "LevelData/DATA_level_C9_spr.bin"

DATA_level_D0_spr:
	incbin "LevelData/DATA_level_D0_spr.bin"

DATA_level_D5_spr:
	incbin "LevelData/DATA_level_D5_spr.bin"

DATA_level_D7_spr:
	incbin "LevelData/DATA_level_D7_spr.bin"

DATA_level_21_obj:
	incbin "LevelData/DATA_level_21_obj.bin"

DATA_level_58_obj:
	incbin "LevelData/DATA_level_58_obj.bin"

DATA_level_85_obj:
	incbin "LevelData/DATA_level_85_obj.bin"

DATA_level_21_spr:
	incbin "LevelData/DATA_level_21_spr.bin"

DATA_level_58_spr:
	incbin "LevelData/DATA_level_58_spr.bin"

DATA_level_85_spr:
	incbin "LevelData/DATA_level_85_spr.bin"

DATA_level_2D_obj:
	incbin "LevelData/DATA_level_2D_obj.bin"

DATA_level_64_obj:
	incbin "LevelData/DATA_level_64_obj.bin"

DATA_level_90_obj:
	incbin "LevelData/DATA_level_90_obj.bin"

DATA_level_B5_obj:
	incbin "LevelData/DATA_level_B5_obj.bin"

DATA_level_2D_spr:
	incbin "LevelData/DATA_level_2D_spr.bin"

DATA_level_64_spr:
	incbin "LevelData/DATA_level_64_spr.bin"

DATA_level_90_spr:
	incbin "LevelData/DATA_level_90_spr.bin"

DATA_level_B5_spr:
	incbin "LevelData/DATA_level_B5_spr.bin"

DATA_level_35_obj:
	incbin "LevelData/DATA_level_35_obj.bin"

DATA_level_6C_obj:
	incbin "LevelData/DATA_level_6C_obj.bin"

DATA_level_98_obj:
	incbin "LevelData/DATA_level_98_obj.bin"

DATA_level_B9_obj:
	incbin "LevelData/DATA_level_B9_obj.bin"

DATA_level_35_spr:
	incbin "LevelData/DATA_level_35_spr.bin"

DATA_level_6C_spr:
	incbin "LevelData/DATA_level_6C_spr.bin"

DATA_level_98_spr:
	incbin "LevelData/DATA_level_98_spr.bin"

DATA_level_B9_spr:
	incbin "LevelData/DATA_level_B9_spr.bin"
