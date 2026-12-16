;#############################################################################################################
;# CustomSprites/Rows.asm -- the rows a build's custom sprites take in the tables a normal sprite's ID
;# indexes, and the bridge of the special sprites' patches: none.
;#
;# Features_YI.asm includes this from the include path. A build given custom sprites writes its own into its
;# output directory (yi_tools/custom_sprites.py), which the include path searches first; Features/Defaults/,
;# this one's folder, is searched last. A macro per table, which %CUSTOM_SPRITE_ROWS(<table>) runs where the
;# table ends, each row a copy of the base's row as the table spells it:
;#
;#	macro CustomSpriteRows_DATA_sprite_inits()
;#		%CUSTOM_SPRITE_ROW(DATA_sprite_inits, 3, 442, $04D, dl, YI_NorSpr113_Snifit_Init)
;#	endmacro
;#
;# CustomSpriteSpecial, which YI_InsertFeatureCode runs, places the special sprite patches' tables and
;# bridge and points the three special dispatches at it.
;#
;# A build's own also defines, per ID it writes pointer rows of, the switch %CUSTOM_SPRITE_INIT reads with
;# Custom sprites off (with it on, every site calls the wrapper):
;#
;#	!CustomSprite_04D = 1
;#############################################################################################################

macro CustomSpriteRows_DATA_sprite_inits()
endmacro

macro CustomSpriteRows_DATA_sprite_mains()
endmacro

macro CustomSpriteRows_DATA_head_bops()
endmacro

macro CustomSpriteRows_DATA_sprite_ridings()
endmacro

macro CustomSpriteRows_DATA_sprite_collision_flags_table()
endmacro

macro CustomSpriteRows_DATA_sprite_terrain_flags_table()
endmacro

macro CustomSpriteRows_DATA_sprite_render_control_table()
endmacro

macro CustomSpriteRows_DATA_sprite_priority_attr_table()
endmacro

macro CustomSpriteRows_DATA_sprite_gravity_table()
endmacro

macro CustomSpriteRows_DATA_sprite_gfx_file_table()
endmacro

macro CustomSpriteRows_DATA_sprite_spit_graphic_table()
endmacro

macro CustomSpriteRows_DATA_enemy_object_data_ptrs()
endmacro

macro CustomSpriteRows_DATA_enemy_special_chr_addrs()
endmacro

macro CustomSpriteSpecial()
endmacro
