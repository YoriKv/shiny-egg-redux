;#############################################################################################################
;# MSU1/Stamp.asm -- the stamp the MSU-1 data file starts with, which the boot check compares.
;#
;# Features/MSU1.asm includes this from the include path: a build with MSU-1 data writes its own into its
;# output directory (yi_tools/msu.py); Features/Defaults/ holds the stamp of a file of no parts.
;#############################################################################################################

	db $59,$49,$4D,$53,$55,$44,$41,$54,$DA,$39,$A3,$EE,$5E,$6B,$4B,$0D
