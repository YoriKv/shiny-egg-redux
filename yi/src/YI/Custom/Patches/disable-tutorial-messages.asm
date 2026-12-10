; @name Disable Tutorial Messages
; @description The three message boxes the game shows once by itself never appear: the first middle ring,
; @description the first flower, and Baby Mario's first fall from Yoshi. Message blocks still show theirs.
; @author Shiny Egg
; @category Skips and Speedups
;
; Each writer shows its message only while its bit of !RAM_YI_Level_TutorialMessageFlagsLo is clear, then
; sets it. Each edit turns the branch taken while the bit is set into a BRA, so the message never shows,
; the bit is never set, and the rest of the writer runs as before.

org CODE_0293FC+$1D							; the middle ring: its touch handling from CODE_029434 still runs
	BRA.b CODE_029434

org CODE_0EB525+$0F							; the flower: it still despawns
	BRA.b CODE_0EB549

org CODE_01C27B+$07							; Baby Mario's star countdown: its tick has been queued and
	BRA.b CODE_01C29D						; the frame goes on at CODE_01C29D
