"""Level loads kept off the UI thread, and the emulator's lifetime.

Every call to the emulator supervisor blocks for up to seconds, so all of
them run on one worker thread, which owns the supervisor: it is made there
for a project's ROM on the first load, replaced when the ROM is another
project's or a build replaced it, started ahead of the first load by
:meth:`LevelLoader.prepare`, and closed by :meth:`LevelLoader.close`,
which waits for it. Each snapshot is decoded there too, into a
:class:`Picture`. The check that a project's ROM shows its levels as they
are (:func:`shiny_egg.build.needs_build_to_show`) stats every input, so it
runs there too.

**One load runs at a time, and for each level the newest request wins.** A
load cannot be interrupted short of killing the emulator, which costs more
than waiting for it. So a request made while one runs waits in its level's
slot, served in the order the levels first joined, and a later request for
the same level takes its place. The current level
(:meth:`LevelLoader.prefer`) is served first among pictures and previews,
and among art. The answer of a load that a request for its level waits
behind is dropped, as is the answer of a load whose level
:meth:`LevelLoader.forget` named, that :meth:`LevelLoader.retire`
abandoned or that a build replaced the ROM under; any other answer is
reported, whatever else waits. A load given up so while its check ran does
not go on to load: the thread reads the given-up count when the check
returns (:class:`_Lapses`).

**A build holds the loader** (:meth:`LevelLoader.hold`): until
:meth:`LevelLoader.release`, nothing new is sent to the thread. Every
request, catalog ask, count, player part and prepare waits in its slot as
it would behind a running load, and what runs finishes. A build that fails
drops what would only ask for it again (:meth:`LevelLoader.drop_checks`).

**A preview waits in a slot of its own.** It asks what a stream nobody has
committed would stamp (:attr:`Request.preview`), so it neither takes the
place of a redraw nor counts as a picture on its way, and a redraw asked for
after it drops it. A redraw of the very stream and patch set a preview is
running on takes that load as its own, and is answered by it.

**Art comes after the picture.** What the game draws for some of a level's
sprite records (:attr:`Request.art`, :attr:`Request.wanted`) is asked for
once the level's picture has landed, a part at a time, so the picture never
waits for more than one part: an art request waits in a slot of its own, is
served only when no load or preview waits, and a later load or art request
for its level takes its place. Its answer is :attr:`LevelLoader.drawn` or
:attr:`LevelLoader.art_failed`; :meth:`LevelLoader.drawing` says whether a
part runs.

**A catalog ask waits in one of two slots of its own** (:class:`CatalogAsk`):
the pictures of objects laid out in plots, or of a sprite alone, for the
lists, answered as a picture for each record proven drawn as alone
(:mod:`shiny_egg.catalog_preview`), or what a measure makes of a load of
the empty level (:attr:`CatalogAsk.measure`). A newer ask takes the place of the one
waiting in its slot. The first slot, the hover's, is
served after any load or preview that waits and before the next part of
art, so a hover never waits behind a level's art and a level's picture never
waits behind a hover. The second, :attr:`CatalogAsk.background`'s, is served
last of all, once nothing else waits and the answers of the moment are
handled, after the player's next part: the lists' fill never holds up
anything, and a hover overtakes it by the one ask that runs at most. A hover
ask of what the second slot holds takes it from there; one of what runs is
answered by it. One catalog ask runs at a time. It is not a
load: :attr:`LevelLoader.busy`, :attr:`LevelLoader.awaited` and
:meth:`LevelLoader.drawing` leave it out. Its answer is
:attr:`LevelLoader.catalogued` or :attr:`LevelLoader.catalog_failed`, and is
dropped once a build replaced the ROM or the loader retires;
:meth:`LevelLoader.drop_background_catalog` drops the background slot's;
:meth:`LevelLoader.forget` leaves it, since it is not a picture of the level
and its asker drops what is no longer of its basis. An ask replaced or
dropped is :attr:`LevelLoader.catalog_dropped`, and
:attr:`LevelLoader.catalog_asks` are those still to be answered, so the
asker knows what is in flight rather than guessing.

**A count waits in a slot of its own per level** (:class:`CountAsk`): a
level loaded with no tab, its snapshot handed to the ask's measure on the
thread, for Level > Statistics. A newer ask for a level takes the place of
the one waiting. Counts are served after catalog asks and before art, in the
order their levels joined, and are not loads either. The answer is
:attr:`LevelLoader.counted` or :attr:`LevelLoader.count_failed`; an ask
replaced, or dropped by :meth:`LevelLoader.forget_counts`, a build or a
retire, is :attr:`LevelLoader.count_dropped`.

**An intro check waits in a slot of one** (:meth:`LevelLoader.check_intro`):
whether Yoshi lands at 1-1's entrance on the numbers asked of. A newer ask
takes its place, or drops the running one's answer. It is served after
counts and before art, and is no load. Its answer is
:attr:`LevelLoader.intro_checked`; a failure is logged. A build replacing the
ROM leaves it, since it says the numbers it is asked of.

**The player follows the patch set of the last picture landed.** The art a
child drew him with when it opened is :attr:`LevelLoader.player` under the
empty set. When a picture lands under a set he is not drawn under, he is
drawn under it a part at a time, each part served only when nothing else
waits, until he is :attr:`LevelLoader.player` or
:attr:`LevelLoader.player_failed`; a picture landing under another set takes
the place of the parts still to come.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject, QThread, QTimer, Signal, SignalInstance, Slot

from shiny_egg.background import Background, background
from shiny_egg.bg1_regions import Swap, level_regions, wanted
from shiny_egg.build import needs_build_to_show
from shiny_egg.catalog_preview import Plot, object_picture, plotted_pictures
from shiny_egg.collision import collision_raster
from shiny_egg.crash import CrashReport, Shown
from shiny_egg.emu import CrashError, EmulatorError, UndrawnError, log_unreported
from shiny_egg.emu.protocol import PatchItems, patch_items
from shiny_egg.invisible import invisible
from shiny_egg.level import Layer1
from shiny_egg.level_intro import Missed
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.project import Project
from shiny_egg.raster import Raster
from shiny_egg.sprite_art import BUILT_RATES, NO_CHANGES, InEffect, SpriteArt
from shiny_egg.ui.messages import failure_text
from yi_tools.level_data import SPRITE_RECORD_LENGTH, SPRITE_TERMINATOR

_log = logging.getLogger(__name__)


class LevelSupervisor(Protocol):
    """What a load needs of :class:`shiny_egg.emu.EmulatorSupervisor`."""

    #: The player standing at a level's start, once the child is running,
    #: and the patch set he is drawn under.
    player: SpriteArt | None
    player_patches: PatchItems

    def start(self) -> None: ...

    def keep_levels(self, levels: Iterable[int]) -> None: ...

    def draw_player(self, patches: Mapping[int, bytes] = ...) -> SpriteArt | None: ...

    def check_intro(self, numbers: Sequence[int]) -> Missed | None: ...

    def load_level(
        self,
        level: int,
        world: int,
        stream: bytes,
        seed: int,
        patches: Mapping[int, bytes] = ...,
        files: Iterable[int] = ...,
        palettes: Iterable[int] = ...,
        tilesets: Iterable[int] = ...,
    ) -> LevelSnapshot: ...

    def sprite_art(
        self,
        level: int,
        world: int,
        stream: bytes,
        seed: int,
        sprites: bytes,
        wanted: Sequence[int],
        patches: Mapping[int, bytes] = ...,
        changed: Mapping[int, InEffect] = ...,
        bg2_rates: bytes = ...,
    ) -> tuple[SpriteArt | None, ...]: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class Picture:
    """What a load's snapshot is drawn as, decoded on the worker thread."""

    layer_1: Raster
    background: Background
    #: The object records the picture shows nothing of, by index in stream
    #: order (:func:`shiny_egg.invisible.invisible`).
    invisible: frozenset[int]
    #: The collision overlay, drawn only for a request that asked for it.
    collision: Raster | None = None


@dataclass(frozen=True)
class Request:
    project: Project
    level: int
    seed: int
    #: The whole object stream to load: the level's file, or the document's.
    stream: bytes
    #: The document ``stream`` is, when the load redraws one being edited;
    #: ``None`` when it opens the level. Carried, not read here.
    document: object = None
    #: The world the level is entered in (``StageMap.world_of``).
    world: int = field(kw_only=True)
    #: Ask first whether the project needs a build before its levels show as
    #: they are, and answer :attr:`LevelLoader.stale` instead of loading when
    #: it does.
    check: bool = field(kw_only=True)
    #: The stream is what a gesture would make of the level, not the level.
    preview: bool = field(default=False, kw_only=True)
    #: The whole sprite stream, with its terminator: the level's file or the
    #: document's. ``None`` for a preview, which draws no sprites.
    sprites: bytes | None = field(default=None, kw_only=True)
    #: Ask for what the game draws for some records of :attr:`sprites`, not
    #: for the level's picture.
    art: bool = field(default=False, kw_only=True)
    #: The indexes of the records an art request asks for, in the order the
    #: answer gives them.
    wanted: tuple[int, ...] = field(default=(), kw_only=True)
    #: For an art request, what is in effect at each record of
    #: :attr:`sprites` where a Sprite Graphics Changer makes it other than
    #: the level's own, by index
    #: (:meth:`shiny_egg.sprite_regions.SpriteRegions.changed`).
    changed: Mapping[int, InEffect] = field(default=NO_CHANGES, kw_only=True)
    #: For an art request, BG2's rates of the level's scroll setting as the
    #: project has them, where they are not the built ROM's.
    bg2_rates: bytes = field(default=BUILT_RATES, kw_only=True)
    #: The patch set the level is drawn with over the built ROM: headerless
    #: ROM offset to the bytes shown there. Empty draws the built ROM.
    patches: Mapping[int, bytes] = field(default_factory=dict, kw_only=True)
    #: Draw the collision overlay too: while View shows it.
    collision: bool = field(default=False, kw_only=True)
    #: What the level's Graphic/Palette Changers change, of the document's
    #: sprites even for a preview: Layer 1 is drawn with the files and the
    #: palette they put in effect in each part of it.
    changers: tuple[Swap, ...] = field(default=(), kw_only=True)

    @property
    def slot(self) -> tuple[int, bool, bool]:
        """What a newer request must share to take this one's place."""
        return self.level, self.preview, self.art


@dataclass(frozen=True)
class CatalogAsk:
    """Pictures of objects or sprites in an empty copy of a level
    (:mod:`shiny_egg.catalog_preview`). The answer is a picture by record
    index, of each record it holds a picture of: an object's ``Raster``, a
    sprite's :class:`~shiny_egg.sprite_art.SpriteArt`, or ``None`` where the
    game drew nothing. With :attr:`measure`, the answer is what it makes of
    the load of :attr:`stream`."""

    project: Project
    level: int
    world: int
    seed: int
    #: The object stream: the level's header, then the objects laid out in
    #: :attr:`slots`, or a sprite's companions.
    stream: bytes
    #: The sprite stream of the sprites captured, each alone; ``None`` asks
    #: for objects' pictures.
    sprites: bytes | None
    patches: Mapping[int, bytes]
    #: What the pictures are of, and what they were asked over: carried, not
    #: read here.
    key: object
    basis: object
    #: Wait in the slot served when nothing else waits, not the hover's.
    background: bool = field(default=False, kw_only=True)
    #: The plot of each object record: only a record proven drawn as alone
    #: there is answered (:func:`~shiny_egg.catalog_preview.plotted_pictures`).
    plots: tuple[Plot, ...] = field(default=(), kw_only=True)
    #: The one object alone at :data:`~shiny_egg.catalog_preview.CELL`,
    #: loaded when record 0 is not proven: its picture is then the answer.
    alone: bytes | None = field(default=None, kw_only=True)
    #: Called on the thread with the snapshot of :attr:`stream`'s load,
    #: instead of drawing pictures; it must not touch Qt
    #: (:class:`~shiny_egg.sprite_pictures.FactsMeasure`).
    measure: Callable[[LevelSnapshot], object] | None = field(
        default=None, kw_only=True
    )


@dataclass(frozen=True)
class CountAsk:
    """A level loaded with no tab, its snapshot measured on the thread."""

    project: Project
    level: int
    world: int
    seed: int
    #: The level's whole object stream, as Save would leave it.
    stream: bytes
    patches: Mapping[int, bytes]
    #: Called on the thread with the snapshot; what it returns is the
    #: answer. It must not touch Qt.
    measure: Callable[[LevelSnapshot], object]
    #: What the count is of: carried, not read here.
    key: object = None


def _twins(held: CatalogAsk | None, ask: CatalogAsk) -> bool:
    """Whether ``held`` asks for what ``ask`` does, in whichever slot."""
    return held is not None and replace(held, background=ask.background) == ask


class _Lapses:
    """How many times the answer of what was sent has been given up: raised
    on the UI thread, read on the worker's, which compares it with the count
    a load or prepare was sent with. A plain int's read and write are each
    atomic, and a stale read only lets one load go on as it did before."""

    def __init__(self) -> None:
        self.count = 0


class _Lane[T]:
    """What one side queue has sent the thread: the ask that runs, and
    whether its answer is given up. What waits stays with the loader, since
    each queue keeps it in a shape of its own."""

    def __init__(self) -> None:
        self.running: T | None = None
        #: The running ask's answer is not wanted.
        self.abandoned = False

    @property
    def live(self) -> T | None:
        """The running ask, unless its answer is given up."""
        return None if self.abandoned else self.running

    def start(self, ask: T) -> None:
        self.running = ask
        self.abandoned = False

    def abandon(self) -> None:
        """Give up the running ask's answer."""
        self.abandoned = self.running is not None

    def finish(self) -> T | None:
        """The running ask is over: it, or ``None`` if its answer is not
        wanted or nothing ran."""
        ask = self.live
        self.reset()
        return ask

    def reset(self) -> None:
        self.running = None
        self.abandoned = False


class _Worker(QObject):
    """Lives on the thread. Reports every exception: a thread has no caller
    to raise to."""

    loaded = Signal(object, object, object)
    drawn = Signal(object, object)
    stale = Signal(object)
    #: A load given up since it was sent, not loaded.
    lapsed = Signal(object)
    unbuilt = Signal(object)
    failed = Signal(object, object)
    catalogued = Signal(object, object)
    catalog_failed = Signal(object, object)
    counted = Signal(object, object)
    count_failed = Signal(object, object)
    #: How the numbers checked miss the entrance, or ``None``.
    intro_checked = Signal(object)
    intro_failed = Signal(object)
    #: The player art and the patch set it is drawn under.
    player = Signal(object, object)
    #: A part of drawing the player ran: whether he is drawn.
    player_part = Signal(bool)
    player_failed = Signal(object)
    #: A :class:`~shiny_egg.crash.CrashReport` of a load's re-run.
    broke = Signal(object)

    def __init__(
        self, make_supervisor: Callable[[Path], LevelSupervisor], lapses: _Lapses
    ) -> None:
        super().__init__()
        self._make_supervisor = make_supervisor
        self._lapses = lapses
        self._supervisor: LevelSupervisor | None = None
        self._rom: Path | None = None
        #: The player art last reported, and its set.
        self._player: tuple[SpriteArt, PatchItems] | None = None
        #: The ROM and the levels with a tab, whose warm-state files are kept
        #: (:meth:`LevelLoader.keep`).
        self._kept: tuple[Path, frozenset[int]] | None = None

    @Slot(object, object)
    def keep(self, rom: Path, levels: frozenset[int]) -> None:
        """Keep warm-state files for ``levels`` of ``rom`` alone: told to the
        supervisor of that ROM, now or when it is made. No I/O."""
        self._kept = (rom, levels)
        if self._supervisor is not None and self._rom == rom:
            self._supervisor.keep_levels(levels)

    @Slot(object, bool, int)
    def load(self, request: Request, fresh: bool, lapses: int) -> None:
        try:
            rom = self._rom_of(request.project, fresh)
            stale = request.check and needs_build_to_show(request.project)
            if self._lapses.count != lapses:
                # The check can wait out a build: its answer is of the ROM
                # before it, or of a request forgotten meanwhile.
                self.lapsed.emit(request)
                return
            if stale:
                self.stale.emit(request)
                return
            if request.art:
                art = self._supervise(rom).sprite_art(
                    request.level,
                    request.world,
                    request.stream,
                    request.seed,
                    request.sprites,
                    request.wanted,
                    request.patches,
                    request.changed,
                    request.bg2_rates,
                )
                self._report_player()
                self.drawn.emit(request, art)
                return
            snapshot = self._supervise(rom).load_level(
                request.level,
                request.world,
                request.stream,
                request.seed,
                request.patches,
                *wanted(request.changers),
            )
            layer = Layer1(
                snapshot,
                level_regions(
                    request.changers,
                    request.stream,
                    snapshot.header_bits,
                    snapshot.entrance,
                )
                if request.changers
                else None,
            )
            picture = Picture(
                layer.render(),
                background(snapshot),
                invisible(snapshot.footprints, layer.draws),
                collision_raster(snapshot) if request.collision else None,
            )
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._report_break(error)
            self.failed.emit(request, error)
        else:
            self._report_player()
            self.loaded.emit(request, snapshot, picture)

    @Slot(object, bool)
    def catalog(self, ask: CatalogAsk, fresh: bool) -> None:
        """Answer the pictures ``ask`` is for, by record index, or what its
        measure makes of its load."""
        try:
            rom = self._rom_of(ask.project, fresh)
            supervisor = self._supervise(rom)

            def load(stream: bytes) -> LevelSnapshot:
                return supervisor.load_level(
                    ask.level, ask.world, stream, ask.seed, ask.patches
                )

            if ask.measure is not None:
                pictures = ask.measure(load(ask.stream))
            elif ask.sprites is None:
                pictures = plotted_pictures(load(ask.stream), ask.plots)
                if ask.alone is not None and 0 not in pictures:
                    pictures = {0: object_picture(load(ask.alone))}
            else:
                count = (
                    len(ask.sprites) - len(SPRITE_TERMINATOR)
                ) // SPRITE_RECORD_LENGTH
                arts = supervisor.sprite_art(
                    ask.level,
                    ask.world,
                    ask.stream,
                    ask.seed,
                    ask.sprites,
                    tuple(range(count)),
                    ask.patches,
                )
                pictures = dict(enumerate(arts))
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._report_break(error)
            self.catalog_failed.emit(ask, error)
        else:
            self._report_player()
            self.catalogued.emit(ask, pictures)

    @Slot(object, bool)
    def count(self, ask: CountAsk, fresh: bool) -> None:
        """Load ``ask``'s level and answer what its measure makes of it."""
        try:
            rom = self._rom_of(ask.project, fresh)
            result = ask.measure(
                self._supervise(rom).load_level(
                    ask.level, ask.world, ask.stream, ask.seed, ask.patches
                )
            )
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._report_break(error)
            self.count_failed.emit(ask, error)
        else:
            self._report_player()
            self.counted.emit(ask, result)

    @Slot(object, object, bool)
    def check_intro(
        self, project: Project, numbers: tuple[int, ...], fresh: bool
    ) -> None:
        """Run 1-1's intro on ``numbers``."""
        try:
            rom = self._rom_of(project, fresh)
            found = self._supervise(rom).check_intro(numbers)
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self.intro_failed.emit(error)
        else:
            self._report_player()
            self.intro_checked.emit(found)

    @Slot(object, bool, bool, int)
    def prepare(self, project: Project, check: bool, fresh: bool, lapses: int) -> None:
        """Start the emulator on ``project``'s ROM, so the first load finds
        it running; with ``check``, only when that ROM is current, else
        report the project unbuilt. Given up since it was sent, it does
        neither. A failure is logged and the emulator closed: the load that
        follows starts another and reports its own."""
        try:
            rom = self._rom_of(project, fresh)
            stale = check and needs_build_to_show(project)
            if self._lapses.count != lapses:
                return
            if stale:
                self.unbuilt.emit(project)
            else:
                self._supervise(rom).start()
                self._report_player()
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            log_unreported(_log, error, "the emulator did not start ahead of a load")
            self.retire()

    @Slot(object, object, bool)
    def draw_player(
        self, project: Project, patches: Mapping[int, bytes], fresh: bool
    ) -> None:
        """A part of drawing the player under ``patches``; once he is drawn,
        he is reported ahead of the part."""
        try:
            rom = self._rom_of(project, fresh)
            drawn = self._supervise(rom).draw_player(patches)
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self.player_failed.emit(error)
        else:
            self._report_player()
            self.player_part.emit(drawn is not None)

    def _report_break(self, error: Exception) -> None:
        """Report what a load's re-run found the cartridge stopped at, if
        it did (``docs/editor/test-debugging.md``)."""
        if isinstance(error, CrashError):
            self.broke.emit(error.report)

    def _report_player(self) -> None:
        """Report the player art the running child drew, with the set it is
        drawn under, when it is not the one reported last."""
        supervisor = self._supervisor
        if supervisor.player is None:
            return
        drawn = (supervisor.player, supervisor.player_patches)
        if drawn != self._player:
            self._player = drawn
            self.player.emit(*drawn)

    def _rom_of(self, project: Project, fresh: bool) -> Path:
        """``project``'s ROM, the emulator closed first when it runs another
        or a build replaced it."""
        rom = project.rom
        if fresh or rom != self._rom:
            self.retire()
        return rom

    def _supervise(self, rom: Path) -> LevelSupervisor:
        if self._supervisor is None:
            self._supervisor = self._make_supervisor(rom)
            self._rom = rom
            if self._kept is not None and self._kept[0] == rom:
                self._supervisor.keep_levels(self._kept[1])
        return self._supervisor

    @Slot()
    def retire(self) -> None:
        """Close the emulator, if one is running."""
        if self._supervisor is not None:
            self._supervisor.close()
            self._supervisor = None
            self._rom = None
            self._player = None


class LevelLoader(QObject):
    """The UI thread's side: ask with :meth:`request`, hear by signal."""

    #: A load's request, its snapshot and its :class:`Picture`.
    loaded = Signal(object, object, object)
    #: The request's project needs a build before its ROM can be loaded.
    stale = Signal(object)
    #: A prepared project needs a build before its ROM can be loaded.
    unbuilt = Signal(object)
    #: A request and why it failed, in words for the person.
    failed = Signal(object, str)
    #: A request for a level in a level mode the worker does not draw: the
    #: ``LevelTables`` its files are read by, the mode, and the refusal in
    #: words for the person.
    undrawn = Signal(object, object, int, str)
    #: An art request and what the game drew for each sprite record.
    drawn = Signal(object, object)
    #: An art request and why it failed, in words for the person.
    art_failed = Signal(object, str)
    #: The player standing at a level's start, as a ``SpriteArt``, as a
    #: build with the patch set of the last picture landed would draw him:
    #: each time that differs from the one reported before.
    player = Signal(object)
    #: Why the player could not be drawn under a set, in words.
    player_failed = Signal(str)
    #: A :class:`CatalogAsk` and its answer: its pictures by record index,
    #: or what its measure made of its load.
    catalogued = Signal(object, object)
    #: A :class:`CatalogAsk` and why it failed, in words.
    catalog_failed = Signal(object, str)
    #: A catalog ask is dropped unanswered: replaced while it waited, or
    #: forgotten.
    catalog_dropped = Signal()
    #: A :class:`CountAsk` and what its measure returned.
    counted = Signal(object, object)
    #: A :class:`CountAsk` and why it failed, in words.
    count_failed = Signal(object, str)
    #: A :class:`CountAsk` dropped unanswered.
    count_dropped = Signal(object)
    #: The numbers an intro check was asked of, and how Yoshi misses the
    #: entrance on them (:class:`~shiny_egg.level_intro.Missed`), or ``None``.
    intro_checked = Signal(object, object)
    #: A :class:`~shiny_egg.crash.CrashReport`: a load that failed was run
    #: again watched, and the cartridge stopped at an address none was
    #: reported at since the ROM was replaced or the project retired. The
    #: load's failure is reported as well.
    broke = Signal(object)
    #: A report as :attr:`broke`, at an address one was reported at already:
    #: a redraw meets it again.
    broke_again = Signal(object)

    _ask = Signal(object, bool, int)
    _ask_catalog = Signal(object, bool)
    _ask_count = Signal(object, bool)
    _ask_player = Signal(object, object, bool)
    _ask_intro = Signal(object, object, bool)
    _prepare = Signal(object, bool, bool, int)
    _retire = Signal()
    _keep = Signal(object, object)

    def __init__(
        self,
        make_supervisor: Callable[[Path], LevelSupervisor],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._make_supervisor = make_supervisor
        self._thread: QThread | None = None
        self._worker: _Worker | None = None
        self._running: Request | None = None
        #: A slot to the request that waits in it, in the order the slots
        #: were first taken.
        self._waiting: dict[tuple[int, bool, bool], Request] = {}
        #: The running load's answer is not wanted.
        self._abandoned = False
        #: Raised each time the answer of what was sent is given up; the
        #: thread reads it.
        self._lapses = _Lapses()
        #: The ROM was replaced: the next load starts a new emulator.
        self._fresh = False
        #: How many holds are on: while any is, nothing new is sent.
        self._holds = 0
        #: The prepare that waits for the holds to end, and whether it
        #: checks.
        self._prepared: tuple[Project, bool] | None = None
        #: The current level, served first.
        self._preferred: int | None = None
        #: The catalog ask that waits in the hover's slot, the one that waits
        #: in the background slot, and the one that runs.
        self._catalog: CatalogAsk | None = None
        self._catalog_background: CatalogAsk | None = None
        self._cataloguing: _Lane[CatalogAsk] = _Lane()
        #: A level to the count ask that waits for it, and the one that runs.
        self._counts: dict[int, CountAsk] = {}
        self._counting: _Lane[CountAsk] = _Lane()
        #: The project and numbers whose intro check waits, and those of the
        #: one that runs.
        self._intro: tuple[Project, tuple[int, ...]] | None = None
        self._introing: _Lane[tuple[Project, tuple[int, ...]]] = _Lane()
        #: The patch set of the last picture landed, which the player
        #: reported is to be drawn under.
        self._set: PatchItems = ()
        #: The player the worker last drew, and the set he is drawn under.
        self._drawn_player: tuple[SpriteArt, PatchItems] | None = None
        #: The player last reported.
        self._player: SpriteArt | None = None
        #: The project and set the player waits to be drawn under, and those
        #: of the part that runs.
        self._player_wanted: tuple[Project, Mapping[int, bytes]] | None = None
        self._playering: _Lane[tuple[Project, Mapping[int, bytes]]] = _Lane()
        #: Every side queue's lane.
        self._lanes = (
            self._cataloguing,
            self._counting,
            self._playering,
            self._introing,
        )
        #: The ROM and the levels with a tab, as :meth:`keep` was last told.
        self._kept: tuple[Path, frozenset[int]] | None = None
        #: The addresses reported by :attr:`broke`.
        self._shown = Shown()

    @property
    def busy(self) -> bool:
        return self._running is not None

    @property
    def drawing_player(self) -> bool:
        """A part of drawing the player runs, its answer wanted, or waits."""
        running = self._playering.live is not None
        return running or self._player_wanted is not None

    @property
    def awaited(self) -> frozenset[int]:
        """The levels a picture will be reported for."""
        asked = list(self._waiting.values())
        if self._running is not None and not self._abandoned:
            asked.append(self._running)
        return frozenset(
            request.level
            for request in asked
            if not request.preview and not request.art
        )

    def drawing(self, level: int) -> bool:
        """Whether a part of ``level``'s art runs, its answer still wanted."""
        running = self._running
        return (
            running is not None
            and running.art
            and running.level == level
            and not self._abandoned
        )

    def request(self, request: Request) -> None:
        """Load a level; the answer is one of the three signals, unless a
        later request for the level, :meth:`forget` or :meth:`retire`
        overtakes it."""
        if not request.art:
            # The art a level waits for is of the level before this.
            self._waiting.pop((request.level, False, True), None)
        if not request.preview and not request.art:
            self._waiting.pop((request.level, True, False), None)
            if self._previewing(request):
                self._waiting.pop(request.slot, None)
                self._running = request
                return
        if self._ready:
            self._send(request)
        else:
            self._waiting[request.slot] = request

    def ask_catalog(self, ask: CatalogAsk) -> None:
        """Draw one object or sprite alone; the answer is
        :attr:`catalogued` or :attr:`catalog_failed`, unless a newer ask
        takes its place while it waits or it is dropped. A background ask
        always waits, for the answers of the moment to be handled."""
        if ask.background:
            replaced, self._catalog_background = self._catalog_background, ask
            if self._ready:
                self._serve_idle_later()
        else:
            if _twins(self._cataloguing.live, ask):
                # Its answer is on its way.
                return
            if _twins(self._catalog_background, ask):
                self._catalog_background = None
            if self._ready:
                self._send_catalog(ask)
                return
            replaced, self._catalog = self._catalog, ask
        if replaced is not None:
            self.catalog_dropped.emit()

    @property
    def catalog_asks(self) -> tuple[CatalogAsk, ...]:
        """The catalog asks an answer is still to be reported for: the one
        running, unless dropped, and the one waiting in each slot."""
        asks = (self._cataloguing.live, self._catalog, self._catalog_background)
        return tuple(ask for ask in asks if ask is not None)

    def ask_count(self, ask: CountAsk) -> None:
        """Load ``ask``'s level and measure it; the answer is :attr:`counted`
        or :attr:`count_failed`, unless a newer ask for the level takes its
        place while it waits or it is dropped."""
        if self._ready:
            self._send_count(ask)
            return
        replaced = self._counts.get(ask.level)
        self._counts[ask.level] = ask
        if replaced is not None:
            self.count_dropped.emit(replaced)

    @property
    def count_asks(self) -> tuple[CountAsk, ...]:
        """The count asks an answer is still to be reported for: the one
        running, unless dropped, and those waiting."""
        running = self._counting.live
        held = () if running is None else (running,)
        return (*held, *self._counts.values())

    def forget_counts(self) -> None:
        """Drop every count ask that waits, and the running one's answer."""
        dropped = self.count_asks
        self._counts.clear()
        self._counting.abandon()
        for ask in dropped:
            self.count_dropped.emit(ask)

    def check_intro(self, project: Project, numbers: tuple[int, ...]) -> None:
        """Check the level intro on ``numbers``, in place of any check asked
        before; the answer is :attr:`intro_checked`."""
        self.forget_intro()
        self._intro = (project, numbers)
        if self._ready:
            self._send_intro()

    def forget_intro(self) -> None:
        """Drop the intro check that waits and the running one's answer."""
        self._intro = None
        self._introing.abandon()

    @property
    def _idle(self) -> bool:
        """Nothing runs on the thread."""
        return self._running is None and all(
            lane.running is None for lane in self._lanes
        )

    @property
    def _ready(self) -> bool:
        """Something asked now is sent now: nothing runs, and no hold is
        on."""
        return self._idle and not self._holds

    @property
    def held(self) -> bool:
        """A hold is on: nothing new is sent."""
        return self._holds > 0

    def hold(self) -> None:
        """Send nothing new to the thread until as many :meth:`release`
        calls: everything asked waits in its slot, as it would behind a
        running load, newest first per slot. What runs finishes. A build
        holds the loader, so nothing is asked of a ROM it is replacing."""
        self._holds += 1

    def release(self) -> None:
        """End a :meth:`hold`; the last one sends what waits."""
        if not self._holds:
            raise RuntimeError("the level loader was released with no hold on")
        self._holds -= 1
        if self._holds:
            return
        prepared, self._prepared = self._prepared, None
        if prepared is not None:
            self.prepare(*prepared)
        if self._idle:
            self._serve_next()

    def drop_checks(self) -> None:
        """A build failed: drop every load that would ask whether the ROM
        is current, and so only ask for the build again; the running one's
        answer too, and the prepare that waits."""
        for slot in [slot for slot, request in self._waiting.items() if request.check]:
            del self._waiting[slot]
        self._prepared = None
        running = self._running
        if running is None or running.check:
            # A prepare on its way is given up with it.
            self._lapse()

    def keep(self, project: Project, levels: Iterable[int]) -> None:
        """``levels`` of ``project`` have a tab: the emulator keeps
        warm-state files for them alone, in the folder beside ``project``'s
        ROM. Not a load: sent immediately, before anything asked after it, and
        never held back nor forgotten; it starts no emulator. A set for
        another project's ROM reaches no emulator of this one's."""
        self._kept = (project.rom, frozenset(levels))
        if self._thread is not None:
            self._keep.emit(*self._kept)

    def prefer(self, level: int | None) -> None:
        """``level`` is current: what waits for it is served before what
        waits for other levels, among pictures and previews and among
        art."""
        self._preferred = level

    def _lapse(self) -> None:
        """Give up the answer of what was sent: the running load's, which
        the thread does not go on with past its check, and a prepare's."""
        self._abandoned = self._running is not None
        self._lapses.count += 1

    def _previewing(self, request: Request) -> bool:
        """Whether the running load is a preview that draws just what
        ``request`` asks for."""
        running = self._running
        return (
            running is not None
            and running.preview
            and not self._abandoned
            and not request.check
            and running.project is request.project
            and (
                running.level,
                running.seed,
                running.stream,
                running.patches,
                running.changers,
            )
            == (
                request.level,
                request.seed,
                request.stream,
                request.patches,
                request.changers,
            )
        )

    def prepare(self, project: Project, check: bool = True) -> None:
        """Start the emulator for ``project`` ahead of its first load; with
        ``check``, only if its ROM is current, else answer :attr:`unbuilt`.
        A load asked for meanwhile waits behind it. Does nothing while a
        wanted load runs, which starts it itself. While held, it waits in a
        slot of one, the newest kept."""
        if self._holds:
            self._prepared = (project, check)
            return
        if self._running is not None and not self._abandoned:
            return
        if self._thread is None:
            self._start()
        self._prepare.emit(project, check, self._fresh, self._lapses.count)
        self._fresh = False

    def forget(self, level: int) -> None:
        """Report nothing more for ``level``: its waiting request is dropped,
        and so is the running load's answer if it is that level's."""
        for slot in [slot for slot in self._waiting if slot[0] == level]:
            del self._waiting[slot]
        if self._running is not None and self._running.level == level:
            self._lapse()

    def drop_background_catalog(self) -> None:
        """Drop the catalog ask that waits in the background slot; one that
        runs is answered."""
        if self._catalog_background is not None:
            self._catalog_background = None
            self.catalog_dropped.emit()

    def _forget_catalog(self) -> None:
        """Drop the waiting catalog ask, and the running one's answer."""
        dropped = self.catalog_asks
        self._catalog = None
        self._catalog_background = None
        self._cataloguing.abandon()
        if dropped:
            self.catalog_dropped.emit()

    def forget_art(self, level: int) -> None:
        """Drop the part of ``level``'s art that waits: nothing in it is
        needed any more."""
        self._waiting.pop((level, False, True), None)

    def rom_replaced(self) -> None:
        """A build wrote a new ROM: the emulator running the old one is
        closed before the next load; the running load's answer, a catalog
        ask and the counts of the old one are dropped, and the player is
        drawn again from the new ROM."""
        self._fresh = True
        self._lapse()
        self._forget_catalog()
        self.forget_counts()
        self._forget_player()
        self._shown.clear()

    def _forget_player(self) -> None:
        """Drop the player part that waits and the running one's answer."""
        self._player_wanted = None
        self._playering.abandon()
        self._drawn_player = None

    def retire(self) -> None:
        """Forget every request and close the emulator once the running load
        returns: the project it serves is no longer the open one. A hold
        stays on."""
        self._waiting.clear()
        self._prepared = None
        self._lapse()
        self._forget_catalog()
        self.forget_counts()
        self._forget_player()
        self.forget_intro()
        self._set = ()
        self._shown.clear()
        if self._thread is not None:
            self._retire.emit()

    def close(self) -> None:
        """End the thread and the emulator, waiting for both: neither
        outlives this. A load in flight is waited for."""
        self.retire()
        if self._thread is None:
            return
        self._thread.quit()
        self._thread.wait()
        # The thread is over, so this is the only caller left. Not left to
        # the queued retire: a loop told to quit may not run it.
        self._worker.retire()
        self._thread = None
        self._worker = None
        self._running = None
        self._abandoned = False
        for lane in self._lanes:
            lane.reset()

    def _start(self) -> None:
        self._worker = _Worker(self._make_supervisor, self._lapses)
        self._thread = QThread(self)
        self._worker.moveToThread(self._thread)
        self._ask.connect(self._worker.load)
        self._ask_catalog.connect(self._worker.catalog)
        self._ask_count.connect(self._worker.count)
        self._prepare.connect(self._worker.prepare)
        self._retire.connect(self._worker.retire)
        self._keep.connect(self._worker.keep)
        self._worker.loaded.connect(self._loaded)
        self._worker.drawn.connect(self._drawn)
        self._worker.stale.connect(self._stale)
        self._worker.lapsed.connect(self._lapsed)
        self._worker.unbuilt.connect(self.unbuilt)
        self._ask_player.connect(self._worker.draw_player)
        self._ask_intro.connect(self._worker.check_intro)
        self._worker.intro_checked.connect(self._intro_checked)
        self._worker.intro_failed.connect(self._intro_failed)
        self._worker.player.connect(self._player_drawn)
        self._worker.player_part.connect(self._player_part)
        self._worker.player_failed.connect(self._player_failed)
        self._worker.failed.connect(self._failed)
        self._worker.catalogued.connect(self._catalogued)
        self._worker.catalog_failed.connect(self._catalog_failed)
        self._worker.counted.connect(self._counted)
        self._worker.count_failed.connect(self._count_failed)
        self._worker.broke.connect(self._broke)
        self._thread.start()
        if self._kept is not None:
            # Before anything this start is made for.
            self._keep.emit(*self._kept)

    def _send(self, request: Request) -> None:
        if self._thread is None:
            self._start()
        self._running = request
        self._abandoned = False
        self._ask.emit(request, self._fresh, self._lapses.count)
        self._fresh = False

    def _send_side[T](
        self, lane: _Lane[T], ask: T, signal: SignalInstance, *args: object
    ) -> None:
        """Send ``ask`` on a side queue's ``lane``: ``signal`` carries
        ``args`` and whether the ROM was replaced."""
        if self._thread is None:
            self._start()
        lane.start(ask)
        signal.emit(*args, self._fresh)
        self._fresh = False

    def _send_catalog(self, ask: CatalogAsk) -> None:
        self._send_side(self._cataloguing, ask, self._ask_catalog, ask)

    def _send_count(self, ask: CountAsk) -> None:
        self._send_side(self._counting, ask, self._ask_count, ask)

    def _send_player(self) -> None:
        wanted, self._player_wanted = self._player_wanted, None
        self._send_side(self._playering, wanted, self._ask_player, *wanted)

    def _send_intro(self) -> None:
        asked, self._intro = self._intro, None
        self._send_side(self._introing, asked, self._ask_intro, *asked)

    def _serve_next(self) -> None:
        """Send what waits of the first kind that waits: a picture or a
        preview, then a hover's catalog ask, then a count, then an
        intro check, then art, then a part of the player, then a background
        catalog ask; within a kind,
        the current level first, then what waits longest. The last two are
        sent once the answers of the moment are handled. Nothing while
        held."""
        if self._holds:
            return
        slot = self._first(art=False)
        if slot is not None:
            self._send(self._waiting.pop(slot))
        elif self._catalog is not None:
            ask, self._catalog = self._catalog, None
            self._send_catalog(ask)
        elif self._counts:
            self._send_count(self._counts.pop(next(iter(self._counts))))
        elif self._intro is not None:
            self._send_intro()
        elif self._waiting:
            self._send(self._waiting.pop(self._first(art=True)))
        elif self._player_wanted is not None or self._catalog_background is not None:
            self._serve_idle_later()

    def _first(self, art: bool) -> tuple[int, bool, bool] | None:
        """The slot of art, or of a picture or preview, served next."""
        slots = [slot for slot in self._waiting if slot[2] == art]
        preferred = (slot for slot in slots if slot[0] == self._preferred)
        return next(preferred, slots[0] if slots else None)

    def _landed(self, request: Request) -> None:
        """A picture landed under its request's set: the player is drawn
        under that set, unless he is already."""
        self._set = patch_items(request.patches)
        drawn = self._drawn_player
        if drawn is None:
            # The child has not drawn him yet: there is no player to show.
            return
        if drawn[1] == self._set:
            self._player_wanted = None
            self._report_player()
            return
        self._player_wanted = (request.project, request.patches)
        self._serve_idle_later()

    def _serve_idle_later(self) -> None:
        """Send the part of the player that waits, else the background
        catalog ask, once the answers of the moment are handled, if nothing
        was asked by them: the next part of a level's art is asked in its
        answer's handler."""
        QTimer.singleShot(0, self, self._serve_idle)

    def _serve_idle(self) -> None:
        if not self._ready:
            return
        if self._player_wanted is not None:
            self._send_player()
        elif self._catalog_background is not None:
            ask, self._catalog_background = self._catalog_background, None
            self._send_catalog(ask)

    def _broke(self, report: CrashReport) -> None:
        (self.broke if self._shown.first(report) else self.broke_again).emit(report)

    def _player_drawn(self, art: SpriteArt, patches: PatchItems) -> None:
        self._drawn_player = (art, patches)
        self._report_player()

    def _report_player(self) -> None:
        """Report the player drawn under the set of the last picture landed,
        when he is not the one reported last."""
        drawn = self._drawn_player
        if drawn is not None and drawn[1] == self._set and drawn[0] != self._player:
            self._player = drawn[0]
            self.player.emit(drawn[0])

    def _player_part(self, done: bool) -> None:
        # None, too, for an answer already on its way when close() ended the
        # thread.
        running = self._playering.finish()
        if (
            running is not None
            and not done
            and self._player_wanted is None
            and patch_items(running[1]) == self._set
        ):
            # Not drawn yet, and his set is still the one landed last.
            self._player_wanted = running
        if self._idle:
            self._serve_next()

    def _player_failed(self, error: Exception) -> None:
        wanted = self._playering.finish() is not None
        if self._idle:
            self._serve_next()
        if wanted:
            self.player_failed.emit(failure_text(error, EmulatorError))

    def _answered(self) -> Request | None:
        """The running load is over: the request that waited longest is
        sent. The request its answer is for, which is not the one the worker
        was sent when a redraw took a preview's load; ``None`` if the answer
        is not wanted."""
        running = self._running
        if running is None:
            # An answer already on its way when close() ended the thread.
            return None
        # Art is kept whatever waits behind it: a part is never asked twice.
        wanted = not self._abandoned and (
            running.art or running.slot not in self._waiting
        )
        self._running = None
        self._abandoned = False
        self._serve_next()
        return running if wanted else None

    def _side_answered[T](self, lane: _Lane[T]) -> T | None:
        """The ask running on a side queue's ``lane`` is over: what waits is
        sent. The ask, or ``None`` if its answer is not wanted."""
        if lane.running is None:
            # An answer already on its way when close() ended the thread.
            return None
        ask = lane.finish()
        self._serve_next()
        return ask

    def _catalogued(self, _sent: CatalogAsk, picture: object) -> None:
        ask = self._side_answered(self._cataloguing)
        if ask is not None:
            self.catalogued.emit(ask, picture)

    def _catalog_failed(self, _sent: CatalogAsk, error: Exception) -> None:
        ask = self._side_answered(self._cataloguing)
        if ask is not None:
            self.catalog_failed.emit(ask, failure_text(error, EmulatorError))

    def _counted(self, _sent: CountAsk, result: object) -> None:
        ask = self._side_answered(self._counting)
        if ask is not None:
            self.counted.emit(ask, result)

    def _count_failed(self, _sent: CountAsk, error: Exception) -> None:
        ask = self._side_answered(self._counting)
        if ask is not None:
            self.count_failed.emit(ask, failure_text(error, EmulatorError))

    def _intro_checked(self, found: Missed | None) -> None:
        asked = self._side_answered(self._introing)
        if asked is not None:
            self.intro_checked.emit(asked[1], found)

    def _intro_failed(self, error: Exception) -> None:
        self._side_answered(self._introing)
        log_unreported(_log, error, "the level intro was not checked")

    def _loaded(self, _sent: Request, snapshot: object, picture: object) -> None:
        request = self._answered()
        if request is not None:
            self.loaded.emit(request, snapshot, picture)
            self._landed(request)

    def _drawn(self, _sent: Request, art: tuple) -> None:
        request = self._answered()
        if request is not None:
            self.drawn.emit(request, art)

    def _stale(self, _sent: Request) -> None:
        request = self._answered()
        if request is not None:
            self.stale.emit(request)

    def _lapsed(self, _sent: Request) -> None:
        if self._answered() is not None:
            raise RuntimeError("a load given up on its way was still wanted")

    def _failed(self, _sent: Request, error: Exception) -> None:
        request = self._answered()
        if request is not None:
            if isinstance(error, UndrawnError) and not request.art:
                self.undrawn.emit(request, error.tables, error.mode, str(error))
                return
            # A bug is worded too, rather than lost on the thread.
            signal = self.art_failed if request.art else self.failed
            signal.emit(request, failure_text(error, EmulatorError))
