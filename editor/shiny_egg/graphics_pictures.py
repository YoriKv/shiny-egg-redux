"""A graphics file's picture as the overlay holds it: an indexed PNG at the
file's own path with a ``.png`` suffix.

:func:`write_picture` writes one; :func:`read_picture` reads one back
strictly -- indexed, the file's own size, no index past its layout's colors --
and :func:`raw_from_picture` is the raw form the build compiles from it. A
picture from anywhere else, flattened or not, is
:func:`shiny_egg.graphics.import_png`'s.

Qt-free; ``docs/editor/graphics.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Sequence

from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_png import (
    BLACK,
    Color,
    GraphicsError,
    Png,
    read_png,
    write_indexed,
)


def record(file: GraphicsFile) -> str:
    """What a picture of ``file`` says it is, under ``shiny-egg``: its name,
    layout and how many cells it has."""
    width, height = file.shape
    cell_width, cell_height = file.layout.cell
    cells = -(-width // cell_width) * -(-height // cell_height)
    return f"name={file.path.stem};layout={file.layout.name};tiles={cells}"


def palette_for(file: GraphicsFile, palette: Sequence[Color]) -> list[Color]:
    """``palette`` cut or padded with black to ``file``'s colors."""
    entries = [tuple(color) for color in palette][: file.colors]
    return entries + [BLACK] * (file.colors - len(entries))


def write_picture(
    file: GraphicsFile, picture: bytes, palette: Sequence[Color]
) -> bytes:
    """``picture`` as the indexed PNG the overlay holds ``file`` as, under
    ``palette``, which is a display hint and nothing more."""
    width, height = file.shape
    return write_indexed(
        width, height, picture, palette_for(file, palette), record(file)
    )


def checked_size(file: GraphicsFile, png: Png) -> None:
    """Refuse a picture that is not ``file``'s size, or that records another
    layout."""
    width, height = file.shape
    if (png.width, png.height) != (width, height):
        raise GraphicsError(
            f"the picture is {png.width} x {png.height}; {file.name} is "
            f"{width} x {height}"
        )
    held = png.record().get("layout")
    if held is not None and held != file.layout.name:
        raise GraphicsError(
            f"the picture was written as {held}; {file.name} is {file.layout.label}"
        )


def indices(file: GraphicsFile, png: Png) -> bytes:
    """An indexed ``png``'s pixels, refused past ``file``'s colors."""
    picture = b"".join(png.rows)
    if picture and max(picture) >= file.colors:
        raise GraphicsError(
            f"the picture uses color {max(picture)}; {file.name} is "
            f"{file.layout.label}, which hold {file.colors} (0-{file.colors - 1})"
        )
    return picture


def read_picture(file: GraphicsFile, data: bytes) -> bytes:
    """The picture the overlay's PNG ``data`` of ``file`` holds. It must be
    indexed: a flattened one is refused, since its colors are not indices."""
    png = read_png(data)
    if not png.indexed:
        raise GraphicsError(
            "the picture is not indexed: save it as an indexed PNG, or bring it "
            "in with the Graphics window's Import PNG"
        )
    checked_size(file, png)
    return indices(file, png)


def raw_from_picture(file: GraphicsFile, data: bytes) -> bytes:
    """``file``'s raw form, from the overlay's PNG ``data`` of it."""
    return file.layout.encode(read_picture(file, data), file.size)
