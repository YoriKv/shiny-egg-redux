"""The ROM import run over every kind: open the image, plan, apply, and
verify the project's next build against the image.

**Opening** (:func:`open_rom`) reads the image (:func:`yi_tools.foreign.
read_image`) and refuses one whose level loader is not the stock
cartridge's (:func:`yi_tools.foreign.check_base`), and one that holds MSU-1
data without its own data file beside it (:func:`check_data_file`).

**Planning** (:func:`plan_import`) reads every kind out of the image and out
of the stock cartridge (:func:`read_import`, the expensive part) and asks
each for its plan, in registry order, against the project as the kinds before
it leave it: each plan without a problem that the person left on is applied
to a scratch workspace, never saved, over a project that has the features it
asks for. A kind that cannot locate its data is a failure named in the plan,
and the others proceed. When the person turns kinds off, :meth:`Planner.plan`
plans again from the same readings.

**The features the image was built with** are identified first
(:mod:`shiny_egg.rom_import.identify`) and said in the plan
(:attr:`ImportPlan.identified`); identifying switches nothing on.

**What no kind imports** (:class:`Unclaimed`) is the image's differences
from the stock cartridge less every kind's claims, its homes (its stock
reading's claims and :attr:`Reading.homes`, where the build writes it), the
code of the features the image holds, and the internal header's checksum: a
hack's code changes, and whatever data no kind reads. It is listed, by the
label at or below each run inside the stock image's size (a partly held
feature's code by the feature) and by range beyond it, and never imported.

**Applying** (:func:`apply_import`) switches on the features the kinds need
and stages each kind whose plan has no problem and that the person left on
(:attr:`ImportPlan.off`). Each replaces the project's content of its kind.

**Verifying** (:func:`verify`) reads each kind applied out of the project's
built cartridge, through the stock build's labels as any image is read, and
has the kind compare it with what its plan made the project hold.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from shiny_egg import features as project_features
from shiny_egg import ring_population
from shiny_egg.project import Project
from shiny_egg.rom_import import identify
from shiny_egg.rom_import.identify import Identity
from shiny_egg.rom_import.kind import Item, Kind, KindPlan, Reading
from shiny_egg.rom_import.registry import KINDS
from shiny_egg.stages import read_stage_map
from shiny_egg.stock_build import Stock
from shiny_egg.wording import plural
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.cartridge_ram import STOCK_RAM, ram_name
from yi_tools.features import ADVANCED_LEVEL_SETTINGS, MSU1, checked, feature
from yi_tools.foreign import (
    CannotLocate,
    ForeignError,
    Holding,
    Range,
    Rom,
    check_base,
    differences,
    read_image,
    subtract,
)
from yi_tools.msu import STAMP, STAMP_BYTES, msu_path
from yi_tools.patch_formats import Span
from yi_tools.patch_import import Anchors
from yi_tools.progress import Progress
from yi_tools.rom_map import FreeSpan, free_spans, image_span

#: The internal header's checksum complement and checksum, which every build
#: writes.
CHECKSUM: Range = image_span(0x00FFDC, 0x00FFE0)


def labels(stock: Stock) -> dict[str, int]:
    """The stock build's main-pass labels by name, the first of a name
    kept, then the SuperFX pass's the main pass lacks: the files in the
    SuperFX's banks are labelled there, at the same ROM addresses."""
    found: dict[str, int] = {}
    for name, address in (*stock.symbols.labels, *stock.superfx.labels):
        found.setdefault(name, address)
    return found


def open_rom(path: Path, stock: Stock) -> Rom:
    """The image at ``path`` read through the stock build's labels, refused
    by name (:class:`yi_tools.foreign.ForeignError`) when it is not a hack of
    the stock cartridge, or holds MSU-1 data without its own data file beside
    it (:func:`check_data_file`), which it reads once as :attr:`Rom.data`
    for the kinds."""
    rom = Rom(read_image(path), stock.image, labels(stock))
    check_base(rom, path.name)
    rom.data = check_data_file(rom, path)
    return rom


def check_data_file(rom: Rom, path: Path) -> bytes | None:
    """The MSU-1 data file beside ``rom``, the image at ``path``, where it
    holds MSU-1 data, read whole; ``None`` for an image that holds the
    feature partly, or not, which is not asked. Refused by name when the file
    (:func:`yi_tools.msu.msu_path`) is missing or does not start with the
    stamp the image holds: the image's data is in that file."""
    found = identify.identity(rom, MSU1)
    if found.state is not Holding.HELD:
        return None
    data = msu_path(path)
    said = f"{path.name} holds {MSU1.name}, and {data.name}"
    try:
        held = data.read_bytes()
    except FileNotFoundError:
        raise ForeignError(f"{said} is not beside it") from None
    except OSError as error:
        raise ForeignError(f"{said} cannot be read: {error.strerror}") from None
    if held[:STAMP_BYTES] != rom.read(found.place(STAMP), STAMP_BYTES):
        raise ForeignError(f"{said} was made for another ROM")
    return held


def built_rom(path: Path, stock: Stock) -> Rom:
    """A cartridge this editor built, read as a foreign one is: through the
    stock build's labels, not its own, with its data file
    (:func:`check_data_file`)."""
    rom = Rom(path.read_bytes(), stock.image, labels(stock))
    rom.data = check_data_file(rom, path)
    return rom


@dataclass(frozen=True)
class KindResult:
    """One kind's part of an import."""

    kind: Kind
    #: Its plan; ``None`` when its data could not be located.
    plan: KindPlan | None
    #: The image's reading, which :func:`verify` compares a build with.
    theirs: Reading | None
    #: Why its data could not be located.
    failure: str = ""
    #: The stock cartridge's reading, which :func:`verify` compares what
    #: the plan skipped with.
    home: Reading | None = None


@dataclass(frozen=True)
class Unclaimed:
    """The bytes the image changes that no kind claims: not imported."""

    #: Inside the stock image's size.
    spans: tuple[Span, ...] = ()
    #: The same, by the nearest label at or below each run.
    places: tuple[Item, ...] = ()
    #: Beyond it, the runs of bytes other than fill.
    beyond: tuple[Range, ...] = ()

    @property
    def size(self) -> int:
        return sum(len(span.data) for span in self.spans)


@dataclass(frozen=True)
class ImportPlan:
    """What importing an image would do, before anything is written."""

    #: The image's file name.
    name: str
    kinds: tuple[KindResult, ...]
    unclaimed: Unclaimed = field(default_factory=Unclaimed)
    #: The kinds, by id, the person chose not to import.
    off: frozenset[str] = frozenset()
    #: The features the image holds, whole or in part.
    identified: tuple[Identity, ...] = ()

    @property
    def features(self) -> tuple[str, ...]:
        """The features the applied kinds need switched on, by id."""
        wanted = [
            one
            for result in self.applied
            for one in result.plan.features  # type: ignore[union-attr]
        ]
        return tuple(dict.fromkeys(wanted))

    @property
    def cartridge_ram(self) -> int:
        """The least cartridge RAM the applied kinds need, in KB."""
        return max(
            (result.plan.cartridge_ram for result in self.applied),  # type: ignore[union-attr]
            default=STOCK_RAM,
        )

    @property
    def applied(self) -> tuple[KindResult, ...]:
        """The kinds :func:`apply_import` stages: located, planned with no
        problem, and not turned off."""
        return tuple(
            result
            for result in self.kinds
            if result.plan is not None
            and not result.plan.problems
            and result.kind.id not in self.off
        )

    @property
    def empty(self) -> bool:
        """Nothing to import and nothing to say."""
        return (
            all(result.plan is not None and result.plan.empty for result in self.kinds)
            and not self.unclaimed.spans
            and not self.unclaimed.beyond
        )


@dataclass(frozen=True)
class KindRead:
    """One kind read out of the image and out of the stock cartridge."""

    kind: Kind
    #: The image's reading; ``None`` when its data could not be located.
    theirs: Reading | None
    #: The stock cartridge's reading.
    home: Reading
    #: Why its data could not be located.
    failure: str = ""


@dataclass(frozen=True)
class Planner:
    """An image read for import into the project as ``view`` reads it: what
    planning, again for each choice of kinds, starts from."""

    rom: Rom
    stock: Stock
    view: WorkspaceView
    #: The image's file name.
    name: str
    kinds: tuple[KindRead, ...]
    #: What no kind claims, whether or not it is applied.
    unclaimed: Unclaimed
    #: The features the image holds, whole or in part.
    identified: tuple[Identity, ...] = ()
    #: Each kind's plan by its id and the ids of the kinds applied before
    #: it, which are all it depends on; the project as each run of applied
    #: kinds leaves it. Planning again reuses them.
    _plans: dict[tuple[str, tuple[str, ...]], KindPlan] = field(
        default_factory=dict, compare=False, repr=False
    )
    _views: dict[tuple[str, ...], WorkspaceView] = field(
        default_factory=dict, compare=False, repr=False
    )

    def plan(self, off: frozenset[str] = frozenset()) -> ImportPlan:
        """The plan with the kinds by id in ``off`` turned off: each kind
        plans against the project as the kinds before it that are applied
        leave it, so one turned off takes nothing from those after it. A
        kind turned off is still planned, where it stands, but not
        applied. Not to be called from two threads at once."""
        view = self.view
        applied: tuple[str, ...] = ()
        results: list[KindResult] = []
        for read in self.kinds:
            kind = read.kind
            if read.theirs is None:
                results.append(KindResult(kind, None, None, read.failure, read.home))
                continue
            key = (kind.id, applied)
            if key not in self._plans:
                self._plans[key] = kind.plan(read.theirs, read.home, view)
            plan = self._plans[key]
            results.append(KindResult(kind, plan, read.theirs, home=read.home))
            if plan.problems or kind.id in off:
                continue
            applied = (*applied, kind.id)
            if applied not in self._views:
                self._views[applied] = planned(view, kind, plan)
            view = self._views[applied]
        return ImportPlan(
            self.name, tuple(results), self.unclaimed, off, self.identified
        )


def read_import(
    rom: Rom,
    stock: Stock,
    view: WorkspaceView,
    name: str,
    kinds: Iterable[Kind] = KINDS,
    on_progress: Callable[[str], None] | None = None,
) -> Planner:
    """``rom``, the file ``name``, read by every kind for importing into the
    project as ``view`` reads it; ``stock`` is the stock cartridge and its
    symbols. ``on_progress`` hears each kind's title as it is read, with the
    share of the kinds behind (:class:`yi_tools.progress.Progress`)."""
    kinds = tuple(kinds)
    stock_rom = Rom.stock(stock.image, rom.labels)
    reads: list[KindRead] = []
    if on_progress:
        on_progress(Progress(f"Finding the Shiny Egg features {name} uses", 0.0))
    found = tuple(
        one for one in identify.identities(rom) if one.state is not Holding.NONE
    )
    claims: list[Range] = [CHECKSUM, *identify.claims(rom)]
    for at, kind in enumerate(kinds):
        if on_progress:
            line = f"Reading {name}: {kind.title}"
            on_progress(Progress(line, at / len(kinds)))
        home = kind.read(stock_rom)
        try:
            theirs = kind.read(rom)
        except CannotLocate as error:
            reads.append(KindRead(kind, None, home, f"cannot locate: {error}"))
            continue
        claims += [*theirs.claims, *theirs.homes, *home.claims, *home.homes]
        reads.append(KindRead(kind, theirs, home))
    partly = [
        (span, one.name)
        for one in found
        if one.state is Holding.PARTLY
        for span in one.ranges
    ]
    return Planner(
        rom,
        stock,
        view,
        name,
        tuple(reads),
        unclaimed(rom, stock, claims, partly),
        found,
    )


def plan_import(
    rom: Rom,
    stock: Stock,
    view: WorkspaceView,
    name: str,
    kinds: Iterable[Kind] = KINDS,
    on_progress: Callable[[str], None] | None = None,
) -> ImportPlan:
    """What importing ``rom`` with every kind on would do
    (:func:`read_import`, then :meth:`Planner.plan`)."""
    return read_import(rom, stock, view, name, kinds, on_progress).plan()


@dataclass(frozen=True)
class _Planned(Project):
    """A project with the features the kinds planned so far ask for on, as
    they read it: nothing writes it."""

    planned: tuple[str, ...] = ()

    @property
    def feature_state(self) -> tuple[str, ...]:
        return checked((*super().feature_state, *self.planned))


def planned(view: WorkspaceView, kind: Kind, plan: KindPlan) -> WorkspaceView:
    """``view`` with ``plan`` applied: its features on and its files staged,
    in a scratch workspace no one saves or listens to."""
    project = view.project
    if plan.features:
        base = project.planned if isinstance(project, _Planned) else ()
        project = _Planned(
            project.root,
            project.source,
            project.assets,
            planned=(*base, *plan.features),
        )
    scratch = Workspace(project)
    for path, data in view.changes.items():
        scratch.stage(path, data)
    kind.apply(plan, scratch)
    return scratch.view()


def unclaimed(
    rom: Rom,
    stock: Stock,
    claims: Iterable[Range],
    named: Iterable[tuple[Range, str]] = (),
) -> Unclaimed:
    """What ``rom`` changes outside ``claims``, by place: a run starting in
    one of ``named``'s ranges by its name there."""
    found = differences(stock.image, rom.image)
    claims = list(claims)
    spans = tuple(subtract(found.inside, claims))
    beyond = tuple((span.offset, span.end) for span in subtract(found.beyond, claims))
    if not spans:
        return Unclaimed(beyond=beyond)
    anchors = Anchors(stock.symbols, stock.superfx)
    free = free_spans(stock.symbols)
    return Unclaimed(spans, _places(spans, anchors, free, tuple(named)), beyond)


def _places(
    spans: Iterable[Span],
    anchors: Anchors,
    free: Iterable[FreeSpan],
    named: tuple[tuple[Range, str], ...] = (),
) -> tuple[Item, ...]:
    """``spans`` by the label at or below each, with their bytes; one that
    starts in ``free``, the stock cartridge's free bytes, says so: the
    label is then only what the free bytes follow. One that starts in a
    range of ``named`` is named by it."""
    free = tuple(free)
    by_label: dict[str, list[int]] = {}
    for span in spans:
        found = anchors.anchor(span.offset)
        where = found[0] if found else f"image offset ${span.offset:X}"
        if any(one.start <= span.offset < one.end for one in free):
            where = f"the free bytes after {where}"
        for (start, end), name in named:
            if start <= span.offset < end:
                where = name
                break
        held = by_label.setdefault(where, [0, 0])
        held[0] += 1
        held[1] += len(span.data)
    return tuple(
        Item(where, f"{size:,} {plural(size, 'byte')} in {runs} {plural(runs, 'run')}")
        for where, (runs, size) in by_label.items()
    )


def apply_import(
    plan: ImportPlan,
    workspace: Workspace,
    on_progress: Callable[[str], None] | None = None,
) -> None:
    """Switch on the features ``plan`` needs, raise the cartridge RAM to what
    it needs, and stage every kind it applies into ``workspace``. The
    features and the size are written to the project as they are switched;
    the staged files wait for Save. ``on_progress`` hears each step."""
    project = workspace.project
    for feature_id in plan.features:
        if feature_id not in project.feature_state:
            if on_progress:
                on_progress(f"Switching on {feature(feature_id).name}")
            project_features.enable(project, feature_id, workspace.view().changes)
    if plan.cartridge_ram > project.cartridge_ram:
        if on_progress:
            on_progress(f"Setting the cartridge RAM to {ram_name(plan.cartridge_ram)}")
        project.set_cartridge_ram(plan.cartridge_ram)
    for result in plan.applied:
        if on_progress:
            on_progress(f"Writing into the project: {result.kind.title}")
        result.kind.apply(result.plan, workspace)  # type: ignore[arg-type]
    if ADVANCED_LEVEL_SETTINGS.id in project.feature_state and ring_population.owed(
        workspace
    ):
        # The image's code reads no checkpoints: its rings restart as the
        # stock game's do, its midway records and levels now the project's.
        if on_progress:
            on_progress("Giving the middle rings their checkpoints")
        ring_population.populate(workspace, read_stage_map(project, {}))
    workspace.inputs_changed()


@dataclass(frozen=True)
class Verified:
    """One kind of a build, compared with the imported image."""

    kind: Kind
    #: What differs, a line each; none when the build reads the same.
    differences: tuple[str, ...] = ()
    #: Why the build could not be read.
    failure: str = ""
    #: What the plan did not import, which is not compared.
    skipped: tuple[Item, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.differences and not self.failure


def verify(plan: ImportPlan, built: Rom) -> tuple[Verified, ...]:
    """Each kind ``plan`` applies, read again out of ``built``, the
    project's cartridge built after the import, and compared with what its
    plan made the project hold: the image's reading, the stock cartridge's
    where the plan skipped (:meth:`Kind.compare`). A kind not applied was
    not imported and is not compared."""
    found = []
    for result in plan.applied:
        skipped = result.plan.skipped  # type: ignore[union-attr]
        try:
            reading = result.kind.read(built)
        except CannotLocate as error:
            found.append(
                Verified(
                    result.kind, failure=f"cannot locate: {error}", skipped=skipped
                )
            )
            continue
        found.append(
            Verified(
                result.kind,
                result.kind.compare(
                    result.theirs.content,  # type: ignore[union-attr]
                    result.home.content,  # type: ignore[union-attr]
                    reading.content,
                    result.plan,  # type: ignore[arg-type]
                ),
                skipped=skipped,
            )
        )
    return tuple(found)
