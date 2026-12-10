; @name No Crying
; @description Baby Mario no longer cries: off Yoshi, his crying sound is never played. From Trisma's No
; @description Crying, Improved SFX and Red Coins.
; @author Trisma
; @category Sound
;
; https://www.romhacking.net/hacks/3945/ (its code edit only; the hack's graphics are not ported)
;
; Off Yoshi, Baby Mario's state CODE_06C591 picks his next frame in CODE_06C639 each time his frame timer
; runs out, and queues !Define_YI_SoundID44_MarioCrying on frame $24. This drops the sound and keeps the
; frame.

org CODE_06C639+$15
	LDA.w #$0000							; the sound's load and push, replaced
	NOP #4
