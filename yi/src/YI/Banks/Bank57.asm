;#############################################################################################################
;# Bank57.asm -- banks $57-$5F, the SuperFX HiROM-mirrored asset region.
;#
;# Despite the name, this single asar macro emits ~9 full SNES banks of content. The SuperFX co-processor
;# accesses ROM via a HiROM-style mapping (banks $40-$5F each expose a contiguous 64 KB), and this region
;# is where YI parks every asset the SuperFX needs to read directly: the SuperFX program itself, then
;# hundreds of compressed graphic blobs (LZ2 + LZ16; LC_LZ2 + LC_LZ16, see Bank08.asm:CODE_lz2_decompress
;# and Bank0A.asm:CODE_lz16_decompress), tilemaps, palettes, and a few hand-curated tables.
;#
;# Why this is one big macro (not 9 BankXX.asm files):
;#   * `%EnableSuperFXHiROMMirroring(<StartBank>)` flips the bank-mapping mode so that the contained data
;#     spans a continuous PC range, not the standard LoROM 32 KB-per-bank layout.
;#   * `check bankcross off` is required because individual incbin blobs routinely span bank boundaries
;#     in the HiROM mapping. The matching `check bankcross on` (line ~1364 in source order) re-enables
;#     the safety check just for the tail-end title-screen / palette tables, which are bank-aligned.
;#
;# Alternative SNES addressing for the same cart bytes (READ THIS BEFORE FOLLOWING AN EXTERNAL REFERENCE):
;#   Every byte emitted by this macro is reachable from the 65816 via TWO valid SNES addresses,
;#   because the SuperFX HiROM region ($40-$5F) and the LoROM region ($00-$3F) are alternate
;#   addressing schemes for the SAME 2 MB of cart bytes:
;#       SuperFX $5F:0000-$7FFF  ==  LoROM $3E:8000-$FFFF   (PC $1F0000-$1F7FFF)
;#       SuperFX $5F:8000-$FFFF  ==  LoROM $3F:8000-$FFFF   (PC $1F8000-$1FFFFF)
;#       ... and analogously for $5E-$57 vs $3D-$36.
;#   So a label here named `DATA_master_palette_rom_blob` IS THE SAME BYTE as a hypothetical `DATA_3FA000`.
;#   External references that use LoROM addressing (SMW Central's memory map, parts of the
;#   yoshisisland-disassembly wiki) will cite `$3F:xxxx` / `$3E:xxxx` / etc. -- the source for
;#   those bytes lives HERE, just under the SuperFX-side label. The framework chose SuperFX
;#   addressing for source-organization because the SuperFX program itself addresses this region
;#   that way (and so do all the per-blob pointer tables it consumes).
;#
;# Contents at a glance (in source order; SNES banks given for orientation):
;#   $57:0000        SuperFXCode_YI.bin slice              -- a chunky bitmap (`%InsertNextPreCompiledCodeBlock`), not code
;#                                                            (source: SuperFX/Banks/Bank57.asm -> Graphics/SuperFX/
;#                                                            DATA_570000.bin): the French and German file-select and
;#                                                            world-map icons, which nothing in this version reads;
;#                                                            !Define_YI_Feature_RemoveUnusedAssets leaves it out.
;#   $57:3C00 ..     115 LZ2 graphics blobs                -- (incbin "Graphics/GFX_57xxxx.lz2" etc.)
;#                   spanning $57-$5A roughly              -- standard-format compressed CHR
;#   $5B-$5C ..      150 LZ2 tilemap blobs                 -- (incbin "Tilemaps/DATA_5BxxxxL.lz2" etc.)
;#                                                           BG tilemaps used by the SuperFX renderer
;#   $5D-$5F ..      187 LZ16 graphics blobs               -- (incbin "Graphics/GFX_xxxxxx.lz16")
;#                                                           the bit-15-flagged "second" compression format
;#                                                           (Lunar Compress LC_LZ16)
;#   after them      free bytes up to DATA_5F9380          -- garbage data (V1.1) or $FF pad (V1.0); the compressed streams
;#                                                           may end anywhere in them with !Define_YI_Feature_ExpandableGraphics
;#   $5F:9380        3 title-screen tilemaps               -- (incbin "Tilemaps/DATA_5F9380.bin" etc., stored as shipped)
;#                                                           the world 6 sky, then the two Mode 7 islands
;#   $5F:DA80        giant Hookbill palette block          -- DATA_5FDA80..DADC (48 words: CGRAM 1-15, 224-239, 240-255; loaded by Bank01 CODE_019291)
;#   $5F:DA9E..      more uncompressed palette / mode-7    -- many small `dw` blocks (palettes, fade ramps, anim frames)
;#                   support tables                           interleaved through the rest of bank $5F
;#   $5F:FCE4+       garbage data (V1.1) or freespace pad (V1.0)
;#
;# Asset-type tally (from grep at port time, may shift if assets are re-extracted):
;#   - 1   precompiled code block (`SuperFXCode_YI.bin`)
;#   - 302 Graphics/ entries: 115 `.lz2` + 187 `.lz16`
;#   - 153 Tilemaps/ entries: 150 `.lz2` + 3 `.bin`
;#   - 0   LevelData / GarbageData / SPC700 entries (those live elsewhere)
;#
;# Cross-references:
;#   docs/yi/superfx.md S4                         -- the 65816 <-> SuperFX bridge and bank-mapping math
;#       (banks $40-$5F = full 64 KB per bank; $C0-$DF are HiROM mirrors; $57-$5F live together
;#       because all SuperFX-mapped banks share the same %EnableSuperFXHiROMMirroring scheme).
;#   docs/yi/superfx.md S3.2                       -- the two LZ formats (lz2 / lz16) and how the
;#       decompressor selects between them.
;#   Raidenthequick bank2F.asm                -- HiROM-mirror counterpart in their layout (different
;#                                               address arithmetic, but same underlying data).
;#   Yoshifanatic v1.4 framework              -- defines %EnableSuperFXHiROMMirroring and the
;#                                               associated bank-mapping macros.
;#############################################################################################################
macro YIBank57Macros(StartBank, EndBank)
%BANK_START(<StartBank>)
%EnableSuperFXHiROMMirroring(<StartBank>)
check bankcross off

; ---- DATA_570000, the bitmap at $57:0000-$57:3BFF. ------------------------
; Emitted via the framework's pre-compiled-code-block macro from
; SuperFX/SuperFXCode_YI.bin; SuperFX/Banks/Bank57.asm says what it is.
; With !Define_YI_Feature_RemoveUnusedAssets the SuperFX pass incbins it from a
; file of no bytes, so this block is empty and the compressed streams start
; here. Everything in this file is read-only data.
	%InsertNextPreCompiledCodeBlock($570000, YI_SuperFXCode, "SuperFX/SuperFXCode_YI.bin")

; ---- Compressed graphics blobs (Lunar Compress LC_LZ2 -- see
; ---- Bank08.asm:CODE_lz2_decompress). ----------------------------------------
; ~115 blobs through approximately the $57-$5A range. Each `DATA_xxxxxx`
; label is the SNES address of the start of that compressed blob; the
; SuperFX engine seeks to these addresses (via DATA_lz2_compressed_gfx_ptrs
; and DATA_lz16_compressed_gfx_ptrs in Bank06.asm, their only references) to
; decode them. An LZ16 stream is plotted into the GSU-RAM screen that
; CODE_00B582 DMAs to VRAM (docs/yi/lz16-model.md).
;
; The run starts at DATA_compressed_streams_start: DATA_573C00 on the cartridge, the bank's first byte with
; !Define_YI_Feature_RemoveUnusedAssets, which leaves DATA_570000 out. A file that feature leaves out is
; incbin'd from a file of no bytes the build writes, so its label falls on the next stream's start.
DATA_compressed_streams_start:
DATA_573C00:
	incbin "Graphics/GFX_573C00.lz2"

DATA_5748E9:
	incbin "Graphics/GFX_5748E9.lz2"

DATA_57555B:
	incbin "Graphics/GFX_57555B.lz2"

DATA_576234:
	incbin "Graphics/GFX_576234.lz2"

DATA_576EAB:
	incbin "Graphics/GFX_576EAB.lz2"

DATA_5778F9:
	incbin "Graphics/GFX_5778F9.lz2"

DATA_57826C:
	incbin "Graphics/GFX_57826C.lz2"

DATA_578DB8:
	incbin "Graphics/GFX_578DB8.lz2"

DATA_579952:
	incbin "Graphics/GFX_579952.lz2"

DATA_57A56A:
	incbin "Graphics/GFX_57A56A.lz2"

DATA_57AECB:
	incbin "Graphics/GFX_57AECB.lz2"

DATA_57B9B0:
	incbin "Graphics/GFX_57B9B0.lz2"

DATA_57C271:
	incbin "Graphics/GFX_57C271.lz2"

DATA_57CEA1:
	incbin "Graphics/GFX_57CEA1.lz2"

DATA_57DBBA:
	incbin "Graphics/GFX_57DBBA.lz2"

DATA_57E85A:
	incbin "Graphics/GFX_57E85A.lz2"

DATA_57F3C7:
	incbin "Graphics/GFX_57F3C7.lz2"

DATA_57F85E:
	incbin "Graphics/GFX_57F85E.lz2"

DATA_57FDEA:
	incbin "Graphics/GFX_57FDEA.lz2"

DATA_58025D:
	incbin "Graphics/GFX_58025D.lz2"

DATA_5803E1:
	incbin "Graphics/GFX_5803E1.lz2"

DATA_5808D6:
	incbin "Graphics/GFX_5808D6.lz2"

DATA_580C65:
	incbin "Graphics/GFX_580C65.lz2"

DATA_580FCD:
	incbin "Graphics/GFX_580FCD.lz2"

DATA_5814E1:
	incbin "Graphics/GFX_5814E1.lz2"

DATA_581B2C:
	incbin "Graphics/GFX_581B2C.lz2"

DATA_581FDA:
	incbin "Graphics/GFX_581FDA.lz2"

DATA_5822D0:
	incbin "Graphics/GFX_5822D0.lz2"

DATA_58285E:
	incbin "Graphics/GFX_58285E.lz2"

DATA_582FC1:
	incbin "Graphics/GFX_582FC1.lz2"

DATA_5835E2:
	incbin "Graphics/GFX_5835E2.lz2"

DATA_583C34:
	incbin "Graphics/GFX_583C34.lz2"

DATA_584016:
	incbin "Graphics/GFX_584016.lz2"

DATA_58451B:
	incbin "Graphics/GFX_58451B.lz2"

DATA_584A74:
	incbin "Graphics/GFX_584A74.lz2"

DATA_584FBF:
	incbin "Graphics/GFX_584FBF.lz2"

DATA_585A68:
	incbin "Graphics/GFX_585A68.lz2"

DATA_586597:
	incbin "Graphics/GFX_586597.lz2"

DATA_58720F:
	incbin "Graphics/GFX_58720F.lz2"

DATA_587E21:
	incbin "Graphics/GFX_587E21.lz2"

DATA_5883AF:
	incbin "Graphics/GFX_5883AF.lz2"

DATA_5888CD:
	incbin "Graphics/GFX_5888CD.lz2"

DATA_588E8F:
	incbin "Graphics/GFX_588E8F.lz2"

DATA_589574:
	incbin "Graphics/GFX_589574.lz2"

;-------------------------------------------------------------------------
; Orphaned LZ16 graphics (gfx file IDs $2C-$2F) -- NOT LZ2, despite the .lz2
; filenames and their slots in DATA_lz2_compressed_gfx_ptrs (Bank06). These
; four blobs are LZ16-compressed (Lunar Compress FORMAT=15, 8 tile-rows ->
; 4 KB / 128 4bpp tiles each); decoding them as LZ2 overruns past the blob
; with no terminator. They are UNREFERENCED: no loader path ever resolves to
; LZ2 file ID $2C-$2F -- the live $2C-$2F graphics are sprites, loaded via
; DATA_lz16_compressed_gfx_ptrs from different addresses. Decoded content is a
; 2-color diagonal diamond/lattice mesh (a stipple / translucency texture);
; $2C/$2D and $2E/$2F are near-duplicate color-polarity pairs. Left in the
; ROM but never decompressed by any code path. (Bytes are reproduced verbatim
; for MD5-exactness; this note documents the orphan, it does not change data.)
;-------------------------------------------------------------------------
DATA_589AE6:
	incbin "Graphics/GFX_589AE6.lz2"

DATA_589D4F:
	incbin "Graphics/GFX_589D4F.lz2"

DATA_589FC4:
	incbin "Graphics/GFX_589FC4.lz2"

DATA_58A2CD:
	incbin "Graphics/GFX_58A2CD.lz2"

DATA_58A5D2:
	incbin "Graphics/GFX_58A5D2.lz2"

DATA_58B241:
	incbin "Graphics/GFX_58B241.lz2"

DATA_58BE20:
	incbin "Graphics/GFX_58BE20.lz2"

DATA_58C992:
	incbin "Graphics/GFX_58C992.lz2"

DATA_58D774:
	incbin "Graphics/GFX_58D774.lz2"

DATA_58E471:
	incbin "Graphics/GFX_58E471.lz2"

DATA_58EE33:
	incbin "Graphics/GFX_58EE33.lz2"

DATA_58F928:
	incbin "Graphics/GFX_58F928.lz2"

DATA_5902AB:
	incbin "Graphics/GFX_5902AB.lz2"

DATA_590E7D:
	incbin "Graphics/GFX_590E7D.lz2"

DATA_591A64:
	incbin "Graphics/GFX_591A64.lz2"

DATA_592757:
	incbin "Graphics/GFX_592757.lz2"

DATA_593432:
	incbin "Graphics/GFX_593432.lz2"

DATA_5941AC:
	incbin "Graphics/GFX_5941AC.lz2"

DATA_594E69:
	incbin "Graphics/GFX_594E69.lz2"

DATA_595892:
	incbin "Graphics/GFX_595892.lz2"

DATA_5964EC:
	incbin "Graphics/GFX_5964EC.lz2"

DATA_597241:
	incbin "Graphics/GFX_597241.lz2"

DATA_597F14:
	incbin "Graphics/GFX_597F14.lz2"

DATA_598ABB:
	incbin "Graphics/GFX_598ABB.lz2"

DATA_5996AF:
	incbin "Graphics/GFX_5996AF.lz2"

DATA_599C37:
	incbin "Graphics/GFX_599C37.lz2"

DATA_59A7C1:
	incbin "Graphics/GFX_59A7C1.lz2"

DATA_59B3E4:
	incbin "Graphics/GFX_59B3E4.lz2"

DATA_59C08B:
	incbin "Graphics/GFX_59C08B.lz2"

DATA_59CD17:
	incbin "Graphics/GFX_59CD17.lz2"

DATA_59D92C:
	incbin "Graphics/GFX_59D92C.lz2"

DATA_59ED9E:
	incbin "Graphics/GFX_59ED9E.lz2"

DATA_5A05C4:
	incbin "Graphics/GFX_5A05C4.lz2"

DATA_5A1135:
	incbin "Graphics/GFX_5A1135.lz2"

DATA_5A17A3:
	incbin "Graphics/GFX_5A17A3.lz2"

DATA_5A1CED:
	incbin "Graphics/GFX_5A1CED.lz2"

DATA_5A235C:
	incbin "Graphics/GFX_5A235C.lz2"

DATA_5A28D6:
	incbin "Graphics/GFX_5A28D6.lz2"

DATA_5A2EE2:
	incbin "Graphics/GFX_5A2EE2.lz2"

DATA_5A3453:
	incbin "Graphics/GFX_5A3453.lz2"

DATA_5A3944:
	incbin "Graphics/GFX_5A3944.lz2"

DATA_5A4110:
	incbin "Graphics/GFX_5A4110.lz2"

DATA_5A4608:
	incbin "Graphics/GFX_5A4608.lz2"

DATA_5A4C5F:
	incbin "Graphics/GFX_5A4C5F.lz2"

DATA_5A53A6:
	incbin "Graphics/GFX_5A53A6.lz2"

DATA_5A5905:
	incbin "Graphics/GFX_5A5905.lz2"

DATA_5A5E25:
	incbin "Graphics/GFX_5A5E25.lz2"

DATA_5A64A1:
	incbin "Graphics/GFX_5A64A1.lz2"

DATA_5A6952:
	incbin "Graphics/GFX_5A6952.lz2"

DATA_5A6DE8:
	incbin "Graphics/GFX_5A6DE8.lz2"

DATA_5A736D:
	incbin "Graphics/GFX_5A736D.lz2"

DATA_5A7994:
	incbin "Graphics/GFX_5A7994.lz2"

DATA_5A8748:
	incbin "Graphics/GFX_5A8748.lz2"

DATA_5A9257:
	incbin "Graphics/GFX_5A9257.lz2"

DATA_5A97E0:
	incbin "Graphics/GFX_5A97E0.lz2"

DATA_5A9C3D:
	incbin "Graphics/GFX_5A9C3D.lz2"

DATA_5AA0EF:
	incbin "Graphics/GFX_5AA0EF.lz2"

DATA_5AA75A:
	incbin "Graphics/GFX_5AA75A.lz2"

DATA_5AAD40:
	incbin "Graphics/GFX_5AAD40.lz2"

DATA_5AB189:
	incbin "Graphics/GFX_5AB189.lz2"

DATA_5AB630:
	incbin "Graphics/GFX_5AB630.lz2"

DATA_5ABC4D:
	incbin "Graphics/GFX_5ABC4D.lz2"

DATA_5ACAD1:
	incbin "Graphics/GFX_5ACAD1.lz2"

DATA_5AD992:
	incbin "Graphics/GFX_5AD992.lz2"

DATA_5AE7A0:
	incbin "Graphics/GFX_5AE7A0.lz2"

DATA_5AF2D5:
	incbin "Graphics/GFX_5AF2D5.lz2"

DATA_5AFE28:
	incbin "Graphics/GFX_5AFE28.lz2"

DATA_5B03C0:
	incbin "Graphics/GFX_5B03C0.lz2"

DATA_5B08CC:
	incbin "Graphics/GFX_5B08CC.lz2"

DATA_5B0C94:
	incbin "Graphics/GFX_5B0C94.lz2"

DATA_5B121D:
	incbin "Graphics/GFX_5B121D.lz2"

; ---- Compressed BG tilemaps (.lz2) -- LC_LZ2 format, same decompressor as
; ---- the Graphics/ section above; semantic difference is they decode into
; ---- BG tilemap RAM, not CHR/VRAM.
DATA_5B17A1:
	incbin "Tilemaps/DATA_5B17A1.lz2"

DATA_5B1A25:
	incbin "Tilemaps/DATA_5B1A25.lz2"

DATA_5B1CC2:
	incbin "Tilemaps/DATA_5B1CC2.lz2"

DATA_5B2058:
	incbin "Tilemaps/DATA_5B2058.lz2"

DATA_5B2323:
	incbin "Tilemaps/DATA_5B2323.lz2"

DATA_5B25DB:
	incbin "Tilemaps/DATA_5B25DB.lz2"

DATA_5B278F:
	incbin "Tilemaps/DATA_5B278F.lz2"

DATA_5B28B2:
	incbin "Tilemaps/DATA_5B28B2.lz2"

DATA_5B2A43:
	incbin "Tilemaps/DATA_5B2A43.lz2"

DATA_5B2BAB:
	incbin "Tilemaps/DATA_5B2BAB.lz2"

DATA_5B2EA9:
	incbin "Tilemaps/DATA_5B2EA9.lz2"

DATA_5B32B7:
	incbin "Tilemaps/DATA_5B32B7.lz2"

DATA_5B35C3:
	incbin "Tilemaps/DATA_5B35C3.lz2"

DATA_5B3942:
	incbin "Tilemaps/DATA_5B3942.lz2"

DATA_5B3C69:
	incbin "Tilemaps/DATA_5B3C69.lz2"

DATA_5B40C4:
	incbin "Tilemaps/DATA_5B40C4.lz2"

DATA_5B457B:
	incbin "Tilemaps/DATA_5B457B.lz2"

DATA_5B4937:
	incbin "Tilemaps/DATA_5B4937.lz2"

DATA_5B4D88:
	incbin "Tilemaps/DATA_5B4D88.lz2"

DATA_5B51E9:
	incbin "Tilemaps/DATA_5B51E9.lz2"

DATA_5B561D:
	incbin "Tilemaps/DATA_5B561D.lz2"

DATA_5B5A43:
	incbin "Tilemaps/DATA_5B5A43.lz2"

DATA_5B5DE5:
	incbin "Tilemaps/DATA_5B5DE5.lz2"

DATA_5B6042:
	incbin "Tilemaps/DATA_5B6042.lz2"

DATA_5B6270:
	incbin "Tilemaps/DATA_5B6270.lz2"

DATA_5B6446:
	incbin "Tilemaps/DATA_5B6446.lz2"

DATA_5B6718:
	incbin "Tilemaps/DATA_5B6718.lz2"

DATA_5B69A5:
	incbin "Tilemaps/DATA_5B69A5.lz2"

DATA_5B6C06:
	incbin "Tilemaps/DATA_5B6C06.lz2"

DATA_5B6DDC:
	incbin "Tilemaps/DATA_5B6DDC.lz2"

DATA_5B70B5:
	incbin "Tilemaps/DATA_5B70B5.lz2"

DATA_5B7361:
	incbin "Tilemaps/DATA_5B7361.lz2"

DATA_5B75AB:
	incbin "Tilemaps/DATA_5B75AB.lz2"

DATA_5B77F0:
	incbin "Tilemaps/DATA_5B77F0.lz2"

DATA_5B7AA3:
	incbin "Tilemaps/DATA_5B7AA3.lz2"

DATA_5B7B89:
	incbin "Tilemaps/DATA_5B7B89.lz2"

DATA_5B7D18:
	incbin "Tilemaps/DATA_5B7D18.lz2"

DATA_5B7EBC:
	incbin "Tilemaps/DATA_5B7EBC.lz2"

DATA_5B8070:
	incbin "Tilemaps/DATA_5B8070.lz2"

DATA_5B83C7:
	incbin "Tilemaps/DATA_5B83C7.lz2"

DATA_5B85A0:
	incbin "Tilemaps/DATA_5B85A0.lz2"

DATA_5B8C16:
	incbin "Tilemaps/DATA_5B8C16.lz2"

DATA_5B8CE5:
	incbin "Tilemaps/DATA_5B8CE5.lz2"

DATA_5B8D8F:
	incbin "Tilemaps/DATA_5B8D8F.lz2"

DATA_5B8E39:
	incbin "Tilemaps/DATA_5B8E39.lz2"

DATA_5B8F62:
	incbin "Tilemaps/DATA_5B8F62.lz2"

DATA_5B9179:
	incbin "Tilemaps/DATA_5B9179.lz2"

DATA_5B92A1:
	incbin "Tilemaps/DATA_5B92A1.lz2"

DATA_5B92AD:
	incbin "Tilemaps/DATA_5B92AD.lz2"

DATA_5B93BC:
	incbin "Tilemaps/DATA_5B93BC.lz2"

DATA_5B93C8:
	incbin "Tilemaps/DATA_5B93C8.lz2"

DATA_5B94C1:
	incbin "Tilemaps/DATA_5B94C1.lz2"

DATA_5B9588:
	incbin "Tilemaps/DATA_5B9588.lz2"

DATA_5B9669:
	incbin "Tilemaps/DATA_5B9669.lz2"

DATA_5B9A2E:
	incbin "Tilemaps/DATA_5B9A2E.lz2"

DATA_5B9BF5:
	incbin "Tilemaps/DATA_5B9BF5.lz2"

DATA_5B9F48:
	incbin "Tilemaps/DATA_5B9F48.lz2"

DATA_5BA1BE:
	incbin "Tilemaps/DATA_5BA1BE.lz2"

DATA_5BA405:
	incbin "Tilemaps/DATA_5BA405.lz2"

DATA_5BA6A5:
	incbin "Tilemaps/DATA_5BA6A5.lz2"

DATA_5BA99E:
	incbin "Tilemaps/DATA_5BA99E.lz2"

DATA_5BAD4E:
	incbin "Tilemaps/DATA_5BAD4E.lz2"

DATA_5BAE23:
	incbin "Tilemaps/DATA_5BAE23.lz2"

DATA_5BBAC5:
	incbin "Tilemaps/DATA_5BBAC5.lz2"

DATA_5BBE47:
	incbin "Tilemaps/DATA_5BBE47.lz2"

DATA_5BC472:
	incbin "Tilemaps/DATA_5BC472.lz2"

DATA_5BCB3F:
	incbin "Tilemaps/DATA_5BCB3F.lz2"

DATA_5BD161:
	incbin "Tilemaps/DATA_5BD161.lz2"

DATA_5BD781:
	incbin "Tilemaps/DATA_5BD781.lz2"

DATA_5BDC95:
	incbin "Tilemaps/DATA_5BDC95.lz2"

DATA_5BE14B:
	incbin "Tilemaps/DATA_5BE14B.lz2"

DATA_5BE7E6:
	incbin "Tilemaps/DATA_5BE7E6.lz2"

DATA_5BEDDD:
	incbin "Tilemaps/DATA_5BEDDD.lz2"

DATA_5BF3C3:
	incbin "Tilemaps/DATA_5BF3C3.lz2"

DATA_5BF986:
	incbin "Tilemaps/DATA_5BF986.lz2"

DATA_5BFCA8:
	incbin "Tilemaps/DATA_5BFCA8.lz2"

DATA_5C0892:
	incbin "Tilemaps/DATA_5C0892.lz2"

DATA_5C0BEA:
	incbin "Tilemaps/DATA_5C0BEA.lz2"

DATA_5C12CD:
	incbin "Tilemaps/DATA_5C12CD.lz2"

DATA_5C145A:
	incbin "Tilemaps/DATA_5C145A.lz2"

DATA_5C1996:
	incbin "Tilemaps/DATA_5C1996.lz2"

DATA_5C1BFA:
	incbin "Tilemaps/DATA_5C1BFA.lz2"

DATA_5C1DA2:
	incbin "Tilemaps/DATA_5C1DA2.lz2"

DATA_5C1ED3:
	incbin "Tilemaps/DATA_5C1ED3.lz2"

DATA_5C24BA:
	incbin "Tilemaps/DATA_5C24BA.lz2"

DATA_5C2658:
	incbin "Tilemaps/DATA_5C2658.lz2"

DATA_5C28B0:
	incbin "Tilemaps/DATA_5C28B0.lz2"

DATA_5C2A9D:
	incbin "Tilemaps/DATA_5C2A9D.lz2"

DATA_5C340D:
	incbin "Tilemaps/DATA_5C340D.lz2"

DATA_5C3545:
	incbin "Tilemaps/DATA_5C3545.lz2"

DATA_5C3A30:
	incbin "Tilemaps/DATA_5C3A30.lz2"

DATA_5C3D29:
	incbin "Tilemaps/DATA_5C3D29.lz2"

DATA_5C3EDA:
	incbin "Tilemaps/DATA_5C3EDA.lz2"

DATA_5C437B:
	incbin "Tilemaps/DATA_5C437B.lz2"

DATA_5C4711:
	incbin "Tilemaps/DATA_5C4711.lz2"

DATA_5C490A:
	incbin "Tilemaps/DATA_5C490A.lz2"

DATA_5C50AB:
	incbin "Tilemaps/DATA_5C50AB.lz2"

DATA_5C532C:
	incbin "Tilemaps/DATA_5C532C.lz2"

DATA_5C5727:
	incbin "Tilemaps/DATA_5C5727.lz2"

DATA_5C573B:
	incbin "Tilemaps/DATA_5C573B.lz2"

DATA_5C5839:
	incbin "Tilemaps/DATA_5C5839.lz2"

DATA_5C5CA3:
	incbin "Tilemaps/DATA_5C5CA3.lz2"

DATA_5C5D18:
	incbin "Tilemaps/DATA_5C5D18.lz2"

DATA_5C6148:
	incbin "Tilemaps/DATA_5C6148.lz2"

DATA_5C63B8:
	incbin "Tilemaps/DATA_5C63B8.lz2"

DATA_5C654D:
	incbin "Tilemaps/DATA_5C654D.lz2"

DATA_5C6564:
	incbin "Tilemaps/DATA_5C6564.lz2"

DATA_5C6790:
	incbin "Tilemaps/DATA_5C6790.lz2"

DATA_5C69A5:
	incbin "Tilemaps/DATA_5C69A5.lz2"

DATA_5C6C1C:
	incbin "Tilemaps/DATA_5C6C1C.lz2"

DATA_5C6E1A:
	incbin "Tilemaps/DATA_5C6E1A.lz2"

DATA_5C6E26:
	incbin "Tilemaps/DATA_5C6E26.lz2"

DATA_5C6E32:
	incbin "Tilemaps/DATA_5C6E32.lz2"

DATA_5C6E3E:
	incbin "Tilemaps/DATA_5C6E3E.lz2"

DATA_5C7083:
	incbin "Tilemaps/DATA_5C7083.lz2"

DATA_5C7170:
	incbin "Tilemaps/DATA_5C7170.lz2"

DATA_5C7532:
	incbin "Tilemaps/DATA_5C7532.lz2"

DATA_5C7782:
	incbin "Tilemaps/DATA_5C7782.lz2"

DATA_5C7A54:
	incbin "Tilemaps/DATA_5C7A54.lz2"

DATA_5C7C40:
	incbin "Tilemaps/DATA_5C7C40.lz2"

DATA_5C7D9D:
	incbin "Tilemaps/DATA_5C7D9D.lz2"

DATA_5C7FD3:
	incbin "Tilemaps/DATA_5C7FD3.lz2"

DATA_5C84DD:
	incbin "Tilemaps/DATA_5C84DD.lz2"

DATA_5C84EE:
	incbin "Tilemaps/DATA_5C84EE.lz2"

DATA_5C8653:
	incbin "Tilemaps/DATA_5C8653.lz2"

DATA_5C86E9:
	incbin "Tilemaps/DATA_5C86E9.lz2"

DATA_5C8892:
	incbin "Tilemaps/DATA_5C8892.lz2"

DATA_5C8A60:
	incbin "Tilemaps/DATA_5C8A60.lz2"

DATA_5C8DA4:
	incbin "Tilemaps/DATA_5C8DA4.lz2"

DATA_5C8DC6:
	incbin "Tilemaps/DATA_5C8DC6.lz2"

DATA_5C8EF6:
	incbin "Tilemaps/DATA_5C8EF6.lz2"

DATA_5C9024:
	incbin "Tilemaps/DATA_5C9024.lz2"

DATA_5C90C8:
	incbin "Tilemaps/DATA_5C90C8.lz2"

DATA_5C9456:
	incbin "Tilemaps/DATA_5C9456.lz2"

DATA_5C94CD:
	incbin "Tilemaps/DATA_5C94CD.lz2"

DATA_5C97A4:
	incbin "Tilemaps/DATA_5C97A4.lz2"

DATA_5C981D:
	incbin "Tilemaps/DATA_5C981D.lz2"

DATA_5C98D3:
	incbin "Tilemaps/DATA_5C98D3.lz2"

DATA_5C9AC1:
	incbin "Tilemaps/DATA_5C9AC1.lz2"

DATA_5C9D51:
	incbin "Tilemaps/DATA_5C9D51.lz2"

DATA_5CA15C:
	incbin "Tilemaps/DATA_5CA15C.lz2"

DATA_5CA51B:
	incbin "Tilemaps/DATA_5CA51B.lz2"

DATA_5CA62A:
	incbin "Tilemaps/DATA_5CA62A.lz2"

DATA_5CA824:
	incbin "Tilemaps/DATA_5CA824.lz2"

DATA_5CACB2:
	incbin "Tilemaps/DATA_5CACB2.lz2"

DATA_5CAF37:
	incbin "Tilemaps/DATA_5CAF37.lz2"

DATA_5CB2B0:
	incbin "Tilemaps/DATA_5CB2B0.lz2"

DATA_5CB518:
	incbin "Tilemaps/DATA_5CB518.lz2"

DATA_5CB71B:
	incbin "Tilemaps/DATA_5CB71B.lz2"

DATA_5CB929:
	incbin "Tilemaps/DATA_5CB929.lz2"

; ---- Compressed graphics blobs (.lz16 -- Lunar Compress LC_LZ16 format). --
; ---- LZ16 is the "second" format YI uses, selected when bit 15 of the VRAM
; ---- destination is set (see LoadGraphics dispatcher). Different bit-stream
; ---- layout than .lz2; shares the same blob/seek convention.
DATA_5CBA89:
	incbin "Graphics/GFX_5CBA89.lz16"

DATA_5CC342:
	incbin "Graphics/GFX_5CC342.lz16"

DATA_5CCB44:
	incbin "Graphics/GFX_5CCB44.lz16"

DATA_5CD671:
	incbin "Graphics/GFX_5CD671.lz16"

DATA_5CDFC6:
	incbin "Graphics/GFX_5CDFC6.lz16"

DATA_5CE630:
	incbin "Graphics/GFX_5CE630.lz16"

DATA_5CEEE1:
	incbin "Graphics/GFX_5CEEE1.lz16"

DATA_5CF376:
	incbin "Graphics/GFX_5CF376.lz16"

DATA_5CF91E:
	incbin "Graphics/GFX_5CF91E.lz16"

DATA_5CFF0B:
	incbin "Graphics/GFX_5CFF0B.lz16"

DATA_5D04ED:
	incbin "Graphics/GFX_5D04ED.lz16"

DATA_5D0FEB:
	incbin "Graphics/GFX_5D0FEB.lz16"

DATA_5D180F:
	incbin "Graphics/GFX_5D180F.lz16"

DATA_5D1FFF:
	incbin "Graphics/GFX_5D1FFF.lz16"

DATA_5D26DE:
	incbin "Graphics/GFX_5D26DE.lz16"

DATA_5D2F69:
	incbin "Graphics/GFX_5D2F69.lz16"

DATA_5D351B:
	incbin "Graphics/GFX_5D351B.lz16"

DATA_5D3A65:
	incbin "Graphics/GFX_5D3A65.lz16"

DATA_5D3F7A:
	incbin "Graphics/GFX_5D3F7A.lz16"

DATA_5D4050:
	incbin "Graphics/GFX_5D4050.lz16"

DATA_5D46D0:
	incbin "Graphics/GFX_5D46D0.lz16"

DATA_5D4B93:
	incbin "Graphics/GFX_5D4B93.lz16"

DATA_5D511D:
	incbin "Graphics/GFX_5D511D.lz16"

DATA_5D57EE:
	incbin "Graphics/GFX_5D57EE.lz16"

DATA_5D5D3A:
	incbin "Graphics/GFX_5D5D3A.lz16"

DATA_5D6469:
	incbin "Graphics/GFX_5D6469.lz16"

DATA_5D6ACF:
	incbin "Graphics/GFX_5D6ACF.lz16"

DATA_5D6C99:
	incbin "Graphics/GFX_5D6C99.lz16"

DATA_5D6DAC:
	incbin "Graphics/GFX_5D6DAC.lz16"

DATA_5D6EA2:
	incbin "Graphics/GFX_5D6EA2.lz16"

DATA_5D7033:
	incbin "Graphics/GFX_5D7033.lz16"

DATA_5D728B:
	incbin "Graphics/GFX_5D728B.lz16"

DATA_5D7466:
	incbin "Graphics/GFX_5D7466.lz16"

DATA_5D7623:
	incbin "Graphics/GFX_5D7623.lz16"

DATA_5D7810:
	incbin "Graphics/GFX_5D7810.lz16"

DATA_5D79BB:
	incbin "Graphics/GFX_5D79BB.lz16"

DATA_5D7B30:
	incbin "Graphics/GFX_5D7B30.lz16"

DATA_5D7C85:
	incbin "Graphics/GFX_5D7C85.lz16"

DATA_5D7E57:
	incbin "Graphics/GFX_5D7E57.lz16"

DATA_5D80A3:
	incbin "Graphics/GFX_5D80A3.lz16"

DATA_5D82C8:
	incbin "Graphics/GFX_5D82C8.lz16"

DATA_5D845B:
	incbin "Graphics/GFX_5D845B.lz16"

DATA_5D86B4:
	incbin "Graphics/GFX_5D86B4.lz16"

DATA_5D87F8:
	incbin "Graphics/GFX_5D87F8.lz16"

DATA_5D8990:
	incbin "Graphics/GFX_5D8990.lz16"

DATA_5D8B43:
	incbin "Graphics/GFX_5D8B43.lz16"

DATA_5D8D2D:
	incbin "Graphics/GFX_5D8D2D.lz16"

DATA_5D8E69:
	incbin "Graphics/GFX_5D8E69.lz16"

DATA_5D8FC6:
	incbin "Graphics/GFX_5D8FC6.lz16"

DATA_5D90F8:
	incbin "Graphics/GFX_5D90F8.lz16"

DATA_5D9242:
	incbin "Graphics/GFX_5D9242.lz16"

DATA_5D93BD:
	incbin "Graphics/GFX_5D93BD.lz16"

DATA_5D952A:
	incbin "Graphics/GFX_5D952A.lz16"

DATA_5D969C:
	incbin "Graphics/GFX_5D969C.lz16"

DATA_5D98F0:
	incbin "Graphics/GFX_5D98F0.lz16"

DATA_5D9AEC:
	incbin "Graphics/GFX_5D9AEC.lz16"

DATA_5D9C49:
	incbin "Graphics/GFX_5D9C49.lz16"

DATA_5D9DC6:
	incbin "Graphics/GFX_5D9DC6.lz16"

DATA_5D9FFA:
	incbin "Graphics/GFX_5D9FFA.lz16"

DATA_5DA191:
	incbin "Graphics/GFX_5DA191.lz16"

DATA_5DA389:
	incbin "Graphics/GFX_5DA389.lz16"

DATA_5DA536:
	incbin "Graphics/GFX_5DA536.lz16"

DATA_5DA714:
	incbin "Graphics/GFX_5DA714.lz16"

DATA_5DA960:
	incbin "Graphics/GFX_5DA960.lz16"

DATA_5DAB59:
	incbin "Graphics/GFX_5DAB59.lz16"

DATA_5DACF1:
	incbin "Graphics/GFX_5DACF1.lz16"

DATA_5DAE74:
	incbin "Graphics/GFX_5DAE74.lz16"

DATA_5DAFBA:
	incbin "Graphics/GFX_5DAFBA.lz16"

DATA_5DB0F3:
	incbin "Graphics/GFX_5DB0F3.lz16"

DATA_5DB321:
	incbin "Graphics/GFX_5DB321.lz16"

DATA_5DB48B:
	incbin "Graphics/GFX_5DB48B.lz16"

DATA_5DB5F0:
	incbin "Graphics/GFX_5DB5F0.lz16"

DATA_5DB80E:
	incbin "Graphics/GFX_5DB80E.lz16"

DATA_5DBA3E:
	incbin "Graphics/GFX_5DBA3E.lz16"

DATA_5DBC21:
	incbin "Graphics/GFX_5DBC21.lz16"

DATA_5DBDC1:
	incbin "Graphics/GFX_5DBDC1.lz16"

DATA_5DBF2C:
	incbin "Graphics/GFX_5DBF2C.lz16"

DATA_5DC0DF:
	incbin "Graphics/GFX_5DC0DF.lz16"

DATA_5DC1EC:
	incbin "Graphics/GFX_5DC1EC.lz16"

DATA_5DC3EF:
	incbin "Graphics/GFX_5DC3EF.lz16"

DATA_5DC58C:
	incbin "Graphics/GFX_5DC58C.lz16"

DATA_5DC70B:
	incbin "Graphics/GFX_5DC70B.lz16"

DATA_5DC885:
	incbin "Graphics/GFX_5DC885.lz16"

DATA_5DC947:
	incbin "Graphics/GFX_5DC947.lz16"

DATA_5DCA3E:
	incbin "Graphics/GFX_5DCA3E.lz16"

DATA_5DCC2E:
	incbin "Graphics/GFX_5DCC2E.lz16"

DATA_5DCE2B:
	incbin "Graphics/GFX_5DCE2B.lz16"

DATA_5DCFDF:
	incbin "Graphics/GFX_5DCFDF.lz16"

DATA_5DD119:
	incbin "Graphics/GFX_5DD119.lz16"

DATA_5DD286:
	incbin "Graphics/GFX_5DD286.lz16"

DATA_5DD445:
	incbin "Graphics/GFX_5DD445.lz16"

DATA_5DD5FB:
	incbin "Graphics/GFX_5DD5FB.lz16"

DATA_5DD7C6:
	incbin "Graphics/GFX_5DD7C6.lz16"

DATA_5DD930:
	incbin "Graphics/GFX_5DD930.lz16"

DATA_5DDAF4:
	incbin "Graphics/GFX_5DDAF4.lz16"

DATA_5DDCCE:
	incbin "Graphics/GFX_5DDCCE.lz16"

DATA_5DDE10:
	incbin "Graphics/GFX_5DDE10.lz16"

DATA_5DDFB0:
	incbin "Graphics/GFX_5DDFB0.lz16"

DATA_5DE0E8:
	incbin "Graphics/GFX_5DE0E8.lz16"

DATA_5DE1DC:
	incbin "Graphics/GFX_5DE1DC.lz16"

DATA_5DE3A5:
	incbin "Graphics/GFX_5DE3A5.lz16"

DATA_5DE581:
	incbin "Graphics/GFX_5DE581.lz16"

DATA_5DE6E9:
	incbin "Graphics/GFX_5DE6E9.lz16"

DATA_5DE8AE:
	incbin "Graphics/GFX_5DE8AE.lz16"

DATA_5DEA53:
	incbin "Graphics/GFX_5DEA53.lz16"

DATA_5DEC4C:
	incbin "Graphics/GFX_5DEC4C.lz16"

DATA_5DEDF4:
	incbin "Graphics/GFX_5DEDF4.lz16"

DATA_5DEFCA:
	incbin "Graphics/GFX_5DEFCA.lz16"

DATA_5DF13D:
	incbin "Graphics/GFX_5DF13D.lz16"

DATA_5DF2C3:
	incbin "Graphics/GFX_5DF2C3.lz16"

DATA_5DF399:
	incbin "Graphics/GFX_5DF399.lz16"

DATA_5DF4BE:
	incbin "Graphics/GFX_5DF4BE.lz16"

DATA_5DF5A6:
	incbin "Graphics/GFX_5DF5A6.lz16"

DATA_5DF70A:
	incbin "Graphics/GFX_5DF70A.lz16"

DATA_5DF804:
	incbin "Graphics/GFX_5DF804.lz16"

DATA_5E03D3:
	incbin "Graphics/GFX_5E03D3.lz16"

DATA_5E0596:
	incbin "Graphics/GFX_5E0596.lz16"

DATA_5E0750:
	incbin "Graphics/GFX_5E0750.lz16"

DATA_5E0956:
	incbin "Graphics/GFX_5E0956.lz16"

DATA_5E0AB6:
	incbin "Graphics/GFX_5E0AB6.lz16"

DATA_5E0F30:
	incbin "Graphics/GFX_5E0F30.lz16"

DATA_5E16FA:
	incbin "Graphics/GFX_5E16FA.lz16"

DATA_5E1DD1:
	incbin "Graphics/GFX_5E1DD1.lz16"

DATA_5E2450:
	incbin "Graphics/GFX_5E2450.lz16"

DATA_5E2E3F:
	incbin "Graphics/GFX_5E2E3F.lz16"

DATA_5E3939:
	incbin "Graphics/GFX_5E3939.lz16"

DATA_5E3E16:
	incbin "Graphics/GFX_5E3E16.lz16"

DATA_5E42AC:
	incbin "Graphics/GFX_5E42AC.lz16"

DATA_5E4D55:
	incbin "Graphics/GFX_5E4D55.lz16"

DATA_5E57A7:
	incbin "Graphics/GFX_5E57A7.lz16"

DATA_5E5E4B:
	incbin "Graphics/GFX_5E5E4B.lz16"

DATA_5E6583:
	incbin "Graphics/GFX_5E6583.lz16"

DATA_5E6AAE:
	incbin "Graphics/GFX_5E6AAE.lz16"

DATA_5E70E0:
	incbin "Graphics/GFX_5E70E0.lz16"

DATA_5E77FD:
	incbin "Graphics/GFX_5E77FD.lz16"

DATA_5E829F:
	incbin "Graphics/GFX_5E829F.lz16"

DATA_5E9360:
	incbin "Graphics/GFX_5E9360.lz16"

DATA_5EA7C0:
	incbin "Graphics/GFX_5EA7C0.lz16"

DATA_5EBA21:
	incbin "Graphics/GFX_5EBA21.lz16"

DATA_5EC639:
	incbin "Graphics/GFX_5EC639.lz16"

DATA_5ED157:
	incbin "Graphics/GFX_5ED157.lz16"

DATA_5ED7BE:
	incbin "Graphics/GFX_5ED7BE.lz16"

DATA_5EE3D2:
	incbin "Graphics/GFX_5EE3D2.lz16"

DATA_5EE999:
	incbin "Graphics/GFX_5EE999.lz16"

DATA_5EEC88:
	incbin "Graphics/GFX_5EEC88.lz16"

DATA_5EF3B1:
	incbin "Graphics/GFX_5EF3B1.lz16"

DATA_5EF5DC:
	incbin "Graphics/GFX_5EF5DC.lz16"

DATA_5EF845:
	incbin "Graphics/GFX_5EF845.lz16"

DATA_5EFA6E:
	incbin "Graphics/GFX_5EFA6E.lz16"

DATA_5EFCD6:
	incbin "Graphics/GFX_5EFCD6.lz16"

DATA_5EFEFF:
	incbin "Graphics/GFX_5EFEFF.lz16"

DATA_5F01FE:
	incbin "Graphics/GFX_5F01FE.lz16"

DATA_5F0576:
	incbin "Graphics/GFX_5F0576.lz16"

DATA_5F0922:
	incbin "Graphics/GFX_5F0922.lz16"

DATA_5F0BBB:
	incbin "Graphics/GFX_5F0BBB.lz16"

DATA_5F10E1:
	incbin "Graphics/GFX_5F10E1.lz16"

DATA_5F15BA:
	incbin "Graphics/GFX_5F15BA.lz16"

DATA_5F1960:
	incbin "Graphics/GFX_5F1960.lz16"

DATA_5F1D97:
	incbin "Graphics/GFX_5F1D97.lz16"

DATA_5F21AB:
	incbin "Graphics/GFX_5F21AB.lz16"

DATA_5F25FB:
	incbin "Graphics/GFX_5F25FB.lz16"

DATA_5F2948:
	incbin "Graphics/GFX_5F2948.lz16"

DATA_5F2CAC:
	incbin "Graphics/GFX_5F2CAC.lz16"

DATA_5F2EB0:
	incbin "Graphics/GFX_5F2EB0.lz16"

DATA_5F3352:
	incbin "Graphics/GFX_5F3352.lz16"

DATA_5F3A70:
	incbin "Graphics/GFX_5F3A70.lz16"

DATA_5F4013:
	incbin "Graphics/GFX_5F4013.lz16"

DATA_5F45B7:
	incbin "Graphics/GFX_5F45B7.lz16"

DATA_5F4D68:
	incbin "Graphics/GFX_5F4D68.lz16"

DATA_5F5485:
	incbin "Graphics/GFX_5F5485.lz16"

DATA_5F55D7:
	incbin "Graphics/GFX_5F55D7.lz16"

DATA_5F5742:
	incbin "Graphics/GFX_5F5742.lz16"

DATA_5F5942:
	incbin "Graphics/GFX_5F5942.lz16"

DATA_5F5B92:
	incbin "Graphics/GFX_5F5B92.lz16"

DATA_5F5D48:
	incbin "Graphics/GFX_5F5D48.lz16"

DATA_5F5F21:
	incbin "Graphics/GFX_5F5F21.lz16"

DATA_5F6126:
	incbin "Graphics/GFX_5F6126.lz16"

DATA_5F62D2:
	incbin "Graphics/GFX_5F62D2.lz16"

DATA_5F6925:
	incbin "Graphics/GFX_5F6925.lz16"

DATA_5F6E88:
	incbin "Graphics/GFX_5F6E88.lz16"

DATA_5F725C:
	incbin "Graphics/GFX_5F725C.lz16"

DATA_5F7906:
	incbin "Graphics/GFX_5F7906.lz16"

DATA_5F7AC9:
	incbin "Graphics/GFX_5F7AC9.lz16"

DATA_5F7CE1:
	incbin "Graphics/GFX_5F7CE1.lz16"

DATA_5F7EA6:
	incbin "Graphics/GFX_5F7EA6.lz16"

DATA_5F80B8:
	incbin "Graphics/GFX_5F80B8.lz16"

DATA_5F8589:
	incbin "Graphics/GFX_5F8589.lz16"

; With Expandable graphics, the streams of the added files, DATA_added_lz16_<number>,
; DATA_added_lz2_<number> and DATA_added_tilemap_<number> (Features/AddedGraphics.asm).
	%ADDED_GRAPHICS_STREAMS()

; ---- End of bank-crossing compressed blobs. The remaining tail of bank $5F
; ---- is uncompressed, bank-aligned tables (tilemaps, palettes, anim frames),
; ---- so re-enable the bank-cross safety check from here on.
check bankcross on

; Per-version freespace pad / garbage block, from the end of the shipped
; streams to DATA_5F9380. V1.1 ships explicit garbage bytes here (matching the
; original Nintendo cart); V1.0 reserves the bytes as freespace filled with $FF.
;
; With !Define_YI_Feature_ExpandableGraphics on, the streams above may end
; anywhere up to DATA_5F9380: whatever they leave is filled with $FF, and
; ending past it is an assembly error. With
; !Define_YI_Feature_RemoveUnusedAssets they end short, maybe a bank short,
; and the same fill takes the bytes freed. yi_tools/packed.py reads the number of
; free bytes from the define below. With Expandable graphics and
; !Define_YI_Feature_ExpandableLevels both on, level files the other tails cannot
; take are placed after the streams, before the fill, one after another: an object
; file may cross from $5E into $5F, a sprite file never crosses a bank
; (yi_tools/level_layout.py, AfterGraphics).
;
; With neither feature, edited files compressed smaller may still end the streams
; in a bank before $5F: the same fill takes what they leave, where %FREE_BYTES
; would refuse data ending in another bank.
!Define_YI_CompressedStreams_FreeBytes = 2378
DATA_compressed_streams_end:
!CompressedStreamsEndBank #= pc()>>16
if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
	%InsertGarbageData($5F8A36, incbin, DATA_5F8A36_YI_U2.bin)
elseif !Define_YI_Feature_ExpandableGraphics == !TRUE || !Define_YI_Feature_RemoveUnusedAssets == !TRUE || !CompressedStreamsEndBank != $5F8A36>>16
	assert DATA_compressed_streams_end <= $5F8A36+!Define_YI_CompressedStreams_FreeBytes, "The compressed streams end past the free bytes after them, at DATA_5F9380."
	check bankcross off						; The fill starts wherever the streams ended, which may be a bank short of DATA_5F9380.
	if !Define_YI_Feature_ExpandableGraphics == !TRUE
		%LEVEL_DATA_TAIL(AfterGraphics)
	endif
	%FREE_BYTES_START()
	fillbyte $FF : fill $5F8A36+!Define_YI_CompressedStreams_FreeBytes-pc()
	%FREE_BYTES_END()
	check bankcross on
	%InsertMacroAtXPosition(($5F8A36+!Define_YI_CompressedStreams_FreeBytes))	; DATA_5F9380 stays where it is, so streams past it fail on the assert above.
else
	check bankcross off						; %FREE_BYTES asserts the bank itself. Over an empty assets root (yi_tools.build.files_read) the streams are no bytes and the fill crosses banks: unchecked, the pass goes on to name the files incbin'd after it.
	%FREE_BYTES($5F8A36, !Define_YI_CompressedStreams_FreeBytes, $FF)
	check bankcross on
endif

; ---- Uncompressed tables ($5F:9380 onwards) -------------------------------
; The title screen's three tilemap files, then palettes, mode-7 fade ramps and
; miscellaneous helper arrays consumed by the title-screen / cinema /
; boss-render code; many of the smaller blocks remain unannotated.

; Title screen sky, world 6: the 32x18 BG tilemap ($480 bytes) that takes
; DATA_0FF800's place in DATA_title_screen_tilemap_ptr_table.
DATA_5F9380:
	incbin "Tilemaps/DATA_5F9380.bin"

; Title screen island, worlds 1-5, and world 6 below it: each a 32x32 Mode 7
; tilemap, a byte a cell ($400 bytes). CODE_gm_load_title_screen queues one
; as 32 rows of $20 bytes, and picks world 6's by DATA_5F9C00-DATA_5F9800.
DATA_5F9800:
	incbin "Tilemaps/DATA_5F9800.bin"

DATA_5F9C00:
	incbin "Tilemaps/DATA_5F9C00.bin"

;-----------------------------------------------------------------------------
; SMWC tweaks: the palette ROM blob below is the target of ~26 SMWC "tweak"
; hex-edits. The PC offset cited on SMWC (e.g. "$3FA064") maps directly to
; (this blob start + ($3FA064 - $3FA000) = +$64 bytes). Notable clusters:
;   $3FA064 / $3FA0D8-$3FA0E6  Yoshi color fixups (Pink, Brown -> map vs game)
;   $3FC876 / $3FC894 / $3FC8B2  World Map hud palette (Worlds 1-3, BGR-15 LE)
;   $3FDAF8 .. $3FDD24            Dynamic-palette HUD colors for Worlds 4-6
;                                 across each currently-visited overworld (W1-W6)
;   $3FED72                       (single tweak; ending/credits palette region)
; Words are BGR-15 little-endian; "written backwards" in SMWC means low byte first.
; DO NOT bulk-edit -- each tweak is a targeted 2-byte palette color swap; use
; the SMWC entry to pick the exact word.
;-----------------------------------------------------------------------------
DATA_5FA000:
	incsrc "Tables/MasterPalette.asm"

DATA_5FFA5E:
	dw $0000,$0000,$0000,$401F,$0000,$0000,$0000,$401F
	dw $0000,$0000,$0000,$401F,$0000,$0000,$0000,$401F
	dw $0000,$0000,$0000,$1800,$0000,$0000,$401F,$0000
	dw $0000,$0000,$401F,$0000,$0000,$0000,$401F,$0000
	dw $0000,$0000,$401F,$0000,$0000,$0000,$3000,$1000
	dw $0000,$401F,$0000,$0000,$0000,$401F,$0000,$0000
	dw $0000,$401F,$0000,$0000,$0000,$401F,$0000,$0000
	dw $0000,$3863,$2000,$0000,$401F,$0000,$0000,$0000
	dw $401F,$0000,$0000,$0000,$401F,$0000,$0000,$0000
	dw $401F,$0000,$0000,$0000,$3CA5,$3000,$1000,$401F
	dw $1000,$0000,$0000,$401F,$0000,$0000,$0000,$401F
	dw $0000,$0000,$0000,$401F,$0000,$0000,$0000,$44E7
	dw $3863,$2000,$401F,$2000,$0000,$0000,$401F,$0000
	dw $0000,$0000,$401F,$0000,$0000,$0000,$401F,$0000
	dw $0000,$0000,$4929,$3CA5,$3000,$401F,$3000,$1000
	dw $0000,$401F,$1000,$0000,$0000,$401F,$0000,$0000
	dw $0000,$401F,$0000,$0000,$0000,$518C,$44E7,$3863
	dw $401F,$3863,$2000,$0000,$401F,$2000,$0000,$0000
	dw $401F,$0000,$0000,$0000,$401F,$0000,$0000,$0000
	dw $55CE,$4929,$3CA5,$401F,$3CA5,$3000,$1000,$401F
	dw $3000,$1000,$0000,$401F,$1000,$0000,$0000,$401F
	dw $0000,$0000,$0000,$5A10,$518C,$44E7,$401F,$44E7
	dw $3863,$2000,$401F,$3863,$2000,$0000,$401F,$2000
	dw $0000,$0000,$401F,$0000,$0000,$0000,$5E52,$55CE
	dw $4929,$401F,$4929,$3CA5,$3000,$401F,$3CA5,$3000
	dw $1000,$401F,$3000,$1000,$0000,$401F,$1000,$0000
	dw $0000,$66B5,$5A10,$518C,$401F,$518C,$44E7,$3863
	dw $401F,$44E7,$3863,$2000,$401F,$3863,$2000,$0000
	dw $401F,$2000,$0000,$0000,$6AF7,$5E52,$55CE,$401F
	dw $55CE,$4929,$3CA5,$401F,$4929,$3CA5,$3000,$401F
	dw $3CA5,$3000,$1000,$401F,$3000,$1000,$0000,$7339
	dw $66B5,$5A10,$401F,$5A10,$518C,$44E7,$401F,$518C
	dw $44E7,$3863,$401F,$44E7,$3863,$2000,$401F,$3863
	dw $2000,$0000,$777B,$6AF7,$5E52,$401F,$5E52,$55CE
	dw $4929,$401F,$55CE,$4929,$3CA5,$401F,$4929,$3CA5
	dw $3000,$401F,$3CA5,$3000,$1000,$7BBD,$7339,$66B5
	dw $401F,$66B5,$5A10,$518C,$401F,$5A10,$518C,$44E7
	dw $401F,$518C,$44E7,$3863,$401F,$44E7,$3863,$2000
	dw $7FFF,$777B,$6AF7,$401F,$6AF7,$5E52,$55CE,$401F
	dw $5E52,$55CE,$4929,$401F,$55CE,$4929,$3CA5,$401F
	dw $4929,$3CA5,$3000

if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
	%InsertGarbageData($5FFCE4, incbin, DATA_5FFCE4_YI_U2.bin)
else
	%FREE_BYTES($5FFCE4, 796, $FF)
endif
%BANK_END(<EndBank>)
endmacro
