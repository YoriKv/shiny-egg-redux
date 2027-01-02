"""What a new sprite patch opens as (:data:`yi_tools.patches.SPRITE`).

The contract of a sprite routine, said briefly
(``docs/yi/custom-sprites.md``, "A sprite routine's contract"), with a note
under ``init:`` where code spawns the ID and runs the stock Init on it
(:func:`contract`), then code that does something as made, so a new sprite
is seen immediately:

- **for a sprite with no base**, the self-drawn one-tile sprite the build's
  emulator test runs (``yi/tests/test_custom_sprites_build.py``): one OAM
  record at the slot's place;
- **for a clone**, ``init:`` and ``main:`` handing over to the base's own
  routines, each named as the pointer table's row for the base spells it
  in the project's source, after setting the data bank to that routine's
  bank, as the dispatch would: the clone behaves as it did, and its code
  starts where the person's goes. A sprite that keeps its own rows is its
  own base, so they hand over to its own stock routines;
- **for a special sprite**, its own contract, and ``init:`` and ``main:``
  handing over to its stock routines, which end in ``RTS`` in bank ``$03``:
  each pushes the address before ``init_unused_rtl_stub``, an ``RTL`` in that
  bank, and jumps, so the stock ``RTS`` returns through it to the build's
  bridge; for a new command sprite, ``$1F5``-``$1FF``, which has no stock
  routines, ``init:`` and ``main:`` that return.

Qt-free.
"""

from __future__ import annotations

from pathlib import Path

from shiny_egg.project import Project
from yi_tools.custom_sprites import (
    POINTER_ENTRIES,
    SPECIAL_POINTER_ENTRIES,
    SPECIAL_TABLES,
    TABLES,
    CustomSprite,
    special_table_rows,
    spelled,
    table_rows,
)
from yi_tools.patches import NEW_SPECIAL_SPRITE_IDS, SPECIAL_SPRITE_IDS
from yi_tools.sprite_bases_table import SPAWNED_BY
from yi_tools.sprite_spawn_sites import STOCK_INIT_SAID

#: The contract's lines up to ``init:``'s, and the rest.
_CONTRACT_INIT = """\
;
; Sprite code: the game calls this patch's entry points for each sprite of
; the ID its @sprite line names, in place of the rows of its base, if it has
; one. Declare only those you need; at least one.
;
; init:    once, as the sprite spawns. Some of the game's code that spawns
;          a sprite skips its init, and those copies start at main.
"""
_CONTRACT_REST = """\
; main:    each frame it is alive.
; headbop: when the player bops it on the head.
; riding:  each frame it rides on Yoshi.
;
; On entry:
;   A          16-bit
;   X, Y       8-bit
;   X          the sprite's slot, times four (also in $12)
;   Y          the bank byte
;   D          $7960
;   Data bank  this code's own bank
;
; On return, by RTL:
;   A          16-bit
;   X, Y       8-bit
;   X, D       as they were
;   A, Y and the flags are free.
;
; The slot's fields:
;   !EXRAM_YI_Level_NorSpr_<field>|!EXRAMBankMirror,x
;   Only banks $00-$3F map them, so the build places this code below
;   bank $40, and refuses when it cannot.
;
; This file is placed in patch freespace, in a namespace of its own: its code
; needs no org or %patchcode(), and its labels are its own.
"""
#: The contract every sprite patch's template states.
CONTRACT = _CONTRACT_INIT + _CONTRACT_REST
#: Under ``init:``, for an ID some code spawns and runs the stock Init on
#: (:data:`~yi_tools.sprite_spawn_sites.STOCK_INIT_SAID`).
STOCK_INIT_NOTE = """\
;          Some of the game's code that spawns this ID runs the stock
;          sprite's Init on it, not this init:.
"""


def contract(id: int) -> str:
    """:data:`CONTRACT` for sprite ``id``, with :data:`STOCK_INIT_NOTE` where
    code spawns it and runs the stock Init on it."""
    spawns = SPAWNED_BY.get(id, ())
    if not any(STOCK_INIT_SAID in what for _, what in spawns):
        return CONTRACT
    return _CONTRACT_INIT + STOCK_INIT_NOTE + _CONTRACT_REST


#: The contract every special sprite's patch template states.
SPECIAL_CONTRACT = """\
;
; Special sprite code: the game calls this patch's entry points for each
; special sprite of the ID its @sprite line names, in place of its stock
; routines where it has them. Declare only those you need; at least one.
;
; init:  once, as the sprite spawns.
; main:  each frame while it is in a special slot; an autoscroller's main:
;        runs each frame its scroll runs, with D $0000 and Y not a slot.
;
; On entry:
;   A, X, Y    16-bit
;   A, X       (ID - $1B9) * 2
;   Y          its special slot (0, 2, 4 or 6)
;   D          $7960
;   Data bank  $03
;   $00, $02   in init: its record's column and row
;
; On return, by RTL:
;   A, X, Y    16-bit
;   Y, D and the data bank as they were.
;
; To end the sprite, with Y its slot:
;   PEA.w init_unused_rtl_stub-1 : JML CODE_remove_special_spr
;
; This file is placed in patch freespace, in a namespace of its own: its code
; needs no org or %patchcode(), and its labels are its own.
"""

#: A new command sprite's code as made: it spawns and does nothing.
NEW_COMMAND = """\
;
; A new command sprite: this patch is all its code, and an entry point you
; leave out does nothing. As made it spawns, holds a special slot and does
; nothing; put your code before each RTL.

init:
\tRTL

main:
\tRTL
"""

#: A sprite with no base: it draws itself, one 16x16 tile.
SELF_DRAWN = """\
;
; This sprite draws itself: init: sets draw method 2 in its behavior flags,
; and main: writes its one OAM record, eight bytes from $6000 plus the
; offset the OAM pass gives the slot: X and Y on screen, the tile and its
; attributes (vhoopppN), and a word whose bit 1 is a 16x16 tile.

init:
\tLDA.w #$0806\t\t\t; one record, method 2, despawn class 1
\tSTA.w !EXRAM_YI_Level_NorSpr_BehaviorFlags|!EXRAMBankMirror,x
\tRTL

main:
\tREP.b #$10
\tLDY.w !EXRAM_YI_Level_NorSpr_OAMIndex|!EXRAMBankMirror,x
\tLDA.w !EXRAM_YI_Level_NorSpr_XRelativeCamLo|!EXRAMBankMirror,x
\tSTA.w $6000,y
\tLDA.w !EXRAM_YI_Level_NorSpr_YRelativeCamLo|!EXRAMBankMirror,x
\tSTA.w $6002,y
\tLDA.w #$3E64\t\t\t; tile $64, palette 7, priority 3
\tSTA.w $6004,y
\tLDA.w #$0002\t\t\t; 16x16
\tSTA.w $6006,y
\tSEP.b #$10
\tRTL
"""

#: The entry points a clone's template hands to its base.
HANDED = ("init", "main")


def _handed(entry: str, routine: str) -> str:
    return (
        f"{entry}:\n"
        f"\tLDY.b #{routine}>>16\t; the base's routine runs with its own bank\n"
        f"\tPHY\n"
        f"\tPLB\n"
        f"\tJML {routine}\n"
    )


def base_routines(project: Project, base: int) -> dict[str, str]:
    """``base``'s Init and Main as the pointer tables' rows in the project's
    source spell them, by entry point."""
    found = {}
    for table in TABLES:
        entry = POINTER_ENTRIES.get(table.label)
        if entry not in HANDED:
            continue
        text = project.read(Path(table.file)).decode("utf-8")
        found[entry] = table_rows(text, table, table.file)[base]
    return found


def _special_handed(entry: str, routine: str) -> str:
    return (
        f"{entry}:\n"
        f"\tPEA.w init_unused_rtl_stub-1\t; its RTS returns to an RTL in bank $03\n"
        f"\tJML {routine}\n"
    )


def special_routines(project: Project, id: int) -> dict[str, str]:
    """Special sprite ``id``'s Init and Main as the special tables' rows in
    the project's source spell them, by entry point."""
    found = {}
    for table in SPECIAL_TABLES:
        text = project.read(Path(table.file)).decode("utf-8")
        rows = special_table_rows(text, table, table.file)
        found[SPECIAL_POINTER_ENTRIES[table.label]] = rows[
            id - SPECIAL_SPRITE_IDS.start
        ]
    return found


def body(project: Project, sprite: CustomSprite) -> str:
    """The code a new sprite patch for ``sprite`` opens with."""
    if sprite.id in NEW_SPECIAL_SPRITE_IDS:
        return SPECIAL_CONTRACT + NEW_COMMAND
    if sprite.special:
        routines = special_routines(project, sprite.id)
        handed = "\n".join(
            _special_handed(entry, routine) for entry, routine in routines.items()
        )
        return (
            f"{SPECIAL_CONTRACT};\n"
            f"; As made, init: and main: hand over to its stock routines, so the\n"
            f"; sprite behaves as {spelled(sprite.id)} always has; an entry point you\n"
            f"; leave out keeps its stock routine. Put your code before the\n"
            f"; hand-over, keeping A, X and Y, or in its place.\n\n{handed}"
        )
    if sprite.base is None:
        return contract(sprite.id) + SELF_DRAWN
    routines = base_routines(project, sprite.base)
    handed = "\n".join(_handed(entry, routines[entry]) for entry in HANDED)
    whose = (
        f"; As made, init: and main: hand over to its own stock routines, so\n"
        f"; the sprite behaves as {spelled(sprite.id)} always has; an entry point\n"
        f"; you leave out keeps its stock routine. Put your code before the\n"
        f"; hand-over, or in its place.\n"
        if sprite.keeps_own
        else f"; As made, init: and main: hand over to {spelled(sprite.base)}'s own\n"
        f"; routines, so the sprite behaves as its base does: put your code\n"
        f"; before the hand-over, or in its place.\n"
    )
    return f"{contract(sprite.id)};\n{whose}\n{handed}"
