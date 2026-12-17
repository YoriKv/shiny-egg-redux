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
construction. Only a built ROM whose symbol file has the list's two labels
holds the feature; without them the set is empty, and the change needs a
build to be shown (:func:`shiny_egg.build.needs_build_to_show`). Settings
naming an added graphics file or tilemap the built ROM does not hold
(:func:`shiny_egg.asset_preview.built_added`) are refused too, not laid
over it: the game would read a row the ROM lacks; :func:`needs_build` asks
it of one level.
:class:`SettingsGather` keeps one project's set between gathers.

``docs/editor/level-graphics.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from pathlib import Path

from shiny_egg.asset_preview import Added, built_added, declared_added
from shiny_egg.graphics_catalog import ADDED_RECORDS, added_records
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.level_settings import RECORDS
from shiny_egg.levels import read_sprites
from shiny_egg.preview import differing
from shiny_egg.ring_checkpoints import built_settings
from yi_tools.advanced_level_settings import (
    END,
    SettingsError,
    added_named,
    check_declared,
    encode,
    parse,
)
from yi_tools.rom_map import labels_beside, rom_offset

#: The list's first byte, and one past its room's last.
LIST = "YI_AdvancedLevelSettings_Records"
ROOM_END = "YI_AdvancedLevelSettings_RecordsRoomEnd"


class SettingsPreviewError(ValueError):
    """Settings the next build would refuse, in the build's own words or by
    the records file's line."""


def built_room(rom: Path) -> dict[str, int] | None:
    """The addresses of :data:`LIST` and :data:`ROOM_END` from the symbol
    file beside ``rom``; ``None`` for a ROM built without the feature, whose
    symbol file has neither."""
    try:
        return labels_beside(rom, (LIST, ROOM_END))
    except KeyError:
        return None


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
) -> dict[int, bytes]:
    """The list as the next build would write it from :data:`LIST` to
    :data:`ROOM_END` in ``names``, the records file, the added files' and
    the sprite files of ``levels`` as ``read`` gives them, where it differs
    from ``rom``: one patch per run of differing bytes. A file
    :func:`~yi_tools.advanced_level_settings.parse` refuses, a setting naming
    an added file not declared, rings a level cannot hold, and a list past
    its room, are refused as the build refuses them; settings naming an
    added file not in ``held``, the files ``rom`` holds
    (:func:`~shiny_egg.asset_preview.built_added`), by :data:`UNBUILT_ADDED`."""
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
        listed = encode(
            built_settings(read, levels, {one.level: one for one in stored})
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


class SettingsGather:
    """One project's set, :attr:`patches`, kept between gathers: the built
    ROM's bytes, the list's labels and the added files it holds are read
    once per build
    (:meth:`forget`), and the list encoded again only when the records file
    or a level's sprite file reads otherwise than at the last gather."""

    def __init__(self) -> None:
        #: The built ROM's bytes, the list's labels, ``None`` for a ROM
        #: without the feature, and the added files it holds; unset until
        #: the first gather after a build.
        self._built: tuple[bytes, dict[str, int] | None, frozenset[Added]] | None = None
        #: The records file, the added files' and the sprite files as the
        #: last gather read them, and their set or why it could not be gathered.
        self._last: (
            tuple[tuple[bytes, ...], dict[int, bytes] | SettingsPreviewError] | None
        ) = None
        self.patches: dict[int, bytes] = {}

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
            self.patches = {}
            return
        if self._built is None:
            names = built_room(rom)
            if names is None:
                self._built = b"", None, frozenset()
            else:
                image = rom.read_bytes()
                self._built = image, names, built_added(rom, image)
            self._last = None
        image, names, held = self._built
        if names is None:
            self.patches = {}
            return
        listed = tuple(levels())
        source = (
            read(RECORDS),
            read(ADDED_RECORDS),
            *(read_sprites(read, level) for level in listed),
        )
        last = self._last
        if last is not None and last[0] == source:
            found = last[1]
            self.patches = {} if isinstance(found, SettingsPreviewError) else found
            return
        try:
            found = settings_patches(read, image, names, listed, held)
        except SettingsPreviewError as error:
            self._last = source, error
            self.patches = {}
            raise
        self._last = source, found
        self.patches = found
