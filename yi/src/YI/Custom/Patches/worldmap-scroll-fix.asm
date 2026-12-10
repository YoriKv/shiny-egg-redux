; @name World Map Scroll Fix
; @description Stops the world-map camera scrolling forever, the map visibly looping, when a level's Yoshi
; @description position on the map has an odd X. Unmodified positions behave as before.
; @author Shiny Egg
; @category Engine Fixes
;
; CODE_17BF63 steps the map camera by 2 toward its target, keeps it even, and stops only when the two are
; equal, which an odd target never is. This rewrites it in place to stop once the two are in the same even
; pair, at most a pixel apart, and to drop the evening. Even targets step exactly as before.

org CODE_17BF63
	REP.b #$30
	LDA.b !RAM_YI_Map_XScrollDestLo
	EOR.b $6D							; the camera
	AND.w #$FFFE							; arrived: in the same even pair
	BEQ.b CODE_17BF7C
	LDX.b $7B							; 0 steps right, 2 left
	LDA.b $6D
	CLC
	ADC.w DATA_17BECE,x
	STA.b $69
	STA.b $6D
	STA.b !RAM_YI_Global_Layer3XPosLo
	assert pc() <= CODE_17BF7C, "World Map Scroll Fix has outgrown the routine it replaces."
	padbyte $EA : pad CODE_17BF7C
