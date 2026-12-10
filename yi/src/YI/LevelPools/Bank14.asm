;# LevelPools/Bank14.asm -- a run of level files, back to back, in the cartridge's order.
;#
;# Included by %LEVEL_DATA_POOL(Bank14) in Banks/Bank14.asm. The room is the run as the
;# cartridge has it and the free bytes after it, which the stock build asserts at
;# %LEVEL_DATA_POOL_END(Bank14); yi_tools/level_layout.py reads the files, their order and
;# the room from here. Labels and incbins only.

!LevelPool_Bank14_Room = 32768

DATA_level_03_obj:
	incbin "LevelData/DATA_level_03_obj.bin"

DATA_level_3D_obj:
	incbin "LevelData/DATA_level_3D_obj.bin"

DATA_level_6E_obj:
	incbin "LevelData/DATA_level_6E_obj.bin"

DATA_level_99_obj:
	incbin "LevelData/DATA_level_99_obj.bin"

DATA_level_03_spr:
	incbin "LevelData/DATA_level_03_spr.bin"

DATA_level_3D_spr:
	incbin "LevelData/DATA_level_3D_spr.bin"

DATA_level_6E_spr:
	incbin "LevelData/DATA_level_6E_spr.bin"

DATA_level_99_spr:
	incbin "LevelData/DATA_level_99_spr.bin"

DATA_level_0A_obj:
	incbin "LevelData/DATA_level_0A_obj.bin"

DATA_level_42_obj:
	incbin "LevelData/DATA_level_42_obj.bin"

DATA_level_72_obj:
	incbin "LevelData/DATA_level_72_obj.bin"

DATA_level_0A_spr:
	incbin "LevelData/DATA_level_0A_spr.bin"

DATA_level_42_spr:
	incbin "LevelData/DATA_level_42_spr.bin"

DATA_level_72_spr:
	incbin "LevelData/DATA_level_72_spr.bin"

DATA_level_0F_obj:
	incbin "LevelData/DATA_level_0F_obj.bin"

DATA_level_47_obj:
	incbin "LevelData/DATA_level_47_obj.bin"

DATA_level_77_obj:
	incbin "LevelData/DATA_level_77_obj.bin"

DATA_level_A0_obj:
	incbin "LevelData/DATA_level_A0_obj.bin"

DATA_level_0F_spr:
	incbin "LevelData/DATA_level_0F_spr.bin"

DATA_level_47_spr:
	incbin "LevelData/DATA_level_47_spr.bin"

DATA_level_77_spr:
	incbin "LevelData/DATA_level_77_spr.bin"

DATA_level_A0_spr:
	incbin "LevelData/DATA_level_A0_spr.bin"

DATA_level_12_obj:
	incbin "LevelData/DATA_level_12_obj.bin"

DATA_level_4A_obj:
	incbin "LevelData/DATA_level_4A_obj.bin"

DATA_level_79_obj:
	incbin "LevelData/DATA_level_79_obj.bin"

DATA_level_A2_obj:
	incbin "LevelData/DATA_level_A2_obj.bin"

DATA_level_12_spr:
	incbin "LevelData/DATA_level_12_spr.bin"

DATA_level_4A_spr:
	incbin "LevelData/DATA_level_4A_spr.bin"

DATA_level_79_spr:
	incbin "LevelData/DATA_level_79_spr.bin"

DATA_level_A2_spr:
	incbin "LevelData/DATA_level_A2_spr.bin"

DATA_level_13_obj:
	incbin "LevelData/DATA_level_13_obj.bin"

DATA_level_4B_obj:
	incbin "LevelData/DATA_level_4B_obj.bin"

DATA_level_13_spr:
	incbin "LevelData/DATA_level_13_spr.bin"

DATA_level_4B_spr:
	incbin "LevelData/DATA_level_4B_spr.bin"

DATA_level_14_obj:
	incbin "LevelData/DATA_level_14_obj.bin"

DATA_level_4C_obj:
	incbin "LevelData/DATA_level_4C_obj.bin"

DATA_level_7A_obj:
	incbin "LevelData/DATA_level_7A_obj.bin"

DATA_level_14_spr:
	incbin "LevelData/DATA_level_14_spr.bin"

DATA_level_4C_spr:
	incbin "LevelData/DATA_level_4C_spr.bin"

DATA_level_7A_spr:
	incbin "LevelData/DATA_level_7A_spr.bin"

DATA_level_19_obj:
	incbin "LevelData/DATA_level_19_obj.bin"

DATA_level_51_obj:
	incbin "LevelData/DATA_level_51_obj.bin"

DATA_level_7F_obj:
	incbin "LevelData/DATA_level_7F_obj.bin"

DATA_level_A7_obj:
	incbin "LevelData/DATA_level_A7_obj.bin"

DATA_level_51_spr:
	incbin "LevelData/DATA_level_51_spr.bin"
DATA_14C6C6:							; no bytes of its own: the stock pointer table's row $19 (3-8 "Naval
								; Piranha's Castle") names DATA_14C6C6-$02, the $FFFF that ends
								; DATA_level_51_spr, as an empty sprite list. With Expandable levels on, row
								; $19 names DATA_level_19_spr.

DATA_level_7F_spr:
	incbin "LevelData/DATA_level_7F_spr.bin"

DATA_level_A7_spr:
	incbin "LevelData/DATA_level_A7_spr.bin"

DATA_level_1B_obj:
	incbin "LevelData/DATA_level_1B_obj.bin"

DATA_level_52_obj:
	incbin "LevelData/DATA_level_52_obj.bin"

DATA_level_80_obj:
	incbin "LevelData/DATA_level_80_obj.bin"

DATA_level_A8_obj:
	incbin "LevelData/DATA_level_A8_obj.bin"

DATA_level_1B_spr:
	incbin "LevelData/DATA_level_1B_spr.bin"

DATA_level_52_spr:
	incbin "LevelData/DATA_level_52_spr.bin"

DATA_level_80_spr:
	incbin "LevelData/DATA_level_80_spr.bin"

DATA_level_A8_spr:
	incbin "LevelData/DATA_level_A8_spr.bin"

DATA_level_1C_obj:
	incbin "LevelData/DATA_level_1C_obj.bin"

DATA_level_53_obj:
	incbin "LevelData/DATA_level_53_obj.bin"

DATA_level_81_obj:
	incbin "LevelData/DATA_level_81_obj.bin"

DATA_level_A9_obj:
	incbin "LevelData/DATA_level_A9_obj.bin"

DATA_level_1C_spr:
	incbin "LevelData/DATA_level_1C_spr.bin"

DATA_level_53_spr:
	incbin "LevelData/DATA_level_53_spr.bin"

DATA_level_81_spr:
	incbin "LevelData/DATA_level_81_spr.bin"

DATA_level_A9_spr:
	incbin "LevelData/DATA_level_A9_spr.bin"

DATA_level_1F_obj:
	incbin "LevelData/DATA_level_1F_obj.bin"

DATA_level_56_obj:
	incbin "LevelData/DATA_level_56_obj.bin"

DATA_level_83_obj:
	incbin "LevelData/DATA_level_83_obj.bin"

DATA_level_1F_spr:
	incbin "LevelData/DATA_level_1F_spr.bin"

DATA_level_56_spr:
	incbin "LevelData/DATA_level_56_spr.bin"

DATA_level_83_spr:
	incbin "LevelData/DATA_level_83_spr.bin"

DATA_level_25_obj:
	incbin "LevelData/DATA_level_25_obj.bin"

DATA_level_5C_obj:
	incbin "LevelData/DATA_level_5C_obj.bin"

DATA_level_88_obj:
	incbin "LevelData/DATA_level_88_obj.bin"

DATA_level_AE_obj:
	incbin "LevelData/DATA_level_AE_obj.bin"

DATA_level_25_spr:
	incbin "LevelData/DATA_level_25_spr.bin"

DATA_level_5C_spr:
	incbin "LevelData/DATA_level_5C_spr.bin"

DATA_level_88_spr:
	incbin "LevelData/DATA_level_88_spr.bin"

DATA_level_AE_spr:
	incbin "LevelData/DATA_level_AE_spr.bin"

DATA_level_33_obj:
	incbin "LevelData/DATA_level_33_obj.bin"

DATA_level_6A_obj:
	incbin "LevelData/DATA_level_6A_obj.bin"

DATA_level_96_obj:
	incbin "LevelData/DATA_level_96_obj.bin"

DATA_level_B7_obj:
	incbin "LevelData/DATA_level_B7_obj.bin"

DATA_level_33_spr:
	incbin "LevelData/DATA_level_33_spr.bin"

DATA_level_6A_spr:
	incbin "LevelData/DATA_level_6A_spr.bin"

DATA_level_96_spr:
	incbin "LevelData/DATA_level_96_spr.bin"

DATA_level_B7_spr:
	incbin "LevelData/DATA_level_B7_spr.bin"

DATA_level_36_obj:
	incbin "LevelData/DATA_level_36_obj.bin"

DATA_level_37_obj:
	incbin "LevelData/DATA_level_37_obj.bin"

DATA_level_36_spr:
	incbin "LevelData/DATA_level_36_spr.bin"

DATA_level_37_spr:
	incbin "LevelData/DATA_level_37_spr.bin"
