;#############################################################################################################
;# AddedGraphics/Offsets.asm -- each added graphics file's offset in the MSU-1 data file, none.
;#
;# %ADDED_GRAPHICS_ROWS() (Features/AddedGraphics.asm) includes this from the include path in a build with
;# Expandable graphics and MSU-1 data both on, and writes each declared file's row as a file row over its
;# offset. A build that declares a file writes its own into its output directory
;# (yi_tools/added_graphics.py), a define a file:
;#
;#	!AddedGraphics_Offset_LZ16_BB = $000010
;#	!AddedGraphics_Offset_LZ2_ADDED_BE = $001012
;#############################################################################################################
