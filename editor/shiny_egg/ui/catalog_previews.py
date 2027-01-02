"""The pictures of the object and sprite lists' rows, between the lists and
the loader.

Every row is asked for its picture over the current tab's level
(:class:`~shiny_egg.ui.level_loader.CatalogAsk`), and the answer given to its
list as an image, which the list shows as the row's thumbnail and as its
hover. Where the game draws nothing, or an ask of the row alone fails, the
row gets the glyph the canvas would draw instead, so a row answered is never
asked again.

**The fill** asks in the loader's background slot, one ask at a time, so it
never holds up a picture, art, a count or a hover: the next rows are picked
each time an answer arrives or an ask is dropped, from the list shown
first: its rows the filter shows, then those it hides, each with the rows
whose graphics the level has first, in row order
(:meth:`~shiny_egg.ui.catalog_panel.CatalogPanel.fill_order`); then the
other list's. A sprite is asked alone. An object is asked with the fill's
next objects, one to a plot
(:func:`~shiny_egg.catalog_preview.plotted_stream`); one the load does not
prove drawn as alone, and each of a load that fails, is asked alone after.
Nothing is asked while the loader holds another catalog ask
(:attr:`LevelLoader.catalog_asks`), nor while a sprite portrait waits
(:attr:`CatalogPreviews.defer`). With File > Editor Settings' thumbnails
at None the fill stops (:meth:`CatalogPreviews.fill`): its waiting ask is
dropped, what is answered is kept, and it goes on where it stopped once
they are back.

**A hover** (:attr:`CatalogPanel.wants_preview`) asks its row alone in the
hover's slot, ahead of the fill, unless the loader holds a hover ask of it
already; the row the pointer is on rests again whenever an answer arrives or
an ask is dropped, so it is never left waiting on an ask that is gone.

The pictures are of one :class:`~shiny_egg.catalog_preview.CatalogBasis`:
when the current one changes (another tab, a header edit but the music's, a
reroll, a change to the patch set that a picture depends on, a rebuilt ROM)
both lists are given that basis's pictures. The answers of the last
:data:`KEPT_BASES` bases are kept, so a basis that comes back shows what it
had and its fill goes on where it stopped; an answer over a kept basis is
kept, one over any other dropped. ``docs/editor/editing.md`` "The lists'
pictures".

**A shareable sprite** (:func:`~shiny_egg.sprite_pictures.shareable`) is
answered across bases from :attr:`CatalogPreviews.shared`: before it is
asked, by the fill, a hover or :meth:`CatalogPreviews.want`, it is looked up
against its basis's level facts, asked for first (a :class:`CatalogAsk`
with a measure); a hit is answered immediately, and a miss's answer is stored.
The shared pictures follow the current basis's facts, and are written to
their file beside the ROM :data:`SAVE_AFTER_MS` after the last one stored,
and at :meth:`CatalogPreviews.close`. ``docs/editor/editing.md`` "Shared
sprite pictures".

The canvas asks for sprites' pictures too, without a list: a generator is
drawn by the art of what it spawns (``docs/editor/sprites.md``
"Stand-ins"). :meth:`CatalogPreviews.want` names them; they are asked one at
a time in the hover's slot, ahead of the fill, and
:attr:`CatalogPreviews.pictured` says when one arrives.
:attr:`CatalogPreviews.pictures` keeps every sprite picture answered over the
basis, however it was asked.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections.abc import Callable, Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QColor, QImage

from shiny_egg import sprite_pictures
from shiny_egg.catalog_preview import (
    PLOTS,
    CatalogBasis,
    captured,
    empty_stream,
    home_plot,
    object_stream,
    plotted_stream,
    sprite_level,
    sprite_stream,
)
from shiny_egg.emu.art_cache import rested_changers, without_level_data
from shiny_egg.glyphs import object_glyph, sprite_glyph
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.preview import patched
from shiny_egg.raster import Raster
from shiny_egg.run_layout import stream_pointers
from shiny_egg.sprite_art import SpriteArt
from shiny_egg.sprite_pictures import (
    FactsAnswer,
    LevelFacts,
    SharedPicture,
    SharedPictures,
    shareable,
)
from shiny_egg.ui.catalog_panel import CatalogPanel
from shiny_egg.ui.level_loader import CatalogAsk, LevelLoader
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.render import raster_to_image
from yi_tools.build_outputs import symbol_files
from yi_tools.symbols import load_symbol_file

_log = logging.getLogger(__name__)


#: How many bases' answers are kept, the one least recently current dropped
#: first: a tab or two to go back to, and a header edit to undo.
KEPT_BASES = 4
#: How long after the last picture stored the shared pictures' file is
#: written: once a fill's burst has settled.
SAVE_AFTER_MS = 5000

#: What makes a basis's facts ask's measure, given the code the shared
#: pictures hold (:class:`~shiny_egg.sprite_pictures.FactsMeasure`).
type Facts = Callable[
    [CatalogBasis, bytes | None], Callable[[LevelSnapshot], FactsAnswer]
]


_digests: dict[tuple[Path, int, int], bytes] = {}
_digests_lock = threading.Lock()


def rom_digest(rom: Path) -> bytes:
    """A digest of the built ROM ``rom`` less its level data and its changers'
    rows, as the worker's art cache keys it
    (:func:`~shiny_egg.emu.art_cache.without_level_data`,
    :func:`~shiny_egg.emu.art_cache.rested_changers`): a build that changes
    only those keeps it. Read once per file as
    it stands, since reading the symbols costs about a second; for the
    loader's thread."""
    stat = rom.stat()
    known = (rom, stat.st_mtime_ns, stat.st_size)
    with _digests_lock:
        if known in _digests:
            return _digests[known]
    image = rom.read_bytes()
    main, superfx = map(load_symbol_file, symbol_files(rom))
    names = dict(main.labels)
    rows = len(stream_pointers(image, names))
    image = patched(image, 0, rested_changers(names))
    digest = hashlib.sha256(without_level_data(image, main, superfx, rows)).digest()
    with _digests_lock:
        _digests.clear()
        _digests[known] = digest
    return digest


class _NoFacts(Enum):
    #: The facts ask failed: the basis's sprites are asked as a level's.
    FAILED = "failed"


class Listing(Enum):
    """Which list a row is of: its key is ``(extended, id)``, or a sprite's
    ID."""

    OBJECTS = "objects"
    SPRITES = "sprites"


type Row = tuple[Listing, Hashable]


@dataclass
class _Answers:
    """What is answered over ``basis``."""

    basis: CatalogBasis
    #: Each row answered, as its list shows it.
    images: dict[Row, QImage] = field(default_factory=dict)
    #: Each sprite's art alone, by ID; a sprite that draws nothing is
    #: answered and absent. Replaced, never changed in place.
    pictures: dict[int, Raster] = field(default_factory=dict)
    #: The objects a load with others did not prove drawn as alone: each is
    #: asked alone.
    alone: set[Row] = field(default_factory=set)
    #: What the level provides a shared picture, once its facts ask is
    #: answered.
    facts: LevelFacts | _NoFacts | None = None
    #: The facts ask, made once.
    facts_ask: CatalogAsk | None = None


class CatalogPreviews(QObject):
    """Serves :meth:`serve`'s panels from ``loader``, over the basis
    ``basis`` answers, ``None`` while no level is open."""

    #: A sprite's picture arrived over the basis, or the basis changed:
    #: :attr:`pictures` is new.
    pictured = Signal()

    def __init__(
        self,
        loader: LevelLoader,
        basis: Callable[[], CatalogBasis | None],
        parent: QObject | None = None,
        *,
        facts: Facts | None = None,
    ) -> None:
        super().__init__(parent)
        self._loader = loader
        self._read_basis = basis
        #: ``None``: no sprite picture is shared.
        self._facts = facts
        #: The shared pictures, of the ROM :attr:`_shared_rom`.
        self.shared = SharedPictures()
        self._shared_rom: Path | None = None
        #: The pictures last read from the file, and the code they are of.
        self._restored: tuple[bytes, tuple[SharedPicture, ...]] | None = None
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_AFTER_MS)
        self._save_timer.timeout.connect(self._save_later)
        self._writer = Reader(self)
        self._basis: CatalogBasis | None = None
        self._panels: dict[Listing, CatalogPanel] = {}
        #: What the person's canvas draws a level on: behind each picture.
        self._base = QColor()
        #: The answers of the last bases, the current one first. A list:
        #: a basis's patch set is a mapping, so it is not hashable.
        self._kept: list[_Answers] = []
        #: The current basis's answers; ``None`` with no basis.
        self._now: _Answers | None = None
        #: Each sprite's art alone answered over the basis, by ID.
        self.pictures: dict[int, Raster] = {}
        #: The sprites the canvas wants pictures of, not yet answered.
        self._wanted_sprites: set[int] = set()
        self._closed = False
        #: Whether the fill asks: the lists draw thumbnails.
        self._filling = True
        #: While this answers true the fill asks nothing, and the canvas and
        #: a hover still do: the sprite portraits go first
        #: (:mod:`shiny_egg.ui.sprite_portraits`), which :meth:`advance`
        #: once they are done.
        self.defer: Callable[[], bool] = lambda: False
        loader.catalogued.connect(self._catalogued)
        loader.catalog_failed.connect(self._failed)
        loader.catalog_dropped.connect(self._rest_again)

    def serve(self, kind: Listing, panel: CatalogPanel) -> None:
        self._panels[kind] = panel
        panel.set_preview_base(self._base)
        panel.wants_preview.connect(lambda key: self._wanted(kind, key))
        self._advance()

    def set_base(self, color: QColor) -> None:
        self._base = QColor(color)
        for panel in self._panels.values():
            panel.set_preview_base(color)

    def follow(self) -> None:
        """Read the basis again: when it changed, the lists are given its
        pictures and its fill goes on."""
        basis = self._read_basis()
        if basis == self._basis:
            return
        self._basis = basis
        self._wanted_sprites.clear()
        self._now = None if basis is None else self._keep(basis)
        images = {} if self._now is None else self._now.images
        for kind, panel in self._panels.items():
            panel.set_previews(
                {key: image for (of, key), image in images.items() if of is kind}
            )
        old = self.pictures
        self.pictures = {} if self._now is None else self._now.pictures
        if old or self.pictures:
            self.pictured.emit()
        if self._now is not None and isinstance(self._now.facts, LevelFacts):
            self.adopt(self._now.basis, self._now.facts)
        self._advance()

    def _keep(self, basis: CatalogBasis) -> _Answers:
        """``basis``'s answers, kept first; the least recently current
        dropped past :data:`KEPT_BASES`."""
        answers = self._kept_for(basis) or _Answers(basis)
        self._kept = [answers, *(kept for kept in self._kept if kept is not answers)]
        del self._kept[KEPT_BASES:]
        return answers

    def _kept_for(self, basis: object) -> _Answers | None:
        return next((kept for kept in self._kept if kept.basis == basis), None)

    def want(self, ids: Iterable[int]) -> None:
        """Ask for sprites ``ids``' pictures for the canvas, those not yet
        answered over the basis."""
        self.follow()
        if self._now is None:
            return
        self._wanted_sprites |= {
            id for id in ids if (Listing.SPRITES, id) not in self._now.images
        }
        self._advance()

    def fill(self, on: bool) -> None:
        """Let the fill ask, or stop it: an ask of it that waits is dropped,
        one that runs is kept; hovers and :meth:`want` still ask."""
        self._filling = on
        if on:
            self._advance()
        else:
            self._loader.drop_background_catalog()

    def close(self) -> None:
        """Ask nothing more: the loader is closing. The shared pictures not
        yet written are written, waiting for it."""
        self._closed = True
        self._save_timer.stop()
        # The flush writes the same file.
        self._writer.wait_and_close()
        self._flush()

    def advance(self) -> None:
        """Ask for the next row, if the loader holds no catalog ask."""
        self._advance()

    def _advance(self) -> None:
        """Ask for the next row while the loader holds no catalog ask: a
        sprite the canvas wants, else the fill's next row. A special sprite
        is answered by its glyph on the way, and a shared one the level
        provides by its shared picture, once the level's facts are asked
        for; the canvas hears of those immediately."""
        now = self._now
        if self._closed or now is None or self._loader.catalog_asks:
            return
        rows = self._next_rows(now)
        pictured = False
        for row, background in rows:
            kind, key = row
            if kind is Listing.SPRITES and not captured(key):
                self._answer(now, row, None)
                continue
            if kind is Listing.SPRITES and self.sharing(key):
                if now.facts is None:
                    self._ask_facts(now, background)
                    break
                hit = self._look(now, key)
                if hit is not None:
                    pictured |= self._answer(now, row, _raster(hit.art), quiet=True)
                    continue
            if kind is Listing.OBJECTS and background and row not in now.alone:
                self._ask(self._batch(row, rows, now), now.basis, True)
            else:
                self._ask((row,), now.basis, background)
            break
        if pictured:
            self.pictured.emit()

    def sharing(self, id: int) -> bool:
        """Whether sprite ``id``'s picture is looked up and stored shared."""
        return self._facts is not None and shareable(id)

    def _look(self, answers: _Answers, id: int) -> SharedPicture | None:
        """Sprite ``id``'s shared picture ``answers``' level provides, if its
        facts are there."""
        facts = answers.facts
        if not isinstance(facts, LevelFacts):
            return None
        return self.shared.look(id, facts)

    def _ask_facts(self, answers: _Answers, background: bool) -> None:
        """Ask for ``answers``' level's facts, unless it is asked in the
        hover's slot already: a hover's ask takes the fill's from its
        slot."""
        if answers.facts_ask is None:
            answers.facts_ask = self.facts_ask(answers.basis)
        ask = replace(answers.facts_ask, background=background)
        if any(
            held.measure is ask.measure and not held.background
            for held in self._loader.catalog_asks
        ):
            return
        self._loader.ask_catalog(ask)

    def facts_ask(self, basis: CatalogBasis, background: bool = False) -> CatalogAsk:
        """The ask of ``basis``'s level's facts, whose answer the shared
        pictures follow (:meth:`adopt`); it reads their file unless they hold
        its code. Answered over a basis not kept, it is logged and its file's
        pictures are held for :meth:`adopt`."""
        same = basis.project.rom == self._shared_rom
        return CatalogAsk(
            basis.project,
            basis.level,
            basis.world,
            basis.seed,
            empty_stream(basis),
            None,
            basis.patches,
            key=(),
            basis=basis,
            background=background,
            measure=self._facts(basis, self.shared.code if same else None),
        )

    @staticmethod
    def _batch(
        first: Row, rows: Iterator[tuple[Row, bool]], now: _Answers
    ) -> tuple[Row, ...]:
        """``first`` and the fill's next objects after it that may share its
        load: one to a plot, none that must be drawn alone."""
        taken = {home_plot(*first[1]): first}
        for row, background in rows:
            if len(taken) == len(PLOTS):
                break
            kind, key = row
            if kind is Listing.OBJECTS and background and row not in now.alone:
                taken.setdefault(home_plot(*key), row)
        return tuple(taken.values())

    def _next_rows(self, now: _Answers) -> Iterator[tuple[Row, bool]]:
        """The rows unanswered over ``now``, in the order they are asked,
        and whether each is the fill's."""
        for id in sorted(self._wanted_sprites):
            row = (Listing.SPRITES, id)
            if row not in now.images:
                yield row, False
        if not self._filling or self.defer():
            return
        # The list shown first; sorted() keeps the serving order otherwise.
        panels = sorted(
            self._panels.items(), key=lambda served: not served[1].isVisible()
        )
        for kind, panel in panels:
            for key in panel.fill_order():
                if (kind, key) not in now.images:
                    yield (kind, key), True

    def _wanted(self, kind: Listing, key: Hashable) -> None:
        self.follow()
        row = (kind, key)
        now = self._now
        if self._closed or now is None or row in now.images:
            return
        if any(
            row in ask.key and ask.basis == now.basis and not ask.background
            for ask in self._loader.catalog_asks
        ):
            return
        if kind is Listing.SPRITES and not captured(key):
            self._answer(now, row, None)
            return
        if kind is Listing.SPRITES and self.sharing(key):
            if now.facts is None:
                self._ask_facts(now, False)
                return
            hit = self._look(now, key)
            if hit is not None:
                self._answer(now, row, _raster(hit.art))
                return
        self._ask((row,), now.basis, False)

    def _ask(
        self, rows: tuple[Row, ...], basis: CatalogBasis, background: bool
    ) -> None:
        """Ask for the pictures of ``rows``: one sprite, or objects each at
        its home plot, one alone falling back to
        :data:`~shiny_egg.catalog_preview.CELL`."""
        (kind, key), *_ = rows
        if kind is Listing.OBJECTS:
            objects = [key for _, key in rows]
            stream, sprites = plotted_stream(basis, objects), None
            plots = tuple(home_plot(*object) for object in objects)
            alone = object_stream(basis, *key) if len(rows) == 1 else None
        else:
            stream, sprites = sprite_level(basis, key), sprite_stream(key)
            plots, alone = (), None
        self._loader.ask_catalog(
            CatalogAsk(
                basis.project,
                basis.level,
                basis.world,
                basis.seed,
                stream,
                sprites,
                basis.patches,
                key=rows,
                basis=basis,
                background=background,
                plots=plots,
                alone=alone,
            )
        )

    def _catalogued(self, ask: CatalogAsk, answer: object) -> None:
        answers = self._answers_of(ask)
        if ask.measure is not None:
            self._facts_answered(ask, answers, answer)
        elif answers is not None:
            pictures: Mapping[int, Raster | SpriteArt | None] = answer
            for index, row in enumerate(ask.key):
                if index in pictures:
                    picture = pictures[index]
                    if ask.sprites is not None:
                        self._share(answers, row[1], picture)
                        picture = _raster(picture)
                    self._answer(answers, row, picture)
                elif len(ask.key) > 1:
                    answers.alone.add(row)
                else:
                    self._glyph(answers, row, "the worker answered no picture")
        self._rest_again()

    def _facts_answered(
        self, ask: CatalogAsk, answers: _Answers | None, answer: FactsAnswer
    ) -> None:
        """A level's facts arrived: kept for its basis, followed by the
        shared pictures when it is current, with what the file held."""
        if answer.said is not None:
            _log.info("%s", answer.said)
        if answer.restored is not None:
            self._restored = (answer.facts.code, answer.restored)
        if answers is not None:
            answers.facts = answer.facts
            if answers is self._now:
                self.adopt(answers.basis, answer.facts)

    def _share(self, answers: _Answers, id: int, art: SpriteArt | None) -> None:
        """Store sprite ``id``'s ``art`` answered over ``answers``' basis in
        the shared pictures, when it is shared there."""
        if isinstance(answers.facts, LevelFacts):
            self.share(id, art, answers.facts)

    def share(self, id: int, art: SpriteArt | None, facts: LevelFacts) -> None:
        """Store sprite ``id``'s ``art`` captured over the level of ``facts``
        in the shared pictures, when it is shared, to be written to their
        file."""
        if self.sharing(id) and self.shared.store(id, art, facts):
            self._save_timer.start()

    def adopt(self, basis: CatalogBasis, facts: LevelFacts) -> None:
        """The shared pictures follow the current level's ``facts``: another
        project's ROM's are written and replaced, and another code's are
        dropped for the file's, where it held that code."""
        rom = basis.project.rom
        if rom != self._shared_rom:
            self._save_timer.stop()
            self._flush()
            self.shared = SharedPictures()
            self._shared_rom = rom
        if self.shared.adopt(facts):
            self._save_timer.stop()
            restored = self._restored
            if restored is not None and restored[0] == facts.code:
                self.shared.restore(restored[1])

    def _save_later(self) -> None:
        """Write the shared pictures on a thread of their own."""
        if self._shared_rom is None or not self.shared.unsaved:
            return
        path = sprite_pictures.file_of(self._shared_rom)
        code, held = self.shared.code, tuple(self.shared)
        self.shared.unsaved = False
        self._writer.ask(
            lambda: sprite_pictures.write(path, code, held),
            lambda said: _log.info("%s", said),
            lambda error: _log.warning("the shared sprite pictures: %s", error),
        )

    def _flush(self) -> None:
        """Write the shared pictures not yet written, now."""
        if self._shared_rom is None or not self.shared.unsaved:
            return
        said = sprite_pictures.write(
            sprite_pictures.file_of(self._shared_rom),
            self.shared.code,
            tuple(self.shared),
        )
        self.shared.unsaved = False
        _log.info("%s", said)

    def _failed(self, ask: CatalogAsk, message: str) -> None:
        answers = self._answers_of(ask)
        if ask.measure is not None:
            _log.info(
                "level $%02X's sprite pictures are not shared: %s",
                ask.level,
                message,
            )
            if answers is not None:
                answers.facts = _NoFacts.FAILED
        elif answers is not None:
            if len(ask.key) > 1:
                _log.info(
                    "%d objects are drawn alone instead: %s", len(ask.key), message
                )
                answers.alone.update(ask.key)
            else:
                self._glyph(answers, ask.key[0], message)
        self._rest_again()

    def _glyph(self, answers: _Answers, row: Row, why: str) -> None:
        """Give ``row`` its glyph, logged with ``why`` it has no picture."""
        kind, key = row
        named = (
            f"{'extended' if key[0] else 'standard'} object ${key[1]:02X}"
            if kind is Listing.OBJECTS
            else f"sprite ${key:03X}"
        )
        _log.info("%s has no picture, so its glyph stands in: %s", named, why)
        self._answer(answers, row, None)

    def _rest_again(self) -> None:
        """The row the pointer is on asks again once it rests, if it still
        has no picture: what it asked may have been dropped or of another
        basis. Then the next row is asked."""
        for panel in self._panels.values():
            panel.rest_again()
        self._advance()

    def _answers_of(self, ask: CatalogAsk) -> _Answers | None:
        """Where ``ask``'s answer is kept: its basis's answers, if they are
        kept."""
        self.follow()
        return self._kept_for(ask.basis)

    def _answer(
        self,
        answers: _Answers,
        row: Row,
        picture: Raster | None,
        *,
        quiet: bool = False,
    ) -> bool:
        """Give ``row`` its picture over ``answers``' basis, or its glyph for
        ``None``; shown when that basis is current. Whether :attr:`pictures`
        is new, which :attr:`pictured` says unless ``quiet``."""
        kind, key = row
        current = answers is self._now
        pictured = False
        if kind is Listing.SPRITES:
            if current:
                self._wanted_sprites.discard(key)
            if picture is not None:
                # A new mapping, so a holder of the last one sees it changed.
                answers.pictures = {**answers.pictures, key: picture}
                if current:
                    self.pictures = answers.pictures
                    pictured = True
                    if not quiet:
                        self.pictured.emit()
        if picture is None:
            picture = (
                object_glyph(*key) if kind is Listing.OBJECTS else sprite_glyph(key)
            )
        image = raster_to_image(picture)
        answers.images[row] = image
        if current:
            self._panels[kind].set_preview(key, image)
        return pictured


def _raster(art: SpriteArt | None) -> Raster | None:
    return None if art is None else art.raster
