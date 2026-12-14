; The autoscrollers' checkpoints: runs of records x, y, speed, each run closed
; by an end command. The camera's top-left heads for x*16, y*16+$1C at the
; speed, a signed byte; on arriving, CODE_main_autoscroller reads the byte after
; the record: $FE ends the scroll and frees the camera, $FF ends it and keeps
; the camera locked, anything else is the next record's x. A track starts on any
; record (Starts.asm), so tracks may share a run; a comment names each where it
; starts. Unused bytes are $FF at the end; the bank's code follows.
; Included by Banks/Bank03.asm.

DATA_autoscroller_values:
; $1CA
	db $20,$00,$04
	db $30,$00,$04
	db $40,$00,$04
	db $80,$00,$04
	db $FF		; end: keep the camera locked
; $1CB
	db $6E,$60,$06
	db $63,$6A,$08
	db $5B,$6C,$08
	db $3C,$6C,$06
	db $1E,$6C,$05
	db $16,$69,$05
	db $10,$65,$05
	db $0C,$60,$05
	db $09,$57,$05
; $1CC
	db $0A,$4D,$05
	db $10,$45,$05
	db $1A,$36,$05
	db $21,$2D,$05
	db $30,$2B,$08
	db $40,$2E,$06
	db $50,$2F,$05
	db $FF		; end: keep the camera locked
; $1CF
	db $0B,$30,$08
	db $13,$36,$08
	db $1B,$37,$08
	db $23,$39,$08
	db $2A,$3B,$08
	db $41,$3D,$08
	db $4B,$3E,$08
	db $60,$4A,$08
	db $64,$52,$08
	db $66,$5D,$08
	db $6E,$61,$08
	db $71,$67,$08
	db $6E,$6D,$08
	db $64,$70,$08
	db $54,$70,$06
	db $4B,$70,$04
	db $46,$68,$04
	db $41,$5E,$04
	db $41,$53,$04
	db $43,$4D,$04
	db $48,$4B,$06
	db $51,$4C,$08
	db $61,$51,$08
	db $70,$55,$08
	db $82,$58,$06
	db $8B,$59,$04
; $1CD
	db $A0,$59,$08
	db $FF		; end: keep the camera locked
; $1D0
	db $11,$5C,$10
	db $18,$5C,$18
	db $1F,$5D,$20
	db $23,$5F,$1D
	db $30,$62,$14
	db $50,$69,$12
	db $71,$6A,$12
	db $8F,$64,$12
	db $AA,$5F,$12
	db $E0,$5F,$15
	db $FF		; end: keep the camera locked
; $1CE
	db $10,$70,$05
	db $40,$70,$07
	db $70,$70,$09
	db $A0,$70,$0B
	db $FF		; end: keep the camera locked
; $1D1
	db $1A,$50,$05
	db $20,$4E,$05
	db $2C,$50,$05
	db $39,$4E,$05
	db $42,$4A,$05
	db $4D,$49,$05
	db $58,$48,$05
	db $63,$4B,$05
	db $6E,$4E,$05
	db $7E,$4A,$05
	db $8A,$47,$05
	db $95,$44,$05
	db $A2,$43,$05
	db $AE,$41,$05
	db $B9,$3F,$05
	db $C0,$3E,$05
	db $E0,$3E,$05
	db $FF		; end: keep the camera locked
; $1D2
	db $02,$20,$02
	db $02,$19,$03
	db $FE		; end: free the camera
; $1D3
	db $CB,$5A,$06
	db $C0,$5D,$08
	db $B0,$5F,$08
	db $AA,$5D,$08
	db $A6,$5F,$08
	db $98,$6C,$08
	db $88,$6E,$08
	db $80,$67,$06
	db $79,$60,$08
	db $6B,$60,$08
	db $4B,$5A,$08
	db $40,$5D,$08
	db $30,$5F,$08
	db $2A,$5D,$08
	db $26,$5F,$08
	db $18,$6C,$08
	db $08,$6E,$08
	db $00,$67,$08
	db $FE		; end: free the camera
; $1D4
	db $20,$6F,$08
	db $80,$6F,$08
	db $D8,$6F,$08
	db $FF		; end: keep the camera locked
; $1D5's records, which nothing reads: its Init is CODE_init_horizontal_scroll_stop
	db $0C,$70,$08
	db $14,$6E,$08
	db $1E,$70,$08
	db $2A,$6A,$08
	db $2E,$6A,$08
	db $3B,$70,$08
	db $53,$70,$0A
	db $71,$70,$0A
	db $8F,$70,$08
	db $98,$67,$04
	db $8F,$5B,$06
	db $90,$2E,$03
	db $94,$2C,$08
	db $9D,$2C,$08
	db $A6,$2C,$08
	db $AD,$2F,$0A
	db $B6,$36,$08
	db $CA,$36,$08
	db $D4,$3A,$04
	db $E2,$43,$08
	db $F0,$3F,$08
	db $FF		; end: keep the camera locked
