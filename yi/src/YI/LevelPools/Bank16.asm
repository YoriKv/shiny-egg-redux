;# LevelPools/Bank16.asm -- a run of level files, back to back, in the cartridge's order.
;#
;# Included by %LEVEL_DATA_POOL(Bank16) in Banks/Bank16.asm. The room is the run as the
;# cartridge has it and the free bytes after it, which the stock build asserts at
;# %LEVEL_DATA_POOL_END(Bank16); yi_tools/level_layout.py reads the files, their order and
;# the room from here. Labels and incbins only.

!LevelPool_Bank16_Room = 32768

DATA_level_38_obj:
	incbin "LevelData/DATA_level_38_obj.bin"

DATA_level_39_obj:
	incbin "LevelData/DATA_level_39_obj.bin"

DATA_level_00_obj:
	incbin "LevelData/DATA_level_00_obj.bin"

DATA_level_3A_obj:
	incbin "LevelData/DATA_level_3A_obj.bin"

DATA_level_38_spr:
	incbin "LevelData/DATA_level_38_spr.bin"

DATA_level_39_spr:
	incbin "LevelData/DATA_level_39_spr.bin"

DATA_level_00_spr:
	incbin "LevelData/DATA_level_00_spr.bin"

DATA_level_3A_spr:
	incbin "LevelData/DATA_level_3A_spr.bin"

DATA_level_02_obj:
	incbin "LevelData/DATA_level_02_obj.bin"

DATA_level_3C_obj:
	incbin "LevelData/DATA_level_3C_obj.bin"

DATA_level_6D_obj:
	incbin "LevelData/DATA_level_6D_obj.bin"

DATA_level_02_spr:
	incbin "LevelData/DATA_level_02_spr.bin"

DATA_level_3C_spr:
	incbin "LevelData/DATA_level_3C_spr.bin"

DATA_level_6D_spr:
	incbin "LevelData/DATA_level_6D_spr.bin"

DATA_level_08_obj:
	incbin "LevelData/DATA_level_08_obj.bin"

DATA_level_08_spr:
	incbin "LevelData/DATA_level_08_spr.bin"

DATA_level_17_obj:
	incbin "LevelData/DATA_level_17_obj.bin"

DATA_level_4F_obj:
	incbin "LevelData/DATA_level_4F_obj.bin"

DATA_169D23:							; level $7D's object stream as the cartridge has it: it ends at the object
								; list's $FF with no exit list, so CODE_108BAF reads the next file's first
								; byte as the first exit's screen, and DATA_level_A5_obj's ($F4) has bit 7
								; set: no exits. With Expandable levels on, DATA_level_7D_obj takes its place:
								; this stream and an $FF of its own (yi_tools/level_layout.py).
	incbin "LevelData/DATA_169D23.bin"

DATA_level_A5_obj:
	incbin "LevelData/DATA_level_A5_obj.bin"

DATA_level_17_spr:
	incbin "LevelData/DATA_level_17_spr.bin"

DATA_level_4F_spr:
	incbin "LevelData/DATA_level_4F_spr.bin"

DATA_level_7D_spr:
	incbin "LevelData/DATA_level_7D_spr.bin"

DATA_level_A5_spr:
	incbin "LevelData/DATA_level_A5_spr.bin"

DATA_level_18_obj:
	incbin "LevelData/DATA_level_18_obj.bin"

DATA_level_50_obj:
	incbin "LevelData/DATA_level_50_obj.bin"

DATA_level_7E_obj:
	incbin "LevelData/DATA_level_7E_obj.bin"

DATA_level_A6_obj:
	incbin "LevelData/DATA_level_A6_obj.bin"

DATA_level_C0_obj:
	incbin "LevelData/DATA_level_C0_obj.bin"

DATA_level_18_spr:
	incbin "LevelData/DATA_level_18_spr.bin"

DATA_level_50_spr:
	incbin "LevelData/DATA_level_50_spr.bin"

DATA_level_7E_spr:
	incbin "LevelData/DATA_level_7E_spr.bin"

DATA_level_A6_spr:
	incbin "LevelData/DATA_level_A6_spr.bin"

DATA_level_C0_spr:
	incbin "LevelData/DATA_level_C0_spr.bin"

DATA_level_20_obj:
	incbin "LevelData/DATA_level_20_obj.bin"

DATA_level_57_obj:
	incbin "LevelData/DATA_level_57_obj.bin"

DATA_level_84_obj:
	incbin "LevelData/DATA_level_84_obj.bin"

DATA_level_AB_obj:
	incbin "LevelData/DATA_level_AB_obj.bin"

DATA_level_20_spr:
	incbin "LevelData/DATA_level_20_spr.bin"

DATA_level_57_spr:
	incbin "LevelData/DATA_level_57_spr.bin"

DATA_level_84_spr:
	incbin "LevelData/DATA_level_84_spr.bin"

DATA_level_AB_spr:
	incbin "LevelData/DATA_level_AB_spr.bin"

DATA_level_22_obj:
	incbin "LevelData/DATA_level_22_obj.bin"

DATA_level_59_obj:
	incbin "LevelData/DATA_level_59_obj.bin"

DATA_level_86_obj:
	incbin "LevelData/DATA_level_86_obj.bin"

DATA_level_AC_obj:
	incbin "LevelData/DATA_level_AC_obj.bin"

DATA_level_22_spr:
	incbin "LevelData/DATA_level_22_spr.bin"

DATA_level_59_spr:
	incbin "LevelData/DATA_level_59_spr.bin"

DATA_level_86_spr:
	incbin "LevelData/DATA_level_86_spr.bin"

DATA_level_AC_spr:
	incbin "LevelData/DATA_level_AC_spr.bin"

DATA_level_27_obj:
	incbin "LevelData/DATA_level_27_obj.bin"

DATA_level_5E_obj:
	incbin "LevelData/DATA_level_5E_obj.bin"

DATA_level_8A_obj:
	incbin "LevelData/DATA_level_8A_obj.bin"

DATA_level_B0_obj:
	incbin "LevelData/DATA_level_B0_obj.bin"

DATA_level_27_spr:
	incbin "LevelData/DATA_level_27_spr.bin"

DATA_level_5E_spr:
	incbin "LevelData/DATA_level_5E_spr.bin"

DATA_level_8A_spr:
	incbin "LevelData/DATA_level_8A_spr.bin"

DATA_level_B0_spr:
	incbin "LevelData/DATA_level_B0_spr.bin"

DATA_level_28_obj:
	incbin "LevelData/DATA_level_28_obj.bin"

DATA_level_5F_obj:
	incbin "LevelData/DATA_level_5F_obj.bin"

DATA_level_8B_obj:
	incbin "LevelData/DATA_level_8B_obj.bin"

DATA_level_B1_obj:
	incbin "LevelData/DATA_level_B1_obj.bin"

DATA_level_28_spr:
	incbin "LevelData/DATA_level_28_spr.bin"

DATA_level_5F_spr:
	incbin "LevelData/DATA_level_5F_spr.bin"

DATA_level_8B_spr:
	incbin "LevelData/DATA_level_8B_spr.bin"

DATA_level_B1_spr:
	incbin "LevelData/DATA_level_B1_spr.bin"

DATA_level_2B_obj:
	incbin "LevelData/DATA_level_2B_obj.bin"

DATA_level_62_obj:
	incbin "LevelData/DATA_level_62_obj.bin"

DATA_level_8E_obj:
	incbin "LevelData/DATA_level_8E_obj.bin"

DATA_level_B3_obj:
	incbin "LevelData/DATA_level_B3_obj.bin"

DATA_level_C4_obj:
	incbin "LevelData/DATA_level_C4_obj.bin"

DATA_level_CB_obj:
	incbin "LevelData/DATA_level_CB_obj.bin"

DATA_level_D2_obj:
	incbin "LevelData/DATA_level_D2_obj.bin"

DATA_level_2B_spr:
	incbin "LevelData/DATA_level_2B_spr.bin"

DATA_level_62_spr:
	incbin "LevelData/DATA_level_62_spr.bin"

DATA_level_8E_spr:
	incbin "LevelData/DATA_level_8E_spr.bin"

DATA_level_B3_spr:
	incbin "LevelData/DATA_level_B3_spr.bin"

DATA_level_C4_spr:
	incbin "LevelData/DATA_level_C4_spr.bin"
DATA_16F097:							; no bytes of its own: the stock pointer table's row $CB names
								; DATA_16F097-$02, the $FFFF that ends DATA_level_C4_spr, as an empty
								; sprite list. With Expandable levels on, row $CB names DATA_level_CB_spr.

DATA_level_D2_spr:
	incbin "LevelData/DATA_level_D2_spr.bin"

DATA_level_31_obj:
	incbin "LevelData/DATA_level_31_obj.bin"

DATA_level_68_obj:
	incbin "LevelData/DATA_level_68_obj.bin"

DATA_level_94_obj:
	incbin "LevelData/DATA_level_94_obj.bin"

DATA_level_31_spr:
	incbin "LevelData/DATA_level_31_spr.bin"

DATA_level_68_spr:
	incbin "LevelData/DATA_level_68_spr.bin"

DATA_level_94_spr:
	incbin "LevelData/DATA_level_94_spr.bin"
