; The three lines of the SCORE box of the bonus game Scratch and Match, BG2
; tilemap words, two rows of seven each, which CODE_10BCDD queues through
; DATA_10BC80 as the line won flashes. The screen's tilemap file holds the
; same lines, but for line 3's twelfth word, $14DB there. The editor rewrites
; the words.
; Included by Banks/Bank10.asm.

DATA_scratch_and_match_score_3:
	dw $0A50,$0A51,$0CFC,$0A62,$0CCB,$0EE0,$0EE1,$0A60
	dw $0A61,$0A52,$0A64,$0CDB,$0EF0,$0EF1

DATA_scratch_and_match_score_2:
	dw $0A50,$0A51,$0CFC,$0A62,$0CC8,$0EE0,$0EE1,$0A60
	dw $0A61,$0A52,$0A63,$0CD8,$0EF0,$0EF1

DATA_scratch_and_match_score_1:
	dw $0A50,$0A51,$0CFC,$0A53,$0CC7,$0EE0,$0EE1,$0A60
	dw $0A61,$0A52,$0A54,$0CD7,$0EF0,$0EF1
