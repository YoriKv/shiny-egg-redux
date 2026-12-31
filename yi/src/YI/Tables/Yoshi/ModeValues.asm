; The numbers of the default Yoshi mode, which an added mode has its own of (docs/yi/yoshi-movement.md).
; SuperFX/Banks/Bank0B.asm loads them as immediates. Speeds are 1/256 pixel a frame, negative upward; gravity
; and lift are what a frame adds to the Y speed.

; Jump
!Define_YI_Yoshi_JumpSpeed = $FB60		; the Y speed a jump starts at (CODE_0BE090)
!Define_YI_Yoshi_JumpXSpeedLimit = $0300	; the most X speed, either way, a jump starts with (CODE_0BE0D0)

; Gravity
!Define_YI_Yoshi_GravityHeld = $0028		; with jump held, $00-$7F (CODE_0BCE0A)
!Define_YI_Yoshi_GravityReleased = $00A0	; with jump not held (CODE_0BCE24)
!Define_YI_Yoshi_FallSpeedLimit = $0400		; the most Y speed gravity gives (CODE_0BCE27)

; Flutter
!Define_YI_Yoshi_FlutterStartSpeed = $0160	; a flutter starts once he falls faster (CODE_0BCD88)
!Define_YI_Yoshi_FlutterLift = $FFF0		; what a flutter adds to the Y speed, $FF80-$FFFF (CODE_0BCDF1)
!Define_YI_Yoshi_FlutterEndSpeed = $FE80	; a flutter ends once he rises this fast (CODE_0BCDBE)
!Define_YI_Yoshi_ExtendedFlutterEndSpeed = $FD40	; the same while !EXRAM_YI_Player_ExtendedFlutterFlag is set
!Define_YI_Yoshi_ReflutterDelay = $0012		; frames from a flutter's end to the next, $00-$7F (CODE_0BCDFA)

; Water
!Define_YI_Yoshi_WaterJumpSpeed = $FB80		; the Y speed of a jump out at the surface (CODE_0BCA50)
!Define_YI_Yoshi_WaterRiseLimit = $FF00		; the most upward speed in water (CODE_0BCA99)
!Define_YI_Yoshi_WaterEntryLimit = $0280	; the most Y speed he enters water with (CODE_0BCB8E)

; Ground pound
!Define_YI_Yoshi_PoundFallSpeed = $0800		; the Y speed of the fall (CODE_0BC930)
