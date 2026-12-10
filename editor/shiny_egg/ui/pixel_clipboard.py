"""The Pixel Editor's clipboard: a region put on the system clipboard twice,
and what the clipboard holds read back as one.

:func:`put` writes the indices under :data:`PIXELS_MIME`, which a paste back
here reads exactly, and beside them a picture, which any other program
receives. :func:`taken` reads the indices where they are there, else any
other program's picture matched by color under the palette on show
(:func:`shiny_egg.pixel_edit.matched`, the redmean matching
:func:`shiny_egg.graphics.import_png` uses), a transparent pixel color 0.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QMimeData
from PySide6.QtGui import QGuiApplication, QImage

from shiny_egg.graphics_png import Color
from shiny_egg.pixel_edit import Region, matched
from shiny_egg.ui.render import indexed_to_image

#: The clipboard's own spelling of a region: ``width, height`` as two
#: little-endian words, then the indices.
PIXELS_MIME = "application/x-shiny-egg-pixels"


def put(region: Region, colors: Sequence[Color]) -> None:
    """Copy ``region``: its indices, and its picture under ``colors``."""
    mime = QMimeData()
    mime.setData(
        PIXELS_MIME,
        region.width.to_bytes(2, "little")
        + region.height.to_bytes(2, "little")
        + region.pixels,
    )
    picture = indexed_to_image(region.pixels, region.width, region.height, colors)
    mime.setImageData(picture.convertToFormat(QImage.Format.Format_RGB32))
    QGuiApplication.clipboard().setMimeData(mime)


def taken(colors: Sequence[Color]) -> Region | None:
    """What the clipboard holds to paste: a region copied here by its
    indices, else another program's picture matched to ``colors``; ``None``
    for neither."""
    clipboard = QGuiApplication.clipboard()
    mime = clipboard.mimeData()
    if mime is not None and mime.hasFormat(PIXELS_MIME):
        data = bytes(mime.data(PIXELS_MIME))
        width = int.from_bytes(data[0:2], "little")
        height = int.from_bytes(data[2:4], "little")
        return Region(width, height, data[4:])
    image = clipboard.image()
    if image.isNull():
        return None
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height, stride = rgba.width(), rgba.height(), rgba.bytesPerLine()
    raw = bytes(rgba.constBits())
    rows = [raw[y * stride : y * stride + width * 4] for y in range(height)]
    return matched(rows, colors)
