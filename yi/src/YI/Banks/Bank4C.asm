;#############################################################################################################
;# Bank4C.asm -- SNES bank $4C (HiROM-mirrored, original cart bank $1C). Mixed bank:
;#   1. First ~54 KB of pre-compiled SuperFX (GSU) code, which ALSO contains the cart's
;#      Map16 page-table data at $4C:33F2-$4C:D619 (167 pages, ~41 KB; read when a cell is
;#      drawn -- see docs/yi/level-data-engine.md S3.4.5). Reachable
;#      from the 65816 at LoROM $18:B3F2 too (same byte, different mapping form).
;#      SMW Central's memory map calls these the "MAP16 page tables".
;#   2. DATA_4CD61A: per-tileset Map16-ID template-slot init table (77 records, $00-terminated,
;#      Tables/PerTilesetTemplateTable.asm). With Custom tiles on, the table is in bank $01's
;#      patch freespace and its bytes here are the custom region (docs/yi/custom-tiles.md).
;#      Consumed by the 65816 (NOT the GSU) at level-load time via CODE_init_per_tileset_template_slots
;#      (Bank10 CODE_init_per_tileset_template_slots), which is JSLed once from CODE_load_level_object_stream
;#      (Bank10 CODE_108B61) to populate the sparse WRAM template-slot region
;#      $00:19DA-$00:1DFC. See the "PER-TILESET MAP16-ID TEMPLATE SLOTS" header
;#      at the top of yi/src/YI/Banks/Bank13.asm for what the slots are used for at runtime.
;#      Each record is 35 bytes:
;#         db  count                                        ; 1B   how many consecutive WRAM slots this family fills
;#         dw  ram_slot_addr                                ; 2B   first slot of the family ($19DA..$1DFC)
;#         dw  anchor[0], anchor[1], ..., anchor[$F]        ; 32B  16 Map16 anchor IDs, indexed by BG1TYP
;#      The loader stores anchor[BG1TYP], anchor[BG1TYP]+1, anchor[BG1TYP]+2, ...
;#      `count` times into adjacent 16-bit WRAM slots, so an N-slot family
;#      occupies 2*N bytes starting at ram_slot_addr.
;#      NOTE: this is a DIFFERENT structure from the Map16 page tables (#1 above). SMW
;#      Central's "MAP16 page tables" entry over-includes these bytes plus part of Bank4D
;#      enemy data; see yi/src/YI/SuperFX/Banks/Bank4C.asm header for the full correction.
;#      See also: ys_unit.asm (RUTDATA), ys_bgsc.asm (RUTSET loader),
;#      ys_unit.h (per-family slot-address equates).
;#   3. A run of per-level object/sprite data blobs (DATA_4CExxxx, DATA_4CFxxxx). Most of
;#      these are referenced by the Ptrs: table in
;#      Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm.
;#   4. A V1.0/V1.1-gated tail: V1.1 hoists DATA_10F5xx..DATA_10FFxx level-data blobs up
;#      into this bank and packs garbage; V1.0 keeps DATA_4CF4D9..DATA_4CFE9A here and
;#      pads with $FF.
;#
;# Cross-references:
;#   yi/src/YI/Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm -- Ptrs: consumer for the DATA_4CE*, DATA_4CF* blobs.
;#   yi/src/YI/SuperFX/                                               -- GSU source that consumes the graphics descriptor table.
;#   Bank4D.asm header                                         -- HiROM/SuperFX bank scheme.
;#############################################################################################################
macro YIBank4CMacros(StartBank, EndBank)
%BANK_START(<StartBank>)
%EnableSuperFXHiROMMirroring(<StartBank>)

	%InsertNextPreCompiledCodeBlock($4C0000, YI_SuperFXCode, "SuperFX/SuperFXCode_YI.bin")	; ~54 KB of GSU code

;---- Per-tileset Map16-template-slot init table: 77 records, $00-terminated, read by
;---- CODE_init_per_tileset_template_slots (Bank10) at level load; the Bank13 header has what the slots are.
;---- With Custom tiles on, the custom region takes its bytes (Features/CustomTiles.asm), and the table is
;---- assembled in bank $01's patch freespace (%YI_InsertFeatureCode()).
DATA_4CD61A:
if !Define_YI_Feature_CustomTiles == !TRUE
	if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
		error "Custom tiles builds USA V1.0 only."
	endif
	incsrc "Features/CustomTiles.asm"
	%CUSTOM_TILES_REGION()
else
	incsrc "Tables/PerTilesetTemplateTable.asm"
endif

;---- Level-data blobs. V1.1 hoists level data from bank $10 into this bank, after the eight both versions have. ----
if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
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

DATA_level_30_obj:							; V1.1 only: relocated from low-bank in V1.0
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

	%InsertGarbageData($4CFEE7, incbin, DATA_4CFEE7_YI_U2.bin)	; V1.1 padding tail
else
	%LEVEL_DATA_POOL(Bank4C)
	%FREE_BYTES($4CFEB7, 329, $FF)				; V1.0: 329-byte $FF tail
	%LEVEL_DATA_POOL_END(Bank4C)
endif
%BANK_END(<EndBank>)
endmacro
