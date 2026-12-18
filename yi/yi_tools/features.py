"""Features: what a build may have that the cartridge has not.

A **feature** is a section of the disassembly that is assembled only when a
build asks for it. The asm sits behind an asar define whose default, off, is
declared once in ``YI/Features/Features_YI.asm``; a build switches the feature
on by handing asar that define (:func:`build_defines`), so a build given none
is the stock cartridge. The same id reaches the compile step
(:func:`yi_tools.packed.compile_assets`), for a feature that also changes how
an asset is compiled.

**A feature is a declaration**: its id, the words a person reads, the defines
that switch it on, and the features it is built on or cannot be combined
with. :attr:`Feature.described` is those words in reading order, which every
surface renders rather than assembling its own. What switching one costs a
project is the editor's (``shiny_egg.features``); nothing here knows what a
project is.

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
    #: caller punctuates, so no full stop.
    name: str
    #: One line of what it is; no full stop.
    summary: str
    #: The paragraph for whoever is deciding whether to switch it on. Prose,
    #: ending in a full stop.
    detail: str
    #: The asar defines that switch it on, as ``(name, value)``.
    defines: tuple[tuple[str, str], ...] = ()
    #: Features that must be on with it.
    requires: tuple[str, ...] = ()
    #: Features it cannot be combined with. Either side naming the other
    #: refuses the pair (:func:`conflicting`).
    conflicts: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Refuse a declaration that would not render."""
        if not ID_PATTERN.match(self.id):
            raise FeatureError(
                f"{self.id!r} is not a usable feature id: lowercase letters, "
                f"digits, '-' and '_', starting with a letter or digit"
            )
        for field, text in (("name", self.name), ("summary", self.summary)):
            if not text:
                raise FeatureError(f"{self.id} has no {field}")
            if text.endswith("."):
                raise FeatureError(
                    f"{self.id}'s {field} ends in a full stop; it is a phrase "
                    f"a caller punctuates"
                )
        if not self.detail.endswith("."):
            raise FeatureError(f"{self.id}'s detail is prose and ends in a full stop")

    def on(self, features: Iterable[str]) -> bool:
        """Whether ``features``, the ids a build has on, holds this one."""
        return self.id in features

    @property
    def described(self) -> tuple[str, ...]:
        """This feature as a reader is shown it, a line each, under a title
        the surface gives it: the summary, the paragraph, then what it is
        built on and what it cannot be combined with."""
        lines = [self.summary, self.detail]
        if self.requires:
            lines.append(f"Built on: {_names(self.requires)}")
        if against := conflicting(self.id):
            lines.append(f"Conflicts with: {_names(against)}")
        return tuple(lines)


EXPANDABLE_GRAPHICS = Feature(
    id="expandable-graphics",
    name="Expandable graphics",
    summary="graphics and tilemaps that can grow when edited",
    detail=(
        "Without this, an edited graphics file or tilemap cannot take more "
        "room than the original, and a build fails once one does. With this "
        "on, the game's graphics are packed tighter and the free space after "
        "them is opened up, so edited files can grow into it. The game looks "
        "and plays the same."
    ),
    defines=(("Define_YI_Feature_ExpandableGraphics", "1"),),
)

EXPANDABLE_LEVELS = Feature(
    id="expandable-levels",
    name="Expandable levels",
    summary="levels that can grow past the room the game gives them",
    detail=(
        "Without this, an edited level can only grow by the few free bytes "
        "after it, and a build fails once it outgrows them. With this on, "
        "levels that no longer fit move to the free space at the end of the "
        "cartridge, every level can be edited, including those the game "
        "shares with another level, and a level deleted in Project > Levels "
        "takes no room. It also lets autoscroll tracks grow. The game plays "
        "the same. It uses 192 free bytes of bank $03, which leaves patches "
        "less room there."
    ),
    defines=(("Define_YI_Feature_ExpandableLevels", "1"),),
)

ADDITIONAL_LEVEL_IDS = Feature(
    id="additional-level-ids",
    name="Additional level IDs",
    summary="22 empty levels a screen exit can lead to",
    detail=(
        "Without this, a screen exit leads only to the game's own levels. "
        "With this on, it adds 22 empty levels, $EA-$FF, that a screen exit "
        "can lead to, each edited like any other level. The game plays the "
        "same. Its code uses free bytes of bank $0F, and the levels' rows of "
        "the pointer table 204 free bytes of bank $17, which leaves patches "
        "less room in both."
    ),
    defines=(("Define_YI_Feature_AdditionalLevelIDs", "1"),),
    requires=(EXPANDABLE_LEVELS.id,),
)

EXPANDABLE_STRINGS = Feature(
    id="expandable-strings",
    name="Expandable strings",
    summary="an intro story, ending and credits that can grow",
    detail=(
        "Without this, the intro story, the ending and the credits cannot get "
        "longer than the original text. With this on, they move to free space "
        "in the cartridge, which they share with the messages and the level "
        "data, so they can grow. The game shows the same text."
    ),
    defines=(("Define_YI_Feature_ExpandableStrings", "1"),),
)

ADVANCED_TITLE_SCREEN_SETTINGS = Feature(
    id="advanced-title-screen-settings",
    name="Advanced title screen settings",
    summary="each world's day or night title, and two tile slots of your own",
    detail=(
        "In the original game the title screen shows the day island for "
        "Worlds 1-5 and the night island, with its own sky, colors, objects "
        "and song, for World 6. With this on, each world's title can show "
        "either, and the title can load two more graphics files of 2bpp "
        "tiles for the logo and the sky to draw from, both chosen in Project "
        "> Title Screen. Until a choice is changed the game looks the same. "
        "It uses 76 free bytes of bank $0F and 8 of bank $00, which leaves "
        "patches less room there."
    ),
    defines=(("Define_YI_Feature_AdvancedTitleScreenSettings", "1"),),
)

REMOVE_UNUSED_ASSETS = Feature(
    id="remove-unused-assets",
    name="Remove unused assets",
    summary="more room, by leaving out graphics the game never uses",
    detail=(
        "The cartridge carries French and German graphics from the European "
        "release that the game never shows. With this on, they are left out, "
        "and their room becomes free space that Expandable graphics lets "
        "edited files grow into. The game looks the same; the files left out "
        "are no longer listed or edited."
    ),
    defines=(("Define_YI_Feature_RemoveUnusedAssets", "1"),),
)

ADVANCED_LEVEL_SETTINGS = Feature(
    id="advanced-level-settings",
    name="Advanced level settings",
    summary="settings a level may have beyond its header",
    detail=(
        "Normally a level's tilesets and sprite set decide which graphics it "
        "loads. With this on, a level can also choose the graphics file each "
        "of its thirteen slots loads, and how the player arrives when entering "
        "from the world map, in place of jumping in from the left. Each middle "
        "ring also gets a checkpoint of its own, where a restart after "
        "touching it begins. A level without settings plays as in the "
        "original game. Switching this on gives every middle ring the "
        "original game's checkpoint; switching it off brings the original "
        "checkpoints back. It uses free bytes of bank $0F."
    ),
    defines=(("Define_YI_Feature_AdvancedLevelSettings", "1"),),
)

CUSTOM_TILES = Feature(
    id="custom-tiles",
    name="Custom tiles",
    summary="Map16 tiles of your own, drawn from the level's graphics",
    detail=(
        "The game's Map16 tiles are fixed, each page sharing one behavior: "
        "solid, a ledge, water, a slope. With this on, a project can add up "
        "to 88 pages of its own, each with a behavior the game already knows, "
        "drawn from the graphics a level has loaded, and place any tile with "
        "one new object. It uses free bytes of bank $01, which leaves patches "
        "less room there. A project that adds no tiles plays as the original "
        "game does."
    ),
    defines=(("Define_YI_Feature_CustomTiles", "1"),),
)

CUSTOM_SPRITES = Feature(
    id="custom-sprites",
    name="Custom sprites",
    summary="new sprites, each under a sprite ID of its own",
    detail=(
        "With this on, a project can give a sprite ID its own code, "
        "properties and graphics file: a copy of another sprite, a stock "
        "sprite kept under a new name with a graphics file of its own, or an "
        "empty ID that a sprite patch gives code to. Editing a sprite's "
        "properties, graphics file or nickname needs no feature, and neither "
        "does a sprite patch. It uses free bytes of bank $0F, which leaves "
        "patches less room there. A project with no custom sprites plays as "
        "the original game does."
    ),
    defines=(("Define_YI_Feature_CustomSprites", "1"),),
)

CUSTOM_AUDIO = Feature(
    id="custom-audio",
    name="Custom audio",
    summary="support for songs written for other games",
    detail=(
        "Without this, the game's sound engine plays only what its own songs "
        "use. With this on, it also understands what songs written for other "
        "games most often ask for: a longer echo, a loop inside a loop, notes "
        "that run into each other or stop short, louder voices, an echo "
        "filter and an envelope of a song's own, and echo on one voice at a "
        "time. A level's own song also gets more audio memory. It uses free "
        "bytes at the end of bank $50. The game's own songs play as before."
    ),
    defines=(("Define_YI_Feature_CustomAudio", "1"),),
)

MSU1 = Feature(
    id="msu1",
    name="MSU-1 data",
    summary="much more room for graphics, levels and audio",
    detail=(
        "Keeps the graphics files and songs a project adds in a data file "
        "beside the ROM, which leaves the cartridge's own room to the levels. "
        "The game needs that .msu file beside it to run. Modern emulators and "
        "the FXPAK Pro support it; much older emulators may not."
    ),
    defines=(("Define_YI_Feature_MSU1", "1"),),
)

MSU1_MUSIC = Feature(
    id="msu1-music",
    name="MSU-1 music",
    summary="full quality custom music that does not use the sound chip",
    detail=(
        "A song can be a recording, such as an Ogg, MP3 or WAV file, that "
        "the MSU-1 plays in place of the sound chip's song for a level's "
        "music. The recordings are .pcm files beside the ROM, which must stay "
        "with it. The game's sound effects still come from the sound chip."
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
