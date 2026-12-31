"""Features: what a build may have that the cartridge has not.

A **feature** is a section of the disassembly that is assembled only when a
build asks for it. The asm sits behind an asar define whose default, off, is
declared once in ``YI/Features/Features_YI.asm``; a build switches the feature
on by handing asar that define (:func:`build_defines`), so a build given none
is the stock cartridge. The same id reaches the compile step
(:func:`yi_tools.packed.compile_assets`), for a feature that also changes how
an asset is compiled.

**A feature is a declaration**: its id, the words a person reads, a technical
paragraph for whoever asks, the defines that switch it on, and the features
it is built on or cannot be combined with, and the cartridge RAM it needs.
:attr:`Feature.described` is the
plain words in reading order, which every surface renders rather than
assembling its own; :attr:`Feature.technical` is offered apart. What
switching one costs a project is the editor's (``shiny_egg.features``);
nothing here knows what a project is.

**A feature identifies itself in an image**: the module that defines it
provides ``identify(rom)``, a :class:`yi_tools.foreign.Identified`, named in
:data:`IDENTIFIED_BY`; one that cannot be told surely is in
:data:`IDENTIFIES_NONE` with why (:func:`identification`).
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from importlib import import_module
from typing import TYPE_CHECKING

from yi_tools.cartridge_ram import RAM_SIZES, STOCK_RAM, ram_name

if TYPE_CHECKING:
    from yi_tools.foreign import Identified, Rom

#: What a feature or patch id may look like: a file name on every platform, a
#: token in JSON, in generated asm, on a command line and in a message.
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class FeatureError(Exception):
    """A feature that is not declared, or a set of them that cannot be built."""


@dataclass(frozen=True)
class Feature:
    #: As stored in a project and named on the command line.
    id: str
    #: The capability, in the words someone would pick it by: a noun phrase a
    #: caller punctuates, so no period.
    name: str
    #: A sentence or two for whoever is deciding whether to switch it on, in
    #: plain words. Prose, ending in a period.
    detail: str
    #: The asar defines that switch it on, as ``(name, value)``.
    defines: tuple[tuple[str, str], ...] = ()
    #: Features that must be on with it.
    requires: tuple[str, ...] = ()
    #: Features it cannot be combined with. Either side naming the other
    #: refuses the pair (:func:`conflicting`).
    conflicts: tuple[str, ...] = ()
    #: What it lets a person do, a phrase each; no period.
    enables: tuple[str, ...] = ()
    #: How it works and what it costs, for whoever asks: empty, or prose
    #: ending in a period. Not part of :attr:`described`.
    technical: str = ""
    #: The least cartridge RAM it needs, in KB, one of
    #: :data:`~yi_tools.cartridge_ram.RAM_SIZES`. A build with less is
    #: refused (:func:`checked_ram`), and a project that has the feature on
    #: has at least this.
    cartridge_ram: int = STOCK_RAM

    def __post_init__(self) -> None:
        """Refuse a declaration that would not render."""
        if not ID_PATTERN.match(self.id):
            raise FeatureError(
                f"{self.id!r} is not a usable feature id: lowercase letters, "
                f"digits, '-' and '_', starting with a letter or digit"
            )
        phrases = (
            ("name", self.name),
            *(("enables", text) for text in self.enables),
        )
        for field, text in phrases:
            if not text:
                raise FeatureError(f"{self.id} has an empty {field}")
            if text.endswith("."):
                raise FeatureError(
                    f"{self.id}'s {field} ends in a period; it is a phrase "
                    f"a caller punctuates"
                )
        if not self.detail.endswith("."):
            raise FeatureError(f"{self.id}'s detail is prose and ends in a period")
        if self.technical and not self.technical.endswith("."):
            raise FeatureError(f"{self.id}'s technical is prose and ends in a period")
        if self.cartridge_ram not in RAM_SIZES:
            raise FeatureError(
                f"{self.id} needs {self.cartridge_ram} KB of cartridge RAM, which "
                f"is not a size a build has"
            )

    def on(self, features: Iterable[str]) -> bool:
        """Whether ``features``, the ids a build has on, holds this one."""
        return self.id in features

    @property
    def opening(self) -> str:
        """The first sentence of :attr:`detail`, for a tooltip."""
        return self.detail.split(". ")[0].removesuffix(".") + "."

    @property
    def described(self) -> tuple[str, ...]:
        """This feature as a reader is shown it, a paragraph each, under a
        title the surface gives it: the detail, what it enables
        as one paragraph of ``- `` lines, then what it is built on, what it
        cannot be combined with and the cartridge RAM it needs past the
        original's. :attr:`technical` is the surface's to offer apart."""
        paragraphs = [self.detail]
        if self.enables:
            paragraphs.append("\n".join(f"- {text}" for text in self.enables))
        if self.requires:
            paragraphs.append(f"Built on: {_names(self.requires)}")
        if against := conflicting(self.id):
            paragraphs.append(f"Conflicts with: {_names(against)}")
        if self.cartridge_ram > STOCK_RAM:
            paragraphs.append(f"Needs cartridge RAM: {ram_name(self.cartridge_ram)}")
        return tuple(paragraphs)


EXPANDABLE_GRAPHICS = Feature(
    id="expandable-graphics",
    name="Expandable graphics",
    detail="Lets edited graphics and tilemaps grow as large as free space allows.",
    enables=(
        "Edited graphics files and tilemaps can grow",
        "New graphics files and tilemaps can be added",
    ),
    technical=(
        "Without this, an edited graphics file or tilemap cannot take more room than "
        "the original, and a build fails once one does. With it, the game's graphics "
        "are packed tighter and the free space after them is opened up for edited "
        "files to grow into. The game looks and plays the same."
    ),
    defines=(("Define_YI_Feature_ExpandableGraphics", "1"),),
)

EXPANDABLE_LEVELS = Feature(
    id="expandable-levels",
    name="Expandable levels",
    detail="Lets levels grow as large as free space allows.",
    enables=(
        "Level data is managed automatically to fit available free space",
        "Fix structural issues with some stock levels to make them editable",
        "Levels can be deleted in Project > Levels to clear out room",
        "Autoscroll tracks can grow",
    ),
    technical=(
        "Without this, an edited level can grow only by the few free bytes after it, "
        "and a build fails once it outgrows them. With it, levels that no longer fit "
        "move to the free space at the end of the cartridge. The game plays the same. "
        "It uses 192 free bytes of bank $03, which leaves patches less room there."
    ),
    defines=(("Define_YI_Feature_ExpandableLevels", "1"),),
)

ADDITIONAL_LEVEL_IDS = Feature(
    id="additional-level-ids",
    name="Additional level IDs",
    detail="Adds 22 empty levels to build in, on top of the game's own.",
    enables=(
        "22 new level IDs for additional levels",
        "Screen exits fix to work with the new IDs",
    ),
    technical=(
        "The levels are $EA-$FF. Without this, a screen exit leads only to the game's "
        "own levels. The game plays the same. Its code uses free bytes of bank $0F, "
        "and the levels' rows of the pointer table 204 free bytes of bank $17, which "
        "leaves patches less room in both."
    ),
    defines=(("Define_YI_Feature_AdditionalLevelIDs", "1"),),
    requires=(EXPANDABLE_LEVELS.id,),
)

EXPANDABLE_STRINGS = Feature(
    id="expandable-strings",
    name="Expandable strings",
    detail="Lets the game's fixed text grow as large as free space allows.",
    enables=(
        "Messages, the intro story, the ending and the credits",
        "The file select's opening text, titles and prompts",
        "The PAL console and controller-error screens",
    ),
    technical=(
        "The text moves to free space in the cartridge, which it shares with the "
        "messages and the level data. The game shows the same text."
    ),
    defines=(("Define_YI_Feature_ExpandableStrings", "1"),),
)

ADVANCED_TITLE_SCREEN_SETTINGS = Feature(
    id="advanced-title-screen-settings",
    name="Advanced title screen settings",
    detail="More control over the title screen, set in Project > Title Screen.",
    enables=(
        "Choose the day or night island for each world's title",
        "Load two more graphics files for the logo and the sky to draw from",
    ),
    technical=(
        "In the original game the title screen shows the day island for Worlds 1-5 "
        "and the night island, with its own sky, colors, objects and song, for World "
        "6. The two added graphics files hold 2bpp tiles. Until a choice is changed "
        "the game looks the same. It uses 74 free bytes of bank $0F and 8 of bank "
        "$00, which leaves patches less room there."
    ),
    defines=(("Define_YI_Feature_AdvancedTitleScreenSettings", "1"),),
)

REMOVE_UNUSED_ASSETS = Feature(
    id="remove-unused-assets",
    name="Remove unused assets",
    detail=(
        "Frees room by leaving out French and German graphics that the game never "
        "shows as well as a few other unused graphics."
    ),
    technical=(
        "The graphics come from the European release. Their room becomes free space "
        "that Expandable graphics lets edited files grow into. The game looks the "
        "same; the files left out are no longer listed or edited."
    ),
    defines=(("Define_YI_Feature_RemoveUnusedAssets", "1"),),
)

ADVANCED_LEVEL_SETTINGS = Feature(
    id="advanced-level-settings",
    name="Advanced level settings",
    detail="Gives each level settings beyond its header.",
    enables=(
        "Choose the graphics file each of a level's thirteen slots loads",
        "Choose how the player arrives from the world map",
        "Give each middle ring its own checkpoint instead of item memory checkpoints",
        "Give a level a music ID its header has no room for, with Custom audio on",
        "Lock or unlock the pause menu's items in a level",
        "Choose where each of a level's four Rotating Doors leads",
    ),
    technical=(
        "Normally a level's tilesets and sprite set decide which graphics it loads, "
        "and the player jumps in from the left. A level without settings plays as in "
        "the original game. Switching this on gives every middle ring the original "
        "game's checkpoint; switching it off brings the original checkpoints back. It "
        "uses free bytes of bank $0F."
    ),
    defines=(("Define_YI_Feature_AdvancedLevelSettings", "1"),),
)

ADVANCED_LEVEL_YOSHI_SETTINGS = Feature(
    id="advanced-level-yoshi-settings",
    name="Advanced level Yoshi settings",
    detail="Lets each level choose how Yoshi moves in it, from modes you make.",
    enables=(
        "Make more Yoshi modes in Project > Yoshi",
        "Choose the Yoshi mode a level is played in, in Level > Level Header",
    ),
    technical=(
        "A Yoshi mode is a set of the numbers for his jump, gravity, flutter, water "
        "movement and ground pound. Changing the default mode needs no feature. The "
        "level's mode is kept in the added cartridge RAM. It uses free bytes of banks "
        "$0F and $0B, which leaves patches less room in both. A project that adds no "
        "mode plays as the original game does."
    ),
    defines=(("Define_YI_Feature_AdvancedLevelYoshiSettings", "1"),),
    requires=(ADVANCED_LEVEL_SETTINGS.id,),
    cartridge_ram=64,
)

CUSTOM_TILES = Feature(
    id="custom-tiles",
    name="Custom tiles",
    detail="Adds tiles of your own to place in levels.",
    enables=(
        "Up to 88 pages of new Map16 tiles",
        "Pick which behavior a tile uses: solid, a ledge, water, a slope and more",
        "Tiles are drawn from the graphics a level has loaded",
    ),
    technical=(
        "The game's Map16 tiles are fixed, each page sharing one behavior. Any custom "
        "tile is placed with one new object. It uses free bytes of bank $01, which "
        "leaves patches less room there. A project that adds no tiles plays as the "
        "original game does."
    ),
    defines=(("Define_YI_Feature_CustomTiles", "1"),),
)

CUSTOM_SPRITES = Feature(
    id="custom-sprites",
    name="Custom sprites",
    detail="Adds sprites of your own, made in Project > Sprites.",
    enables=(
        "Copy another sprite to a new ID",
        "Keep a stock sprite under a new name with a graphics file of its own",
        "Give a new sprite custom code using a sprite patch",
        "Change a level's sprite graphics files and sprite palette partway through "
        "it: place command sprite $1F5, choose what it loads in Project > Sprites, "
        "and clone it there to load something else",
        "Choose the Layer 1 graphics files and palette each Graphic/Palette Changer "
        "loads",
    ),
    technical=(
        "Each custom sprite ID has its own code, properties and graphics file. "
        "Editing a sprite's properties, graphics file or nickname needs no feature, "
        "and neither does a sprite patch. It uses about 1,300 bytes of bank $0F and 32 "
        "of bank $03, which leaves patches less room there. A project with no "
        "custom sprites plays as the original game does."
    ),
    defines=(("Define_YI_Feature_CustomSprites", "1"),),
)

CUSTOM_AUDIO = Feature(
    id="custom-audio",
    name="Custom audio",
    detail=(
        "Lets the game play imported songs, and reorganizes audio memory "
        "so there's more room for music data."
    ),
    enables=("44 more music IDs for imported songs, with Advanced level settings on",),
    technical=(
        "Without this, the game's sound engine plays only what its own songs use. "
        "With it, the engine also understands what songs written for other games most "
        "often ask for: a longer echo, a loop inside a loop, notes that run into each "
        "other or stop short, louder voices, an echo filter and an envelope of a "
        "song's own, and echo on one voice at a time. It uses free bytes at the end "
        "of bank $50. The game's own songs play as before."
    ),
    defines=(("Define_YI_Feature_CustomAudio", "1"),),
)

MSU1 = Feature(
    id="msu1",
    name="MSU-1 data",
    detail=(
        "Moves the graphics files and songs a project adds into a data file beside "
        "the ROM, leaving the cartridge's free space for levels. The game needs that "
        ".msu file beside it to run."
    ),
    technical=(
        "Modern emulators and the FXPAK Pro support MSU-1; much older emulators may "
        "not."
    ),
    defines=(("Define_YI_Feature_MSU1", "1"),),
)

MSU1_MUSIC = Feature(
    id="msu1-music",
    name="MSU-1 music",
    detail="Lets a level's music be a recording, such as an Ogg, MP3 or WAV file.",
    technical=(
        "The MSU-1 plays the recording in place of the sound chip's song. The "
        "recordings are .pcm files beside the ROM, which must stay with it. The "
        "game's sound effects still come from the sound chip."
    ),
    defines=(("Define_YI_Feature_MSU1Music", "1"),),
    requires=(MSU1.id,),
)

#: Every feature this build declares, by id, in the order a person reads them.
FEATURES: dict[str, Feature] = {
    declared.id: declared
    for declared in (
        EXPANDABLE_LEVELS,
        ADDITIONAL_LEVEL_IDS,
        EXPANDABLE_GRAPHICS,
        EXPANDABLE_STRINGS,
        REMOVE_UNUSED_ASSETS,
        ADVANCED_TITLE_SCREEN_SETTINGS,
        ADVANCED_LEVEL_SETTINGS,
        ADVANCED_LEVEL_YOSHI_SETTINGS,
        CUSTOM_TILES,
        CUSTOM_SPRITES,
        CUSTOM_AUDIO,
        MSU1,
        MSU1_MUSIC,
    )
}


#: The module of each feature that identifies it in an image, by id: the one
#: its definitions live in, whose ``identify(rom)`` answers.
IDENTIFIED_BY: dict[str, str] = {
    ADDITIONAL_LEVEL_IDS.id: "yi_tools.level_data",
    EXPANDABLE_GRAPHICS.id: "yi_tools.added_graphics",
    ADVANCED_LEVEL_SETTINGS.id: "yi_tools.advanced_level_settings",
    ADVANCED_LEVEL_YOSHI_SETTINGS.id: "yi_tools.advanced_level_yoshi_settings",
    CUSTOM_TILES.id: "yi_tools.custom_tiles",
    CUSTOM_SPRITES.id: "yi_tools.custom_sprites",
    MSU1.id: "yi_tools.msu",
    MSU1_MUSIC.id: "yi_tools.msu_music",
    ADVANCED_TITLE_SCREEN_SETTINGS.id: "yi_tools.advanced_title_screen_settings",
}
#: The features no image tells surely, by id, and why.
IDENTIFIES_NONE: dict[str, str] = {
    EXPANDABLE_LEVELS.id: (
        "it moves level data and re-points the pointer table's rows, as a hack "
        "that moves a level does; it adds no code"
    ),
    EXPANDABLE_STRINGS.id: (
        "it re-points the readers of the text it moves (the intro story, the "
        "ending, the file select's, the boot screens'), as a hack that moves "
        "that text does; it adds no code"
    ),
    REMOVE_UNUSED_ASSETS.id: (
        "it writes stand-ins over data no code reads, which leaves no sign in code"
    ),
    CUSTOM_AUDIO.id: (
        "its code is in the sound engine's upload stream, which identification "
        "reads nothing of"
    ),
}


def identification(found: Feature) -> Callable[[Rom], Identified] | None:
    """``found``'s identification, or ``None`` for one in
    :data:`IDENTIFIES_NONE`."""
    if found.id in IDENTIFIES_NONE:
        return None
    return import_module(IDENTIFIED_BY[found.id]).identify


def feature(feature_id: str) -> Feature:
    """One feature by id; :class:`FeatureError` naming the ones there are."""
    try:
        return FEATURES[feature_id]
    except KeyError:
        known = ", ".join(FEATURES)
        raise FeatureError(
            f"no feature {feature_id!r}: this build declares {known}"
        ) from None


def _names(ids: Iterable[str]) -> str:
    return ", ".join(feature(held).name for held in ids)


def conflicting(feature_id: str) -> tuple[str, ...]:
    """The features ``feature_id`` cannot be combined with: the ones it names
    and the ones that name it."""
    found = feature(feature_id)
    return tuple(
        other.id
        for other in FEATURES.values()
        if other.id in found.conflicts or feature_id in other.conflicts
    )


def checked(ids: Iterable[str]) -> tuple[str, ...]:
    """``ids`` as a set that can be built, in :data:`FEATURES` order.

    Refuses, by id, one this build does not declare, one whose requirement is
    not among them, and two that cannot be combined.
    """
    asked = set(ids)
    for feature_id in sorted(asked):
        feature(feature_id)
    ordered = tuple(feature_id for feature_id in FEATURES if feature_id in asked)
    for feature_id in ordered:
        for needed in FEATURES[feature_id].requires:
            if needed not in asked:
                raise FeatureError(
                    f"{feature_id} is built on {needed}, which is not switched on"
                )
        for other in conflicting(feature_id):
            if other in asked:
                raise FeatureError(f"{feature_id} cannot be combined with {other}")
    return ordered


def needed_ram(ids: Iterable[str]) -> int:
    """The least cartridge RAM a build with ``ids`` on may have, in KB."""
    return max((feature(held).cartridge_ram for held in ids), default=STOCK_RAM)


def checked_ram(size: int, ids: Iterable[str]) -> None:
    """Refuses ``size``, in KB, as the cartridge RAM of a build with ``ids``
    on: when no build has that size, and by feature and size when one of
    ``ids`` needs more."""
    if size not in RAM_SIZES:
        raise FeatureError(
            f"no build has {size} KB of cartridge RAM: the sizes are "
            f"{', '.join(map(ram_name, RAM_SIZES))}"
        )
    for held in map(feature, ids):
        if held.cartridge_ram > size:
            raise FeatureError(
                f"{held.id} needs {ram_name(held.cartridge_ram)} of cartridge "
                f"RAM, and the build has {ram_name(size)}"
            )


def build_defines(ids: Iterable[str]) -> tuple[tuple[str, str], ...]:
    """The asar defines that switch ``ids`` on, in the order named."""
    return tuple(pair for feature_id in ids for pair in feature(feature_id).defines)


def add_feature_argument(parser: argparse.ArgumentParser, help: str) -> None:
    """The repeatable ``--feature ID`` on a command's parser, collected as
    ``args.feature``; :func:`checked` is the command's to call. ``help`` says
    what a feature named there does to the command."""
    parser.add_argument(
        "--feature",
        action="append",
        default=[],
        metavar="ID",
        help=f"{help} (repeatable; `yi features` lists them)",
    )
