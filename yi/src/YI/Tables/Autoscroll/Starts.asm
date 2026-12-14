; Each autoscroller's start, a word per sprite from $1CA: the byte offset of its
; first checkpoint from DATA_autoscroller_values, which CODE_init_autoscroller
; reads with the data bank on bank $03. An offset past that table's bytes reads
; on into the bank: with Expandable levels on, into DATA_autoscroller_tail.
; Included by Banks/Bank03.asm.

DATA_autoscroller_indices:
	dw $0000	; $1CA
	dw $000D	; $1CB
	dw $0028	; $1CC
	dw $008C	; $1CD
	dw $00AF	; $1CE
	dw $003E	; $1CF
	dw $0090	; $1D0
	dw $00BC	; $1D1
	dw $00F0	; $1D2
	dw $00F7	; $1D3
	dw $012E	; $1D4
	dw $0138	; $1D5, unread: its Init is CODE_init_horizontal_scroll_stop
