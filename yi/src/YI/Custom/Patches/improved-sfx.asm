; @name Improved SFX
; @description Replaces some grating sound effects with gentler ones: the mouse squeak, the pulleys' squeak
; @description and the star countdown's low-stars alarm; silences the chained spike ball's clank and Yoshi's
; @description steps on ice. From Trisma's No Crying, Improved SFX and Red Coins.
; @author Trisma
; @category Sound
;
; https://www.romhacking.net/hacks/3945/
;
; Each site is an LDA.w #<sound> before JSL CODE_push_sound_queue, unless it says otherwise. The tunables
; take any !Define_YI_SoundID...; !ImprovedSFX_IceStep is a byte and 0 plays nothing.

!ImprovedSFX_Squeak = !Define_YI_SoundID5A_PulleySqueak			; for !Define_YI_SoundID75_LitterMouserSqueak
!ImprovedSFX_Pulley = !Define_YI_SoundID1B_MaceTick			; for !Define_YI_SoundID5A_PulleySqueak
!ImprovedSFX_StarCountdownLow = !Define_YI_SoundID57_LoseStarsTimerAbove10	; for !Define_YI_SoundID58_LoseStarsTimerUnder10
!ImprovedSFX_IceStep = !Define_YI_SoundID00_None			; for !Define_YI_SoundID75_LitterMouserSqueak

; --- The squeak -------------------------------------------------------------------------------------------

org CODE_02B9F4+$05							; the hanging Grinder that throws ($1A7)
	LDA.w #!ImprovedSFX_Squeak

org CODE_0CA396+$12							; Little Mouser ($030)
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CA43D+$25
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CA534+$07
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CA616+$21
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CA6C2+$09
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CA732+$06
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CA7FC+$09
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CA8E3+$10
	LDA.w #!ImprovedSFX_Squeak

org CODE_0CAAA6+$21							; Little Mouser exiting its nest ($033)
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CACE8+$19
	LDA.w #!ImprovedSFX_Squeak
org CODE_0CB1CF+$35
	LDA.w #!ImprovedSFX_Squeak

org CODE_0CB3D5+$0A							; Little Skull Mouser ($1A3)
	LDA.w #!ImprovedSFX_Squeak

org CODE_0F8FE8+$44							; the sparrow ($191)
	LDA.w #!ImprovedSFX_Squeak

org CODE_11BBB0+$17							; the seed-spitting bandit ($1B7)
	LDA.w #!ImprovedSFX_Squeak

org CODE_11C6BA+$0C							; the seed-spitting bandit, phase 2 ($1B9)
	LDA.w #!ImprovedSFX_Squeak

; --- Ice --------------------------------------------------------------------------------------------------
; DATA_0AF7E1 is a byte per !EXRAM_YI_Player_GroundTypeLo: the player's GSU code queues a non-zero entry as
; the sound of each step, as !EXRAM_YI_Player_RunAnimStateLo comes round to 0. Ground type 3 is ice.

org DATA_0AF7E1+$03
	db !ImprovedSFX_IceStep

; --- Pulleys ----------------------------------------------------------------------------------------------

org CODE_01AEA9+$08							; Boo Guy operating a pulley ($10D), every 4th frame
	LDA.w #!ImprovedSFX_Pulley

org CODE_0D97C3+$10							; the pulley of a spiked log ($127)
	LDA.w #!ImprovedSFX_Pulley

; --- The chained spike ball -------------------------------------------------------------------------------

org CODE_0D8CFA+$09							; Chained Spike Ball ($10C), every 4th frame: its clank
	LDA.w #$0000							; and the push, replaced
	NOP #4

; --- The star countdown -----------------------------------------------------------------------------------
; The in-level frame, at CODE_01C260, queues the countdown's tick while $0389 is set: one sound while
; !RAM_YI_Level_StarTimerLo is above !Define_YI_Level_MaxRegenStarTimerThreshold, another at or below it.
; This makes the low one the high one.

org CODE_01C260+$18
	LDA.w #!ImprovedSFX_StarCountdownLow
