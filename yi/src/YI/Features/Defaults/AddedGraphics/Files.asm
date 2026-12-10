;#############################################################################################################
;# AddedGraphics/Files.asm -- the graphics files a build with Expandable graphics adds, none.
;#
;# Banks/Bank06.asm and Banks/Bank57.asm include this from the include path, through the macros of
;# Features/AddedGraphics.asm: the first writes the files' rows, the second places their streams.
;# Features/Defaults/, this one's folder, is searched last; an editor project's overlay holds its own at this
;# path, written by yi_tools.added_graphics.fragment, which is also the one reader of it
;# (docs/yi/added-graphics.md). A file, a line, with its raw length and, as the line's comment, its
;# description: the LZ16 files, then the LZ2 files, each ascending by number:
;#
;#	%ADDED_GRAPHICS($BB, $1000) ; Castle wall tiles
;#	%ADDED_LZ2_GRAPHICS($BE, $0800)
;#############################################################################################################
