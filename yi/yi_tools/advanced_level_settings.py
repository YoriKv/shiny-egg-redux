"""Advanced level settings: what a build's levels have beyond their headers.

With the feature on (:data:`yi_tools.features.ADVANCED_LEVEL_SETTINGS`), the
cartridge carries a list with an entry per setting a level has, which
``YI/Features/AdvancedLevelSettings_Records.asm`` assembles from
``AdvancedLevelSettings/Records.asm`` on the include path. The source's own
holds no entry; a build given settings writes its own (:func:`write_records`)
into its output directory, which the include path searches first.
``docs/yi/advanced-level-settings.md`` has the format.

:class:`LevelSettings` is one level's settings and :func:`checked` refuses a
set of them by name; :func:`check_declared` refuses a graphics slot naming an
added file the build does not declare. :func:`fragment` is the text the
assembler reads, written with the source's macros so that it counts every
length itself, :func:`parse` reads it back and :func:`read` reads the
source's own; :func:`encode` is the bytes the assembler makes of it, which
the editor writes over a built list in place: the list is the last block of
its freespace region, so its start never moves and it may grow to
``YI_AdvancedLevelSettings_RecordsRoomEnd``. :func:`decode` reads that list
back.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from yi_tools.added_graphics import LZ2, LZ16, AddedFile
from yi_tools.paths import DEFAULTS, GAME_FOLDER

#: The level-data IDs an entry may name: the rows of the level pointer table.
LEVELS = range(0x00, 0xDE)
#: The graphics setting's slots: direct page ``$10``-``$1C`` as
#: ``CODE_load_level_gfx`` fills it (BG1's three, BG2's two, BG3's two, the
#: sprite set's six).
GRAPHICS_SLOTS = 13
#: The slots that decompress as LZ16, the rest as LZ2: the level's scene
#: program, at offset 0 of ``DATA_scene_gfx_layout``.
LZ16_SLOTS = frozenset({3, 4, 7, 8, 9, 10, 11, 12})
#: The file numbers a slot may name; ``$FF`` in the list is "the header's".
FILES = range(0x00, 0xFF)
#: The arrivals a map arrival may name: a screen exit's arrival states, which
#: ``CODE_04DB68`` maps through ``DATA_04DB52``, but for ``$0A``, Raphael's
#: room's, which does not load from the map.
ARRIVALS = range(0x00, 0x0A)

#: Where a build writes the fragment, under its output directory: the root
#: the include path gets.
SETTINGS_DIR = ".advanced-level-settings"
#: The fragment, relative to that root and to the source's defaults.
RECORDS = PurePosixPath("AdvancedLevelSettings/Records.asm")
#: The source's fragment, relative to the source root.
SOURCE_RECORDS = PurePosixPath(GAME_FOLDER, DEFAULTS) / RECORDS


class SettingsError(ValueError):
    """Settings the cartridge cannot carry, named."""


@dataclass(frozen=True)
class LevelSettings:
    """One level's settings, each ``None`` where the level has none.

    ``graphics`` is the file each of the thirteen slots loads, ``None`` for a
    slot that keeps the file its header gives. ``map_arrival`` is the arrival
    state the level is entered in from the world map, in place of the level
    intro.
    """

    level: int
    graphics: tuple[int | None, ...] | None = None
    map_arrival: int | None = None


def checked(settings: Iterable[LevelSettings]) -> tuple[LevelSettings, ...]:
    """``settings`` ascending by level. Refuses, by level, one outside
    ``$00``-``$DD``, one given twice or given no setting, a graphics setting
    that is not thirteen files, a file number outside ``$00``-``$FE``, and a
    map arrival outside ``$00``-``$09``."""
    seen: dict[int, LevelSettings] = {}
    for one in settings:
        if one.level not in LEVELS:
            raise SettingsError(
                f"level {one.level:#04x} has settings, but a level is a "
                f"level-data ID, $00-$DD"
            )
        name = f"level ${one.level:02X}"
        if one.level in seen:
            raise SettingsError(f"{name} is given settings twice")
        if one.graphics is None and one.map_arrival is None:
            raise SettingsError(f"{name} is given no setting")
        if one.graphics is not None:
            _check_graphics(name, one.graphics)
        if one.map_arrival is not None and one.map_arrival not in ARRIVALS:
            raise SettingsError(
                f"{name}'s map arrival is {one.map_arrival:#x}; an arrival is $00-$09"
            )
        seen[one.level] = one
    return tuple(seen[level] for level in sorted(seen))


def _check_graphics(name: str, graphics: tuple[int | None, ...]) -> None:
    if len(graphics) != GRAPHICS_SLOTS:
        raise SettingsError(
            f"{name}'s graphics name {len(graphics)} files; there "
            f"are {GRAPHICS_SLOTS} slots"
        )
    for slot, file in enumerate(graphics):
        if file is not None and file not in FILES:
            raise SettingsError(
                f"{name}'s graphics slot {slot} names file {file:#x}; "
                f"a file number is $00-$FE"
            )


def check_declared(
    settings: Iterable[LevelSettings], declared: Iterable[AddedFile]
) -> None:
    """Refuses, by level and slot, a graphics slot naming a number of its
    kind's added range (``docs/yi/added-graphics.md``) that ``declared`` does
    not hold: the game would read a gap row, or past the rows."""
    held = {(one.kind, one.number) for one in declared}
    for one in settings:
        for slot, file in enumerate(one.graphics or ()):
            kind = LZ16 if slot in LZ16_SLOTS else LZ2
            if file in kind.numbers and (kind, file) not in held:
                raise SettingsError(
                    f"level ${one.level:02X}'s graphics slot {slot} names "
                    f"{kind.file_name(file)}, which the project does not declare"
                )


#: The graphics setting's tag.
GRAPHICS_TAG = 0x01
#: The map arrival's tag.
MAP_ARRIVAL_TAG = 0x02
#: What ends the list, in an entry's level byte; also a graphics slot's
#: "the header's file".
END = 0xFF

_GRAPHICS_LINE = re.compile(
    r"^%LEVEL_GRAPHICS\(\$([0-9A-F]{2}), ((?:\$[0-9A-F]{2}, ){12}\$[0-9A-F]{2})\)$"
)
_MAP_ARRIVAL_LINE = re.compile(
    r"^%LEVEL_MAP_ARRIVAL\(\$([0-9A-F]{2}), \$([0-9A-F]{2})\)$"
)


def _entries(settings: Iterable[LevelSettings]) -> list[tuple[int, int, bytes]]:
    """``settings`` as the list's entries, ``(level, tag, payload)``,
    ascending by level then tag, checked first."""
    entries = []
    for one in checked(settings):
        if one.graphics is not None:
            files = bytes(END if file is None else file for file in one.graphics)
            entries.append((one.level, GRAPHICS_TAG, files))
        if one.map_arrival is not None:
            entries.append((one.level, MAP_ARRIVAL_TAG, bytes((one.map_arrival,))))
    return sorted(entries)


def fragment(settings: Iterable[LevelSettings]) -> str:
    """The fragment for ``settings``: a line a setting, ascending by level
    then tag, written with the source's macros. :func:`parse` reads it
    back."""
    lines = [
        "; Written by yi_tools.advanced_level_settings: the entries of",
        "; Advanced level settings (docs/yi/advanced-level-settings.md).",
    ]
    for level, tag, payload in _entries(settings):
        given = ", ".join(f"${byte:02X}" for byte in payload)
        macro = "LEVEL_GRAPHICS" if tag == GRAPHICS_TAG else "LEVEL_MAP_ARRIVAL"
        lines.append(f"%{macro}(${level:02X}, {given})")
    return "\n".join(lines) + "\n"


def encode(settings: Iterable[LevelSettings]) -> bytes:
    """The list as the assembler places :func:`fragment`'s entries, from
    ``YI_AdvancedLevelSettings_Records`` through its ``$FF``."""
    out = bytearray()
    for level, tag, payload in _entries(settings):
        out += bytes((level, tag, len(payload))) + payload
    return bytes(out + bytes((END,)))


def decode(data: bytes) -> tuple[LevelSettings, ...]:
    """The settings of the list :func:`encode` makes, read from ``data``'s
    first entry up to its ``$FF``; what follows it is not read. Checked; an
    entry of another tag, a map arrival of another length and a setting
    given twice are refused."""
    found: dict[int, dict[str, object]] = {}
    at = 0
    while at < len(data) and data[at] != END:
        level, tag, length = data[at : at + 3]
        payload = data[at + 3 : at + 3 + length]
        name = f"level ${level:02X}"
        if tag == GRAPHICS_TAG:
            field = "graphics"
            value: object = tuple(None if file == END else file for file in payload)
        elif tag == MAP_ARRIVAL_TAG and length == 1:
            field, value = "map_arrival", payload[0]
        elif tag == MAP_ARRIVAL_TAG:
            raise SettingsError(f"{name}'s map arrival is {length} bytes")
        else:
            raise SettingsError(f"{name}'s entry has tag {tag:#04x}")
        fields = found.setdefault(level, {})
        if field in fields:
            raise SettingsError(f"{name}'s entry of tag {tag:#04x} is given twice")
        fields[field] = value
        at += 3 + length
    return checked(LevelSettings(level, **fields) for level, fields in found.items())


def parse(text: str) -> tuple[LevelSettings, ...]:
    """The settings :func:`fragment` wrote as ``text``, checked. It reads only
    what that writes, comments and blank lines besides; any other line, and a
    setting given twice, is refused by its number, so nothing a hand edit
    added is dropped unseen."""
    found: dict[int, dict[str, object]] = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(";"):
            continue
        if given := _GRAPHICS_LINE.match(line):
            field, what = "graphics", "graphics"
            value: object = tuple(
                None if byte == END else byte
                for byte in (int(file[1:], 16) for file in given[2].split(", "))
            )
        elif given := _MAP_ARRIVAL_LINE.match(line):
            field, what = "map_arrival", "map arrival"
            value = int(given[2], 16)
        else:
            raise SettingsError(
                f"line {number} is not a line of Advanced level settings' "
                f"entries as yi_tools writes them: {line.strip()!r}"
            )
        level = int(given[1], 16)
        fields = found.setdefault(level, {})
        if field in fields:
            raise SettingsError(
                f"line {number} gives level ${level:02X}'s {what} again"
            )
        fields[field] = value
    return checked(LevelSettings(level, **fields) for level, fields in found.items())


def read(src_dir: Path) -> tuple[LevelSettings, ...]:
    """The settings the source root ``src_dir``'s fragment holds
    (:data:`SOURCE_RECORDS`), :func:`parse` refusing it by line."""
    path = src_dir / SOURCE_RECORDS
    try:
        return parse(path.read_text(encoding="utf-8"))
    except SettingsError as error:
        raise SettingsError(f"{path}: {error}") from None


def write_records(output_dir: Path, settings: Iterable[LevelSettings]) -> Path | None:
    """Write the fragment for ``settings`` into
    ``output_dir``/:data:`SETTINGS_DIR` and return that root for the include
    path, ahead of the source's own. With none, the folder is cleared and
    ``None`` returned, and the source's fragment, which holds no entry, is
    read."""
    root = output_dir / SETTINGS_DIR
    if root.exists():
        shutil.rmtree(root)
    given = checked(settings)
    if not given:
        return None
    path = root / RECORDS
    path.parent.mkdir(parents=True)
    path.write_text(fragment(given), encoding="utf-8", newline="\n")
    return root
