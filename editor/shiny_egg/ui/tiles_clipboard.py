"""The Tilemap Editor's Tiles mode on the system clipboard: a copy of cells
put there as their picture, for any other program, and their pixels' indices,
for a paste in Pixels mode (:mod:`~shiny_egg.ui.pixel_clipboard`'s spelling),
beside a marker, :data:`TILES_MIME`.

The words stay in :attr:`shiny_egg.tilemap_tools.Tools.clipboard`: they are
indices into the layer's characters, which no other program knows. The
marker is a token minted for each copy, and the stamp pastes only while the
system clipboard still carries the token it was copied under, so any copy
since -- in another program, in Pixels, a clipboard history putting another
back -- retires it.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QGuiApplication, QImage

from shiny_egg.pixel_edit import Region
from shiny_egg.tilemap_tools import Box
from shiny_egg.ui.pixel_clipboard import carrying

#: The marker of a copy of cells: the token minted for it, in ASCII.
TILES_MIME = "application/x-shiny-egg-tiles"


class TilesClipboard:
    """The :class:`~shiny_egg.tilemap_tools.SystemClipboard` of Tiles mode.
    ``picture`` answers a box of the layer edited as the canvas draws it,
    and its pixels' indices, ``None`` where they cannot be read."""

    def __init__(self, picture: Callable[[Box], tuple[QImage, Region | None]]) -> None:
        self._picture = picture
        self._token: str | None = None

    def copied(self, box: Box) -> None:
        """Put ``box``'s picture, indices and a new marker on the clipboard.
        The token is remembered first: whatever hears the clipboard change
        may ask :meth:`current`."""
        image, region = self._picture(box)
        token = uuid4().hex
        self._token = token
        mime = carrying(region, image)
        mime.setData(TILES_MIME, QByteArray(token.encode("ascii")))
        QGuiApplication.clipboard().setMimeData(mime)

    def current(self) -> bool:
        mime = QGuiApplication.clipboard().mimeData()
        if self._token is None or mime is None or not mime.hasFormat(TILES_MIME):
            return False
        return bytes(mime.data(TILES_MIME)).decode("ascii", "replace") == self._token
