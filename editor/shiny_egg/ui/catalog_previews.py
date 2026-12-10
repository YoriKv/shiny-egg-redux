"""The pictures of the object and sprite lists' rows, between the lists and
the loader.

A list says which row the pointer rests on (:attr:`CatalogPanel.wants_preview`);
this asks the loader for its picture over the current tab's level
(:class:`~shiny_egg.ui.level_loader.CatalogAsk`) and gives the answer to the
list as an image. Where the game draws nothing, or the ask fails, the row
gets the glyph the canvas would draw instead, so a row answered is never
asked again. A row is asked when the loader holds no ask of it
(:attr:`LevelLoader.catalog_asks`); the row the pointer is on rests again
whenever an answer arrives or an ask is dropped, so it is never left
waiting on an ask that is gone.

The pictures are of one :class:`~shiny_egg.catalog_preview.CatalogBasis`:
when the current one changes (another tab, a header edit, a reroll, another
patch set, a rebuilt ROM) both lists drop theirs, and an answer over another
basis is dropped. ``docs/editor/editing.md`` "The lists' pictures".

The canvas asks for sprites' pictures too, without a list: a generator is
drawn by the art of what it spawns (``docs/editor/sprites.md``
"Stand-ins"). :meth:`CatalogPreviews.want` names them; they are asked one at
a time while the loader holds no other catalog ask, so a hover is never
held up behind them, and :attr:`CatalogPreviews.pictured` says when one
arrives. :attr:`CatalogPreviews.pictures` keeps every sprite picture
answered over the basis, either way it was asked.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Hashable, Iterable
from enum import Enum

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

from shiny_egg.catalog_preview import (
    CatalogBasis,
    captured,
    object_stream,
    sprite_level,
    sprite_stream,
)
from shiny_egg.glyphs import object_glyph, sprite_glyph
from shiny_egg.raster import Raster
from shiny_egg.ui.catalog_panel import CatalogPanel
from shiny_egg.ui.level_loader import CatalogAsk, LevelLoader
from shiny_egg.ui.render import raster_to_image

_log = logging.getLogger(__name__)


class Listing(Enum):
    """Which list a row is of: its key is ``(extended, id)``, or a sprite's
    ID."""

    OBJECTS = "objects"
    SPRITES = "sprites"


class CatalogPreviews(QObject):
    """Serves :meth:`serve`'s panels from ``loader``, over the basis
    ``basis`` answers, ``None`` while no level is open."""

    #: A sprite's picture arrived over the basis, or the basis changed and
    #: every one was dropped: :attr:`pictures` is new.
    pictured = Signal()

    def __init__(
        self,
        loader: LevelLoader,
        basis: Callable[[], CatalogBasis | None],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._loader = loader
        self._read_basis = basis
        self._basis: CatalogBasis | None = None
        self._panels: dict[Listing, CatalogPanel] = {}
        #: What the person's canvas draws a level on: behind each picture.
        self._base = QColor()
        #: The rows answered over the basis.
        self._answered: set[tuple[Listing, Hashable]] = set()
        #: Each sprite's art alone answered over the basis, by ID; a sprite
        #: that draws nothing is answered and absent. Replaced, never
        #: changed in place.
        self.pictures: dict[int, Raster] = {}
        #: The sprites the canvas wants pictures of, not yet answered.
        self._wanted_sprites: set[int] = set()
        self._closed = False
        loader.catalogued.connect(self._catalogued)
        loader.catalog_failed.connect(self._failed)
        loader.catalog_dropped.connect(self._rest_again)

    def serve(self, kind: Listing, panel: CatalogPanel) -> None:
        self._panels[kind] = panel
        panel.set_preview_base(self._base)
        panel.wants_preview.connect(lambda key: self._wanted(kind, key))

    def set_base(self, color: QColor) -> None:
        self._base = QColor(color)
        for panel in self._panels.values():
            panel.set_preview_base(color)

    def follow(self) -> None:
        """Read the basis again: every picture is dropped when it changed."""
        basis = self._read_basis()
        if basis == self._basis:
            return
        self._basis = basis
        self._answered.clear()
        self._wanted_sprites.clear()
        had = bool(self.pictures)
        self.pictures = {}
        for panel in self._panels.values():
            panel.drop_previews()
        if had:
            self.pictured.emit()

    def want(self, ids: Iterable[int]) -> None:
        """Ask for sprites ``ids``' pictures for the canvas, those not yet
        answered over the basis."""
        self.follow()
        self._wanted_sprites |= {
            id for id in ids if (Listing.SPRITES, id) not in self._answered
        }
        self._ask_wanted()

    def _ask_wanted(self) -> None:
        """Ask for the next wanted sprite's picture while the loader holds
        no catalog ask."""
        basis = self._basis
        if self._closed or basis is None or self._loader.catalog_asks:
            return
        for id in sorted(self._wanted_sprites):
            row = (Listing.SPRITES, id)
            if row in self._answered:
                continue
            if not captured(id):
                self._answer(row, None)
                continue
            self._ask(row, basis)
            return

    def close(self) -> None:
        """Ask nothing more: the loader is closing."""
        self._closed = True

    def _wanted(self, kind: Listing, key: Hashable) -> None:
        self.follow()
        row = (kind, key)
        basis = self._basis
        if self._closed or basis is None or row in self._answered:
            return
        if any(
            (ask.key, ask.basis) == (row, basis) for ask in self._loader.catalog_asks
        ):
            return
        if kind is Listing.SPRITES and not captured(key):
            self._answer(row, None)
            return
        self._ask(row, basis)

    def _ask(self, row: tuple[Listing, Hashable], basis: CatalogBasis) -> None:
        kind, key = row
        if kind is Listing.OBJECTS:
            stream, sprites = object_stream(basis, *key), None
        else:
            stream, sprites = sprite_level(basis, key), sprite_stream(key)
        self._loader.ask_catalog(
            CatalogAsk(
                basis.project,
                basis.level,
                basis.world,
                basis.seed,
                stream,
                sprites,
                basis.patches,
                key=row,
                basis=basis,
            )
        )

    def _catalogued(self, ask: CatalogAsk, picture: Raster | None) -> None:
        if self._current(ask):
            self._answer(ask.key, picture)
        self._rest_again()

    def _failed(self, ask: CatalogAsk, message: str) -> None:
        if self._current(ask):
            kind, key = ask.key
            named = (
                f"{'extended' if key[0] else 'standard'} object ${key[1]:02X}"
                if kind is Listing.OBJECTS
                else f"sprite ${key:03X}"
            )
            _log.info("%s has no picture, so its glyph stands in: %s", named, message)
            self._answer(ask.key, None)
        self._rest_again()

    def _rest_again(self) -> None:
        """The row the pointer is on asks again once it rests, if it still
        has no picture: what it asked may have been dropped or of another
        basis. Then the canvas's next wanted picture is asked."""
        for panel in self._panels.values():
            panel.rest_again()
        self._ask_wanted()

    def _current(self, ask: CatalogAsk) -> bool:
        """Whether ``ask`` was over the basis as it is now."""
        self.follow()
        return ask.basis == self._basis

    def _answer(self, row: tuple[Listing, Hashable], picture: Raster | None) -> None:
        """Give ``row`` its picture, or its glyph for ``None``."""
        kind, key = row
        self._answered.add(row)
        if kind is Listing.SPRITES:
            self._wanted_sprites.discard(key)
            if picture is not None:
                # A new mapping, so a holder of the last one sees it changed.
                self.pictures = {**self.pictures, key: picture}
                self.pictured.emit()
        if picture is None:
            picture = (
                object_glyph(*key) if kind is Listing.OBJECTS else sprite_glyph(key)
            )
        self._panels[kind].set_preview(key, raster_to_image(picture))
