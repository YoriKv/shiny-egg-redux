; The numbers of Yoshi's movement that every Yoshi mode shares (docs/yi/yoshi-movement.md), which
; SuperFX/Banks/Bank0B.asm loads as immediates, all signed bytes.

; Water: speeds are 1/256 pixel a frame, negative upward, and what is added each frame.
!Define_YI_Yoshi_Buoyancy = $F0			; added to the Y speed under the surface, negative (CODE_0BCA2D)
!Define_YI_Yoshi_SurfaceSink = $02		; added at the surface (CODE_0BCA97)
!Define_YI_Yoshi_SurfaceRiseLimit = $D0		; the most upward speed at the surface (CODE_0BCA90)

; Ground pound
!Define_YI_Yoshi_PoundHold = 8		; frames of Down held in the air until one starts, 1-15 (CODE_0BE004)
