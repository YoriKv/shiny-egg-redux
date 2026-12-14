"""The Sprites window's pictures: each normal sprite pictured in its home
level, whatever tab is open.

A portrait is a sprite captured alone in the empty copy of its home level
(:mod:`shiny_egg.sprite_home`), as the sprite list's are
(:class:`~shiny_egg.ui.level_loader.CatalogAsk`), over a
:class:`~shiny_egg.catalog_preview.CatalogBasis` of that level. A shareable
sprite (:func:`~shiny_egg.sprite_pictures.shareable`) is looked up in the
sprite list's shared pictures (:attr:`CatalogPreviews.shared`) against its
home level's facts, asked once per home level, and a miss's capture is
stored there, so the list and the window feed each other; any other
sprite's is kept here.

**The shown sprite** is the first ID :meth:`SpritePortraits.want` is given. Its
portrait and the draft are urgent: asked in the loader's foreground slot,
behind no portrait and no fill, behind a hover only; the shown sprite's
without waiting for its home's facts when they are not answered yet. Every
other portrait is asked in the background slot, one at a time and only while
the loader holds no other catalog ask, ahead of the sprite list's fill while
any wanted sprite waits (:attr:`CatalogPreviews.defer`). A sprite never
captured, one whose ask fails and one that draws nothing has its glyph,
which is not asked again until a reset.

**What is held follows the project**: the homes and the bases are read
again whenever :class:`Place`'s stamp moves (an edit, a save, another patch
set), and a picture whose home's basis moved is asked again, shown until
the new one lands. Another project, a build that replaces the ROM or
another code (``sprite_pictures.code_key``) drops what is not of the bases
as they stand: :attr:`SpritePortraits.reset`. The shown sprite's picture
stays shown through it until its new one lands.

**A draft** (:meth:`SpritePortraits.want_draft`) is one sprite captured as
its portrait is, in the home its draft's graphics file gives it, with its
rows of the property tables holding words not yet written
(:func:`~shiny_egg.catalog_preview.with_properties`). It is never shared;
once those words are applied and its patch set shows what the portrait's
does (:func:`~shiny_egg.catalog_preview.shows_alike`), it is the portrait,
with no ask. ``docs/editor/editing.md`` "Sprite portraits" is the design.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QImage

from shiny_egg.catalog_preview import (
    CatalogBasis,
    captured,
    shows_alike,
    sprite_level,
    sprite_stream,
    with_properties,
)
from shiny_egg.glyphs import sprite_glyph
from shiny_egg.project import Project
from shiny_egg.sprite_art import SpriteArt
from shiny_egg.sprite_home import file_of
from shiny_egg.sprite_pictures import FactsAnswer, LevelFacts
from shiny_egg.sprite_properties import GFX_FILE, TABLES
from shiny_egg.ui.catalog_previews import CatalogPreviews, Listing
from shiny_egg.ui.level_loader import CatalogAsk, LevelLoader
from shiny_egg.ui.render import raster_to_image

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Reading:
    """Where the sprites are pictured, as one stamp reads the project."""

    #: Each captured sprite's home level, by ID.
    homes: Mapping[int, int]
    #: The basis of a level's empty copy.
    basis: Callable[[int], CatalogBasis]
    #: The ROM offset of each sprite property table, in
    #: :data:`shiny_egg.sprite_properties.TABLES`' order
    #: (:func:`~shiny_egg.catalog_preview.property_starts`): read only for a
    #: draft.
    starts: Callable[[], Sequence[int]]
    #: The home sprite ``id`` has drawing from graphics file ``file``, or
    #: ``None`` (:func:`~shiny_egg.sprite_home.home_for`): a draft's.
    home_for: Callable[[int, int | None], int | None]


@dataclass(frozen=True)
class Place:
    """The open project, as its sprites' portraits are of it."""

    project: Project
    #: How many builds have replaced the project's ROM this session.
    builds: int
    #: Moves whenever a home or a home's basis may have: they are read
    #: again.
    stamp: Hashable
    #: Reads them, once a stamp and only while a sprite is wanted.
    read: Callable[[], Reading]


class _Failed:
    """A home level's facts could not be made: its sprites are kept here."""


_FAILED = _Failed()


@dataclass
class _Home:
    """A home level over one basis, and its facts once they are answered."""

    basis: CatalogBasis
    facts: LevelFacts | _Failed | None = None


@dataclass
class _Held:
    """What is held of one stamp's homes and bases."""

    place: Place
    reading: Reading
    bases: dict[int, CatalogBasis] = field(default_factory=dict)
    #: The pictures found to be of their home's basis under this stamp.
    checked: set[int] = field(default_factory=set)
    #: :attr:`Reading.starts`, once a draft needs them.
    starts: tuple[int, ...] | None = None


@dataclass(frozen=True)
class Portrait:
    """A sprite's picture, and where it sits."""

    image: QImage
    #: The picture's top-left pixel from the top-left pixel of the sprite's
    #: 16x16 cell (:attr:`SpriteArt.x`, :attr:`SpriteArt.y`); ``None`` for
    #: a glyph, which is not placed.
    offset: tuple[int, int] | None


@dataclass(frozen=True)
class _Draft:
    """What a draft ask is of: sprite ``id`` with ``words``, over its home's
    ``basis``. An ask's basis, so no list takes the answer for its own."""

    id: int
    words: tuple[int, ...]
    basis: CatalogBasis


@dataclass(frozen=True)
class _Landed:
    """A draft's picture, and the patch set it was captured over."""

    draft: _Draft
    patches: Mapping[int, bytes]
    art: SpriteArt


#: Where the graphics file is among a sprite's seven words.
_GFX = TABLES.index(GFX_FILE)


class SpritePortraits(QObject):
    """Every normal sprite's picture in its home level, asked of ``loader``
    while :meth:`want`\\ ed, over ``place``: ``None`` while no project is
    open or its ROM is not built."""

    #: A sprite's picture arrived or changed, or the shown sprite's was
    #: confirmed: its ID. The shown sprite is answered once for each stamp,
    #: by a new picture or by its picture found current.
    portrayed = Signal(int)
    #: The pictures are gone (another project, ROM or code) but the shown
    #: sprite's, which stands until its new one lands: ask again.
    reset = Signal()
    #: The draft picture of a sprite landed, or the one held was dropped:
    #: its ID.
    drafted = Signal(int)

    def __init__(
        self,
        loader: LevelLoader,
        previews: CatalogPreviews,
        place: Callable[[], Place | None],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._loader = loader
        self._previews = previews
        self._place = place
        #: The project and builds the pictures are of.
        self._scope: tuple[Project, int] | None = None
        #: The built ROM's bytes, once a landed draft is weighed as a
        #: portrait.
        self._rom: bytes | None = None
        #: The code the shared pictures were last found under.
        self._code: bytes | None = None
        self._held: _Held | None = None
        self._images: dict[int, Portrait] = {}
        #: The shown sprite's picture of before a reset, until its new one.
        self._standing: dict[int, Portrait] = {}
        #: The basis each picture was taken over; ``None`` for a glyph.
        self._taken: dict[int, CatalogBasis | None] = {}
        #: Shareable sprites' captures taken before their home's facts were
        #: answered: stored shared once they are.
        self._unshared: dict[int, tuple[CatalogBasis, SpriteArt | None]] = {}
        self._homes: dict[int, _Home] = {}
        self._wanted: tuple[int, ...] = ()
        #: The draft wanted: a sprite's ID and its seven words.
        self._draft: tuple[int, tuple[int, ...]] | None = None
        #: What the draft picture held is of, once one landed.
        self._draft_landed: _Draft | None = None
        self._draft_image: Portrait | None = None
        #: The last draft landed with a picture, wanted or not: the portrait
        #: once its words are applied.
        self._spare: _Landed | None = None
        #: A stamp, and the sprites answered under it.
        self._answered: tuple[Hashable, set[int]] | None = None
        #: The urgent asks sent, until answered or dropped.
        self._sent: list[CatalogAsk] = []
        #: Every wanted sprite has its picture of the stamp, or its glyph,
        #: and the wanted draft has landed or needs no ask.
        self._done = True
        self._closed = False
        previews.defer = lambda: not self._done
        loader.catalogued.connect(self._catalogued)
        loader.catalog_failed.connect(self._failed)
        loader.catalog_dropped.connect(self._advance)

    def image(self, id: int) -> QImage | None:
        """Sprite ``id``'s picture: its art alone over transparency, or its
        glyph; ``None`` while it has none."""
        portrait = self.portrait(id)
        return None if portrait is None else portrait.image

    def portrait(self, id: int) -> Portrait | None:
        """Sprite ``id``'s picture and where it sits; ``None`` while it has
        none."""
        return self._images.get(id) or self._standing.get(id)

    def want(self, ids: Iterable[int]) -> None:
        """Ask for the pictures of ``ids``, the most wanted first, in place
        of those wanted before; the first is the shown sprite. None stops
        asking, and drops the draft."""
        self._wanted = tuple(dict.fromkeys(ids))
        if self._wanted:
            self._done = False
            self._advance()
        else:
            self._drop_draft()
            self._finish()

    def want_draft(self, id: int, words: Sequence[int] | None) -> None:
        """Ask for sprite ``id``'s picture with ``words``, its seven property
        words in :data:`shiny_egg.sprite_properties.TABLES`' order as a
        build would write them into its own rows, in place of the draft
        wanted before; ``None`` drops the draft. A sprite with no portrait
        (special, or with no home) has none."""
        # A reset owed drops what was wanted before, not this.
        self._follow()
        draft = None if words is None else (id, tuple(words))
        if draft == self._draft:
            return
        self._drop_draft()
        self._draft = draft
        if draft is not None:
            self._done = False
            self._advance()

    def draft_image(self, id: int) -> QImage | None:
        """The picture of the last draft of sprite ``id`` wanted, once it
        landed; ``None`` until then, after it is dropped, and for a draft
        that draws nothing or whose ask failed."""
        draft = self.draft_portrait(id)
        return None if draft is None else draft.image

    def draft_portrait(self, id: int) -> Portrait | None:
        """:meth:`draft_image` and where it sits."""
        if self._draft is None or self._draft[0] != id:
            return None
        return self._draft_image

    def follow(self) -> None:
        """The project, its ROM or its files may have changed: drop what is
        no longer of it, and go on."""
        self._follow()
        self._advance()

    def close(self) -> None:
        """Ask nothing more: the loader is closing."""
        self._closed = True
        self._finish()

    # -- following the project -------------------------------------------------

    def _follow(self) -> Place | None:
        """The place as it stands: the pictures dropped with :attr:`reset`
        for another project or ROM, and the homes and bases forgotten when
        its stamp moved, to be read again once a sprite is wanted."""
        place = self._place()
        scope = None if place is None else (place.project, place.builds)
        if scope != self._scope:
            same = (
                scope is not None
                and self._scope is not None
                and scope[0] == self._scope[0]
            )
            self._scope = scope
            self._held = None
            self._rom = None
            self._spare = None
            self._drop_draft()
            self._clear(stand=same)
        if self._held is not None and (
            place is None or self._held.place.stamp != place.stamp
        ):
            self._held = None
            self._done = not self._wanted and self._draft is None
        return place

    def _holding(self) -> _Held | None:
        """The homes and bases of the place's stamp, read once a stamp."""
        place = self._follow()
        if place is not None and self._held is None:
            self._held = _Held(place, place.read())
        return self._held

    def _clear(
        self, stand: bool, keep: Callable[[int], bool] = lambda id: False
    ) -> None:
        """Drop the pictures but those ``keep`` keeps, and say so; with
        ``stand``, the shown sprite's stays shown until its new one lands."""
        shown = self._wanted[0] if self._wanted else None
        standing = None if shown is None else self.portrait(shown)
        kept = [id for id in self._images if keep(id)]
        self._images = {id: self._images[id] for id in kept}
        self._taken = {id: self._taken[id] for id in kept}
        self._standing = {}
        if stand and standing is not None and shown not in self._images:
            self._standing[shown] = standing
        self._unshared.clear()
        self._answered = None
        self._code = None
        self._homes.clear()
        if self._held is not None:
            self._held.checked &= set(kept)
        self._done = not self._wanted and self._draft is None
        self.reset.emit()

    def _drop_draft(self) -> None:
        """Want no draft, and say so when a picture of one was held."""
        draft, held = self._draft, self._draft_image
        self._draft = None
        self._draft_landed = None
        self._draft_image = None
        if draft is not None and held is not None:
            self.drafted.emit(draft[0])

    def _basis(self, held: _Held, level: int) -> CatalogBasis:
        if level not in held.bases:
            held.bases[level] = held.reading.basis(level)
        return held.bases[level]

    def _home(self, basis: CatalogBasis) -> _Home:
        """``basis``'s level as a home, its facts dropped when its basis
        moved."""
        home = self._homes.get(basis.level)
        if home is None or home.basis != basis:
            home = self._homes[basis.level] = _Home(basis)
        return home

    def _current(self, id: int) -> bool:
        """Whether sprite ``id``'s picture is of its home's basis as the
        stamp held stands."""
        held = self._held
        taken = self._taken.get(id)
        if held is None or taken is None:
            return False
        return held.bases.get(held.reading.homes.get(id)) == taken

    # -- asking ----------------------------------------------------------------

    def _advance(self) -> None:
        """Ask for the draft, else the shown sprite, in the foreground slot
        behind nothing but a hover; else answer the wanted sprites the shared
        pictures hold, and ask for the first that needs an ask while the
        loader holds none. Once none is left, the sprite list's fill goes
        on."""
        if self._closed or self._done:
            return
        held = self._holding()
        if held is None:
            self._finish()
            return
        asks = self._loader.catalog_asks
        self._sent = [ask for ask in self._sent if ask in asks]
        urgent = self._urgent(held)
        if urgent is not None:
            if any(_twins(ask, urgent) for ask in asks):
                return
            # A hover's ask is not taken from its slot: this one goes next.
            if any(not ask.background and ask not in self._sent for ask in asks):
                return
            self._sent.append(urgent)
            self._loader.ask_catalog(urgent)
            return
        if asks:
            return
        for id in self._wanted[1:]:
            ask = self._needs(held, id, urgent=False)
            if ask is not None:
                self._loader.ask_catalog(ask)
                return
        for basis, _ in self._unshared.values():
            # Its facts follow, to store it shared.
            if basis in held.bases.values() and self._home(basis).facts is None:
                self._loader.ask_catalog(
                    self._previews.facts_ask(basis, background=True)
                )
                return
        self._finish()

    def _urgent(self, held: _Held) -> CatalogAsk | None:
        """The draft's ask, else the shown sprite's, when one is needed; the
        shown sprite confirmed when its picture is current without one."""
        shown = None
        if self._wanted:
            id = self._wanted[0]
            shown = self._needs(held, id, urgent=True)
            if shown is None and id in self._images:
                self._answer(held, id)
        draft = self._draft_wanted(held)
        if draft is not None:
            return self._draft_ask(held, draft)
        return shown

    def _answer(self, held: _Held, id: int) -> None:
        """Say sprite ``id``'s picture is of ``held``'s stamp, once a
        stamp: once the event loop turns, as a capture's answer is, so a
        caller that moved the stamp hears it after it is done; not when
        another sprite is shown by then."""
        answers = self._answers(held)
        if id not in answers:
            answers.add(id)
            QTimer.singleShot(0, self, lambda: self._confirmed(id))

    def _confirmed(self, id: int) -> None:
        if self._wanted[:1] == (id,) and self.portrait(id) is not None:
            self.portrayed.emit(id)

    def _answers(self, held: _Held) -> set[int]:
        """The sprites answered under ``held``'s stamp."""
        stamp = held.place.stamp
        if self._answered is None or self._answered[0] != stamp:
            self._answered = (stamp, set())
        return self._answered[1]

    def _needs(self, held: _Held, id: int, urgent: bool) -> CatalogAsk | None:
        """The ask sprite ``id``'s picture needs, answering it first where
        it can be without one: its glyph, the landed draft of its words, a
        shared picture. Urgent, it is not held up by its home's facts."""
        if id in held.checked or self._taken.get(id, False) is None:
            return None
        level = held.reading.homes.get(id)
        if not captured(id) or level is None:
            self._glyph(id, None)
            return None
        basis = self._basis(held, level)
        if id in self._taken and self._taken[id] == basis:
            held.checked.add(id)
            return None
        if self._adopt(held, id, basis):
            return None
        if self._previews.sharing(id):
            home = self._home(basis)
            if isinstance(home.facts, LevelFacts):
                hit = self._previews.shared.look(id, home.facts)
                if hit is not None:
                    self._take(id, basis, hit.art)
                    return None
            elif home.facts is None and not urgent:
                return self._previews.facts_ask(basis, background=True)
        ask = _portrait_ask(id, basis)
        return replace(ask, background=False) if urgent else ask

    def _adopt(self, held: _Held, id: int, basis: CatalogBasis) -> bool:
        """Take the last landed draft as sprite ``id``'s portrait over
        ``basis`` when its patch set shows what ``basis``'s does."""
        spare = self._spare
        if spare is None or spare.draft.id != id:
            return False
        if replace(spare.draft.basis, patches=basis.patches) != basis:
            return False
        if self._rom is None:
            self._rom = held.place.project.rom.read_bytes()
        if not shows_alike(spare.patches, basis.patches, self._rom):
            return False
        self._take(id, basis, spare.art)
        return True

    def _finish(self) -> None:
        """Nothing wanted waits: the sprite list's fill goes on."""
        if not self._done:
            self._done = True
            self._previews.advance()

    def _draft_wanted(self, held: _Held) -> _Draft | None:
        """The draft to be pictured over ``held``'s stamp, in the home its
        graphics file gives it: ``None`` for none wanted, one of a sprite
        with no portrait, and one landed."""
        if self._draft is None:
            return None
        id, words = self._draft
        if not captured(id) or id not in held.reading.homes:
            return None
        level = held.reading.home_for(id, file_of(id, words[_GFX]))
        if level is None:
            return None
        draft = _Draft(id, words, self._basis(held, level))
        return None if draft == self._draft_landed else draft

    def _draft_ask(self, held: _Held, draft: _Draft) -> CatalogAsk:
        if held.starts is None:
            held.starts = tuple(held.reading.starts())
        basis = draft.basis
        patches = with_properties(basis.patches, held.starts, draft.id, draft.words)
        ask = _portrait_ask(draft.id, replace(basis, patches=patches))
        return replace(ask, basis=draft, background=False)

    # -- answers ---------------------------------------------------------------

    def _of_home(self, ask: CatalogAsk) -> _Home | None:
        """The home whose facts ``ask`` asks, whoever asked it."""
        home = self._homes.get(ask.level)
        if ask.measure is None or home is None or home.basis != ask.basis:
            return None
        return home

    def _catalogued(self, ask: CatalogAsk, answer: object) -> None:
        home = self._of_home(ask)
        if isinstance(ask.basis, _Draft):
            pictures: Mapping[int, SpriteArt | None] = answer
            art = pictures.get(0)
            self._draft_answered(ask.basis, ask.patches, art, "no picture answered")
        elif home is not None:
            self._facts_answered(home, answer)
        elif ask.sprites is not None:
            pictures = answer
            facts = self._facts(ask.basis)
            for index, id in self._ours(ask):
                if index in pictures:
                    art = pictures[index]
                    if facts is not None:
                        self._previews.share(id, art, facts)
                    elif self._previews.sharing(id):
                        self._unshared[id] = (ask.basis, art)
                    self._take(id, ask.basis, art)
                else:
                    self._glyph(id, "the worker answered no picture")
        self._advance()

    def _facts(self, basis: CatalogBasis) -> LevelFacts | None:
        """The facts of ``basis``'s level, once they are answered."""
        home = self._homes.get(basis.level)
        if home is None or home.basis != basis:
            return None
        return home.facts if isinstance(home.facts, LevelFacts) else None

    def _facts_answered(self, home: _Home, answer: FactsAnswer) -> None:
        """A home's facts: the shared pictures follow them, and store the
        captures taken over it before them; another code than the one before
        drops every picture not of the bases as they stand."""
        facts = answer.facts
        if self._code is not None and facts.code != self._code:
            self._clear(stand=True, keep=self._current)
            self._homes[home.basis.level] = home
        self._code = facts.code
        home.facts = facts
        self._previews.adopt(home.basis, facts)
        for id, (basis, art) in list(self._unshared.items()):
            if basis == home.basis:
                del self._unshared[id]
                self._previews.share(id, art, facts)

    def _failed(self, ask: CatalogAsk, message: str) -> None:
        home = self._of_home(ask)
        if isinstance(ask.basis, _Draft):
            self._draft_answered(ask.basis, ask.patches, None, message)
        elif home is not None:
            # The sprite list logs it.
            home.facts = _FAILED
        elif ask.sprites is not None:
            for _, id in self._ours(ask):
                self._glyph(id, message)
        self._advance()

    def _draft_answered(
        self,
        draft: _Draft,
        patches: Mapping[int, bytes],
        art: SpriteArt | None,
        why: str,
    ) -> None:
        """The picture of ``draft``, captured over ``patches``, unless
        another is wanted now: ``None`` when it drew nothing or failed,
        logged with ``why``."""
        held = self._held
        if held is None or self._draft_wanted(held) != draft:
            return
        if art is None:
            _log.info("sprite $%03X's draft has no picture: %s", draft.id, why)
        else:
            self._spare = _Landed(draft, patches, art)
        self._draft_landed = draft
        self._draft_image = None if art is None else _portrait(art)
        self.drafted.emit(draft.id)

    def _ours(self, ask: CatalogAsk) -> Iterable[tuple[int, int]]:
        """Each record of ``ask``, over its level's basis as a home, that
        is a sprite homed there, with its index; none once the stamp it was
        asked under moved."""
        held = self._held
        if held is None or held.bases.get(ask.level) != ask.basis:
            return
        for index, (kind, id) in enumerate(ask.key):
            if kind is Listing.SPRITES and held.reading.homes.get(id) == ask.level:
                yield index, id

    def _take(self, id: int, basis: CatalogBasis, art: SpriteArt | None) -> None:
        """Hold sprite ``id``'s ``art`` captured over ``basis``; art that is
        nothing is a glyph."""
        if art is None:
            self._glyph(id, "it draws nothing alone in its home level")
            return
        self._taken[id] = basis
        if self._held is not None:
            self._held.checked.add(id)
        self._standing.pop(id, None)
        self._images[id] = _portrait(art)
        self._said(id)

    def _glyph(self, id: int, why: str | None) -> None:
        """Give sprite ``id`` its glyph, not asked again until a reset;
        logged with ``why`` it has no picture, unless it is never
        captured."""
        if why is not None:
            _log.info(
                "sprite $%03X has no portrait, so its glyph stands in: %s", id, why
            )
        self._taken[id] = None
        self._standing.pop(id, None)
        self._images[id] = Portrait(raster_to_image(sprite_glyph(id)), None)
        self._said(id)

    def _said(self, id: int) -> None:
        """Say sprite ``id``'s picture changed: an answer of the stamp held."""
        if self._held is not None:
            self._answers(self._held).add(id)
        self.portrayed.emit(id)


def _twins(held: CatalogAsk, ask: CatalogAsk) -> bool:
    """Whether ``held`` asks for what ``ask`` does, in whichever slot."""
    return replace(held, background=ask.background) == ask


def _portrait(art: SpriteArt) -> Portrait:
    return Portrait(raster_to_image(art.raster), (art.x, art.y))


def _portrait_ask(id: int, basis: CatalogBasis) -> CatalogAsk:
    """The ask of sprite ``id`` alone in ``basis``'s level, in the
    background slot."""
    return CatalogAsk(
        basis.project,
        basis.level,
        basis.world,
        basis.seed,
        sprite_level(basis, id),
        sprite_stream(id),
        basis.patches,
        key=((Listing.SPRITES, id),),
        basis=basis,
        background=True,
    )
