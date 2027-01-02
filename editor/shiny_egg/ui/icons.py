"""The marks the editor draws, as codepoints in the two bundled icon fonts.

Qt-free, so a table can name a button's face as plain data beside its action;
:mod:`shiny_egg.ui.icon_font` draws them. :class:`Icon` is Material Symbols
Outlined, subset by ``packaging/subset_icon_font.py``; :class:`PadIcon` is
PromptFont, compiled by ``packaging/subset_prompt_font.py``. Each script reads
its enum: a new member draws nothing until it is re-run.

A member is named for what the mark is to the editor; the comment carries the
upstream name. Escapes, because the private-use block is invisible in source.
"""

from __future__ import annotations

from enum import Enum


class Icon(Enum):
    """One mark in the bundled font. ``value`` is the character to draw."""

    # The layer toggles: a framed numeral, which is what tells 2 from 3.
    LAYER_1 = "\ue3d0"  # filter_1
    LAYER_2 = "\ue3d1"  # filter_2
    LAYER_3 = "\ue3d2"  # filter_3

    # The backdrop toggle: a fading field, the gradient behind the layers.
    BACKGROUND_COLOR = "\ue3e9"  # gradient

    # The sprite toggle: a face, the one mark that reads as a creature.
    SPRITES = "\ue24e"  # mood

    # The grid's two lattices: a strip divided into screens, then into cells.
    SCREENS = "\ue8ec"  # view_column
    CELLS = "\ue3ec"  # grid_on

    # The per-kind editing switches: a block for the level's objects; a
    # whole figure for the sprites, not the toggle's face; each framed for
    # its outlines; a door for the screen exits; boxes joined by a line, as
    # the canvas draws a track, for the autoscrollers.
    OBJECTS = "\uf720"  # deployed_code
    OBJECT_OUTLINES = "\ue9fe"  # view_in_ar
    SPRITE_EDITING = "\ue7fd"  # person
    SPRITE_OUTLINES = "\uf8a6"  # frame_person
    EXITS = "\ue77c"  # door_open
    AUTOSCROLLERS = "\uebbb"  # polyline

    # The collision overlay: ground in profile, what the player stands on.
    COLLISION = "\ue564"  # terrain

    REROLL = "\ueb40"  # casino - a die, for the decorations' new seed

    # The header's matching palettes: a painter's palette, colors to choose.
    PALETTE = "\ue40a"  # palette

    # The canvas's vector badges (``shiny_egg.badges.Symbol``): a fault, a
    # flag where the world map puts Yoshi in, an arrow into a bracket where a
    # warp lands, and the arrows a variant or a generator points by.
    FAULT = "\ue645"  # priority_high
    FLAG = "\uf40f"  # flag_2
    ARRIVAL = "\uea77"  # login
    UP = "\ue5d8"  # arrow_upward
    DOWN = "\ue5db"  # arrow_downward
    LEFT = "\ue5c4"  # arrow_back
    RIGHT = "\ue5c8"  # arrow_forward
    UP_LEFT = "\uf1e2"  # north_west
    UP_RIGHT = "\uf1e1"  # north_east
    DOWN_LEFT = "\uf1e5"  # south_west
    DOWN_RIGHT = "\uf1e4"  # south_east
    CLOCKWISE = "\ue5d5"  # refresh - drawn mirrored for counterclockwise


class PadIcon(Enum):
    """One SNES button's mark in the bundled controller font, PromptFont.

    Named alike to :class:`~shiny_egg.play_request.Buttons`, so a button finds
    its mark by name. The two faces do not collide: Material Symbols sits in
    the private-use block, these at real Unicode arrows outside it.

    **The face buttons take the glyph for their position, not their letter.**
    PromptFont's diamond is named for the modern Nintendo and Xbox pad, whose
    top is Y and left is X; a SNES pad puts X on top, Y on the left, A on the
    right and B below. So each member below is the glyph at its button's place
    on a SNES pad, and the upstream name in its comment reads like another.
    """

    UP = "\u219f"  # dpad-up
    DOWN = "\u21a1"  # dpad-down
    LEFT = "\u219e"  # dpad-left
    RIGHT = "\u21a0"  # dpad-right

    X = "\u21a5"  # gamepad-y: the top of the diamond
    Y = "\u21a4"  # gamepad-x: the left
    A = "\u21a6"  # gamepad-b: the right
    B = "\u21a7"  # gamepad-a: the bottom

    L = "\u219c"  # nintendo-left-shoulder
    R = "\u219d"  # nintendo-right-shoulder
    SELECT = "\u21f7"  # gamepad-select
    START = "\u21f8"  # gamepad-start
