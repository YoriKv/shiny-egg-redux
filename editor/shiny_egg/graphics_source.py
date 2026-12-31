"""Where a level's graphics come from: the graphics file, and the palette,
of the characters one selected object or sprite draws, what Project >
Graphics' From Selected Object finds; and for every character the current
level draws, the palettes each file is drawn with there (:func:`level_usage`).

One route for all: **character, VRAM address, the scene-program entry that
loaded it there, file.** An object's characters are those of the cells it
stamped last, read through the picture's Map16 tables as Layer 1 draws them;
a sprite's, those its art carries
(:attr:`~shiny_egg.sprite_art.SpriteArt.characters`); the level's, those of
every cell it places, of Layers 2 and 3's tilemaps where they show, and of
its sprites' art. Blank characters,
every pixel color 0, do not count. The level's scene program
(:func:`shiny_egg.graphics_catalog.level_entries`) says which file each VRAM
byte holds, a later entry over an earlier one, and a character counts for
that file only while its bytes, as it was drawn, are the file's at that
offset as the level was loaded with it. A character no entry put there, or
one the game wrote over as it ran -- an animated tile, Yoshi's frames, what
a sprite loads as it spawns -- has no file. ``docs/editor/graphics.md`` is
the design.

Qt-free.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache

from shiny_egg.asset_loading import Loading, ProgramEntry, SliceEntry
from shiny_egg.background import Layer, shown_layers
from shiny_egg.edit import Item, Level, PlacedSprite
from shiny_egg.graphics_catalog import GraphicsFile, level_entries
from shiny_egg.graphics_layouts import MODE7, PLANAR_2BPP, PLANAR_4BPP
from shiny_egg.level import cell_word, layer_1_tiles, map16_words, placed_words
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.marks import shown_and_buried
from shiny_egg.ppu import Registers
from shiny_egg.sprite_art import SpriteArt
from shiny_egg.tilemap_catalog import Scene, scene_loads
from shiny_egg.tiles import VRAM_BYTES, Tiles

#: Bytes a VRAM word address counts.
WORD = 2
#: The bytes of a character of each layout a character is drawn from.
CHARACTER_BYTES = {
    PLANAR_4BPP: PLANAR_4BPP.tile_bytes,
    PLANAR_2BPP: PLANAR_2BPP.tile_bytes,
}

#: The palettes each file is drawn with in a level: a palette as
#: :data:`Character` names it, to how many of the file's characters are
#: drawn with it.
type Usage = Mapping[GraphicsFile, Mapping[int, int]]


def selected_record(document: Level, selection: Collection[int]) -> Item | None:
    """The one object or sprite ``selection`` holds, and nothing else; else
    ``None``: nothing, several, or an exit."""
    if len(selection) != 1:
        return None
    (uid,) = selection
    for placed in document.placed:
        if placed.uid == uid:
            return placed.object
    for placed in document.sprites:
        if placed.uid == uid:
            return placed.sprite
    return None


class VramFiles:
    """Which graphics file each byte of VRAM holds once a scene program has
    run: ``entries`` (:func:`~shiny_egg.graphics_catalog.scene_entries`),
    each with the files it may decompress, in order, a later one over an
    earlier one. A level is the scene whose program and direct page its
    header fills (:meth:`of_level`); any other screen's is its
    :class:`~shiny_egg.tilemap_catalog.Scene`'s (:meth:`of_scene`).

    An LZ16 entry and a piece of an uncompressed file
    (:class:`~shiny_egg.asset_loading.SliceEntry`) write the bytes they say;
    an LZ2 entry the whole file, so
    one whose number names no graphics file (a tilemap, whose length the
    catalogue does not know), or one that may be several, is left out. A
    Mode 7 file is unpacked into the high byte of each word from its
    destination on, a pixel a byte (:func:`~shiny_egg.graphics_layouts.mode7_lane`),
    and its offset at a byte is that pixel's, an index into its lane. What
    the game writes after the program is not here: :func:`character_file`
    compares the bytes."""

    def __init__(
        self,
        entries: Iterable[
            tuple[ProgramEntry | SliceEntry, tuple[GraphicsFile | None, ...]]
        ],
    ) -> None:
        #: Index into :attr:`_owners` of each byte; 0 for one no file holds.
        self._held = bytearray(VRAM_BYTES)
        self._owners: list[tuple[GraphicsFile | None, int]] = [(None, 0)]
        for entry, loaded in entries:
            file = loaded[0] if len(loaded) == 1 else None
            size = entry.size
            if size is None and file is not None:
                size = file.size
            if size is None:
                continue
            start = entry.destination * WORD
            if file is not None and file.layout is MODE7:
                # Each pixel a high byte: odd bytes, from the word on.
                start += 1
                held = range(start, start + 2 * WORD * size, WORD)
            else:
                held = range(start, start + size)
            self._owners.append((file, start - entry.offset))
            owner = len(self._owners) - 1
            for at in held:
                self._held[at % VRAM_BYTES] = owner

    @classmethod
    def of_level(
        cls,
        files: Sequence[GraphicsFile],
        read: Loading,
        fields: Sequence[int],
        world: int,
        *,
        graphics: Sequence[int | None] | None,
    ) -> VramFiles:
        """A level's whose header holds ``fields``, loaded in ``world`` under
        its graphics setting ``graphics``
        (:func:`~shiny_egg.graphics_catalog.level_entries`)."""
        return cls(level_entries(files, read, fields, world, graphics=graphics))

    @classmethod
    def of_scene(
        cls, files: Sequence[GraphicsFile], read: Loading, scene: Scene
    ) -> VramFiles:
        """``scene``'s, as :func:`shiny_egg.tilemaps.vram` builds its VRAM
        (:func:`~shiny_egg.tilemap_catalog.scene_loads`)."""
        return cls(scene_loads(scene, files, read))

    def file_at(self, address: int) -> tuple[GraphicsFile, int] | None:
        """The file the VRAM byte at ``address`` is from and the byte's offset
        in it, or ``None``."""
        file, start = self._owners[self._held[address]]
        if file is None:
            return None
        offset = (address - start) % VRAM_BYTES
        return file, offset // WORD if file.layout is MODE7 else offset


@dataclass(frozen=True)
class FromFile:
    """The characters a record draws from one file."""

    file: GraphicsFile
    #: Each character's VRAM byte address.
    characters: frozenset[int]
    #: How many of the characters are drawn with each palette
    #: (:data:`Character`); one drawn with two counts in both.
    rows: dict[int, int]

    @property
    def row(self) -> int:
        """The palette the most of its characters are drawn with, the lower
        on a tie."""
        return min(self.rows, key=lambda row: (-self.rows[row], row))


@dataclass(frozen=True)
class Source:
    """Where a record's characters come from."""

    #: How many distinct characters it draws, by address, blank ones left
    #: out.
    characters: int
    #: Each file it draws characters from, the most characters first.
    files: tuple[FromFile, ...]

    @property
    def best(self) -> FromFile | None:
        """The file it draws the most characters from, or ``None``."""
        return self.files[0] if self.files else None


#: A character drawn: its VRAM byte address, the palette its draw names and
#: its bytes as the VRAM it was drawn from held them. The palette is a CGRAM
#: row of sixteen for a 4bpp character, 0-7 a background's and 8-15 a
#: sprite's, and a group of four for a 2bpp one, 0-7 BG3's in BG mode 1;
#: the bytes' length, and so the file's layout, says which.
Character = tuple[int, int, bytes]


def _drawn(tiles: Tiles, entries: Iterable[int]) -> set[Character]:
    """The characters ``tiles`` draws for the tilemap words ``entries``,
    blank ones left out."""
    return {
        (tiles.address(entry), tiles.palette(entry), tiles.raw(entry))
        for entry in entries
        if tiles.colors(entry)
    }


def layer_1_characters(
    snapshot: LevelSnapshot, words: Iterable[int]
) -> frozenset[Character]:
    """The characters Layer 1 draws for the cell words ``words``, through
    ``snapshot``'s Map16 tables, blank ones left out."""
    entries = {entry for word in set(words) for entry in map16_words(snapshot, word)}
    return frozenset(_drawn(layer_1_tiles(snapshot), entries))


def object_characters(
    snapshot: LevelSnapshot, records: Collection[int]
) -> frozenset[Character]:
    """The characters the object records at ``records``, indexes into
    ``snapshot.footprints``, show: those of every cell one of them stamped
    last, from ``snapshot``'s VRAM, blank ones left out."""
    shown, _ = shown_and_buried(snapshot.footprints, records)
    return layer_1_characters(snapshot, (cell_word(snapshot, cell) for cell in shown))


def background_characters(snapshot: LevelSnapshot) -> frozenset[Character]:
    """The characters of Layers 2 and 3's whole tilemaps where the level
    shows them (:func:`shiny_egg.background.shown_layers`), blank ones left
    out: a 2bpp layer's 16 bytes each, named by its group of four."""
    registers = Registers.decode(snapshot.registers)
    found: set[Character] = set()
    for layer, depth in shown_layers(snapshot, registers):
        plane = Layer.of(snapshot, registers, layer, depth)
        found |= _drawn(plane.tiles, plane.entries())
    return frozenset(found)


def level_characters(
    snapshot: LevelSnapshot,
    document: Level,
    art: Callable[[PlacedSprite], SpriteArt | None],
) -> frozenset[Character]:
    """Every character the level ``snapshot`` is a picture of draws: those
    of each cell it places on Layer 1 (:func:`shiny_egg.level.placed_words`),
    of Layers 2 and 3 (:func:`background_characters`), and of the ``art`` of
    each of ``document``'s sprites that has one."""
    found = set(layer_1_characters(snapshot, placed_words(snapshot)))
    found |= background_characters(snapshot)
    for placed in document.sprites:
        drawn = art(placed)
        if drawn is not None:
            found |= drawn.characters
    return frozenset(found)


def record_characters(
    snapshot: LevelSnapshot,
    document: Level,
    uid: int,
    art: Callable[[PlacedSprite], SpriteArt | None],
) -> frozenset[Character]:
    """The characters the record ``uid`` of ``document`` draws, ``snapshot``
    its picture: an object's by :func:`object_characters`, a sprite's from
    its ``art``; none for a sprite with no art."""
    for index, placed in enumerate(document.placed):
        if placed.uid == uid:
            return object_characters(snapshot, {index})
    for placed in document.sprites:
        if placed.uid == uid:
            drawn = art(placed)
            return frozenset() if drawn is None else drawn.characters
    raise ValueError(f"no object or sprite has uid {uid}")


def selection_characters(
    snapshot: LevelSnapshot,
    document: Level,
    selection: Collection[int],
    art: Callable[[PlacedSprite], SpriteArt | None],
) -> frozenset[Character]:
    """The characters the records of ``document`` whose uids are in
    ``selection`` draw, ``snapshot`` its picture: :func:`record_characters`
    of each, its objects' taken together by stream index. An exit draws
    none."""
    records = {index for index, uid in enumerate(document.uids) if uid in selection}
    found = set(object_characters(snapshot, records)) if records else set()
    for placed in document.sprites:
        if placed.uid in selection and (drawn := art(placed)) is not None:
            found |= drawn.characters
    return frozenset(found)


def character_file(
    vram: VramFiles,
    address: int,
    data: bytes,
    file_bytes: Callable[[GraphicsFile], bytes],
) -> tuple[GraphicsFile, int] | None:
    """The file a character drawn from VRAM byte ``address`` with the bytes
    ``data`` is from, and its offset there: the file :meth:`VramFiles.file_at`
    names, when its characters are ``data``'s length
    (:data:`CHARACTER_BYTES`) and ``file_bytes`` of it holds ``data`` at that
    offset. ``None`` for one no entry loaded, or one the game wrote over."""
    held = vram.file_at(address)
    if held is None:
        return None
    file, offset = held
    if CHARACTER_BYTES.get(file.layout) != len(data):
        return None
    if file_bytes(file)[offset : offset + len(data)] != data:
        return None
    return held


def source(
    characters: Collection[Character],
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
    changed: Collection[VramFiles] = (),
) -> Source:
    """Where ``characters`` come from in ``vram``: the file at each one's
    address, when the file's characters are its length
    (:data:`CHARACTER_BYTES`) and its bytes are ``file_bytes``' of that file
    there; else the file one of ``changed`` has there so, VRAM past the
    level's Sprite Graphics Changers."""
    by_file: dict[GraphicsFile, set[int]] = {}
    rows: dict[GraphicsFile, Counter[int]] = {}
    file_bytes = cache(file_bytes)
    for address, row, data in characters:
        for held_by in (vram, *changed):
            held = character_file(held_by, address, data, file_bytes)
            if held is not None:
                break
        if held is None:
            continue
        file = held[0]
        by_file.setdefault(file, set()).add(address)
        rows.setdefault(file, Counter())[row] += 1
    found = [
        FromFile(file, frozenset(held), dict(rows[file]))
        for file, held in by_file.items()
    ]
    found.sort(key=lambda one: (-len(one.characters), one.file.name))
    return Source(len({address for address, _, _ in characters}), tuple(found))


def selection_source(
    snapshot: LevelSnapshot,
    document: Level,
    selection: Collection[int],
    art: Callable[[PlacedSprite], SpriteArt | None],
    files: Sequence[GraphicsFile],
    read: Loading,
    fields: Sequence[int],
    world: int,
    file_bytes: Callable[[GraphicsFile], bytes],
    *,
    graphics: Sequence[int | None] | None,
) -> Source:
    """Where the one record ``selection`` holds (:func:`selected_record`)
    draws its characters from, in the level whose header holds ``fields`` in
    ``world`` under its graphics setting ``graphics``, with ``files`` the
    catalogue, ``read`` what the loaders read and ``file_bytes`` each file's
    bytes as the level was loaded with them."""
    (uid,) = selection
    return source(
        record_characters(snapshot, document, uid, art),
        VramFiles.of_level(files, read, fields, world, graphics=graphics),
        file_bytes,
    )


def level_usage(
    snapshot: LevelSnapshot,
    document: Level,
    art: Callable[[PlacedSprite], SpriteArt | None],
    files: Sequence[GraphicsFile],
    read: Loading,
    fields: Sequence[int],
    world: int,
    file_bytes: Callable[[GraphicsFile], bytes],
    *,
    graphics: Sequence[int | None] | None,
) -> Usage:
    """How many distinct characters of each file each palette draws in the
    level ``snapshot`` is a picture of (:func:`level_characters`), with the
    arguments :func:`selection_source` takes. A file the level draws
    nothing of is not in it."""
    return usage(
        level_characters(snapshot, document, art),
        VramFiles.of_level(files, read, fields, world, graphics=graphics),
        file_bytes,
    )


def usage(
    characters: Collection[Character],
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
    changed: Collection[VramFiles] = (),
) -> Usage:
    """How many of ``characters`` each palette draws of each file, as
    :func:`source` finds their files: :func:`level_usage` past the
    characters, which reads no widget or document and so runs on a
    thread."""
    found = source(characters, vram, file_bytes, changed)
    return {one.file: one.rows for one in found.files}
