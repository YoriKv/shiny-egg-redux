; YI's own SuperFX macros.
; The SuperFX .bin is one entry a bank run: dl base, dl start, dl end, bytes. <start> and <end> are
; offsets into the .bin, and the next entry starts at <end>.

;---------------------------------------------------------------------------

macro SuperFXBankStart(Base)
assert !InBank == !FALSE, "You must put a SuperFXBankEnd macro before calling SuperFXBankStart again!"
	dl $<Base>
	dl FXCODE_<Base>_Start
	dl FXCODE_<Base>_End
	FXCODE_<Base>_Start:
	base $<Base>
	!InBank = !TRUE
endmacro

;---------------------------------------------------------------------------

macro SuperFXBankEnd(Base)
assert !InBank == !TRUE, "You must put a SuperFXBankStart macro before calling SuperFXBankEnd!"
	base off
	FXCODE_<Base>_End:
	!InBank = !FALSE
endmacro

;---------------------------------------------------------------------------

; A patch freespace region in a GSU code bank: the bank's fill, written %PATCH_FREESPACE in place of
; %FREE_BYTES as a 65816 bank's is (SNES_Macros_YI.asm). A define cannot leave this pass, so the region is a
; label instead: PATCH_FREESPACE_<n> beside FREE_BYTES_<n>_end says free run <n> is one. A build with patches
; reads it from this pass's symbol file into the main pass (yi_tools/superfx_exports.py), where
; %SUPERFX_PATCH_FREESPACE declares the region.
macro PATCH_FREESPACE(Address, bytes, fillbyte)
	%FREE_BYTES(<Address>, <bytes>, <fillbyte>)
#PATCH_FREESPACE_!{FreeBytesRun}:
endmacro
