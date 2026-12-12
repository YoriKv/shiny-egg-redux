"""The sprite list's pictures shared between levels, and their file beside
the ROM.

A sprite whose :class:`~shiny_egg.sprite_catalog.SpritePicture` is one of
:data:`SHAREABLE` draws alone the same in every level that holds what its
picture depends on (``docs/editor/sprites.md`` "The catalog"). So a picture
captured over one level is kept as a :class:`SharedPicture`, its art and
those dependencies, and :class:`SharedPictures` answers a later level with it
when that level's :class:`LevelFacts` provide them:

- **each character the capture drew** that the capturing level's graphics
  files explain (:func:`~shiny_egg.graphics_source.character_file`) holds
  the same bytes at its VRAM address in the level's files. One they do not
  explain (the SuperFX's dynamic tiles, rows the game writes as it runs) is
  provided by every level, while the asset set stands that it was captured
  under: :attr:`LevelFacts.assets`;
- **each CGRAM entry it drew with** holds the color the capturing level's
  CGRAM held there at rest;
- **the sprite's own graphics file** (``DATA_sprite_gfx_file_table``) is in
  the same spriteset slots, or in none, or on the common page in both
  (:func:`placement`).

Everything else a picture depends on is :attr:`LevelFacts.code`: the built
ROM less its level data and the preview's sets but the assets' and the level
settings'. Another code empties the cache. ``docs/editor/editing.md``
"Shared sprite pictures" is the design.

Qt-free.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from shiny_egg import keyed_file
from shiny_egg.asset_loading import loading
from shiny_egg.graphics import catalogue, raw
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_layouts import PLANAR_4BPP
from shiny_egg.graphics_source import VramFiles
from shiny_egg.header import MODE_FIELD, SPRITE_TILESET
from shiny_egg.keyed_file import Miss
from shiny_egg.level_settings import shown_graphics
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.list_filters import COMMON_ANYWAY, COMMON_PAGE, spriteset_row
from shiny_egg.raster import BYTES_PER_PIXEL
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
from shiny_egg.sprite_catalog import SPECIAL, SpritePicture, info
from shiny_egg.tiles import VRAM_BYTES
from shiny_egg.workspace import Reads

#: The pictures that may be used in another level.
SHAREABLE = frozenset({SpritePicture.FILES, SpritePicture.DYNAMIC, SpritePicture.NONE})
#: A sprite character's bytes: 4bpp.
CHARACTER_BYTES = PLANAR_4BPP.tile_bytes
#: Pictures kept per sprite, the most recently stored first.
VARIANTS = 8

#: The file beside the ROM.
SUFFIX = ".sprite-pictures"
#: Raised with any change to what a picture depends on or to the file's
#: layout, so a file of the old one is not read.
VERSION = 1
_MAGIC = b"shiny-egg sprite pictures\n"
_DIGEST = 32
_COUNT = struct.Struct("<I")
_HEAD = struct.Struct("<HBB")
_SHORT = struct.Struct("<H")
_ART = 1
_HIDDEN = 2
_COMMON = 4
_ASSETS = 8

#: Where a sprite's own graphics file is in a level's spriteset: the slots
#: holding it, none for a file the level does not load, or ``None`` for a
#: sprite on the common page.
type Placement = tuple[int, ...] | None


def shareable(id: int) -> bool:
    """Whether sprite ``id``'s picture alone may be used in another level."""
    return id < SPECIAL and info(id).picture in SHAREABLE


def placement(sprite_files: bytes, spriteset: bytes, id: int) -> Placement:
    """Where sprite ``id``'s own file is among ``spriteset``, a level's six
    files; ``sprite_files`` is ``DATA_sprite_gfx_file_table``
    (:func:`shiny_egg.list_filters.in_spriteset`)."""
    if id * 2 >= len(sprite_files) or id in COMMON_ANYWAY:
        return None
    file = sprite_files[id * 2]
    if file == COMMON_PAGE:
        return None
    return tuple(slot for slot, held in enumerate(spriteset) if held == file)


@dataclass(frozen=True)
class LevelFacts:
    """What a level provides a picture, as its load leaves it."""

    #: Everything but the level that a picture depends on: the cache holds
    #: one code at a time (:func:`code_key`).
    code: bytes
    #: The preview's asset set, as a digest: what a character no file
    #: explains is captured under.
    assets: bytes
    #: The 32 bytes the level's graphics files hold at each VRAM byte
    #: address a 4bpp file's character starts at, every 32 bytes
    #: (:func:`files_held`).
    files: Mapping[int, bytes] = field(repr=False)
    #: CGRAM as the level's load leaves it, at rest.
    cgram: bytes = field(repr=False)
    #: ``DATA_sprite_gfx_file_table`` as the level is loaded under.
    sprite_files: bytes = field(repr=False)
    #: The six files the level's spriteset loads, under its graphics setting.
    spriteset: bytes

    def placement(self, id: int) -> Placement:
        return placement(self.sprite_files, self.spriteset, id)

    def color(self, entry: int) -> bytes:
        return self.cgram[2 * entry : 2 * entry + 2]


def files_held(
    vram: VramFiles, file_bytes: Callable[[GraphicsFile], bytes]
) -> dict[int, bytes]:
    """:attr:`LevelFacts.files` of the level ``vram`` is the files of, with
    ``file_bytes`` each file's bytes as the level is loaded with them: what
    :func:`~shiny_egg.graphics_source.character_file` compares a 4bpp
    character with."""
    held: dict[int, bytes] = {}
    for address in range(0, VRAM_BYTES, CHARACTER_BYTES):
        found = vram.file_at(address)
        if found is None or found[0].layout is not PLANAR_4BPP:
            continue
        file, offset = found
        data = file_bytes(file)[offset : offset + CHARACTER_BYTES]
        if len(data) == CHARACTER_BYTES:
            held[address] = data
    return held


def _explained(facts: LevelFacts, address: int, data: bytes) -> bool:
    if address % CHARACTER_BYTES:
        raise ValueError(f"a sprite character at VRAM ${address:04X} is not aligned")
    return facts.files.get(address) == data


@dataclass(frozen=True)
class SharedPicture:
    """A sprite's picture alone and what it depends on."""

    id: int
    #: ``None``: the sprite draws nothing.
    art: SpriteArt | None
    #: Where the capturing level loads the sprite's own file.
    placement: Placement
    #: The addresses of :attr:`art`'s characters the capturing level's files
    #: do not explain: provided everywhere under :attr:`assets`.
    untraced: frozenset[int]
    #: Each CGRAM entry the art draws with, ascending, and its color.
    colors: tuple[tuple[int, bytes], ...]
    #: The asset set it was captured under, when :attr:`untraced` has any.
    assets: bytes | None

    @classmethod
    def captured(
        cls, id: int, art: SpriteArt | None, facts: LevelFacts
    ) -> SharedPicture | None:
        """Sprite ``id``'s ``art`` captured over the level of ``facts``, or
        ``None`` where it is not shared: a sprite not :func:`shareable`, or
        art with no characters, found on the background layers."""
        if not shareable(id):
            return None
        where = facts.placement(id)
        if art is None:
            return cls(id, None, where, frozenset(), (), None)
        if not art.characters:
            return None
        untraced = frozenset(
            address
            for address, _, data in art.characters
            if not _explained(facts, address, data)
        )
        colors = tuple((entry, facts.color(entry)) for entry in sorted(art.colors))
        return cls(id, art, where, untraced, colors, facts.assets if untraced else None)

    def fits(self, facts: LevelFacts) -> bool:
        """Whether the level of ``facts`` provides what this depends on."""
        if facts.placement(self.id) != self.placement:
            return False
        if self.assets is not None and self.assets != facts.assets:
            return False
        if any(facts.color(entry) != color for entry, color in self.colors):
            return False
        drawn = () if self.art is None else self.art.characters
        return all(
            address in self.untraced or _explained(facts, address, data)
            for address, _, data in drawn
        )


class SharedPictures:
    """The shared pictures of one code, by sprite ID."""

    def __init__(self) -> None:
        self.code: bytes | None = None
        self.assets: bytes | None = None
        self._by_id: dict[int, list[SharedPicture]] = {}
        #: A picture was stored since the file was read or written.
        self.unsaved = False

    def __len__(self) -> int:
        return sum(map(len, self._by_id.values()))

    def __iter__(self) -> Iterator[SharedPicture]:
        for pictures in self._by_id.values():
            yield from pictures

    def adopt(self, facts: LevelFacts) -> bool:
        """Follow the code and the asset set of ``facts``, the current
        level's: another code empties the cache, another asset set drops each
        picture with a character no file explains. Whether the code was
        another."""
        other = facts.code != self.code
        if other:
            self._by_id.clear()
            self.code = facts.code
            self.unsaved = False
        if facts.assets != self.assets:
            self.assets = facts.assets
            for id, pictures in list(self._by_id.items()):
                kept = [one for one in pictures if one.assets in (None, facts.assets)]
                if len(kept) != len(pictures):
                    self.unsaved = True
                if kept:
                    self._by_id[id] = kept
                else:
                    del self._by_id[id]
        return other

    def store(self, id: int, art: SpriteArt | None, facts: LevelFacts) -> bool:
        """Keep sprite ``id``'s ``art`` captured over the level of ``facts``;
        whether it was kept. Not one that is not shared, one of another code
        or asset set than the cache's, or one kept already."""
        if facts.code != self.code:
            return False
        picture = SharedPicture.captured(id, art, facts)
        if picture is None or picture.assets not in (None, self.assets):
            return False
        return self._keep(picture)

    def restore(self, pictures: Iterable[SharedPicture]) -> None:
        """Take in ``pictures``, read from the file of the cache's code: those
        of another asset set are left out. Not :attr:`unsaved`."""
        unsaved = self.unsaved
        for picture in reversed(tuple(pictures)):
            if picture.assets in (None, self.assets):
                self._keep(picture)
        self.unsaved = unsaved

    def look(self, id: int, facts: LevelFacts) -> SharedPicture | None:
        """Sprite ``id``'s picture the level of ``facts`` provides; ``None``
        for none, or for facts of another code."""
        if facts.code != self.code:
            return None
        return next((one for one in self._by_id.get(id, ()) if one.fits(facts)), None)

    def _keep(self, picture: SharedPicture) -> bool:
        pictures = self._by_id.setdefault(picture.id, [])
        if picture in pictures:
            return False
        pictures.insert(0, picture)
        del pictures[VARIANTS:]
        self.unsaved = True
        return True


def code_key(rom_digest: bytes, patches: Mapping[int, bytes]) -> bytes:
    """:attr:`LevelFacts.code`: ``rom_digest``, the built ROM's less its
    level data, and the preview's set but its assets' and level settings'."""
    return keyed_file.key(b"code", rom_digest, *_patch_parts(patches))


def assets_key(patches: Mapping[int, bytes]) -> bytes:
    """:attr:`LevelFacts.assets` of the preview's asset set."""
    return keyed_file.key(b"assets", *_patch_parts(patches))


def _patch_parts(patches: Mapping[int, bytes]) -> list[bytes]:
    return [
        offset.to_bytes(4, "little") + bytes(data)
        for offset, data in sorted(patches.items())
    ]


@dataclass(frozen=True)
class FactsAnswer:
    """What a facts ask answers."""

    facts: LevelFacts
    #: The pictures the file held under the facts' code, when it was read;
    #: ``None`` when it was not.
    restored: tuple[SharedPicture, ...] | None = None
    #: What reading the file came to, in words; ``None`` when it was not.
    said: str | None = None


@dataclass(frozen=True, eq=False)
class FactsMeasure:
    """Makes a level's :class:`FactsAnswer` of the snapshot of its empty
    copy, on the loader's thread: reads the level's graphics files through
    ``view`` and, when the code is not ``read_unless``, the file."""

    view: Reads
    level: int
    world: int
    #: The level's header fields (:func:`shiny_egg.header.fields`).
    fields: tuple[int, ...]
    rom: Path
    #: The preview's set but its assets' and level settings'.
    code_patches: Mapping[int, bytes]
    #: The preview's asset set.
    asset_patches: Mapping[int, bytes]
    #: The built ROM's digest less its level data.
    rom_digest: Callable[[Path], bytes]
    #: The code the cache holds: its file is not read again.
    read_unless: bytes | None

    def __call__(self, snapshot: LevelSnapshot) -> FactsAnswer:
        view, project = self.view, self.view.project
        graphics = shown_graphics(view, self.level)
        vram = VramFiles.of_level(
            catalogue(project),
            loading(project),
            self.fields,
            self.world,
            graphics=graphics,
        )
        facts = LevelFacts(
            code_key(self.rom_digest(self.rom), self.code_patches),
            assets_key(self.asset_patches),
            files_held(vram, cache(lambda file: raw(view, file))),
            snapshot.cgram,
            snapshot.sprite_files,
            spriteset_row(
                snapshot.spriteset_files,
                self.fields[SPRITE_TILESET],
                self.fields[MODE_FIELD],
                graphics,
            ),
        )
        if facts.code == self.read_unless:
            return FactsAnswer(facts)
        restored, said = read(file_of(self.rom), facts.code)
        return FactsAnswer(facts, restored, said)


# -- the file ----------------------------------------------------------------


def file_of(rom: Path) -> Path:
    """The file beside ``rom`` its shared pictures are kept in."""
    return rom.with_suffix(SUFFIX)


def _file_key(code: bytes) -> bytes:
    return keyed_file.key(b"sprite pictures %d" % VERSION, code)


def read(path: Path, code: bytes) -> tuple[tuple[SharedPicture, ...], str]:
    """The pictures the file at ``path`` holds under ``code``, and what
    reading it came to, in words: none for a file missing, damaged, of
    another code or version, or unreadable."""
    body, miss = keyed_file.read(path, _MAGIC, _file_key(code))
    if miss is Miss.MISSING:
        return (), "no shared sprite pictures"
    if isinstance(miss, OSError):
        return (), f"the shared sprite pictures could not be read ({miss})"
    if miss is Miss.DAMAGED:
        return (), "the shared sprite pictures are damaged"
    if miss is Miss.OTHER_KEY:
        return (), "the shared sprite pictures are of another ROM or patch set"
    try:
        pictures = decode(zlib.decompress(body))
    except (zlib.error, struct.error, ValueError) as error:
        return (), f"the shared sprite pictures are damaged ({error})"
    return pictures, f"{len(pictures)} shared sprite pictures"


def write(path: Path, code: bytes, pictures: Iterable[SharedPicture]) -> str:
    """Write ``pictures`` under ``code`` to ``path``, whole or not at all;
    what came of it, in words."""
    error = keyed_file.write(
        path, _MAGIC, _file_key(code), zlib.compress(encode(pictures))
    )
    if error is not None:
        return f"the shared sprite pictures were not written ({error})"
    return "the shared sprite pictures were written"


def encode(pictures: Iterable[SharedPicture]) -> bytes:
    """``pictures`` as the file's body holds them, before compression: a
    count, then each one's ID, flags and slots, its asset set, and its
    art's colors, characters, untraced addresses, color values and place,
    size and pixels."""
    held = tuple(pictures)
    parts = [_COUNT.pack(len(held))]
    for one in held:
        art, slots = one.art, one.placement
        flags = (
            (_ART if art is not None else 0)
            | (_HIDDEN if art is not None and art.hidden else 0)
            | (_COMMON if slots is None else 0)
            | (_ASSETS if one.assets is not None else 0)
        )
        slots = slots or ()
        parts.append(_HEAD.pack(one.id, flags, len(slots)) + bytes(slots))
        if one.assets is not None:
            parts.append(one.assets)
        if art is None:
            continue
        parts.append(color_mask(art.colors))
        parts.append(_SHORT.pack(len(art.characters)))
        parts.append(pack_characters(art.characters))
        parts.append(_SHORT.pack(len(one.untraced)))
        parts.extend(_SHORT.pack(address) for address in sorted(one.untraced))
        parts.extend(color for _, color in one.colors)
        parts.append(pack_placed(art))
    return b"".join(parts)


def decode(body: bytes) -> tuple[SharedPicture, ...]:
    """The pictures :func:`encode` wrote; :class:`ValueError` or
    :class:`struct.error` for bytes it did not."""
    (count,) = _COUNT.unpack_from(body)
    at = _COUNT.size
    pictures = []
    for _ in range(count):
        id, flags, slot_count = _HEAD.unpack_from(body, at)
        at += _HEAD.size
        slots = tuple(body[at : at + slot_count])
        at += slot_count
        where = None if flags & _COMMON else slots
        assets = None
        if flags & _ASSETS:
            assets = body[at : at + _DIGEST]
            at += _DIGEST
        if not flags & _ART:
            pictures.append(SharedPicture(id, None, where, frozenset(), (), assets))
            continue
        colors = mask_colors(body[at : at + MASK_BYTES])
        at += MASK_BYTES
        (drawn,) = _SHORT.unpack_from(body, at)
        at += _SHORT.size
        characters = unpack_characters(body[at : at + drawn * CHARACTER.size])
        at += drawn * CHARACTER.size
        (untraced_count,) = _SHORT.unpack_from(body, at)
        at += _SHORT.size
        untraced = frozenset(
            _SHORT.unpack_from(body, at + 2 * index)[0]
            for index in range(untraced_count)
        )
        at += 2 * untraced_count
        values = []
        for entry in sorted(colors):
            values.append((entry, body[at : at + 2]))
            at += 2
        x, y, raster, at = unpack_placed(body, at)
        if len(raster.pixels) != raster.width * raster.height * BYTES_PER_PIXEL:
            raise ValueError("a picture is cut short")
        art = SpriteArt(x, y, raster, bool(flags & _HIDDEN), colors, characters)
        pictures.append(SharedPicture(id, art, where, untraced, tuple(values), assets))
    if at != len(body):
        raise ValueError(f"{len(body) - at} bytes follow the last picture")
    return tuple(pictures)
