"""The Tilemap Editor's three layers: which file each shows, each drawn over
its own scene's VRAM and changed a cell at a time, and the three laid
together.

A :class:`Slot` is a file on a layer as one scene shows it (a
:class:`~shiny_egg.tilemaps.Shown`). Opening on a file fills its layer's
slot and the others from the files the same scene places on them
(:func:`slots_for`); each slot offers the files some scene places on its
layer (:func:`offers`). Slots are independent: each layer is drawn from its
own scene's VRAM, so a mix of scenes still draws each right.

A Mode 7 map is the only layer of its scene: its slot is BG1's, and opening
on it leaves BG2 and BG3 empty, Mode 7 having no others
(:func:`slots_for`).

A :class:`LayerPicture` holds one slot's layer as a picture and its file's
bytes, read and written through its :class:`~shiny_egg.tilemap_edit.CellCodec`
-- a word a cell, or a Mode 7 map's byte -- and
:meth:`~LayerPicture.set_words` repaints only the cells that change, which
the layer's cache of a cell's pixels makes cheap. :func:`composite` lays
rasters over a backdrop as the PPU's priorities order them, here and for
the world map's picture (:func:`shiny_egg.world_map.map_picture`).

A :class:`CharacterSource` is what the picker
(:class:`~shiny_egg.ui.tilemap_picker.CharacterPicker`) offers characters
from: a :class:`LayerPicture`, or a level's Layer 1 for the Custom Tiles
window (:class:`shiny_egg.custom_tiles_sheet.LevelCharacters`).

``docs/editor/tilemap-editor.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from shiny_egg.background import Layer
from shiny_egg.mode7 import Mode7Layer, write_map
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from shiny_egg.tilemap_catalog import Scene, TilemapFile, title_loaded, with_title_loads
from shiny_egg.tilemap_edit import CellCodec
from shiny_egg.tilemap_rows import first_placement
from shiny_egg.tilemap_stamps import Cell, Stamp, word_of
from shiny_egg.tilemaps import (
    Shown,
    Sources,
    addresses,
    placement,
    shown_layer,
    write_wrapped,
)
from shiny_egg.tiles import CHARACTER_SIDE, TILE_NUMBER, VRAM_BYTES, Tiles
from shiny_egg.title_tiles import Loads

#: The layers the editor has a slot for.
LAYERS = (1, 2, 3)
#: The characters a word can name, and how many the picker shows a row.
CHARACTERS = TILE_NUMBER + 1
PICKER_COLUMNS = 16
#: The picker's rows where it shows every character a word can name.
EVERY_ROW = tuple(range(CHARACTERS // PICKER_COLUMNS))
#: The colors a row of the picker's palette view holds on a Mode 7 map,
#: whose character sets are of sixteen.
MODE7_ROW = 16
#: The planes laid together, back to front, as mode 1 orders them with
#: BG3's priority bit clear: BG3's low words and its high, BG2's low,
#: BG1's low, BG2's high, BG1's high.
ORDER = ((3, False), (3, True), (2, False), (1, False), (2, True), (1, True))
#: The same with BGMODE's BG3 priority bit set: BG3's high words in front.
ORDER_BG3_ON_TOP = (
    (3, False),
    (2, False),
    (1, False),
    (2, True),
    (1, True),
    (3, True),
)


@dataclass(frozen=True)
class Slot:
    """A file on a layer, as a scene shows it."""

    file: TilemapFile
    shown: Shown

    @property
    def layer(self) -> int:
        return self.shown.layer

    @property
    def scene(self) -> Scene:
        return self.shown.scene

    @property
    def bg3_on_top(self) -> bool:
        """Whether its scene shows BG3's high words over every layer, as a
        tilemap in code declares
        (:attr:`~shiny_egg.code_tilemaps.Declared.bg3_on_top`)."""
        code = self.file.code
        return code is not None and code.declared.bg3_on_top

    @property
    def origin(self) -> Cell:
        """The cell of the layer's tilemap its first cell is: a tilemap in
        code's box's top-left, else the tilemap's own."""
        code = self.file.code
        return (0, 0) if code is None else (code.box.left, code.box.top)


@dataclass(frozen=True)
class EditRequest:
    """The editor asked for on ``slot``, read from ``known``, under the
    colors named ``chosen`` (a palette choice's name, or Automatic), in
    Tiles, or in Pixels with ``pixels``."""

    known: Sources
    slot: Slot
    chosen: str
    pixels: bool = False


def retitled_slot(slot: Slot, title: Loads) -> Slot:
    """``slot`` with its file's title scenes and its own loading ``title``
    (:func:`shiny_egg.tilemaps.retitled`)."""
    (file,) = with_title_loads((slot.file,), title.extra, title.reserved)
    scene = title_loaded(slot.scene, title.extra, title.reserved)
    return Slot(file, replace(slot.shown, scene=scene))


def placed_on(scene: Scene, known: Sources) -> list[Slot]:
    """The files ``scene`` places on a layer, in the catalogue's order."""
    found = []
    for file in known.files:
        if not addresses(file, scene, known.read):
            continue
        shown = placement(file, scene, known)
        if isinstance(shown, Shown):
            found.append(Slot(file, shown))
    return found


def slots_for(
    slot: Slot, known: Sources, readable: Callable[[TilemapFile], bool]
) -> dict[int, Slot]:
    """``slot`` on its layer, and on each other layer the first file
    ``slot``'s scene places there that is ``readable``; a Mode 7 map
    alone."""
    found = {slot.layer: slot}
    if slot.shown.mode7:
        return found
    for other in placed_on(slot.scene, known):
        if other.shown.mode7:
            continue
        if other.layer not in found and readable(other.file):
            found[other.layer] = other
    return found


def offers(
    known: Sources, scene: Scene, readable: Callable[[TilemapFile], bool]
) -> dict[int, tuple[Slot, ...]]:
    """What each layer's slot offers: every ``readable`` file some scene
    places on it, under ``scene`` where that places it, else under the
    first scene it is drawn on (:func:`first_placement`)."""
    here = {slot.file: slot for slot in placed_on(scene, known)}
    found: dict[int, list[Slot]] = {layer: [] for layer in LAYERS}
    for file in known.files:
        if not readable(file):
            continue
        slot = here.get(file)
        if slot is None:
            _, shown = first_placement(file, known)
            if not isinstance(shown, Shown):
                continue
            slot = Slot(file, shown)
        found[slot.layer].append(slot)
    return {layer: tuple(slots) for layer, slots in found.items()}


class CharacterSource(Protocol):
    """What the picker offers characters from, and draws its palette rows
    of."""

    @property
    def side(self) -> int:
        """A cell's side in pixels: a right drag in the picker takes a word
        every ``side // 8`` characters across and down."""

    @property
    def attributes(self) -> bool:
        """Whether a cell is a word with a palette, priority and flips."""

    @property
    def cgram(self) -> bytes:
        """The 512 bytes of CGRAM the characters are drawn under."""

    @property
    def palette_rows(self) -> tuple[int, int]:
        """The first CGRAM color of palette row 0, and the colors a row."""

    @property
    def rows(self) -> tuple[int, ...]:
        """The rows of :data:`PICKER_COLUMNS` characters the picker shows,
        top to bottom, each its first character's number over
        :data:`PICKER_COLUMNS`."""

    def characters(self, row: int, flags: int) -> Raster:
        """The characters of :attr:`rows`, :data:`PICKER_COLUMNS` a row,
        each drawn as a word under palette ``row`` with ``flags`` draws
        it."""


def character_sheet(tiles: Tiles, row: int, flags: int, rows: Sequence[int]) -> Raster:
    """The characters of ``rows``, rows of :data:`PICKER_COLUMNS` a word
    can name, top to bottom, as ``tiles`` draws them, each a word under
    palette ``row`` with ``flags``."""
    side = CHARACTER_SIDE
    raster = Raster.blank(PICKER_COLUMNS * side, len(rows) * side)
    pixels, stride = raster.pixels, raster.stride
    span = side * BYTES_PER_PIXEL
    for line, first in enumerate(rows):
        for column in range(PICKER_COLUMNS):
            number = first * PICKER_COLUMNS + column
            start = line * side * stride + column * span
            for drawn in tiles.tile(word_of(number, row, flags)):
                pixels[start : start + span] = drawn
                start += stride
    return raster


class LayerPicture:
    """One slot's layer drawn: its file's words over ``vram``, colored from
    ``cgram``. The file's bytes are ``data``, written into a copy of
    ``vram`` where the scene shows it, so the picture is the file's
    whatever ``vram`` held there."""

    def __init__(
        self,
        slot: Slot,
        vram_image: bytes,
        data: bytes,
        cgram: bytes,
        *,
        offered: frozenset[int] | None = None,
    ):
        shown = slot.shown
        self.slot = slot
        self.codec = CellCodec.of(shown)
        self._vram = bytearray(vram_image)
        self._data = bytearray(data)
        if shown.mode7:
            write_map(self._vram, shown.address, data, shown.size[0])
        else:
            write_wrapped(self._vram, shown.address, data)
        self._cgram = cgram
        self._layer = self._layer_of(cgram)
        self.raster = self._layer.render()
        self._rows = _picker_rows(shown, offered)

    def _layer_of(self, cgram: bytes) -> Layer | Mode7Layer:
        # The layer reads the cells from this VRAM as it stands, so a cell
        # set here is the one it draws.
        return shown_layer(self._vram, cgram, self.slot.shown)

    @property
    def layer(self) -> Layer | Mode7Layer:
        """The layer as it is drawn now, over the file's words as they
        stand."""
        return self._layer

    @property
    def size(self) -> tuple[int, int]:
        """The layer's cells, wide by tall."""
        return self.slot.shown.size

    @property
    def side(self) -> int:
        return self.slot.shown.side

    @property
    def cgram(self) -> bytes:
        """The 512 bytes of CGRAM the layer is drawn under."""
        return self._cgram

    @property
    def data(self) -> bytes:
        """The file's bytes as the picture shows them."""
        return bytes(self._data)

    @property
    def palette_rows(self) -> tuple[int, int]:
        """The first CGRAM color of palette row 0, and the colors a row: the
        depth's, or :data:`MODE7_ROW` on a Mode 7 map."""
        shown = self.slot.shown
        return shown.first, MODE7_ROW if shown.mode7 else shown.palette_colors

    @property
    def attributes(self) -> bool:
        """Whether a cell is a word with a palette, priority and flips: all
        but a Mode 7 map's."""
        return not self.slot.shown.mode7

    @property
    def rows(self) -> tuple[int, ...]:
        """The picker's rows: those holding a character of ``offered``
        (:func:`~shiny_egg.tilemaps.offered_characters`) where it is given,
        on a Mode 7 map those up to the characters its load unpacks, else
        all."""
        return self._rows

    def word(self, cell: Cell) -> int:
        """``cell``'s value: its word, or a Mode 7 map's character."""
        return self.codec.value(self._data, cell)

    def cell(self, word: int) -> tuple[bytes, ...]:
        """``word``'s rows of pixels as this layer draws it."""
        return self._layer.cell(word)

    def recolor(self, cgram: bytes) -> None:
        """Draw the layer again under ``cgram``."""
        self._cgram = cgram
        self._layer = self._layer_of(cgram)
        self.raster = self._layer.render()

    def set_words(self, words: Mapping[Cell, int]) -> list[Cell]:
        """Put each cell's word of ``words`` in the file and the picture,
        repainting only those cells; the cells that changed."""
        changed = []
        codec, side = self.codec, self.side
        address = self.slot.shown.address
        pixels, stride = self.raster.pixels, self.raster.stride
        span = side * BYTES_PER_PIXEL
        for cell, word in words.items():
            if self.word(cell) == word:
                continue
            held = word.to_bytes(codec.width, "little")
            at = codec.offset(cell)
            self._data[at : at + codec.width] = held
            where = address + codec.vram_offset(cell)
            for n, byte in enumerate(held):
                self._vram[(where + n) % VRAM_BYTES] = byte
            x, y = cell
            start = y * side * stride + x * span
            for line in self._layer.cell(word):
                pixels[start : start + span] = line
                start += stride
            changed.append(cell)
        return changed

    def sync(self, data: bytes) -> list[Cell]:
        """Make the picture ``data``'s, the file's bytes as they now read;
        the cells that changed."""
        return self.set_words(self.codec.differing(self._data, data))

    def render(self, priority: bool | None = None) -> Raster:
        return self._layer.render(priority)

    def stamp(self, stamp: Stamp) -> Raster:
        """``stamp`` drawn as this layer would lay it: the hand's ghost."""
        side = self.side
        raster = Raster.blank(stamp.width * side, stamp.height * side)
        pixels, stride = raster.pixels, raster.stride
        span = side * BYTES_PER_PIXEL
        for dx, dy, word in stamp.cells():
            start = dy * side * stride + dx * span
            for line in self._layer.cell(word):
                pixels[start : start + span] = line
                start += stride
        return raster

    def characters(self, row: int, flags: int) -> Raster:
        """The characters of :attr:`rows`, from the layer's character base,
        :data:`PICKER_COLUMNS` a row, each drawn as a word under palette
        ``row`` with ``flags`` draws it: what the picker offers. On a Mode 7
        map, the characters its scene's load unpacks, as they are drawn."""
        if self.slot.shown.mode7:
            return self._mode7_characters()
        shown = self.slot.shown
        tiles = Tiles(
            self._vram, self._cgram, shown.characters, shown.depth, shown.first
        )
        return character_sheet(tiles, row, flags, self._rows)

    def _mode7_characters(self) -> Raster:
        side = CHARACTER_SIDE
        count = self.slot.shown.loaded
        raster = Raster.blank(PICKER_COLUMNS * side, -(-count // PICKER_COLUMNS) * side)
        pixels, stride = raster.pixels, raster.stride
        span = side * BYTES_PER_PIXEL
        for number in range(count):
            line, column = divmod(number, PICKER_COLUMNS)
            start = line * side * stride + column * span
            for rows in self._layer.cell(number):
                pixels[start : start + span] = rows
                start += stride
        return raster


def _picker_rows(shown: Shown, offered: frozenset[int] | None) -> tuple[int, ...]:
    """:attr:`LayerPicture.rows` of a layer ``shown`` offering
    ``offered``."""
    if shown.mode7:
        return tuple(range(-(-shown.loaded // PICKER_COLUMNS)))
    if offered is not None:
        return tuple(sorted({number // PICKER_COLUMNS for number in offered}))
    return EVERY_ROW


# -- laid together --------------------------------------------------------------


def composite(backdrop: bytes, planes: Iterable[Raster]) -> Raster:
    """``planes`` laid over ``backdrop``, one opaque pixel, back to front,
    each from the top-left corner: an opaque pixel of a plane covers what is
    under it. As large as the largest plane."""
    held = list(planes)
    width = max(plane.width for plane in held)
    height = max(plane.height for plane in held)
    size = width * height * BYTES_PER_PIXEL
    under = int.from_bytes(bytes(backdrop) * (width * height), "little")
    for plane in held:
        pixels = _padded(plane, width, height)
        # Each pixel's alpha, 0 or 255, spread over its four bytes: a mask
        # of the bytes the plane covers.
        mask = bytearray(size)
        alpha = pixels[3::BYTES_PER_PIXEL]
        for channel in range(BYTES_PER_PIXEL):
            mask[channel::BYTES_PER_PIXEL] = alpha
        over = int.from_bytes(pixels, "little")
        covered = int.from_bytes(mask, "little")
        under ^= (under ^ over) & covered
    return Raster(width, height, bytearray(under.to_bytes(size, "little")))


def _padded(plane: Raster, width: int, height: int) -> bytes:
    """``plane``'s pixels in a transparent picture ``width`` by ``height``,
    from its top-left corner."""
    if (plane.width, plane.height) == (width, height):
        return bytes(plane.pixels)
    out = bytearray(width * height * BYTES_PER_PIXEL)
    stride, own = width * BYTES_PER_PIXEL, plane.stride
    for row in range(plane.height):
        out[row * stride : row * stride + own] = plane.pixels[
            row * own : (row + 1) * own
        ]
    return bytes(out)


def layered(
    backdrop: bytes,
    render: Mapping[int, Callable[[bool], Raster]],
    bg3_on_top: bool = False,
) -> Raster:
    """The layers ``render`` holds, by number, each drawn a priority at a
    time, laid over ``backdrop`` in :data:`ORDER`, or
    :data:`ORDER_BG3_ON_TOP`."""
    order = ORDER_BG3_ON_TOP if bg3_on_top else ORDER
    return composite(
        backdrop,
        [render[layer](priority) for layer, priority in order if layer in render],
    )


def pictures_layered(backdrop: bytes, pictures: Sequence[LayerPicture]) -> Raster:
    """The pictures of the filled slots laid together, each at its slot's
    :attr:`~Slot.origin`, BG3's high words in front where a slot says so
    (:attr:`Slot.bg3_on_top`)."""
    return layered(
        backdrop,
        {picture.slot.layer: _placed(picture) for picture in pictures},
        any(picture.slot.bg3_on_top for picture in pictures),
    )


def _placed(picture: LayerPicture) -> Callable[[bool], Raster]:
    """``picture``'s render, moved to its slot's origin."""
    column, row = picture.slot.origin
    if (column, row) == (0, 0):
        return picture.render
    x, y = column * picture.side, row * picture.side

    def render(priority: bool) -> Raster:
        drawn = picture.render(priority)
        moved = Raster.blank(x + drawn.width, y + drawn.height)
        span = drawn.stride
        for line in range(drawn.height):
            at = (y + line) * moved.stride + x * BYTES_PER_PIXEL
            moved.pixels[at : at + span] = drawn.pixels[line * span : (line + 1) * span]
        return moved

    return render
