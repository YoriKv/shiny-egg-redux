"""The project's Advanced level settings shown before a build puts them in
the ROM: the preview layer's third source, beside the tables'
(:mod:`shiny_egg.preview`) and the assets' (:mod:`shiny_egg.asset_preview`).

The list is the last block of its freespace region, so its start never moves
and it may be rewritten in a built ROM in place, up to the room's end
(``docs/yi/advanced-level-settings.md``). :func:`settings_patches` is what the
next build would write there: the records file as the workspace reads it,
checked against the added files the workspace declares
(:func:`yi_tools.advanced_level_settings.check_declared`), each level's
middle rings given their checkpoints as its sprite file has
them (:func:`shiny_egg.ring_checkpoints.built_settings`), encoded
(:func:`yi_tools.advanced_level_settings.encode`), then ``$FF`` to the
room's end, compared with the built ROM's bytes
(:func:`shiny_egg.preview.differing`); after a build it is empty by
construction. Only a built ROM whose symbol file has :data:`LABELS`
holds the feature; without them the set is empty, and the change needs a
build to be shown (:func:`shiny_egg.build.needs_build_to_show`). Settings
naming an added graphics file or tilemap the built ROM does not hold
(:func:`shiny_egg.asset_preview.built_added`) are refused too, not laid
over it: the game would read a row the ROM lacks; :func:`needs_build` asks
it of one level. A level's Yoshi mode is the built ROM's of its number, which
:mod:`shiny_egg.yoshi_preview` gives the project's numbers, and one past the
ROM's last is left out, which plays the default until a build brings it.
:class:`SettingsGather` keeps one project's set between gathers, and beside
it the one a picture is loaded with, which a change to what no picture
depends on (:func:`pictured`) leaves as it is.

``docs/editor/level-graphics.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import replace
from pathlib import Path

from shiny_egg.asset_preview import Added, built_added, declared_added
from shiny_egg.graphics_catalog import ADDED_RECORDS, added_records
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.level_settings import RECORDS
from shiny_egg.levels import read_sprites
from shiny_egg.preview import differing
from shiny_egg.ring_checkpoints import built_settings
from shiny_egg.yoshi_preview import MODE_LABELS, modes_held
from yi_tools.advanced_level_settings import (
    END,
    LevelSettings,
    SettingsError,
    added_named,
    check_declared,
    decode,
    encode,
    parse,
)
from yi_tools.rom_map import labels_beside, labels_held_beside, rom_offset

#: The list's first byte, and one past its room's last.
LIST = "YI_AdvancedLevelSettings_Records"
ROOM_END = "YI_AdvancedLevelSettings_RecordsRoomEnd"
#: What a ROM built with the feature is asked for.
LABELS = (LIST, ROOM_END)


class SettingsPreviewError(ValueError):
    """Settings the next build would refuse, in the build's own words or by
    the records file's line."""


def built_room(rom: Path) -> dict[str, int] | None:
    """The addresses of :data:`LABELS` from the symbol file beside ``rom``,
    and of :data:`~shiny_egg.yoshi_preview.MODE_LABELS` where it holds the
    Yoshi modes; ``None`` for a ROM built without the feature, whose symbol
    file has none."""
    try:
        names = labels_beside(rom, LABELS)
    except KeyError:
        return None
    return names | labels_held_beside(rom, MODE_LABELS)


def needs_build(read: Callable[[Path], bytes], rom: Path | None, level: int) -> bool:
    """Whether ``level``'s settings and its graphics, as ``read`` gives the
    files, show only after a build: no built ROM (``None``), one without
    the feature, one holding other added files than the records file
    declares, whose graphics and tilemaps the asset gather refuses
    (:func:`~shiny_egg.asset_preview.added_refusal`), or one lacking an
    added file the settings name, which the gather refuses."""
    if rom is None or built_room(rom) is None:
        return True
    held = built_added(rom, rom.read_bytes())
    if declared_added(read) != held:
        return True
    stored = parse(read(RECORDS).decode("utf-8"))
    named = {
        (kind, file)
        for one in stored
        if one.level == level
        for _, kind, file in added_named(one)
    }
    return not named <= held


#: Said of a level's settings naming added files the built ROM lacks.
UNBUILT_ADDED = (
    "level ${level:02X}'s settings name {names}, which the built ROM does not "
    "hold, so the level shows them once the project is saved and built"
)


def settings_patches(
    read: Callable[[Path], bytes],
    rom: bytes,
    names: Mapping[str, int],
    levels: Iterable[int],
    held: Collection[Added],
    modes: int = 1,
) -> dict[int, bytes]:
    """The list as the next build would write it from :data:`LIST` to
    :data:`ROOM_END` in ``names``, the records file, the added files' and
    the sprite files of ``levels`` as ``read`` gives them, where it differs
    from ``rom``: one patch per run of differing bytes. A file
    :func:`~yi_tools.advanced_level_settings.parse` refuses, a setting naming
    an added file not declared, rings a level cannot hold, and a list past
    its room, are refused as the build refuses them; settings naming an
    added file not in ``held``, the files ``rom`` holds
    (:func:`~shiny_egg.asset_preview.built_added`), by :data:`UNBUILT_ADDED`.
    ``modes`` is how many Yoshi modes ``rom`` holds, the default counted, 0
    for one without Advanced level Yoshi settings."""
    try:
        stored = parse(read(RECORDS).decode("utf-8"))
    except (SettingsError, UnicodeDecodeError) as error:
        raise SettingsPreviewError(f"{RECORDS.as_posix()}: {error}") from None
    try:
        declared = added_records(read(ADDED_RECORDS).decode("utf-8"))
    except GraphicsError as error:
        raise SettingsPreviewError(str(error)) from None
    try:
        check_declared(stored, declared)
        playable = _in_built_modes(stored, modes)
        listed = encode(
            built_settings(read, levels, {one.level: one for one in playable})
        )
    except SettingsError as error:
        raise SettingsPreviewError(str(error)) from None
    start = names[LIST]
    at, end = rom_offset(start), rom_offset(names[ROOM_END])
    room = end - at
    if len(listed) > room:
        # The words of %endpatchcode()'s assert, which the build stops at.
        raise SettingsPreviewError(
            f"The patch freespace in bank ${(start >> 16) & 0x7F:02X} is "
            f"{len(listed) - room} bytes over."
        )
    for one in stored:
        lacking = {
            kind.file_name(file): None
            for _, kind, file in added_named(one)
            if (kind, file) not in held
        }
        if lacking:
            raise SettingsPreviewError(
                UNBUILT_ADDED.format(level=one.level, names=", ".join(lacking))
            )
    return differing(rom, at, listed + bytes((END,)) * (room - len(listed)))


def _in_built_modes(
    settings: tuple[LevelSettings, ...], modes: int
) -> tuple[LevelSettings, ...]:
    """``settings``, without a Yoshi mode the built ROM, which holds
    ``modes``, lacks."""
    return tuple(
        one
        if one.yoshi_mode is None or one.yoshi_mode < modes
        else replace(one, yoshi_mode=None)
        for one in settings
    )


def pictured(settings: Iterable[LevelSettings]) -> tuple[LevelSettings, ...]:
    """``settings`` less what no picture depends on, the middle rings'
    checkpoints, the added music, the pause menu's items, the Rotating
    Doors' exits and the Yoshi mode: two lists alike in this show every level
    the same."""
    less = (
        replace(
            one,
            checkpoints=None,
            music=None,
            pause_items_locked=None,
            doors=None,
            yoshi_mode=None,
        )
        for one in settings
    )
    return tuple(one for one in less if one != LevelSettings(one.level))


class SettingsGather:
    """One project's set, :attr:`patches`, kept between gathers: the built
    ROM's bytes, the list's labels and settings, and the added files it holds
    are read once per build
    (:meth:`forget`), and the list encoded again only when the records file
    or a level's sprite file reads otherwise than at the last gather.

    :attr:`drawn` is the set a picture is loaded with: a whole list, as
    :attr:`patches` is, but one that stays while the settings' :func:`pictured`
    part does. It is empty while that part is the built ROM's, else
    :attr:`patches` as they were when the part last moved."""

    def __init__(self) -> None:
        #: The built ROM's bytes, the list's labels, ``None`` for a ROM
        #: without the feature, and the added files it holds; unset until
        #: the first gather after a build.
        self._built: tuple[bytes, dict[str, int] | None, frozenset[Added]] | None = None
        #: The :func:`pictured` part of the built ROM's list, and of the
        #: settings :attr:`drawn` was last made for.
        self._built_part: tuple[LevelSettings, ...] = ()
        self._drawn_part: tuple[LevelSettings, ...] = ()
        #: The records file, the added files' and the sprite files as the
        #: last gather read them, which the sets are of.
        self._last: tuple[bytes, ...] | None = None
        self.patches: dict[int, bytes] = {}
        self.drawn: dict[int, bytes] = {}

    def forget(self) -> None:
        """The built ROM was replaced, or is another project's: the next
        gather reads it and the file again."""
        self._built = None
        self._last = None

    def gather(
        self,
        read: Callable[[Path], bytes],
        rom: Path | None,
        levels: Callable[[], Iterable[int]],
    ) -> None:
        """Make :attr:`patches` the list as ``read`` gives the records files
        and the sprite files of the project's ``levels`` against the ROM at
        ``rom`` and its symbol file, or empty for no built ROM (``None``) or
        one without the feature. Settings the build would refuse, or naming
        an added file the ROM lacks, leave the set empty and raise
        :class:`SettingsPreviewError`, once for each reading of the files."""
        if rom is None:
            self.forget()
            self._show_none()
            return
        if self._built is None:
            names = built_room(rom)
            if names is None:
                self._built = b"", None, frozenset()
            else:
                image = rom.read_bytes()
                self._built = image, names, built_added(rom, image)
                at, end = (rom_offset(names[name]) for name in (LIST, ROOM_END))
                self._built_part = pictured(decode(image[at:end]))
            self._show_none()
            self._last = None
        image, names, held = self._built
        if names is None:
            return
        listed = tuple(levels())
        source = (
            read(RECORDS),
            read(ADDED_RECORDS),
            *(read_sprites(read, level) for level in listed),
        )
        if self._last == source:
            return
        try:
            found = settings_patches(
                read, image, names, listed, held, modes_held(names)
            )
        except SettingsPreviewError:
            self._last = source
            self._show_none()
            raise
        self._last = source
        self.patches = found
        part = pictured(parse(read(RECORDS).decode("utf-8")))
        if part == self._built_part:
            self.drawn = {}
        elif part != self._drawn_part:
            self.drawn = found
        self._drawn_part = part

    def _show_none(self) -> None:
        """Both sets are empty: what is shown is the built ROM's list."""
        self.patches = {}
        self.drawn = {}
        self._drawn_part = self._built_part
