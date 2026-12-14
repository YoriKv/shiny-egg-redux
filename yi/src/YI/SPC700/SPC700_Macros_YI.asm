; YI-local SPC700 macros (restored from v1.2 framework, removed in v1.3.0).
; YI's SPC700 .bin files use the original game's upload-stream format
; (size_word, dest_word, payload, ..., 0_word, jump_word), which these macros emit. A block's base is
; any expression asar knows by then: a number, a define of ARAM_Map_YI.asm, or an earlier label.

!SPCDataBlocks = 0

;---------------------------------------------------------------------------

macro SPCDataBlockStart(base)
assert !InBank == !FALSE, "You must put a SPCDataBlockEnd macro before calling SPCDataBlockStart again!"
assert <base> < $10000, "The SNES only has 64 KB of ARAM! Set the base offset to be between $0200 and $FFFF!"
	!SPCDataBlocks #= !SPCDataBlocks+1
	dw SPCDataBlockEnd_!{SPCDataBlocks}-SPCDataBlockStart_!{SPCDataBlocks}
	dw <base>
	base <base>
	SPCDataBlockStart_!{SPCDataBlocks}:
	!InBank = !TRUE
endmacro

;---------------------------------------------------------------------------

macro SPCDataBlockEnd()
assert !InBank == !TRUE, "You must put a SPCDataBlockStart macro before calling SPCDataBlockEnd!"
	SPCDataBlockEnd_!{SPCDataBlocks}:
	base off
	!InBank = !FALSE
endmacro

;---------------------------------------------------------------------------

macro EndSPCUploadAndJumpToEngine(EngineLoc)
assert !InBank == !FALSE, "You can't put a EndSPCUploadAndJumpToEngine in the middle of a data block!"
	dw $0000
	dw <EngineLoc>
endmacro

;---------------------------------------------------------------------------

; A song as source (YI/SPC700/Music/, written by `yi audio source`): the phrase list's loop and end, a
; pattern's eight track pointers ($0000 a silent voice), a track's end, and each voice command $E0-$FA
; by what its handler does (docs/yi/engine-core.md 7). A call names its subroutine by label.

macro PhraseLoop(count, target)
	dw <count>,<target>
endmacro

macro PhraseEnd()
	dw $0000
endmacro

macro Pattern(voice0, voice1, voice2, voice3, voice4, voice5, voice6, voice7)
	dw <voice0>,<voice1>,<voice2>,<voice3>,<voice4>,<voice5>,<voice6>,<voice7>
endmacro

macro SeqEnd()
	db $00
endmacro

macro SeqInstrument(instrument)
	db $E0,<instrument>
endmacro

macro SeqPan(pan)
	db $E1,<pan>
endmacro

macro SeqPanFade(length, pan)
	db $E2,<length>,<pan>
endmacro

macro SeqVibrato(delay, rate, depth)
	db $E3,<delay>,<rate>,<depth>
endmacro

macro SeqVibratoOff()
	db $E4
endmacro

macro SeqMasterVolume(volume)
	db $E5,<volume>
endmacro

macro SeqMasterVolumeFade(length, volume)
	db $E6,<length>,<volume>
endmacro

macro SeqTempo(tempo)
	db $E7,<tempo>
endmacro

macro SeqTempoFade(length, tempo)
	db $E8,<length>,<tempo>
endmacro

macro SeqTranspose(semitones)
	db $E9,<semitones>
endmacro

macro SeqVoiceTranspose(semitones)
	db $EA,<semitones>
endmacro

macro SeqTremolo(delay, rate, depth)
	db $EB,<delay>,<rate>,<depth>
endmacro

macro SeqTremoloOff()
	db $EC
endmacro

macro SeqVolume(volume)
	db $ED,<volume>
endmacro

macro SeqVolumeFade(length, volume)
	db $EE,<length>,<volume>
endmacro

macro SeqCall(target, count)
	db $EF : dw <target> : db <count>
endmacro

macro SeqVibratoFade(length)
	db $F0,<length>
endmacro

macro SeqPitchEnvelopeTo(delay, length, semitones)
	db $F1,<delay>,<length>,<semitones>
endmacro

macro SeqPitchEnvelopeFrom(delay, length, semitones)
	db $F2,<delay>,<length>,<semitones>
endmacro

macro SeqPitchEnvelopeOff()
	db $F3
endmacro

macro SeqFineTune(tune)
	db $F4,<tune>
endmacro

macro SeqEchoOn(voices, left, right)
	db $F5,<voices>,<left>,<right>
endmacro

macro SeqEchoOff()
	db $F6
endmacro

macro SeqEchoParams(delay, feedback, fir)
	db $F7,<delay>,<feedback>,<fir>
endmacro

macro SeqEchoVolumeFade(length, left, right)
	db $F8,<length>,<left>,<right>
endmacro

macro SeqPitchSlide(delay, length, note)
	db $F9,<delay>,<length>,<note>
endmacro

macro SeqDrumBase(base)
	db $FA,<base>
endmacro
