"""A project's features: the switch, and what holds it where it is.

:mod:`yi_tools.features` declares what a feature is. This module is what
switching one asks of a *project*: the reasons it will not move
(:class:`Limit`), the work moving it does to the project's files
(:class:`FeatureLifecycle`), and the rows a dialog draws (:func:`rows`).

**A switch is a claim about the next build.** ``Project.feature_state`` is what
was asked for; :func:`shiny_egg.build.built_features` is what the cartridge on
disk has. The two differ for as long as a build is owed.

**A limit is computed, not discovered by a failed click.** A row carries its
limits when it is drawn, so one that cannot move says why; :func:`enable` and
:func:`disable` ask the same question again and raise :class:`FeatureBlocked`.
A lifecycle whose way off is measured over the merged tree says so
(:meth:`FeatureLifecycle.measures`): its row can be drawn first without the
measuring, as not movable until it is measured, and the measuring run off the
UI thread.

**The cartridge RAM is a size, not a feature** (:func:`ram_choices`). A
feature that needs more than the size chosen raises it while it is on.

**The migration runs before the switch is recorded**, so a project whose
migration failed part-way still has the state its files describe.

**What is pending counts.** :func:`rows`, :func:`enable` and :func:`disable`
take the workspace's pending files, for a lifecycle whose way off depends on
what the person has typed and not yet saved, or whose migration rewrites a
file from it: the file is written to disk as Save would leave it, and the
pending change to it is then the workspace's to drop.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from types import MappingProxyType

from shiny_egg import (
    added_levels,
    autoscroll,
    custom_sprites,
    custom_tiles,
    layer1_changers,
    project_audio,
    project_tracks,
    ring_population,
    sprite_graphics_changers,
    title_tiles,
    yoshi_modes,
)
from shiny_egg import title_island as island
from shiny_egg.build import BuildError, built_features, hold_tree
from shiny_egg.graphics_catalog import (
    ADDED_RECORDS,
    GRAPHICS_KINDS,
    MODE7_FOLDER,
    PICTURE_SUFFIX,
    added_records,
    left_out,
    overlay_paths,
)
from shiny_egg.graphics_catalog import FOLDER as GRAPHICS_FOLDER
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.level_budget import read_scene_data
from shiny_egg.level_settings import (
    LevelSettingsError,
    every_loaded_music,
    read_settings,
)
from shiny_egg.levels import LEVEL_FOLDER as OVERLAY_LEVEL_FOLDER
from shiny_egg.levels import file_level
from shiny_egg.project import ASSETS_NAME, Project
from shiny_egg.stages import read_stage_map, rom_properties
from shiny_egg.wording import quantity
from shiny_egg.workspace import WorkspaceView
from yi_tools import strings_layout
from yi_tools.added_graphics import AddedFile, filed
from yi_tools.asm_text import TextError
from yi_tools.assets import SHIPPED, AssetError
from yi_tools.cartridge_ram import RAM_SIZES, ram_name
from yi_tools.changer_tables import spelled as spelled_id
from yi_tools.custom_songs import ADDED_SETTINGS, only_track, spelled
from yi_tools.custom_tiles import CustomTilesError
from yi_tools.features import (
    ADDITIONAL_LEVEL_IDS,
    ADVANCED_LEVEL_SETTINGS,
    ADVANCED_LEVEL_YOSHI_SETTINGS,
    ADVANCED_TITLE_SCREEN_SETTINGS,
    CUSTOM_AUDIO,
    CUSTOM_SPRITES,
    CUSTOM_TILES,
    EXPANDABLE_GRAPHICS,
    EXPANDABLE_LEVELS,
    EXPANDABLE_STRINGS,
    FEATURES,
    MSU1,
    MSU1_MUSIC,
    REMOVE_UNUSED_ASSETS,
    Feature,
    FeatureError,
    conflicting,
    feature,
)
from yi_tools.level_data import ADDED_LEVELS
from yi_tools.level_layout import (
    AFTER_TAIL,
    DERIVED,
    LEVEL_FOLDER,
    NO_CLAIM,
    LayoutError,
    after_graphics,
    overflowing_text,
    plan,
)
from yi_tools.packed import RAW_SUFFIX, price, registry
from yi_tools.sprite_graphics_changer import ChangerError
from yi_tools.strings_layout import over_homes
from yi_tools.unused_assets import GROUPS
from yi_tools.yoshi_modes import YoshiModesError

#: The workspace's pending files: their bytes, or ``None`` for one waiting to
#: be put back (``Workspace.view().changes``).
type Pending = Mapping[Path, bytes | None]


@dataclass(frozen=True)
class Limit:
    """One reason a feature cannot be switched as the project stands."""

    #: What stands in the way, as a sentence.
    reason: str


class FeatureBlocked(FeatureError):
    """A switch that will not move, and every reason it will not."""

    def __init__(self, feature_id: str, limits: tuple[Limit, ...]) -> None:
        super().__init__(" ".join(limit.reason for limit in limits))
        self.feature_id = feature_id
        self.limits = limits


@dataclass(frozen=True)
class FeatureRow:
    """One feature as a project has it."""

    feature: Feature
    #: Whether the next build has it.
    on: bool
    #: Whether the cartridge on disk has it.
    built: bool
    #: Why the switch will not move from where it is; empty when it will.
    limits: tuple[Limit, ...] = ()
    #: Its limits are being measured, so it does not move until they are
    #: known.
    measuring: bool = False

    @property
    def movable(self) -> bool:
        return not self.limits and not self.measuring

    @property
    def stale(self) -> bool:
        """Whether it is waiting on a build."""
        return self.on != self.built


@dataclass(frozen=True)
class RamChoice:
    """One size of cartridge RAM a project may choose."""

    #: In KB.
    size: int
    #: Why it cannot be chosen: the features that need more; empty when it
    #: can.
    limits: tuple[Limit, ...] = ()


def ram_choices(project: Project) -> tuple[RamChoice, ...]:
    """Every size of cartridge RAM, smallest first, with what holds
    ``project`` above it: each feature that is on and needs more
    (:attr:`yi_tools.features.Feature.cartridge_ram`).
    :meth:`Project.set_cartridge_ram` is the switch, and
    :attr:`Project.cartridge_ram` the size in effect."""
    held = [feature(one) for one in project.feature_state]
    return tuple(
        RamChoice(
            size,
            tuple(
                Limit(
                    f"{one.name} needs at least {ram_name(one.cartridge_ram)} "
                    f"of cartridge RAM."
                )
                for one in held
                if one.cartridge_ram > size
            ),
        )
        for size in RAM_SIZES
    )


class FeatureLifecycle:
    """How one feature is switched in a project.

    This default is whole for a feature its declaration describes in full: its
    limits are the declaration's, and switching it changes no file. A feature
    whose switch depends on what the project holds, or must rewrite it,
    subclasses this, calls ``super()`` for the limits, and registers itself in
    :data:`LIFECYCLES`.
    """

    def __init__(self, feature_id: str) -> None:
        self.feature_id = feature_id

    @property
    def feature(self) -> Feature:
        return feature(self.feature_id)

    def enable_limits(self, project: Project) -> tuple[Limit, ...]:
        """Why this cannot be switched on: a feature it is built on is off, or
        one it cannot be combined with is on."""
        held = project.feature_state
        name = self.feature.name
        return (
            *(
                Limit(f"{name} is built on {feature(needed).name}, which is off.")
                for needed in self.feature.requires
                if needed not in held
            ),
            *(
                Limit(
                    f"{name} cannot be combined with {feature(other).name}, "
                    f"which is on."
                )
                for other in conflicting(self.feature_id)
                if other in held
            ),
        )

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        """Why this cannot be switched off, with ``pending`` the workspace's
        pending files: a feature that is on is built on it."""
        return tuple(
            Limit(f"{feature(other).name} is built on {self.feature.name}.")
            for other in project.feature_state
            if self.feature_id in feature(other).requires
        )

    def measures(self, project: Project) -> bool:
        """Whether :meth:`disable_limits` measures ``project`` over its
        merged tree, which takes long enough to be felt."""
        return False

    def on_enable(self, project: Project, pending: Pending) -> None:
        """Bring ``project``'s files to what the feature's build reads, with
        ``pending`` the workspace's pending files."""

    def on_disable(self, project: Project, pending: Pending) -> None:
        """Bring ``project``'s files back to what a build without it reads,
        with ``pending`` the workspace's pending files."""


#: Where a person deletes an added graphics file, and an added tilemap.
GRAPHICS_WINDOW = "Project > Graphics"
TILEMAPS_WINDOW = "Project > Tilemaps"


class _ExpandableGraphics(FeatureLifecycle):
    """Held on while the project adds a graphics file or a tilemap
    (:mod:`shiny_egg.graphics_added`, :mod:`shiny_egg.tilemap_added`), which
    only a build with it carries;
    while the project's compressed assets need the room it makes; or, with
    Expandable levels on, while level data sits in the room the compressed
    streams leave.

    The added files are read from the overlay's records file alone. They are
    not priced on the way off: a build without the feature carries none,
    so :func:`_holds_compressed_assets` counts the cartridge's files only.

    A project whose overlay holds no compressed asset fits the cartridge as
    the cartridge does, and nothing is merged or priced for it. Otherwise the
    way off is priced by the build's own compile step under the cartridge's
    rule (:func:`yi_tools.packed.price`), over the merged tree and into the
    project's build cache: the first asking encodes the edited files, and
    every later one reads the cache. The level data is measured by the
    build's own planner over the merged tree with the feature on
    (:func:`yi_tools.level_layout.plan`), for a project whose overlay holds
    a level file or that has Expandable strings on; another fits the
    cartridge's runs.
    """

    def measures(self, project: Project) -> bool:
        # Asked on the UI thread, so without reading the source's registry:
        # the measuring itself says whether a file held is a compressed one.
        root = project.overlay / ASSETS_NAME
        levels = project.overlay / OVERLAY_LEVEL_FOLDER
        return _levels_measured(project) or any(
            path.is_file() and levels not in path.parents for path in root.rglob("*")
        )

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = (
            *super().disable_limits(project, pending),
            *self._added_limits(project),
        )
        if _levels_measured(project):
            limits = (*limits, *self._level_limits(project))
        if not _holds_compressed_assets(project):
            return limits
        rest = [one for one in project.feature_state if one != self.feature_id]
        try:
            with hold_tree(project) as merged:
                tree = merged.tree
                room = price(tree, tree / ASSETS_NAME, project.rom.parent, rest).room
        except (BuildError, AssetError) as error:
            return (
                *limits,
                Limit(f"The compressed graphics cannot be measured: {error}"),
            )
        if room.over <= 0:
            return limits
        return (
            *limits,
            Limit(
                f"The compressed graphics and tilemaps need {room.over:,} bytes "
                f"more than the {room.room:,} the cartridge has for them "
                f"without {self.feature.name}."
            ),
        )

    def _added_limits(self, project: Project) -> tuple[Limit, ...]:
        """The graphics files and tilemaps the project adds, which a build
        without the feature does not carry, each kind with the window that
        deletes it."""
        path = project.overlay / ADDED_RECORDS
        if not path.is_file():
            return ()
        try:
            held = added_records(path.read_text(encoding="utf-8"))
        except GraphicsError as error:
            return (Limit(f"The added graphics files cannot be read: {error}"),)
        windows: dict[str, list[str]] = {}
        for one in held:
            window = GRAPHICS_WINDOW if one.kind in GRAPHICS_KINDS else TILEMAPS_WINDOW
            windows.setdefault(window, []).append(one.name)
        return tuple(
            Limit(
                f"The project adds {', '.join(names)}, which only a build with "
                f"{self.feature.name} carries: delete them in {window} first."
            )
            for window, names in windows.items()
        )

    def _level_limits(self, project: Project) -> tuple[Limit, ...]:
        """The level data placed in the room after the compressed streams,
        which a build without the feature does not give it."""
        try:
            with hold_tree(project) as merged:
                tree = merged.tree
                claim = NO_CLAIM
                if _strings_on(project):
                    claim = strings_layout.place(strings_layout.read(tree), True).claim
                room = price(
                    tree, tree / ASSETS_NAME, project.rom.parent, project.feature_state
                ).room
                found = plan(
                    tree,
                    tree / ASSETS_NAME,
                    True,
                    claim,
                    after_graphics(tree, room),
                    project.feature_state,
                )
        except (BuildError, AssetError, TextError) as error:
            return (Limit(f"The level data cannot be measured: {error}"),)
        assert found.after is not None
        placed = found.region(AFTER_TAIL).used
        if not placed:
            return ()
        return (
            Limit(
                f"{placed:,} bytes of level data sit after the compressed "
                f"graphics, room a build without {self.feature.name} does not "
                f"give them."
            ),
        )


class _Msu1(FeatureLifecycle):
    """With Expandable graphics on, the added graphics files are parts of the
    data file (:func:`yi_tools.added_graphics.in_file`), and a build without
    it compiles them into the run of streams. So, while the overlay's records
    file declares one (a tilemap is in the run either way,
    :func:`yi_tools.added_graphics.filed`), it is held on while the run
    cannot take them: the way
    off is priced by the build's own compile step without it
    (:func:`yi_tools.packed.price`), over the merged tree and into the
    project's build cache, and the limit names the bytes over; and, where
    Expandable graphics' way off measures the level data
    (:func:`_levels_measured`), while the level data no longer fits the room
    the larger run leaves it, measured by the build's own planner."""

    def measures(self, project: Project) -> bool:
        # A tilemap is in the run with MSU-1 data on or off.
        return EXPANDABLE_GRAPHICS.id in project.feature_state and bool(
            filed(_declared_added(project))
        )

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        if not self.measures(project):
            return limits
        rest = [one for one in project.feature_state if one != self.feature_id]
        try:
            with hold_tree(project) as merged:
                tree = merged.tree
                room = price(tree, tree / ASSETS_NAME, project.rom.parent, rest).room
                found = None
                if room.over <= 0 and _levels_measured(project):
                    claim = NO_CLAIM
                    if _strings_on(project):
                        claim = strings_layout.place(
                            strings_layout.read(tree), True
                        ).claim
                    found = plan(
                        tree,
                        tree / ASSETS_NAME,
                        True,
                        claim,
                        after_graphics(tree, room),
                        rest,
                    )
        except (BuildError, AssetError, TextError) as error:
            return (
                *limits,
                Limit(f"The added graphics files cannot be measured: {error}"),
            )
        if room.over > 0:
            return (
                *limits,
                Limit(
                    f"The compressed graphics and tilemaps need {room.over:,} "
                    f"bytes more than the {room.room:,} the cartridge has for "
                    f"them with the added graphics files in the run, where a "
                    f"build without {self.feature.name} puts them."
                ),
            )
        if found is None or not found.overflowing:
            return limits
        return (
            *limits,
            Limit(
                f"The level data is {found.over:,} bytes over the room the "
                f"compressed graphics leave it with the added graphics files "
                f"in the run, where a build without {self.feature.name} puts "
                f"them ({overflowing_text(found.overflowing)})."
            ),
        )


def _declared_added(project: Project) -> tuple[AddedFile, ...]:
    """The added graphics files the overlay's records file declares; none
    where it holds none, or cannot be read, which Expandable graphics' own
    limit says."""
    path = project.overlay / ADDED_RECORDS
    if not path.is_file():
        return ()
    try:
        return added_records(path.read_text(encoding="utf-8"))
    except GraphicsError:
        return ()


def _levels_measured(project: Project) -> bool:
    """Whether Expandable graphics' way off measures ``project``'s level
    data: Expandable levels is on, and the overlay holds a level file or
    Expandable strings claims room."""
    return EXPANDABLE_LEVELS.id in project.feature_state and (
        bool(_level_files(project)) or _strings_on(project)
    )


def _holds_compressed_assets(project: Project) -> bool:
    """Whether ``project``'s overlay has a file the compile step reads: a
    compressed file's raw bytes, its picture, which the build converts to
    them, or its shipped stream. The cartridge's files only
    (:func:`yi_tools.packed.registry` without features): the way off is a
    build without Expandable graphics, which carries no added file."""
    root = project.overlay / ASSETS_NAME
    held = {
        PurePosixPath(path.relative_to(root).with_suffix(RAW_SUFFIX).as_posix())
        if path.suffix == PICTURE_SUFFIX
        else PurePosixPath(path.relative_to(root).as_posix())
        for path in root.rglob("*")
        if path.is_file()
    }
    if not held:
        return False
    return any(
        packed.raw_relative in held or packed.shipped_relative in held
        for packed in registry(project.source).values()
    )


class _ExpandableLevels(FeatureLifecycle):
    """Held on while the project's level data needs it.

    Four facts hold it: the level files do not fit the cartridge's runs,
    which the build's own planner measures over the merged tree
    (:func:`yi_tools.level_layout.plan`); the overlay holds a derived level
    file, which a build without the feature does not read; the overlay
    holds a deleted level (a level file of no bytes), which a build without
    the feature cannot place; and an autoscroll track sits in the tail only
    its build has. An added level's files are Additional level IDs' to hold
    (:class:`_AdditionalLevelIDs`), which is built on this. With Expandable
    strings on, the credits pages it moves to the end of a run take that
    run's room in the plan too. A project whose overlay holds no level file,
    without Expandable strings, is none of them, and nothing is merged for
    it.
    """

    def measures(self, project: Project) -> bool:
        return bool(_level_files(project)) or _strings_on(project)

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = (
            *super().disable_limits(project, pending),
            *self._autoscroll_limits(project, pending),
        )
        held = _level_files(project)
        if not held and not _strings_on(project):
            return limits
        derived = [
            one
            for one in DERIVED
            if one.relative in held and one.level not in ADDED_LEVELS
        ]
        folder = project.overlay / OVERLAY_LEVEL_FOLDER
        # A level the derived files' limit names is named once, there.
        blank = sorted(
            {
                found[0]
                for path in held
                if (found := file_level(path.name))
                and not (folder / path.name).stat().st_size
            }
            - {one.level for one in derived}
            - set(ADDED_LEVELS)
        )
        if blank:
            levels = ", ".join(f"${level:02X}" for level in blank)
            limits = (
                *limits,
                Limit(
                    f"Levels {levels} are deleted, and only a build with "
                    f"{self.feature.name} can place a deleted level: restore "
                    f"them in Project > Levels first."
                ),
            )
        if derived:
            levels = ", ".join(
                f"${level:02X}" for level in sorted({one.level for one in derived})
            )
            limits = (
                *limits,
                Limit(
                    f"Levels {levels} have edits only a build with "
                    f"{self.feature.name} reads."
                ),
            )
        try:
            with hold_tree(project) as merged:
                tree = merged.tree
                claim = NO_CLAIM
                if _strings_on(project):
                    claim = strings_layout.place(strings_layout.read(tree), True).claim
                found = plan(tree, tree / ASSETS_NAME, False, claim)
        except (BuildError, AssetError, TextError) as error:
            return (*limits, Limit(f"The level data cannot be measured: {error}"))
        if not found.overflowing:
            return limits
        runs = overflowing_text(found.overflowing)
        return (
            *limits,
            Limit(
                f"The level data is {found.over:,} bytes over the room the "
                f"cartridge has for it without {self.feature.name} ({runs})."
            ),
        )

    def _autoscroll_limits(
        self, project: Project, pending: Pending
    ) -> tuple[Limit, ...]:
        """A track in the autoscroll tail, which only a build with the
        feature has, read from the files as Save would leave them. The
        cartridge's starts are all in the home, so a project whose overlay
        holds none reads nothing."""
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        if not reads.holds(autoscroll.STARTS.path):
            return ()
        try:
            held = autoscroll.in_tail(reads.read_file)
            model = autoscroll.read(reads.read_file, True)
        except autoscroll.AutoscrollError as error:
            return (Limit(f"The autoscroll tracks cannot be read: {error}"),)
        if not held:
            return ()
        names = ", ".join(f"${sprite:03X}" for sprite in held)
        tracks = f"tracks {names} are" if len(held) > 1 else f"track {names} is"
        return (
            Limit(
                f"Autoscroll {tracks} in the bytes only a build with "
                f"{self.feature.name} has: take {model.used - model.home} bytes "
                f"of checkpoints out of the tracks first."
            ),
        )


class _AdditionalLevelIDs(FeatureLifecycle):
    """Held on while the project uses a level it adds
    (:data:`yi_tools.level_data.ADDED_LEVELS`), which a build without it does
    not have: the overlay holds an added level's file, edited or deleted,
    which that build refuses by name (:func:`yi_tools.level_layout.lay_out`),
    or an exit, a level patch, the world map or a level's settings leads to
    one (:func:`shiny_egg.added_levels.leads`). Nothing is merged."""

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        held = _level_files(project)
        if levels := {one.level for one in DERIVED if one.relative in held} & set(
            ADDED_LEVELS
        ):
            limits = (
                *limits,
                Limit(
                    f"Levels {_ids(levels)} have edits only a build with "
                    f"{self.feature.name} reads: restore them in Project > "
                    f"Levels first."
                ),
            )
        return (
            *limits,
            *(Limit(one) for one in added_levels.leads(project, pending)),
        )


def _ids(levels: Iterable[int]) -> str:
    """``levels`` ascending, as a limit names them."""
    return ", ".join(f"${level:02X}" for level in sorted(levels))


def _strings_on(project: Project) -> bool:
    return EXPANDABLE_STRINGS.id in project.feature_state


class _ExpandableStrings(FeatureLifecycle):
    """Held on while the text of any home it moves (the intro story, the
    ending, the credits, the file select's text, the boot screens) is past
    the size the cartridge gives it (:mod:`yi_tools.strings_layout`),
    measured from the text as the workspace has it, saved and pending: the
    files holding the homes are read, and no tree is merged."""

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        try:
            data = read_scene_data(project)
            sizes = data.sizes(pending)
        except (LayoutError, TextError, OSError) as error:
            return (
                *limits,
                Limit(
                    f"The text {self.feature.name} moves cannot be measured: {error}"
                ),
            )
        if over := over_homes(sizes, data.rooms):
            return (*limits, Limit(f"{over} without {self.feature.name}."))
        return limits


class _AdvancedLevelSettings(FeatureLifecycle):
    """Held on while the records file of level settings holds a graphics
    setting, tilemaps, a map arrival, an added music ID or exits of a level's
    own Rotating Doors, each as Save would leave it
    (:mod:`shiny_egg.level_settings`): a build without the feature reads
    none of them. Nothing holds it on the way on. The rings' checkpoints do
    not hold it: the way on gives each ring the stock game's checkpoint, the
    way off drops them all (:mod:`shiny_egg.ring_population`). Nor does a
    level's pause menu items setting: without the feature the level follows
    its music ID, and the setting stays in the file for the next way on."""

    def on_enable(self, project: Project, pending: Pending) -> None:
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        ring_population.switched_on(reads, read_stage_map(project, {}))

    def on_disable(self, project: Project, pending: Pending) -> None:
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        ring_population.switched_off(reads)

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        try:
            held = read_settings(reads)
        except LevelSettingsError as error:
            return (*limits, Limit(f"The level settings cannot be read: {error}"))
        where = []
        for what, place in (
            ("graphics", "Level > Level Graphics"),
            ("tilemaps", "the tilemaps of Level > Level Graphics"),
            ("map_arrival", "the Arrival of their map entrances"),
            ("music", "the Music of Level > Level Header"),
            ("doors", "the exits of their Rotating Doors, in Properties"),
        ):
            levels = [lv for lv, one in held.items() if getattr(one, what) is not None]
            if levels:
                named = ", ".join(f"${level:02X}" for level in sorted(levels))
                where.append(f"Levels {named} in {place}")
        if not where:
            return limits
        return (
            *limits,
            Limit(
                f"Some levels have settings only a build with "
                f"{self.feature.name} reads; clear them first: "
                f"{'; '.join(where)}."
            ),
        )


class _AdvancedLevelYoshiSettings(FeatureLifecycle):
    """Held on while the project has added Yoshi modes
    (:mod:`shiny_egg.yoshi_modes`), or a level names one, each as Save would
    leave it: a build without the feature refuses both. Nothing is
    migrated."""

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        try:
            added = yoshi_modes.read(reads).added
            named = [
                level
                for level, one in read_settings(reads).items()
                if one.yoshi_mode is not None
            ]
        except (YoshiModesError, LevelSettingsError) as error:
            return (*limits, Limit(f"The Yoshi modes cannot be read: {error}"))
        if added:
            limits = (
                *limits,
                Limit(
                    f"The project has {quantity(len(added), 'added Yoshi mode')}, "
                    f"which only a build with {self.feature.name} carries: delete "
                    f"them in Project > Yoshi first."
                ),
            )
        if named:
            limits = (
                *limits,
                Limit(
                    f"Levels {_ids(named)} name a Yoshi mode, which only a build "
                    f"with {self.feature.name} reads: set the Yoshi Mode of "
                    f"Level > Level Header to Default first."
                ),
            )
        return limits


class _CustomTiles(FeatureLifecycle):
    """Held on while the project declares a custom tile, or a level holds a
    direct tile record, each as Save would leave it
    (:mod:`shiny_egg.custom_tiles`): a build without the feature carries
    neither. Nothing holds it on the way on, and nothing is migrated."""

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        try:
            declared = custom_tiles.read(reads)
        except CustomTilesError as error:
            return (*limits, Limit(f"The custom tiles cannot be read: {error}"))
        if declared.tiles:
            count = quantity(len(declared.tiles), "custom tile")
            limits = (
                *limits,
                Limit(
                    f"The project declares {count}, which only a build with "
                    f"{self.feature.name} carries: delete them in the Custom "
                    f"Tiles window first."
                ),
            )
        properties = rom_properties(project)
        if properties is None:
            # Never built: no level was loaded, so none was given a direct
            # tile, which only a loaded level's cartridge offers.
            return limits
        try:
            held = custom_tiles.overlay_carried(reads, properties)
        except custom_tiles.PlacementError as error:
            return (*limits, Limit(f"The direct tiles cannot be read: {error}"))
        if not held:
            return limits
        levels = ", ".join(
            f"${level:02X}" for level in sorted({one.level for one in held})
        )
        return (
            *limits,
            Limit(
                f"Levels {levels} hold direct tile records, which only a build "
                f"with {self.feature.name} reads: delete them first."
            ),
        )


class _CustomSprites(FeatureLifecycle):
    """Held on while the sprites folder holds a file, readable or not
    (:func:`shiny_egg.custom_sprites.listed`), while the Sprite Graphics
    Changers' table (:mod:`shiny_egg.sprite_graphics_changers`) is not the
    source's own, while a level places one, and while the Graphic/Palette Changers'
    table (:mod:`shiny_egg.layer1_changers`) is not the source's own, each as
    Save would leave it: a build without the feature refuses them by name. A
    level placing a Graphic/Palette Changer does not hold it: the original
    game has them. Nothing holds it on the way on, and nothing is migrated."""

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        held = custom_sprites.listed(project)
        if held:
            names = ", ".join(row.path.name for row in held)
            limits += (
                Limit(
                    f"The project's custom sprites ({names}) are built only with "
                    f"{self.feature.name}: make them Stock in Project > Sprites "
                    f"first."
                ),
            )
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        try:
            rows = sprite_graphics_changers.read(reads)
        except ChangerError as error:
            return (
                *limits,
                Limit(f"The Sprite Graphics Changers cannot be read: {error}"),
            )
        changed = sprite_graphics_changers.edited(rows)
        if changed:
            named = ", ".join(spelled_id(id) for id in changed)
            first = spelled_id(sprite_graphics_changers.FIRST)
            limits += (
                Limit(
                    f"Sprite Graphics Changers {named} load graphics files or a "
                    f"sprite palette, which only a build with {self.feature.name} "
                    f"carries: in Project > Sprites, make each clone Empty, and set "
                    f"every slot of {first} to "
                    f"{sprite_graphics_changers.KEEP_SAID} and its palette to "
                    f"{sprite_graphics_changers.KEEP_PALETTE_SAID} first."
                ),
            )
        placed = sprite_graphics_changers.placed_in(
            reads,
            sprite_graphics_changers.changers(
                sprite_graphics_changers.beside_patches(rows, project)
            ),
        )
        if placed:
            levels = _ids({level for found in placed.values() for level in found})
            limits += (
                Limit(
                    f"Levels {levels} place a Sprite Graphics Changer, which only "
                    f"a build with {self.feature.name} has: delete those sprites "
                    f"first."
                ),
            )
        try:
            edited = layer1_changers.edited(layer1_changers.read(reads))
        except ChangerError as error:
            return (
                *limits,
                Limit(f"The Graphic/Palette Changers cannot be read: {error}"),
            )
        if edited:
            named = ", ".join(spelled_id(id) for id in edited)
            limits += (
                Limit(
                    f"Graphic/Palette Changers {named} load graphics files or a "
                    f"palette of your own, which only a build with "
                    f"{self.feature.name} carries: in Project > Sprites, reset "
                    f"each with Reset Sprite first."
                ),
            )
        return limits


class _CustomAudio(FeatureLifecycle):
    """Held on while the project has a song set (:mod:`shiny_egg.project_audio`)
    other than of an MSU-1 track alone, one of those on an added music ID, or
    a level that plays one, as Save would leave it: a build without the
    feature carries none, and refuses them by name."""

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        songs = project_audio.songs_by_id(project)
        sets, tracks = [], []
        for row in project_audio.listed_sets(project):
            if row.group is None or not only_track(row.group, songs):
                sets.append(row.path.name)
            elif set(row.group.settings) & set(ADDED_SETTINGS):
                tracks.append(row.path.name)
        if sets:
            names = ", ".join(sets)
            limits += (
                Limit(
                    f"The project's song sets ({names}) are built only with "
                    f"{self.feature.name}: remove them in Project > Audio first."
                ),
            )
        if tracks:
            limits += (
                Limit(
                    f"The project's song sets ({', '.join(tracks)}) play on music "
                    f"IDs only a build with {self.feature.name} carries: give those "
                    "music IDs No song in Project > Audio first."
                ),
            )
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        try:
            held = every_loaded_music(reads)
        except LevelSettingsError as error:
            return (*limits, Limit(f"The level settings cannot be read: {error}"))
        if held:
            levels = ", ".join(f"${level:02X}" for level in sorted(held))
            music = ", ".join(spelled(one) for one in sorted(set(held.values())))
            limits += (
                Limit(
                    f"Levels {levels} play music IDs {music}, which only a build "
                    f"with {self.feature.name} carries: choose another Music in "
                    "Level > Level Header first."
                ),
            )
        return limits


class _Msu1Music(FeatureLifecycle):
    """Held on while the project has a song set that plays a track
    (:mod:`shiny_egg.project_tracks`): a build without the feature carries
    none, and refuses them by name."""

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        held = project_tracks.sets_with_track(project)
        if not held:
            return limits
        names = ", ".join(group.filename for group in held)
        return (
            *limits,
            Limit(
                f"The project's song sets ({names}) play an MSU-1 track, which is "
                f"built only with {self.feature.name}: choose another song for its "
                "slot, or remove them, in Project > Audio first."
            ),
        )


class _RemoveUnusedAssets(FeatureLifecycle):
    """Held off while the project holds an edit of a file it would leave out
    (:mod:`yi_tools.unused_assets`): the build would not read the edit, and
    the person's file is not deleted for them. Switching it off brings the
    files back, as nothing of them was touched."""

    def enable_limits(self, project: Project) -> tuple[Limit, ...]:
        limits = super().enable_limits(project)
        if held := _held_removed(project):
            what = " and ".join(group.name for group in GROUPS)
            return (
                *limits,
                Limit(
                    f"The project holds edits of {', '.join(held)}, among "
                    f"{what}, which {self.feature.name} leaves out of the "
                    f"build: revert them in the Graphics window first."
                ),
            )
        return limits


def _held_removed(project: Project) -> list[str]:
    """The files Remove unused assets leaves out that ``project``'s overlay
    holds an edit of, by name. Nothing is read for a project whose overlay
    holds no file in a graphics file's folder."""
    root = project.overlay / ASSETS_NAME
    folders = [
        base / folder.name
        for base in (root, root / SHIPPED)
        for folder in (GRAPHICS_FOLDER, MODE7_FOLDER)
    ]
    if not any(path.is_file() for folder in folders for path in folder.rglob("*")):
        return []
    return [
        one.name
        for one in left_out(project, (REMOVE_UNUSED_ASSETS.id,))
        if any((project.overlay / path).is_file() for path in overlay_paths(one))
    ]


def _level_files(project: Project) -> set[PurePosixPath]:
    """The level files ``project``'s overlay holds, by their path in the
    assets root."""
    root = project.overlay / OVERLAY_LEVEL_FOLDER
    return {
        PurePosixPath(LEVEL_FOLDER, path.name)
        for path in root.glob("*")
        if path.is_file()
    }


class _AdvancedTitleScreenSettings(FeatureLifecycle):
    """Held on while a world's title version, as Save would leave the
    versions table, is not the original game's, or while a tile slot, as
    Save would leave the slots' table, names a file: a build without the
    feature ignores both tables, so the title would show other than the
    editor does. Nothing holds it on the way on, and nothing is migrated."""

    def disable_limits(self, project: Project, pending: Pending) -> tuple[Limit, ...]:
        limits = super().disable_limits(project, pending)
        reads = WorkspaceView(project, MappingProxyType(dict(pending)))
        try:
            changed = [
                world
                for world, (now, stock) in enumerate(
                    zip(
                        island.versions(reads.read_file),
                        island.versions(project.stock),
                        strict=True,
                    ),
                    1,
                )
                if now != stock
            ]
        except ValueError as error:
            return (*limits, Limit(f"The title versions cannot be read: {error}"))
        if changed:
            worlds = (
                f"World {changed[0]} shows"
                if len(changed) == 1
                else f"Worlds {', '.join(str(world) for world in changed)} show"
            )
            limits = (
                *limits,
                Limit(
                    f"{worlds} a title version other than the original "
                    f"game's, which only a build with {self.feature.name} shows: "
                    f"set them back in Project > Title Screen first."
                ),
            )
        try:
            slots = title_tiles.tile_slots(reads.read_file)
        except ValueError as error:
            return (*limits, Limit(f"The title's tile slots cannot be read: {error}"))
        named = [
            title_tiles.slot_range(slot)
            for slot, number in enumerate(slots)
            if number is not None
        ]
        if not named:
            return limits
        return (
            *limits,
            Limit(
                f"The title's extra tiles {' and '.join(named)} name graphics "
                f"files, which only a build with {self.feature.name} loads: set "
                f"them to None in Project > Title Screen first."
            ),
        )


#: The features that switch by more than their declaration, by id.
LIFECYCLES: dict[str, FeatureLifecycle] = {
    ADVANCED_LEVEL_SETTINGS.id: _AdvancedLevelSettings(ADVANCED_LEVEL_SETTINGS.id),
    ADVANCED_LEVEL_YOSHI_SETTINGS.id: _AdvancedLevelYoshiSettings(
        ADVANCED_LEVEL_YOSHI_SETTINGS.id
    ),
    CUSTOM_AUDIO.id: _CustomAudio(CUSTOM_AUDIO.id),
    CUSTOM_SPRITES.id: _CustomSprites(CUSTOM_SPRITES.id),
    CUSTOM_TILES.id: _CustomTiles(CUSTOM_TILES.id),
    EXPANDABLE_GRAPHICS.id: _ExpandableGraphics(EXPANDABLE_GRAPHICS.id),
    EXPANDABLE_LEVELS.id: _ExpandableLevels(EXPANDABLE_LEVELS.id),
    ADDITIONAL_LEVEL_IDS.id: _AdditionalLevelIDs(ADDITIONAL_LEVEL_IDS.id),
    EXPANDABLE_STRINGS.id: _ExpandableStrings(EXPANDABLE_STRINGS.id),
    MSU1.id: _Msu1(MSU1.id),
    MSU1_MUSIC.id: _Msu1Music(MSU1_MUSIC.id),
    REMOVE_UNUSED_ASSETS.id: _RemoveUnusedAssets(REMOVE_UNUSED_ASSETS.id),
    ADVANCED_TITLE_SCREEN_SETTINGS.id: _AdvancedTitleScreenSettings(
        ADVANCED_TITLE_SCREEN_SETTINGS.id
    ),
}


def lifecycle(feature_id: str) -> FeatureLifecycle:
    """How ``feature_id`` is switched: its own lifecycle, or the default."""
    feature(feature_id)
    return LIFECYCLES.get(feature_id) or FeatureLifecycle(feature_id)


def rows(
    project: Project, *, pending: Pending, measure: bool = True
) -> tuple[FeatureRow, ...]:
    """Every declared feature as ``project`` has it, with ``pending`` the
    workspace's pending files, in declaration order. Without ``measure``, a
    feature that is on and whose way off :meth:`~FeatureLifecycle.measures`
    the project is a row still ``measuring``."""
    wanted = project.feature_state
    built = built_features(project)
    found = []
    for held in FEATURES.values():
        on = held.id in wanted
        switch = lifecycle(held.id)
        row = FeatureRow(feature=held, on=on, built=held.id in built)
        if not on:
            row = replace(row, limits=switch.enable_limits(project))
        elif not measure and switch.measures(project):
            row = replace(row, measuring=True)
        else:
            row = replace(row, limits=switch.disable_limits(project, pending))
        found.append(row)
    return tuple(found)


def enable(
    project: Project, feature_id: str, pending: Pending = MappingProxyType({})
) -> None:
    """Switch ``feature_id`` on in ``project``, with ``pending`` the
    workspace's pending files: migrate, then record."""
    switch = lifecycle(feature_id)
    held = project.feature_state
    if limits := switch.enable_limits(project):
        raise FeatureBlocked(feature_id, limits)
    switch.on_enable(project, pending)
    project.set_feature_state([*held, feature_id])


def disable(project: Project, feature_id: str, pending: Pending) -> None:
    """Switch ``feature_id`` off in ``project``, with ``pending`` the
    workspace's pending files: migrate, then record."""
    switch = lifecycle(feature_id)
    held = project.feature_state
    if limits := switch.disable_limits(project, pending):
        raise FeatureBlocked(feature_id, limits)
    switch.on_disable(project, pending)
    project.set_feature_state([other for other in held if other != feature_id])
