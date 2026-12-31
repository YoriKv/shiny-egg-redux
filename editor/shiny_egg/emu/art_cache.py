"""The sprite arts a worker has captured: kept in memory, and in a file beside
the ROM so the next session answers from them.

Runs in the child, and needs no core. ``docs/editor/emulator-worker.md`` has
the file and when it is written.
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from collections.abc import Mapping
from pathlib import Path

from shiny_egg import keyed_file
from shiny_egg.keyed_file import Miss
from shiny_egg.sprite_art import (
    CHARACTER,
    MASK_BYTES,
    SpriteArt,
    color_mask,
    mask_colors,
    pack_characters,
    pack_placed,
    unpack_characters,
    unpack_placed,
)
from yi_tools import layer1_changer, rom_map, sprite_graphics_changer
from yi_tools.level_data import LEVEL_POINTERS, POINTER_ROW
from yi_tools.symbols import SymbolFile

#: The file beside the ROM.
ART_CACHE_SUFFIX = ".sprite-art"
#: Arts kept, in memory and in the file, the least recently used dropped
#: first.
ART_LIMIT = 8192
_MAGIC = b"shiny-egg arts\n"
#: An art key's length.
_DIGEST = hashlib.sha256().digest_size
_COUNT = struct.Struct("<I")
#: An art: its flags; a placed one's colors as a
#: :func:`~shiny_egg.sprite_art.color_mask`, its characters as a count
#: (:data:`_CHARACTERS`) and :func:`~shiny_egg.sprite_art.pack_characters`'
#: bytes, and :func:`~shiny_egg.sprite_art.pack_placed`'s follow. The layout
#: is under ``art_session.ART_VERSION``, which keys the file.
_PLACED = 1
_HIDDEN = 2
_FLAGS = struct.Struct("<B")
_CHARACTERS = struct.Struct("<H")
#: The cartridge header's checksum and its complement, which a build rewrites
#: whenever any byte moves: image offsets the LoROM mapping fixes.
HEADER_CHECKSUM = (0x7FDC, 0x7FE0)
#: Each kind of changer's table, by its label, with no row that loads anything.
_CHANGERS_REST = {
    sprite_graphics_changer.TABLE: sprite_graphics_changer.data(
        sprite_graphics_changer.STOCK
    ),
    layer1_changer.TABLE: layer1_changer.data(
        [(layer1_changer.KEEP,) * layer1_changer.WORDS] * len(layer1_changer.IDS)
    ),
}


def rested_changers(names: Mapping[str, int]) -> dict[int, bytes]:
    """The patches, by image offset, that leave the ROM of labels ``names``
    with no changer that loads a file or a palette: what every capture runs
    over, so no picture depends on the tables. None for a ROM without them."""
    return {
        rom_map.rom_offset(names[table]): data
        for table, data in _CHANGERS_REST.items()
        if table in names
    }


def without_level_data(
    image: bytes, main: SymbolFile, superfx: SymbolFile, rows: int
) -> bytes:
    """``image`` with the bytes zeroed that hold or only locate level streams,
    which no art depends on: a capture places its own streams
    (``docs/editor/emulator-worker.md``). They are the runs of level files and
    of free bytes the build labelled, the first ``rows`` rows of the level
    pointer table, and the header checksum."""
    table = rom_map.rom_offset(dict(main.labels)[LEVEL_POINTERS])
    spans = [
        *((run.start, run.end) for run in rom_map.level_runs(main)),
        *((one.start, one.end) for one in rom_map.free_spans(main, superfx)),
        (table, table + rows * POINTER_ROW),
        HEADER_CHECKSUM,
    ]
    made = bytearray(image)
    for start, end in spans:
        made[start:end] = bytes(end - start)
    return bytes(made)


def art_key(*parts: bytes) -> bytes:
    """One art's key: a digest of everything its picture depends on."""
    return keyed_file.key(*parts)


class ArtCache:
    """Arts by :func:`art_key`, ``None`` for a record that draws nothing.

    ``made_under`` names the ROM, the core and the capture that made them: a
    file made under another is not read, and is replaced at the next save.
    """

    def __init__(self, path: Path, made_under: bytes) -> None:
        self.path = path
        self._made_under = made_under
        self._arts: dict[bytes, SpriteArt | None] = {}
        self._unsaved = False

    def __contains__(self, key: bytes) -> bool:
        return key in self._arts

    def __len__(self) -> int:
        return len(self._arts)

    def get(self, key: bytes) -> SpriteArt | None:
        """The art kept under ``key``, now the most recently used."""
        art = self._arts.pop(key)
        self._arts[key] = art
        return art

    def put(self, key: bytes, art: SpriteArt | None) -> None:
        self._arts[key] = art
        self._unsaved = True
        if len(self._arts) > ART_LIMIT:
            del self._arts[next(iter(self._arts))]

    @property
    def unsaved(self) -> bool:
        """Whether an art was captured since the file was read or written."""
        return self._unsaved

    def load(self) -> str:
        """Take in the file's arts when it is whole and made under this
        cache's key; what happened, in words."""
        body, miss = keyed_file.read(self.path, _MAGIC, self._made_under)
        if miss is Miss.MISSING:
            return "no art cache"
        if isinstance(miss, OSError):
            return f"the art cache could not be read ({miss})"
        if miss is Miss.DAMAGED:
            return "the art cache is damaged"
        if miss is Miss.OTHER_KEY:
            return "the art cache is of another ROM, core or capture"
        for key, art in _decode(zlib.decompress(body)):
            self._arts.setdefault(key, art)
        return f"{len(self._arts)} arts from the art cache"

    def save(self) -> str:
        """Write every art kept, whole or not at all. A failure costs the
        next session its captures and nothing else."""
        error = keyed_file.write(
            self.path, _MAGIC, self._made_under, zlib.compress(_encode(self._arts))
        )
        if error is not None:
            return f"the art cache was not written ({error})"
        self._unsaved = False
        return "the art cache was written"


def _encode(arts: dict[bytes, SpriteArt | None]) -> bytes:
    parts = [_COUNT.pack(len(arts))]
    for key, art in arts.items():
        parts.append(key)
        if art is None:
            parts.append(_FLAGS.pack(0))
        else:
            parts.append(_FLAGS.pack(_PLACED | (_HIDDEN if art.hidden else 0)))
            parts.append(color_mask(art.colors))
            parts.append(_CHARACTERS.pack(len(art.characters)))
            parts.append(pack_characters(art.characters))
            parts.append(pack_placed(art))
    return b"".join(parts)


def _decode(body: bytes) -> list[tuple[bytes, SpriteArt | None]]:
    (count,) = _COUNT.unpack_from(body)
    at = _COUNT.size
    arts: list[tuple[bytes, SpriteArt | None]] = []
    for _ in range(count):
        key = body[at : at + _DIGEST]
        (flags,) = _FLAGS.unpack_from(body, at + _DIGEST)
        at += _DIGEST + _FLAGS.size
        if not flags & _PLACED:
            arts.append((key, None))
            continue
        colors = mask_colors(body[at : at + MASK_BYTES])
        at += MASK_BYTES
        (drawn,) = _CHARACTERS.unpack_from(body, at)
        at += _CHARACTERS.size
        characters = unpack_characters(body[at : at + drawn * CHARACTER.size])
        at += drawn * CHARACTER.size
        x, y, raster, at = unpack_placed(body, at)
        art = SpriteArt(x, y, raster, bool(flags & _HIDDEN), colors, characters)
        arts.append((key, art))
    return arts
