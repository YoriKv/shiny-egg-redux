; YI-local SNES-side macros (restored from v1.2 framework).
; v1.4 replaced %InsertNextPreCompiledCodeBlock with %ReadPreCompiledFilePointers
; (different file format & semantics), and changed %SetNextPreCompiledCodePointer
; from an auto-counter to an explicit-index protocol. YI's .bin files use the
; v1.2 linked-list pointer format, so we keep the v1.2 macros locally.
;
; %YI_SetNextPreCompiledCodePointer is prefixed to avoid colliding with the
; v1.4 framework's same-named macro in Global_Macros.asm.

;---------------------------------------------------------------------------

macro YI_SetNextPreCompiledCodePointer(Label, Define, File)
if !FileType != !FileType_InitializeROM
	if getfilestatus("<File>") == $00
		if filesize("<File>") != $00
			if defined("<Define>Pointers") == !FALSE
				!Max<Define>Pointers #= readfile3("<File>", $000000)
				!<Define>Pointers #= $03
				!<Define>BlockIndex #= readfile3("<File>", $000000)
			endif
			if !<Define>Pointers < !Max<Define>Pointers
				<Label> = readfile3("<File>", !<Define>Pointers)
			else
				error "The Pre-compiled data pointer table for <File> is smaller than the number of labels you're trying to set!"
			endif
			!<Define>Pointers #= !<Define>Pointers+$03
		endif
	else
		error "<File> can't be found or is being used by another program."
	endif
endif
endmacro

;---------------------------------------------------------------------------

macro InsertNextPreCompiledCodeBlock(Address, Define, File)
%InsertMacroAtXPosition(<Address>)
if getfilestatus("<File>") == $00
	if filesize("<File>") != $00
		!TEMP1 #= readfile3("<File>", !<Define>BlockIndex+$03)
		!TEMP2 #= readfile3("<File>", !<Define>BlockIndex+$06)
		incbin "<File>":(!TEMP1)-(!TEMP2)
		if !TEMP1 != $00
			!<Define>BlockIndex #= readfile3("<File>", !<Define>BlockIndex+$06)
		endif
	endif
else
	error "<File> can't be found or is being used by another program."
endif
endmacro

;---------------------------------------------------------------------------

; Fails the assembly of USA V1.1, naming <Feature>, a string: where a feature that builds USA V1.0 only places
; its code or data.
macro FEATURE_USA_V10_ONLY(Feature)
	if !Define_Global_ROMToAssemble&(!ROM_YI_U2) != $00
		error "<Feature> builds USA V1.0 only."
	endif
endmacro

;---------------------------------------------------------------------------

; A run of level files: LevelPools/<Name>.asm, which lists them in the cartridge's order and declares
; !LevelPool_<Name>_Room, the bytes from the run's start to the end of the free bytes after it. With
; Expandable levels on, the build's own ExpandableLevels/<Name>.asm takes its place: the files of the run
; that still fit in it, then any moved there from another run, written by yi_tools/level_layout.py into
; the build's output directory, which the include path reaches. That feature builds USA V1.0 only.

macro LEVEL_DATA_POOL(Name)
	!LevelPool_<Name>_Start #= pc()
	if !Define_YI_Feature_ExpandableLevels == !TRUE
		%FEATURE_USA_V10_ONLY("Expandable levels")
		incsrc "ExpandableLevels/<Name>.asm"
	else
		incsrc "LevelPools/<Name>.asm"
	endif
endmacro

; After the free bytes that close the run: the run and those free bytes end where the room says.
macro LEVEL_DATA_POOL_END(Name)
	assert pc() == !LevelPool_<Name>_Start+!LevelPool_<Name>_Room, "LevelPools/<Name>.asm's room is not the bytes from its run's start to the end of the free bytes after it."
endmacro

; The level files Expandable levels moves into the free bytes at the end of a bank, before the
; %FREE_BYTES that then starts after them. !LevelTail_<Name>_Room, declared in the bank, is those free
; bytes.
macro LEVEL_DATA_TAIL(Name)
	if !Define_YI_Feature_ExpandableLevels == !TRUE
		incsrc "ExpandableLevels/Tail_<Name>.asm"
	endif
endmacro

;---------------------------------------------------------------------------

; The home of a kind of text whose size is fixed: <bytes> from <Address>, the cartridge's. The text before
; this may end anywhere in it, or, moved away by Expandable strings, not start in it at all; the rest is
; filled with $FF, labelled TEXT_FILL_<Name>_start and _end, so what follows stays where it is. Text past
; the home is refused, naming <Name>. The fill is not free bytes: nothing else is placed in it.
; yi_tools/strings_layout.py reads <bytes> from here.

macro TEXT_FILL(Name, Address, bytes)
	if !Define_Global_IgnoreCodeAlignments == !FALSE
		if !ROMBankSplitFlag == !TRUE
			!TextFillEnd #= ((<Address>|!FastROMAddressOffset)^!HiROMAddressOffset)+<bytes>
		else
			!TextFillEnd #= (<Address>|!FastROMAddressOffset|!HiROMAddressOffset)+<bytes>
		endif
		assert pc() <= !TextFillEnd, "<Name> is ", dec(pc()-!TextFillEnd), " bytes over the <bytes> its home has."
		assert pc() >= !TextFillEnd-<bytes>, "<Name>'s home does not start at $<Address>."
		!TextFillBytes #= !TextFillEnd-pc()
#TEXT_FILL_<Name>_start:
		fillbyte $FF : fill !TextFillBytes
#TEXT_FILL_<Name>_end:
	endif
endmacro

; The text Expandable strings places here: ExpandableStrings/<File>.asm, written by
; yi_tools/strings_layout.py into the build's output directory, which the include path reaches. That
; feature builds USA V1.0 only.
macro MOVED_TEXT(File)
	if !Define_YI_Feature_ExpandableStrings == !TRUE
		%FEATURE_USA_V10_ONLY("Expandable strings")
		incsrc "ExpandableStrings/<File>.asm"
	endif
endmacro

;---------------------------------------------------------------------------

; A hook site: stock instructions a feature replaces in place with a call to its own code, padded with NOPs to
; the same bytes, so nothing after it moves. <Bytes> is the stock arm's size, stated once:
;
;	%HOOK_START(<Bytes>)
;	if !Define_YI_Feature_<Name> == !TRUE
;		JSL.l <the feature's routine>
;		%HOOK_PAD()
;	else
;		<the stock instructions>
;	endif
;	%HOOK_END()
;
; %HOOK_START() emits nothing; %HOOK_PAD() emits NOPs up to the site's end and refuses an arm already past it;
; %HOOK_END() refuses a site whose arm is not <Bytes>. Every build runs %HOOK_END(), the stock one included,
; so the byte gate checks the stated size against the stock arm. One site is open at a time.

macro HOOK_START(Bytes)
	assert not(defined("HookSiteEnd")), "A hook site is open; close it with %HOOK_END() first."
	!HookSiteBytes #= <Bytes>
	!HookSiteEnd #= pc()+<Bytes>
endmacro

macro HOOK_PAD()
	assert defined("HookSiteEnd"), "%HOOK_PAD() has no %HOOK_START() before it."
	assert pc() <= !HookSiteEnd, "The hook at $", hex(!HookSiteEnd-!HookSiteBytes, 6), " runs ", dec(pc()-!HookSiteEnd), " bytes past the ", dec(!HookSiteBytes), " its site states."
	!HookSitePad #= !HookSiteEnd-pc()
	if !HookSitePad > 0
		rep !HookSitePad : NOP
	endif
endmacro

macro HOOK_END()
	assert defined("HookSiteEnd"), "%HOOK_END() has no %HOOK_START() before it."
	assert pc() == !HookSiteEnd, "The hook site at $", hex(!HookSiteEnd-!HookSiteBytes, 6), " is ", dec(pc()-(!HookSiteEnd-!HookSiteBytes)), " bytes where %HOOK_START() states ", dec(!HookSiteBytes), "."
	undef "HookSiteEnd"
	undef "HookSiteBytes"
endmacro

;---------------------------------------------------------------------------

; Patch freespace: the free bytes a build's own patches (Custom/Asar_Patches_YI.asm) place new code and data
; in. A fill of a 65816 code bank that no level pool owns opts in by being written %PATCH_FREESPACE, which is
; %FREE_BYTES plus the region's next free address and its end, kept in defines keyed by the bank's number in
; decimal: one freespace region a bank. The largest region is the default. A SuperFX code bank's fill opts in
; the same way in its own pass (SuperFX_Macros_YI.asm), which reaches this one through
; %SUPERFX_PATCH_FREESPACE; the largest of those is the SuperFX default, and none is ever the default.
;
; In a patch, new code goes between %patchcode() and %endpatchcode(), in the default freespace region, or
; between %patchcode_in(<bank>) and %endpatchcode() for code a JSR must reach; %patchdata() and
; %endpatchdata() are the same for data. GSU code goes between %patchfx() or %patchfx_in(<bank>) and
; %endpatchfx(), which assemble it under arch superfx and go back to arch 65816. Each block starts where the
; last one in its region ended. A block past its region's end fails the build: by the assert naming the bank
; and the bytes over, or, for a region that ends its bank, by asar's bank-border error at the line that
; crossed it. A region a feature closes (!PatchFreespace_<bank>_Closed, set after Advanced level settings'
; record list, which must stay last) takes no block after that.

macro PATCH_FREESPACE(Address, bytes, fillbyte)
	%FREE_BYTES(<Address>, <bytes>, <fillbyte>)
	!PatchFreespaceBank #= (<Address>>>16)&$7F
	assert not(defined("PatchFreespace_!{PatchFreespaceBank}_End")), "Bank $", hex(<Address>>>16, 2), " has a second patch freespace region."
	!{PatchFreespace_!{PatchFreespaceBank}_End} #= pc()
	!{PatchFreespace_!{PatchFreespaceBank}_Next} #= pc()-(<bytes>-!FreeBytesOver)
	!{PatchFreespace_!{PatchFreespaceBank}_Start} #= pc()-(<bytes>-!FreeBytesOver)
	!{PatchFreespace_!{PatchFreespaceBank}_Run} #= !FreeBytesRun
	!PatchFreespaceBytes #= <bytes>-!FreeBytesOver
	if not(defined("PatchFreespace_Default"))
		!PatchFreespace_Default #= !PatchFreespaceBank
		!PatchFreespace_DefaultBytes #= !PatchFreespaceBytes
	endif
	if !PatchFreespaceBytes > !PatchFreespace_DefaultBytes
		!PatchFreespace_Default #= !PatchFreespaceBank
		!PatchFreespace_DefaultBytes #= !PatchFreespaceBytes
	endif
endmacro

; A SuperFX bank's freespace, from the build's generated SuperFXLabels_YI.asm: <Start> its first free byte, <End>
; one past its last, <Run> the number of the SuperFX pass's free run it is.
macro SUPERFX_PATCH_FREESPACE(Start, End, Run)
	!PatchFreespaceBank #= (<Start>>>16)&$7F
	assert not(defined("PatchFreespace_!{PatchFreespaceBank}_End")), "Bank $", hex(<Start>>>16, 2), " has a second patch freespace region."
	!{PatchFreespace_!{PatchFreespaceBank}_End} #= <End>
	!{PatchFreespace_!{PatchFreespaceBank}_Next} #= <Start>
	!{PatchFreespace_!{PatchFreespaceBank}_Start} #= <Start>
	!{PatchFreespace_!{PatchFreespaceBank}_SuperFXRun} #= <Run>
	!PatchFreespaceBytes #= <End>-<Start>
	if not(defined("PatchFreespace_SuperFXDefault"))
		!PatchFreespace_SuperFXDefault #= !PatchFreespaceBank
		!PatchFreespace_SuperFXDefaultBytes #= !PatchFreespaceBytes
	endif
	if !PatchFreespaceBytes > !PatchFreespace_SuperFXDefaultBytes
		!PatchFreespace_SuperFXDefault #= !PatchFreespaceBank
		!PatchFreespace_SuperFXDefaultBytes #= !PatchFreespaceBytes
	endif
endmacro

macro patchcode_in(Bank)
	assert not(defined("PatchBlockBank")), "A patch block is open; close it with %endpatchcode() or %endpatchfx() first."
	!PatchBlockBank #= (<Bank>)&$7F
	assert defined("PatchFreespace_!{PatchBlockBank}_End"), "Bank $", hex(!PatchBlockBank, 2), " has no patch freespace."
	assert not(defined("PatchFreespace_!{PatchBlockBank}_Closed")), "Bank $", hex(!PatchBlockBank, 2), "'s patch freespace ends with Advanced level settings' record list, which nothing may follow."
	pushpc
	org !{PatchFreespace_!{PatchBlockBank}_Next}
endmacro

macro endpatchcode()
	assert defined("PatchBlockBank"), "%endpatchcode() has no %patchcode() before it."
	assert not(defined("PatchBlockSuperFX")), "A %patchfx() block closes with %endpatchfx()."
	assert pc() <= !{PatchFreespace_!{PatchBlockBank}_End}, "The patch freespace in bank $", hex(!PatchBlockBank, 2), " is ", dec(pc()-!{PatchFreespace_!{PatchBlockBank}_End}), " bytes over."
	!{PatchFreespace_!{PatchBlockBank}_Next} #= pc()
	pullpc
	undef "PatchBlockBank"
endmacro

macro patchcode()
	%patchcode_in(!PatchFreespace_Default)
endmacro

macro patchdata()
	%patchcode_in(!PatchFreespace_Default)
endmacro

macro endpatchdata()
	%endpatchcode()
endmacro

macro patchfx_in(Bank)
	%patchcode_in(<Bank>)
	!PatchBlockSuperFX = 1
	arch superfx
endmacro

macro patchfx()
	assert defined("PatchFreespace_SuperFXDefault"), "No SuperFX bank has patch freespace."
	%patchfx_in(!PatchFreespace_SuperFXDefault)
endmacro

macro endpatchfx()
	assert defined("PatchBlockSuperFX"), "%endpatchfx() has no %patchfx() before it."
	arch 65816
	undef "PatchBlockSuperFX"
	%endpatchcode()
endmacro

; At the end of the main pass, once every block is placed: FREE_BYTES_<n>_claimed at the next free byte of
; each 65816 region a block claimed bytes of, <n> its free run's number, so the symbol file says where the
; run's unclaimed bytes start (yi_tools.symbols.free_runs). A SuperFX region's run is numbered in the SuperFX
; pass, so its claim is FREE_BYTES_SUPERFX_<n>_claimed, in this pass's symbol file all the same.
macro YI_LabelClaimedFreespace()
	!PatchFreespaceBank = 0
	while !PatchFreespaceBank < 128
		if defined("PatchFreespace_!{PatchFreespaceBank}_Start")
			if !{PatchFreespace_!{PatchFreespaceBank}_Next} != !{PatchFreespace_!{PatchFreespaceBank}_Start}
				if defined("PatchFreespace_!{PatchFreespaceBank}_SuperFXRun")
					FREE_BYTES_SUPERFX_!{PatchFreespace_!{PatchFreespaceBank}_SuperFXRun}_claimed = !{PatchFreespace_!{PatchFreespaceBank}_Next}
				else
					FREE_BYTES_!{PatchFreespace_!{PatchFreespaceBank}_Run}_claimed = !{PatchFreespace_!{PatchFreespaceBank}_Next}
				endif
			endif
		endif
		!PatchFreespaceBank #= !PatchFreespaceBank+1
	endwhile
endmacro

; After the last patch: every block closed.
macro PATCH_FREESPACE_CLOSED()
	assert not(defined("PatchBlockBank")), "A patch block has no %endpatchcode() or %endpatchfx()."
endmacro
