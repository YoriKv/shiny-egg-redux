"""What the title island's objects look like: each type's descriptor
(``DATA_08CAC6``, read from the SuperFX bank and never written) and the
textures of ``DATA_560000`` as the workspace holds them, and a type's
picture drawn from them (:func:`object_picture`), which the window lays on
the flat island.

``docs/editor/title-screen.md`` is the design and ``docs/yi/title-screen.md``
the game's side. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import graphics
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from shiny_egg.title_island import END, TYPES
from shiny_egg.title_tables import Read
from shiny_egg.workspace import Reads
from yi_tools import asm_data, asm_lex

#: The descriptors, in the SuperFX program's bank, and the textures.
DESCRIPTORS_FILE = Path("YI/SuperFX/Banks/Bank08.asm")
DESCRIPTORS = "DATA_08CAC6"
#: The label after the descriptors: the perspective ramp.
DESCRIPTORS_END = "DATA_08D011"
TEXTURES = "DATA_560000"
#: The OBJ palette the objects are drawn in: CGRAM 240-255.
OBJECT_PALETTE = 240


@dataclass(frozen=True)
class Layer:
    """A texture the plot draws: its width and height bytes, its first
    byte's place in ``DATA_560000``, which nibble, and whether flipped. A
    flipped layer at offset 0 is an eraser: it clears the pixels where the
    low nibbles at offset 0, read unflipped, are not 0."""

    width: int
    height: int
    texture: int
    high: bool
    flipped: bool

    @property
    def eraser(self) -> bool:
        return self.flipped and self.texture == 0


@dataclass(frozen=True)
class Descriptor:
    """A type's picture: its two bytes, the first kept for the projection's
    next pass, the second how far below the record's point the picture
    starts; then its layers, bottom first."""

    first: int
    drop: int
    layers: tuple[Layer, ...]


_TEXTURE = re.compile(rf"\(?{TEXTURES}\+\$([0-9A-Fa-f]+)\)?(\|\$8000)?$")


def read_descriptors(read_file: Read) -> tuple[Descriptor, ...]:
    """Each type's descriptor, 1 to :data:`TYPES`, from the SuperFX bank."""
    text = read_file(DESCRIPTORS_FILE).decode("utf-8")
    name = DESCRIPTORS_FILE.as_posix()
    after = text.index(f"\n{DESCRIPTORS}:") + len(DESCRIPTORS) + 2
    first = re.search(r"^(\w+):", text[after:], re.MULTILINE)[1]
    pointers = asm_data.label_words(text, DESCRIPTORS, first, name)
    if len(pointers) != TYPES:
        raise ValueError(
            f"{name}: {DESCRIPTORS} has {len(pointers)} types, not {TYPES}"
        )
    data = bytearray()
    labels: dict[str, int] = {}
    for line in text[text.index(f"\n{first}:") + 1 :].splitlines():
        code = asm_lex.code(line)
        if not code.strip():
            continue
        label = asm_lex.label(code)
        if label == DESCRIPTORS_END:
            break
        if label is not None:
            labels[label] = len(data)
            continue
        for part in code.split(":"):
            directive = asm_lex.directive(part)
            if directive is None:
                raise ValueError(f"{name}: {line.strip()!r} is not a descriptor line")
            for operand in directive.operands():
                written = operand.written
                number = asm_lex.number(written)
                if number is None:
                    match = _TEXTURE.match(written)
                    if match is None:
                        raise ValueError(f"{name}: {written!r} is not a texture")
                    number = int(match[1], 16) | (0x8000 if match[2] else 0)
                data += number.to_bytes(directive.width, "little")
    return tuple(_descriptor(data, labels[pointer]) for pointer in pointers)


def _descriptor(data: bytes, at: int) -> Descriptor:
    first, drop = data[at], data[at + 1]
    at += 2
    layers = []
    while data[at] != END:
        width, height = data[at], data[at + 1]
        word = int.from_bytes(data[at + 2 : at + 4], "little")
        layers.append(
            Layer(width, height, word & 0x7FFE, bool(word & 1), bool(word & 0x8000))
        )
        at += 4
    return Descriptor(first, drop, tuple(layers))


def texture_file(files: Sequence[GraphicsFile]) -> GraphicsFile:
    """``DATA_560000`` among ``files``, the graphics catalog."""
    for file in files:
        if file.path.stem == TEXTURES:
            return file
    raise ValueError(f"the graphics catalog has no {TEXTURES}")


def textures(reads: Reads, files: Sequence[GraphicsFile]) -> bytes:
    """``DATA_560000`` as a build loads it, staged edits laid in."""
    return graphics.raw(reads, texture_file(files))


def object_picture(
    descriptor: Descriptor, texels: bytes, palette: Sequence[bytes]
) -> tuple[Raster, tuple[int, int]]:
    """``descriptor`` drawn unscaled, as ``FXCODE_08C7CA`` plots it at a
    record's point: each layer centered on the point, the first's bottom
    row :attr:`Descriptor.drop` below it and each next one stacked on the
    last; a nibble of 0 clear, ``n`` CGRAM ``240 + n`` of ``palette``. The
    picture and the point's place in it."""
    plotted: dict[tuple[int, int], int] = {}
    bottom = descriptor.drop
    for number, layer in enumerate(descriptor.layers):
        rows = layer.height + 1 if number == 0 else layer.height
        flipped = layer.flipped and not layer.eraser
        columns = layer.width + 1
        if flipped and number:
            columns = layer.width
        left = -((layer.width + 1) // 2)
        for row in range(rows):
            texel_row = (layer.height if number == 0 else layer.height - 1) - row
            for column in range(columns):
                texel_column = column if flipped else layer.width - column
                at = layer.texture + (texel_row << 8) + texel_column
                byte = texels[at]
                if layer.eraser:
                    if byte & 0x0F:
                        plotted.pop((left + column, bottom - row), None)
                    continue
                nibble = byte >> 4 if layer.high else byte & 0x0F
                if nibble:
                    plotted[left + column, bottom - row] = nibble
        bottom -= rows
    if not plotted:
        return Raster.blank(1, 1), (0, 0)
    xs = [x for x, _ in plotted]
    ys = [y for _, y in plotted]
    left, top = min(xs), min(ys)
    picture = Raster.blank(max(xs) - left + 1, max(ys) - top + 1)
    for (x, y), nibble in plotted.items():
        at = ((y - top) * picture.width + x - left) * BYTES_PER_PIXEL
        picture.pixels[at : at + BYTES_PER_PIXEL] = palette[OBJECT_PALETTE + nibble]
    return picture, (-left, -top)
