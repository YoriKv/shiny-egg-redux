; @name Example: Flutter Kick
; @description The worked example of a patch: a flutter starts with a burst at each of Yoshi's feet, and
; @description it pops instead of whirring. Read the file top to bottom to learn the format.
; @author Shiny Egg
; @category Examples
;
; A patch's tunables are !defines at its top. Its labels and defines are global, so each carries the
; patch's prefix, here Example_.

!Example_FlutterSound = !Define_YI_SoundID3B_Pop			; the flutter's sound: any !Define_YI_SoundID...
!Example_FlutterStarted = $000176|!SRAMBankBaseAddress		; set by the GSU as a flutter starts; the game only clears it

; --- 1. An in-place edit ----------------------------------------------------------------------------------
; org <label>+$<offset> rewrites the game's own bytes. Name the label, never the address: +$17 is the
; operand of CODE_0BCDC9's IBT R0, #!Define_YI_SoundID37_FlutterJump, the sound of each flap.

org CODE_0BCDC9+$17
	db !Example_FlutterSound

; --- 2. New 65816 code ------------------------------------------------------------------------------------
; New code goes between %patchcode() and %endpatchcode(), in the default freespace region, and a hijack (3) reaches
; it. Name game RAM and registers by their !RAM_YI_* / !EXRAM_YI_* / !REGISTER_* defines, and game routines
; by their labels. JSLed, so it ends in RTL.

%patchcode()
Example_FlutterKick:							; M=16, X=8
	LDA.w !Example_FlutterStarted|!EXRAMBankMirror
	BEQ.b .done
	STZ.w !Example_FlutterStarted|!EXRAMBankMirror
	LDX.b #Example_FeetFx>>16					; (6) the GSU finds Yoshi's feet
	LDA.w #Example_FeetFx
	JSL.l !RAM_YI_Global_BeginSuperFXProcessingRt
	LDA.w #!Example_FlutterSound
	JSL.l CODE_push_sound_queue
	LDX.b #Example_BurstOffsets_end-Example_BurstOffsets-2
.burst
	LDA.w !REGISTER_SuperFX_R1_PLOTXCoordinateLo
	CLC
	ADC.l Example_BurstOffsets,x					; long: the data bank is the game's
	STA.b $00
	LDA.w !REGISTER_SuperFX_R2_PLOTYCoordinateLo
	STA.b $02
	LDA.w #!Define_YI_AmbSpr1E6					; the stomp burst
	JSL.l CODE_03B577						; spawns ambient sprite A at $00, $02
	DEX
	DEX
	BPL.b .burst
.done
	RTL
%endpatchcode()

; --- 3. A hijack, into a bank's own freespace ------------------------------------------------------------------
; A hijack overwrites whole instructions and replays them. A JSR or JMP.w stays in its bank, so code it
; reaches goes in that bank's freespace, %patchcode_in(<bank>). Those regions are small: keep that code short.

org CODE_04F6A2+$1C							; after the player's GSU routine: push its sound
	JMP.w Example_PlayerTail

%patchcode_in($04)
Example_PlayerTail:
	JSL.l Example_FlutterKick
	LDA.w !EXRAM_YI_Global_SuperFXSoundIDLo|!EXRAMBankMirror	; the three replaced instructions
	BEQ.b .quiet
	JSL.l CODE_push_sound_queue
.quiet
	JMP.w CODE_04F6C7
%endpatchcode()

; --- 4. Data ----------------------------------------------------------------------------------------------
; %patchdata() and %endpatchdata() place data as %patchcode() places code.

%patchdata()
Example_BurstOffsets:							; each burst's X from Yoshi's feet
	dw -$0010, $0010
.end
%endpatchdata()

; --- 5. A hook in the GSU's code --------------------------------------------------------------------------
; GSU code is written under arch superfx, then back to arch 65816. The GSU runs the instruction after a jump
; or branch before it lands (the delay slot), so IWT R15 takes a NOP. IWT R15 stays in its bank, so the stub
; goes in the hook's bank's freespace, %patchfx_in(<bank>).

arch superfx
org CODE_0BCDA4								; INC R3 / FROM R3 / OR R8 / SMS: the flutter starts
	IWT R15, #Example_FlutterStartFx : NOP
	NOP
	NOP
arch 65816

%patchfx_in($0B)
Example_FlutterStartFx:
	INC R3									; the four replaced instructions
	FROM R3
	OR R8
	SMS (!EXRAM_YI_Player_CurrentFlutterState&$FFFF), R0
	SMS (!Example_FlutterStarted&$FFFF), R0				; the new state, never 0: the 65816's cue
	IWT R15, #CODE_0BCDAA : NOP

; --- 6. A GSU routine the 65816 launches ------------------------------------------------------------------
; The 65816 launches it by its label through !RAM_YI_Global_BeginSuperFXProcessingRt, X its bank (2). It ends
; in STOP, and the 65816 reads what it leaves in its registers as !REGISTER_SuperFX_R*.

Example_FeetFx:								; out: R1, R2 Yoshi's feet
	LMS R1, (!EXRAM_YI_Player_XPosLo&$FFFF)
	LMS R0, (!EXRAM_YI_Player_YPosLo&$FFFF)
	IBT R2, #$18
	TO R2
	ADD R2
	STOP
	NOP
%endpatchfx()

; --- 7. Rules ---------------------------------------------------------------------------------------------
; asar's freecode, freedata, freespace and autoclean are refused: new bytes go in patch freespace.
; Patches apply in order, and a later patch's writes win over an earlier one's.
; `uv run yi symbol <label or address>` says what lives where; `uv run yi xref <label>` who uses it.
