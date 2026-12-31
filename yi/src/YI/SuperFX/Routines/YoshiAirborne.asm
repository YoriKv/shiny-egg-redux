;#############################################################################################################
;# YoshiAirborne.asm -- the flutter and gravity: SuperFX/Banks/Bank0B.asm's code from CODE_0BCD52, whose label
;# the bank has, up to CODE_0BCE5A, which it runs on into.
;#
;# The bank includes it once a build: at CODE_0BCD52, or with Advanced level Yoshi settings on, whose LMs are
;# longer than the immediates, at CODE_YoshiModes_Airborne in its patch freespace, so the labels here are there
;# (docs/yi/yoshi-movement.md#yoshi-modes).
;#############################################################################################################

	SMS ($A8), R6
	DEC R3
	BPL CODE_0BCD74 : INC R3
	LMS R0, ($72)
	LMS R7, ($84)
	AND R7
	BEQ CODE_0BCD6B : NOP
	LMS R0, ($1E6)
	SUB #8
	BCC CODE_0BCD6F : NOP
CODE_0BCD6B:
	IWT R15, #CODE_0BCE0A : NOP

CODE_0BCD6F:
	IBT R3, #$01
	SMS ($D2), R3
CODE_0BCD74:
	LMS R0, ($1E6)
	DEC R0
	BPL CODE_0BCD6B : NOP
	LMS R0, ($AE)
	DEC R0
	BMI CODE_0BCD88 : INC R0
	IBT R7, #$10
	SUB R7
	BNE CODE_0BCDFA : NOP
CODE_0BCD88:
	LMS R0, ($C2)
	DEC R0
	BPL CODE_0BCDFA : DEC R3
	BNE CODE_0BCDAA : INC R3
	%YOSHI_MODE_WORD(R0, FlutterStartSpeed)
	SUB R2
	BPL CODE_0BCE0A : NOP
	LMS R0, ($84)
	AND R1
	BNE CODE_0BCDA4 : NOP
	IWT R15, #CODE_0BCE24 : NOP

CODE_0BCDA4:
	INC R3
	FROM R3
	OR R8
	SMS ($D2), R0
CODE_0BCDAA:
	LMS R0, ($84)
	AND R1
	BEQ CODE_0BCDFA : NOP
	LMS R0, ($AE)
	IBT R7, #$10
	SUB R7
	BNE CODE_0BCDBE : NOP
	IWT R15, #CODE_0BCECA : NOP

CODE_0BCDBE:
	%YOSHI_MODE_WORD(R0, FlutterEndSpeed)
	MOVES R8, R8
	BPL CODE_0BCDC9 : NOP
	%YOSHI_MODE_WORD(R0, ExtendedFlutterEndSpeed)
CODE_0BCDC9:
	SUB R2
	BPL CODE_0BCDFA : NOP
	LMS R0, ($1D4)
	LOB
	BNE CODE_0BCDE9 : INC R0
	INC R0
	SBK
	INC R3
	FROM R3
	SUB #8
	BCC CODE_0BCDE4 : INC R3
	IBT R3, #$04
	IBT R0, #!Define_YI_SoundID37_FlutterJump
	SMS ($7A), R0
CODE_0BCDE4:
	FROM R3
	OR R8
	SMS ($D2), R0
CODE_0BCDE9:
	IWT R0, #$FEF0
	ADD R2
	BPL CODE_0BCDF1 : NOP
	SUB R0
CODE_0BCDF1:
	LSR
	LSR
	LSR
	NOT						; R0 = -R0-1
if !Define_YI_Feature_AdvancedLevelYoshiSettings == !TRUE
	LM R7, (!EXRAM_YI_YoshiMode_FlutterLift&$00FFFF)
	INC R7
else
	IBT R7, #(!Define_YI_Yoshi_FlutterLift+$01)&$FF
endif
	BRA CODE_0BCE27 : ADD R7

CODE_0BCDFA:
	IBT R3, #$00
	SMS ($D2), R3
	%YOSHI_MODE_BYTE(R0, ReflutterDelay)
	SMS ($1E6), R0
	IWT R0, #$0006
	SMS ($C0), R0
CODE_0BCE0A:
	LMS R0, ($1DC)
	DEC R0
	BPL CODE_0BCE27 : SUB R0
	IBT R7, #$40
	LMS R0, ($AE)
	SUB #2
	BEQ CODE_0BCE27 : FROM R7
	%YOSHI_MODE_BYTE(R7, GravityHeld)
	LMS R0, ($84)
	AND R1
	BNE CODE_0BCE27 : FROM R7
CODE_0BCE24:
	%YOSHI_MODE_WORD(R0, GravityReleased)
CODE_0BCE27:
	TO R2
	ADD R2
	BMI CODE_0BCE57 : NOP
	%YOSHI_MODE_WORD(R0, FallSpeedLimit)
	SUB R2
	BCS CODE_0BCE35 : ADD R2
	MOVE R2, R0
CODE_0BCE35:
	MOVES R5, R5
	BEQ CODE_0BCE57 : FROM R3
	SUB #2
	BCS CODE_0BCE57 : NOP
	IWT R7, #$0008
	FROM R5
	SUB R7
	BCS CODE_0BCE54 : NOP
	LMS R0, ($1D4)
	LOB
	BNE CODE_0BCE54 : NOP
	INC R5
	IBT R0, #$08
	SMS ($1D4), R0
CODE_0BCE54:
	SMS ($C0), R5
CODE_0BCE57:
	SMS ($AA), R2
