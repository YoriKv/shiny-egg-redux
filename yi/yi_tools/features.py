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
    summary="compressed graphics and tilemaps that may grow",
    detail=(
        "The cartridge packs its compressed graphics and tilemaps into a run "
        "filled to the byte, so a build is refused once an edited file "
        "compresses larger. With this on, every file is compressed again, "
        "smaller, and the run may use the free bytes after it, so an edited "
        "file may grow by what that frees. The streams then sit at other "
        "addresses than the cartridge's; what the game decodes from them is "
        "the same."
    ),
    defines=(("Define_YI_Feature_ExpandableGraphics", "1"),),
)

EXPANDABLE_LEVELS = Feature(
    id="expandable-levels",
    name="Expandable levels",
    summary="level data that may grow past the room its bank has",
    detail=(
        "The cartridge packs each level's object and sprite data into a "
        "bank with a few free bytes at most after it, so a build is refused "
        "once an edited level outgrows them. With this on, the level data "
        "of a bank that no longer fits is moved into the free banks at the "
        "end of the cartridge, and every level has a file of its own, so "
        "the levels the cartridge stores in a shared or borrowed file, or "
        "in none, may be edited too; a level deleted in Project > Levels "
        "takes no room. It also adds 22 levels, $EA-$FF, blank to start "
        "with, which a screen exit may lead to. The levels then sit at other "
        "addresses than the cartridge's; what the game loads from them is "
        "the same. The "
        "autoscroll tracks may grow too, into 192 of bank $03's free bytes, "
        "which leaves patches less room there."
    ),
    defines=(("Define_YI_Feature_ExpandableLevels", "1"),),
)

EXPANDABLE_STRINGS = Feature(
    id="expandable-strings",
    name="Expandable strings",
    summary="an intro story, ending and credits that may grow",
    detail=(
        "The cartridge gives the intro story, the ending text and the "
        "credits each the bytes they hold, so an edit that makes one longer "
        "is refused. With this on, the intro story and the ending move to "
        "the free bytes at the end of the cartridge, which they share with "
        "the messages and the level data, and the credits pages that no "
        "longer fit their place move to the free bytes after the level data "
        "of the first bank. The text then sits at other addresses than the "
        "cartridge's; what the game shows from it is the same."
    ),
    defines=(("Define_YI_Feature_ExpandableStrings", "1"),),
)

REMOVE_UNUSED_ASSETS = Feature(
    id="remove-unused-assets",
    name="Remove unused assets",
    summary="room freed by leaving out what the game never uses",
    detail=(
        "The cartridge carries assets the game never loads: the French and "
        "German graphics of the European release. With this on, they are "
        "not built, and their bytes join the free bytes after the "
        "compressed graphics and tilemaps, which Expandable graphics lets "
        "an edited file grow into. The other compressed files then sit at "
        "other addresses than the cartridge's; what the game shows is the "
        "same, and the files left out are no longer listed or edited."
    ),
    defines=(("Define_YI_Feature_RemoveUnusedAssets", "1"),),
)

ADVANCED_LEVEL_SETTINGS = Feature(
    id="advanced-level-settings",
    name="Advanced level settings",
    summary="settings a level may have beyond its header",
    detail=(
        "A level's header names its tilesets and sprite set, and those decide "
        "the graphics files it loads. With this on, a level may also have "
        "settings of its own, kept in a list in the free bytes of bank $0F: "
        "the graphics file each of its thirteen slots loads, in place of the "
        "one its tilesets or sprite set would, and how the player arrives "
        "when it is entered from the world map, in place of the jump in from "
        "the left. A level without settings loads as the cartridge's does. "
        "Each middle ring also gets a checkpoint of its own, where a restart "
        "after touching it enters, in place of the world map's checkpoint "
        "pages; switched on, every ring is given the checkpoint the cartridge "
        "would use, and switched off, the cartridge's checkpoints return."
    ),
    defines=(("Define_YI_Feature_AdvancedLevelSettings", "1"),),
)

CUSTOM_TILES = Feature(
    id="custom-tiles",
    name="Custom tiles",
    summary="Map16 tiles of your own, drawn from the level's graphics",
    detail=(
        "The cartridge's Map16 tiles are fixed, a page of them sharing one "
        "behaviour: solid, a ledge, water, a slope. With this on, a project "
        "may add up to 88 pages of its own, each with a behaviour the game "
        "already knows, and tiles in them made of the characters a level "
        "has loaded, and place any tile, the cartridge's or its own, with "
        "one new object. A table of tile shapes moves to the free bytes of "
        "bank $01 to make room, which leaves patches less room there; a "
        "project that adds nothing plays as the cartridge does."
    ),
    defines=(("Define_YI_Feature_CustomTiles", "1"),),
)

CUSTOM_AUDIO = Feature(
    id="custom-audio",
    name="Custom audio",
    summary="sound engine commands that songs from other games use",
    detail=(
        "The sound engine plays the cartridge's songs and no more. With this "
        "on, it also understands what songs written for other engines most "
        "often ask for: a longer echo, a loop inside a loop, notes that run "
        "into each other or stop short, louder voices, an echo filter and an "
        "envelope of a song's own, and echo on one voice at a time. Audio RAM "
        "is laid out again so that a level's own song has one run of it, as "
        "large as the cartridge's sets allow, and the engine's copy in the "
        "cartridge takes some of the free bytes at the end of bank $50. The "
        "cartridge's songs play as before."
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
        EXPANDABLE_GRAPHICS,
        EXPANDABLE_STRINGS,
        REMOVE_UNUSED_ASSETS,
        ADVANCED_LEVEL_SETTINGS,
        CUSTOM_TILES,
        CUSTOM_AUDIO,
        MSU1,
        MSU1_MUSIC,
    )
}


#: The module of each feature that identifies it in an image, by id: the one
#: its definitions live in, whose ``identify(rom)`` answers.
IDENTIFIED_BY: dict[str, str] = {
    EXPANDABLE_LEVELS.id: "yi_tools.level_data",
    EXPANDABLE_GRAPHICS.id: "yi_tools.added_graphics",
    ADVANCED_LEVEL_SETTINGS.id: "yi_tools.advanced_level_settings",
    CUSTOM_TILES.id: "yi_tools.custom_tiles",
    MSU1.id: "yi_tools.msu",
    MSU1_MUSIC.id: "yi_tools.msu_music",
}
#: The features no image tells surely, by id, and why.
IDENTIFIES_NONE: dict[str, str] = {
    EXPANDABLE_STRINGS.id: (
        "it re-points the intro text's readers, as a hack that moves that text "
        "does; it adds no code"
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
