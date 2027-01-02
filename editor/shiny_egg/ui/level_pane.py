"""The window's center: the open project's levels, one tab each, and how they
are opened.

Each tab is a :class:`~shiny_egg.ui.level_tab.LevelTab`: one level's notice,
canvas, editor and picture. The pane keeps what they share: the project's
stages (:attr:`LevelPane.stage_map`), the one loader that keeps the emulator off
the UI thread (:mod:`shiny_egg.ui.level_loader`), the status bar's readout, each
level's remembered view, seed and test start, which parts of a level and
which grid show, which kinds of record are edited, which autoscrollers' tracks
show, the window's bare keys on a canvas, the staging of edits and the ROM's
state. It asks for every picture and routes each answer to its level's tab; an
answer for a level whose tab is gone is dropped. The lists' pictures are asked
of the same loader (:attr:`LevelPane.catalog_previews`), over the current tab's
level.
``docs/editor/canvas.md`` is the design.

The picture is always of the document: every load is handed the streams to
draw, the level's files when it opens the level and the document's when it
redraws one, and the part a picture depends on of the project's patch set: what
is edited since the build, which a
:class:`~shiny_egg.ui.preview_set.PreviewSet` gathers. A change to that part
outdates every picture. A change to the BG scroll rates is in no load: it
moves Camera Preview and asks again only the art of the sprites BG2 places.
Once a picture lands the loader is asked what the game draws for each sprite
record, and an edit of the sprites alone asks only that.
An edited level is staged in the :class:`~shiny_egg.workspace.Workspace` as its
object file and its sprite file, each taken back out when an undo makes it the
saved file again (``docs/editor/editing.md``). A tab with unsaved edits closes
only once ``settle`` has saved or discarded them. Undo and Redo are the pane's:
each crosses the newer of the current tab's step and the project's
(``Workspace.history``), which the pane applies.

The pane does not build: it is given ``build``, which the window answers
with its build dialog. The window tells it a build runs
(:meth:`LevelPane.build_started`), which holds the loader so nothing is
asked of the ROM being replaced, and how it ended:
:meth:`LevelPane.rom_built` when the project's ROM is current,
:meth:`LevelPane.build_failed` when it failed or was canceled. A load that
finds the ROM stale while a build runs is covered by it. The workspace tells
the pane when what the ROM is built from has changed.

The autoscroll tracks are read as Save would leave them and handed to every
tab; an edit of them is a step of the project's history. Play Autoscroll
drives one tab's view in Camera Preview, which it turns on, until the run
ends or the person stops it, and turns it off again
(``docs/editor/autoscroll.md``).

The stages are read off the UI thread (:class:`~shiny_egg.ui.reader.Reader`).
Opening a project waits for them (:meth:`LevelPane.read_stages`), so no name
is ever shown from a map not read. They are read under the project's patch
set, and again when that set moves the entrance or midway tables, after a
rebuild, after a features switch and when the disk's inputs change,
a save among them, which may move a level's exits: the map in use stays
until the new one lands, then is swapped and :attr:`LevelPane.level_changed`
and :attr:`LevelPane.stages_changed` say so. Only the newest reading lands.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from contextlib import suppress
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence
from PySide6.QtWidgets import QLabel, QTabWidget, QWidget

from shiny_egg import (
    autoscroll,
    bg1_regions,
    custom_sprites,
    layer1_changers,
    level_settings,
    parallax,
    ring_population,
    sprite_catalog,
    sprite_graphics_changers,
    sprite_home,
    sprite_regions,
    world_map,
)
from shiny_egg import patches as project_patches
from shiny_egg.art_plan import Basis
from shiny_egg.autoscroll import Autoscroll, AutoscrollError
from shiny_egg.autoscroll_run import CameraRun
from shiny_egg.build import levels_since_build
from shiny_egg.catalog_preview import CatalogBasis, property_starts
from shiny_egg.edit import Item, Level
from shiny_egg.header import SCROLL_RATE, fields
from shiny_egg.history import History, walked, walks_first
from shiny_egg.landmarks import (
    SOURCES,
    Landmark,
    LandmarkKey,
    edited,
    into,
    landmarks,
)
from shiny_egg.level import CELL_SIDE, cell_at, screen_box
from shiny_egg.level_snapshot import LevelSnapshot, LevelTables, screen_of
from shiny_egg.level_usage import differs_from_stock
from shiny_egg.levels import (
    blank_level,
    expandable,
    label,
    level_files,
    level_ids,
    object_file,
    read_objects,
    read_sprites,
    sprite_file,
)
from shiny_egg.marks import middle
from shiny_egg.navigation import Place, Trail
from shiny_egg.nicknames import LevelNames, Nicknames, long_name, short_name
from shiny_egg.objects import ScreenExit
from shiny_egg.parallax import Snap
from shiny_egg.play_request import HeldLevel
from shiny_egg.play_start import Start, from_text, to_text
from shiny_egg.preview import (
    SCROLL_RATES,
    STAGE_TABLES,
    Gather,
    PreviewError,
    SourceTable,
)
from shiny_egg.project import STRINGS_TABLE, Project
from shiny_egg.project_history import (
    Change,
    FilesChange,
    LandingChange,
    ScrollNicknameChange,
    TypingMarker,
    apply_files,
    edit_files,
)
from shiny_egg.project_levels import ProjectLevels
from shiny_egg.record_wording import counted, page_text
from shiny_egg.scroll_settings import edited_bg2_rates
from shiny_egg.sprite_art import BUILT_RATES, NO_CHANGES, InEffect, SpriteArt
from shiny_egg.sprite_catalog import SPECIAL
from shiny_egg.sprite_pictures import FactsMeasure
from shiny_egg.sprite_spawns import all_pictured
from shiny_egg.stages import StageMap, read_stage_map
from shiny_egg.status_log import Kind
from shiny_egg.ui.autoscroll_play import STOPPED
from shiny_egg.ui.budget_watch import BudgetWatch
from shiny_egg.ui.canvas import Canvas, CanvasView
from shiny_egg.ui.catalog_previews import CatalogPreviews, rom_digest
from shiny_egg.ui.editing_kinds import (
    Editing,
    RecordKind,
    Tracks,
)
from shiny_egg.ui.keys import CAMERA_PREVIEW_KEY, RENDER_ONLY_KEY
from shiny_egg.ui.level_autoscroll import PlayFrom
from shiny_egg.ui.level_editing import LevelEditor
from shiny_egg.ui.level_loader import (
    CountAsk,
    LevelLoader,
    LevelSupervisor,
    Picture,
    Request,
)
from shiny_egg.ui.level_tab import CAMERA_ZOOMS, CameraSettings, LevelTab
from shiny_egg.ui.messages import failure_text
from shiny_egg.ui.preview_set import PreviewSet
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.render import GRID_COLOR, Grid, Group
from shiny_egg.ui.settings import (
    load_bool_setting,
    load_color_setting,
    load_enum_setting,
    load_int_setting,
    load_str_setting,
    save_bool_setting,
    save_color_setting,
    save_enum_setting,
    save_int_setting,
    save_str_setting,
)
from shiny_egg.ui.sprite_portraits import Place as PortraitPlace
from shiny_egg.ui.sprite_portraits import Reading as PortraitReading
from shiny_egg.ui.sprite_portraits import SpritePortraits
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.uses import UseIndex
from shiny_egg.warps import Warp, WarpIndex, index_warps, relanded
from shiny_egg.workspace import Workspace
from yi_tools.advanced_level_settings import LevelSettings
from yi_tools.changer_tables import patched_ids
from yi_tools.layer1_changer import STOCK as LAYER_1_STOCK
from yi_tools.layer1_changer import Rows as Layer1Rows
from yi_tools.sprite_graphics_changer import Rows

#: Whether each of a level's groups shows, which grid does, and the canvas's
#: and the grid's colors: the person's, whatever the project.
GRID_KEY = "canvas/grid"
CANVAS_COLOR_KEY = "canvas/color"
GRID_COLOR_KEY = "canvas/grid-color"
#: How Camera Preview shows: its zoom, its snap and its mask.
CAMERA_ZOOM_KEY = "canvas/camera-zoom"
CAMERA_SNAP_KEY = "canvas/camera-snap"
CAMERA_MASK_KEY = "canvas/camera-mask"
#: Which autoscrollers' tracks show, a :class:`Tracks`.
AUTOSCROLLERS_KEY = "canvas/autoscrollers"

#: Behind the whole level, whatever of it is hidden, until the person picks
#: another.
CANVAS_COLOR = QColor(Qt.GlobalColor.black)

#: What a gesture refused while Render Only or Camera Preview is on says.
RENDER_ONLY_SAID = f"Render Only is on: press {RENDER_ONLY_KEY} to edit"
CAMERA_PREVIEW_SAID = f"Camera Preview is on: press {CAMERA_PREVIEW_KEY} to edit"


def shown_key(group: Group) -> str:
    """Where whether ``group`` shows is remembered: ``canvas/layer-1`` and
    the like."""
    return f"canvas/{group.value}"


def editing_key(kind: RecordKind) -> str:
    """Where how ``kind`` is edited is remembered: ``canvas/objects-editing``
    and ``canvas/sprites-editing``."""
    return f"canvas/{kind.value}-editing"


#: How long a level's sprite art may take to complete before the status bar
#: says it has, in seconds: anything quicker is seen arriving.
ART_NOTICE_S = 3.0

#: The seed of a level never rerolled.
SEED = 0
#: How many seeds draw differently: ``yi_tools.emu.game.seed_random`` takes a
#: word.
SEEDS = 0x10000


def next_seed(seed: int) -> int:
    """The seed a reroll gives a level drawn with ``seed``."""
    return (seed + 1) % SEEDS


def level_key(project: Project) -> str:
    """Where the level of the current tab in ``project`` is remembered, as
    hex."""
    return f"level/{project.name}"


def view_key(project: Project, level: int) -> str:
    """Where the view of ``level`` in ``project`` is remembered: its zoom and
    the picture pixel in its middle, joined by commas."""
    return f"view/{project.name}/{level:02X}"


def seed_key(project: Project, level: int) -> str:
    """Where the seed of ``level`` in ``project`` is remembered."""
    return f"seed/{project.name}/{level:02X}"


def start_key(project: Project, level: int) -> str:
    """Where the test start of ``level`` in ``project`` is remembered, as
    :func:`shiny_egg.play_start.to_text` leaves it."""
    return f"start/{project.name}/{level:02X}"


def tabs_key(project: Project) -> str:
    """Where the levels open in ``project`` are remembered, in tab order, as
    hex joined by commas."""
    return f"tabs/{project.name}"


class LevelPane(QTabWidget):
    #: The current tab's level, the tabs, the project or its stage map changed.
    level_changed = Signal()
    #: The current tab's zoom changed.
    zoom_changed = Signal(float)
    #: The current tab's editor changed, or another tab became current.
    changed = Signal()
    #: A part of the current tab's sprite art arrived.
    art_arrived = Signal()
    #: A test start was placed or taken away.
    start_changed = Signal()
    #: A sentence for the status bar, from any tab's editor.
    said = Signal(str)
    #: A sentence for the status bar that is an error, from any tab's editor
    #: (:attr:`LevelEditor.warned`).
    warned = Signal(str)
    #: A tab's notice over its canvas, for the status log only
    #: (:attr:`LevelTab.noticed`).
    noticed = Signal(str, object)
    #: How a :class:`RecordKind` is edited changed, to the :class:`Editing` given.
    editing_changed = Signal(object, object)
    #: Which autoscrollers' tracks show was set, on every tab or the current
    #: one.
    autoscrollers_set = Signal()
    #: The canvas's color or the grid's changed.
    colors_changed = Signal()
    #: Back or Forward may have somewhere else to go.
    trail_changed = Signal()
    #: Another workspace or none was set: :attr:`project_levels` is its.
    workspace_set = Signal()
    #: :attr:`stage_map` was replaced by one read again.
    stages_changed = Signal()
    #: :attr:`warps` was replaced by an index that differs.
    warps_changed = Signal()
    #: A tab's landmark asked for Project > World Map on the slot given.
    world_map_asked = Signal(int)
    #: A nickname in :attr:`nicknames` was set or removed.
    nicknames_changed = Signal()
    #: An area pick in hand on a tab's canvas was let go over the
    #: :class:`~shiny_egg.layer_area.Area` given (:attr:`LevelEditor.area_picked`).
    area_picked = Signal(object)
    #: A right-click on the current tab's canvas took a copy of the record
    #: given in hand (:attr:`LevelEditor.picked_up`).
    picked_up = Signal(object)
    #: Camera Preview was turned on or off: by View's row, or by Play
    #: Autoscroll starting or stopping.
    camera_preview_set = Signal(bool)
    #: Play Autoscroll started or stopped: whether it plays now.
    playing_set = Signal(bool)

    def __init__(
        self,
        build: Callable[[], object],
        make_supervisor: Callable[[Path], LevelSupervisor],
        settle: Callable[[int], bool],
        parent: QWidget | None = None,
    ) -> None:
        """``build`` builds the open project where the person can see it,
        telling the pane as :meth:`build_started` says; what it returns is
        not read. ``settle`` is asked
        before a level with unsaved edits closes: it saves or discards them
        and answers ``True``, or answers ``False`` to keep the tab."""
        super().__init__(parent)
        self._build = build
        self._settle = settle
        self._workspace: Workspace | None = None
        #: Follows the workspace's changes.
        self._following = WorkspaceFollower(self)
        #: The open project's stages, their levels and the others.
        self.stage_map = StageMap()
        #: The open project's nicknames, which name the tabs and the level
        #: picker's rows: never changed in place, but replaced by
        #: :meth:`set_nickname` and by another workspace, so a holder sees a
        #: change by identity.
        self.nicknames: Nicknames = {}
        #: Reads the stages off the UI thread.
        self._stages = Reader(self)
        #: The patch set the stages in use, or on their way, are read under,
        #: and the character table their names are spelled with.
        self._stages_set: Mapping[int, bytes] = {}
        self._stages_table = b""
        #: The disk's inputs changed while a build ran: the stages are read
        #: again once it lands (:meth:`_rom_built`).
        self._stages_owed = False
        #: The records last copied, each kind in stream order: every tab's to
        #: paste, and the project's, whose cartridge says what their IDs are.
        self.clipboard: tuple[Item, ...] = ()
        #: The open tabs by level.
        self._tabs: dict[int, LevelTab] = {}
        #: What :attr:`revertible` was last asked of, and its answer.
        self._revertible: tuple[tuple[Workspace, int, int], bool] | None = None
        #: The project's ROM is known to show its levels as they are on disk,
        #: the preview's sets laid over it and the levels saved since the
        #: build held (``needs_build_to_show``).
        self._current = False
        #: The levels saved since the build (:meth:`saved_since_build`), and
        #: each one's streams read from disk, until the disk's inputs change
        #: or a build lands.
        self._since: frozenset[int] | None = None
        self._since_held: dict[int, HeldLevel] = {}
        #: The custom sprites the ROM draws otherwise than the project has
        #: them, whose records every tab draws by their glyphs.
        self._unbuilt_sprites: frozenset[int] = frozenset()
        #: A picture is being shown, and its view not yet where it opens.
        self._landing = False
        #: The pane is arranging the tabs itself: a tab it selects is not
        #: loaded for being selected, and nothing is remembered yet.
        self._arranging = False
        #: The player's art every tab's test start is drawn with, once the
        #: emulator has drawn him.
        self._player: SpriteArt | None = None
        #: What each of the window's bare keys does on a canvas, by Qt key:
        #: every tab's editor's table (:meth:`bind_key`).
        self._keys: dict[int, Callable[[], object]] = {}
        #: The project's level files as Save would leave them, and every warp
        #: in them, which each tab draws the arrival markers of.
        self._files: ProjectLevels | None = None
        self.warps = WarpIndex()
        #: The world map's entrances and checkpoints, as Save would leave
        #: them, which each tab draws the landmarks of into its level; and
        #: the bytes of the files they were read from, or why they could
        #: not be.
        self.landmarks: tuple[Landmark, ...] = ()
        self._landmarks_read: tuple[object, ...] | str | None = None
        #: Whether the project has Advanced level settings on, which the
        #: landmarks' map arrivals need: read when a project opens and when
        #: its features change, not on every staged edit.
        self._arrivals_on = False
        #: The project's Sprite Graphics Changers, as Save would leave them
        #: (:mod:`shiny_egg.sprite_regions`), none while the table cannot be
        #: read; and whether the project has the feature on, read when
        #: :attr:`_arrivals_on` is.
        self.sprite_changers: Rows = sprite_regions.NO_ROWS
        self._changers_on = False
        #: Its Graphic/Palette Changers (:mod:`shiny_egg.bg1_regions`), the
        #: same way: the source's while the table cannot be read, and
        #: ``None`` with the feature off; and the command sprites the
        #: project's enabled sprite patches have, read when it opens, when
        #: its features change and when its inputs do.
        self.layer_1_changers: Layer1Rows | None = None
        self._patched: frozenset[int] = frozenset()
        #: Why each kind's table could not be read, by what the kind is
        #: called.
        self._changers_unread: dict[str, str] = {}
        #: Whether the project has Expandable levels on, which reads the
        #: tail: read when a project opens and when its features change,
        #: since asking the project reads its file.
        self._expandable = False
        #: The autoscroll tracks as Save would leave them, which every tab
        #: draws; ``None`` while they cannot be read. The bytes they were
        #: read from, or why they could not be; and a read after the moment's
        #: staging, which may stage one file of an edit before another.
        self.autoscroll: Autoscroll | None = None
        self._autoscroll_read: tuple[object, ...] | str | None = None
        self._autoscroll_later = WorkspaceFollower(self, self._index_autoscroll)
        #: Every use of every target in the project's levels, as Search has
        #: it: which levels place an autoscroller.
        self.use_index: UseIndex | None = None
        #: The tab Play Autoscroll drives, while it plays.
        self._playing: LevelTab | None = None
        #: Where the person has been in the project, for Back and Forward.
        self.trail = Trail()
        #: The level of the tab last made current: the one left when another
        #: is selected.
        self._shown: int | None = None
        #: The project's patch set, the part of it a picture depends on,
        #: which a load carries, and the set each open level's picture was
        #: loaded with: a change to that part shows them all again.
        self._previews = PreviewSet(self)
        self._previews.patches_changed.connect(self._follow_set)
        self._previews.changed.connect(self._show_again)
        self._previews.warned.connect(self.warned)
        #: The BG scroll rates' tables as the project has them and as its
        #: built ROM does; ``None`` with no built ROM.
        self._rates: tuple[bytes | None, bytes | None] = (None, None)
        #: How many builds have replaced the project's ROM.
        self._builds = 0
        #: A build of the project runs: between :meth:`build_started` and
        #: :meth:`rom_built` or :meth:`build_failed`.
        self._building = False
        #: View > Render Only and Camera Preview, on every tab, off as the
        #: window opens and never remembered.
        self.render_only = False
        self.camera_preview = False

        self.setTabsClosable(True)
        self.setMovable(True)
        self.setDocumentMode(True)
        #: For the window's status bar.
        self.position = QLabel()
        #: The tab and picture pixel the pointer is over, which
        #: :attr:`position` says.
        self._pointer: tuple[LevelTab, QPoint] | None = None
        self.budget = BudgetWatch(self, lambda: self.level)
        self.budget.warned.connect(self.warned)

        self.currentChanged.connect(self._selected)
        self.tabCloseRequested.connect(
            lambda index: self.close_level(self._at(index).level)
        )
        self.tabBar().tabMoved.connect(lambda _from, _to: self._remember())

        self._loader = LevelLoader(make_supervisor, self)
        self._loader.loaded.connect(self._loaded)
        self._loader.stale.connect(self._stale)
        self._loader.unbuilt.connect(self._unbuilt)
        self._loader.failed.connect(self._failed)
        self._loader.undrawn.connect(self._undrawn)
        self._loader.drawn.connect(self._drawn)
        self._loader.art_failed.connect(self._art_failed)
        self._loader.player.connect(self._player_drawn)
        self._loader.player_failed.connect(self._player_failed)
        #: The pictures of the object and sprite lists' rows.
        self.catalog_previews = CatalogPreviews(
            self._loader, lambda: self.catalog_basis, self, facts=self._level_facts
        )
        self.catalog_previews.set_base(self.canvas_color)
        self.changed.connect(self.catalog_previews.follow)
        self.level_changed.connect(self.catalog_previews.follow)
        # The art a generator is drawn by: that of what it spawns, alone.
        self.changed.connect(self._want_pictures)
        self.level_changed.connect(self._want_pictures)
        self.catalog_previews.pictured.connect(self._hand_pictures)
        #: Every normal sprite's picture in its home level, with or without
        #: a tab: the Sprites window's.
        self.sprite_portraits = SpritePortraits(
            self._loader, self.catalog_previews, self._portrait_place, self
        )
        self.workspace_set.connect(self.sprite_portraits.follow)
        self._previews.patches_changed.connect(self.sprite_portraits.follow)

    # -- what is open ----------------------------------------------------------

    @property
    def tab(self) -> LevelTab | None:
        """The current tab."""
        return self.currentWidget()

    def tab_of(self, level: int) -> LevelTab | None:
        """The tab ``level`` is open in."""
        return self._tabs.get(level)

    @property
    def open_levels(self) -> list[int]:
        """The levels open, in tab order."""
        return [self._at(index).level for index in range(self.count())]

    @property
    def level(self) -> int | None:
        """The level-data ID of the current tab, loaded or not."""
        return None if self.tab is None else self.tab.level

    @property
    def revertible(self) -> bool:
        """Whether the current tab's level, in the pane's own workspace, is
        other than the cartridge's: what Level > Revert Level puts back.
        Read from the files once for each of the workspace's revisions: the
        window asks on every change of selection."""
        if self.tab is None:
            return False
        asked = (self._workspace, self._workspace.revision, self.tab.level)
        if self._revertible is None or self._revertible[0] != asked:
            self._revertible = (asked, differs_from_stock(*asked[::2]))
        return self._revertible[1]

    @property
    def editor(self) -> LevelEditor | None:
        return None if self.tab is None else self.tab.editor

    @property
    def view(self) -> CanvasView | None:
        return None if self.tab is None else self.tab.view

    @property
    def canvas(self) -> Canvas | None:
        return None if self.tab is None else self.tab.canvas

    @property
    def loading(self) -> frozenset[int]:
        """The levels a load is on its way for."""
        return self._loader.awaited

    def shown(self, group: Group) -> bool:
        return load_bool_setting(shown_key(group), group.shown_by_default)

    @property
    def grid(self) -> Grid:
        return load_enum_setting(GRID_KEY, Grid.OFF)

    @property
    def canvas_color(self) -> QColor:
        """What every tab's level is drawn on: seen where Background Color
        is hidden."""
        return load_color_setting(CANVAS_COLOR_KEY, CANVAS_COLOR)

    @property
    def grid_color(self) -> QColor:
        return load_color_setting(GRID_COLOR_KEY, GRID_COLOR)

    def editing(self, kind: RecordKind) -> Editing:
        return load_enum_setting(editing_key(kind), Editing.ON)

    @property
    def autoscrollers(self) -> Tracks:
        """Which autoscrollers' tracks show on a tab that has none always
        shown (:attr:`LevelEditor.always_shown`)."""
        return load_enum_setting(AUTOSCROLLERS_KEY, Tracks.OFF)

    @property
    def camera_zoom(self) -> int:
        """The zoom Camera Preview pins the view to: one of
        :data:`CAMERA_ZOOMS`, as a stored one not among them is the
        default."""
        zoom = load_int_setting(CAMERA_ZOOM_KEY, CameraSettings.zoom)
        return zoom if zoom in CAMERA_ZOOMS else CameraSettings.zoom

    @property
    def camera_snap(self) -> Snap:
        return load_enum_setting(CAMERA_SNAP_KEY, CameraSettings.snap)

    @property
    def camera_mask(self) -> bool:
        return load_bool_setting(CAMERA_MASK_KEY, CameraSettings.mask)

    def bind_key(self, key: str, slot: Callable[[], object]) -> None:
        """Run ``slot`` on ``key``, a bare key such as ``"G"``, pressed on
        any tab's canvas: a bare key is the canvas's, and is never a shortcut
        that would fire while a text field has the keyboard."""
        sequence = QKeySequence(key)
        combination = sequence[0]
        if (
            sequence.count() != 1
            or combination.keyboardModifiers()
            or combination.key() in self._keys
        ):
            raise ValueError(f"{key!r} is not a bare key free on the canvas")
        self._keys[combination.key()] = slot

    @property
    def _project(self) -> Project:
        return self._workspace.project

    @property
    def workspace(self) -> Workspace | None:
        """The open project and its unsaved changes, which the panels read
        the project's other files through."""
        return self._workspace

    def _at(self, index: int) -> LevelTab:
        return self.widget(index)

    # -- the clipboard ---------------------------------------------------------

    def copy(self) -> None:
        """Hold the current tab's selected records, for any tab to paste."""
        self.clipboard = self.editor.held()
        self.said.emit(f"Copied {counted(self.clipboard)}")
        self.changed.emit()

    def cut(self) -> None:
        """Copy, then delete as a step of its own name."""
        self.copy()
        self.editor.delete("Cut")

    def copy_info(self) -> None:
        """Put the selected records in words on the system clipboard, for
        whoever debugs them; the editor's own clipboard is left as it is."""
        editor = self.editor
        QGuiApplication.clipboard().setText(editor.document.described(editor.selection))
        self.said.emit(f"Copied the details of {counted(editor.held())}")

    def paste(self) -> None:
        """Take the clipboard in hand in the current tab, less what that
        level's records cannot hold."""
        editor = self.editor
        fitting = editor.document.fitting(self.clipboard)
        left_out = [item for item in self.clipboard if item not in fitting]
        if fitting:
            editor.arm(fitting, "Paste")
        if left_out:
            self.warned.emit(
                f"{counted(left_out)} not pasted: too wide for this level's BG1 tileset"
            )

    def read_stages(self, project: Project) -> StageMap:
        """``project``'s stages, read off the UI thread while the caller
        waits, events handled meanwhile, under the stage tables' patch set
        of its files as saved: what an opened workspace, with nothing
        pending, shows of them. Raises what the reading raised. The caller
        keeps the person from acting while it waits."""

        def read() -> tuple[dict[int, bytes], StageMap]:
            gather = Gather(STAGE_TABLES)
            # A set that cannot be gathered is empty, and the workspace's own
            # gather says why.
            with suppress(PreviewError):
                gather.gather(project.read, project.rom if project.built else None)
            return gather.patches, read_stage_map(project, gather.patches)

        self._stages_table = project.read(STRINGS_TABLE)
        self._stages_set, stage_map = self._stages.wait_for(read)
        return stage_map

    @property
    def reading_stages(self) -> bool:
        """The stages are being read again."""
        return self._stages.reading

    def set_workspace(
        self, workspace: Workspace | None, stage_map: StageMap | None
    ) -> None:
        """Work in ``workspace``'s project, whose stages are ``stage_map``
        (:meth:`read_stages`): the tabs open in it last made again, only the
        current one asked for, the project built if its ROM is not current,
        and the emulator of the project before it closed. ``None`` and
        ``None`` leave the pane as it starts, with no project and no tabs."""
        self._following.follow(None)
        # A reading of the stages of the project before lands nowhere.
        self._stages.forget()
        self._loader.retire()
        self._previews.set_workspace(workspace)
        self.clipboard = ()
        self.trail.clear()
        self._arranging = True
        try:
            while self.count():
                self._drop(self._at(0))
            self._workspace = workspace
            self._current = False
            self._stages_owed = False
            self._forget_since()
            self._withhold()
            if workspace is None:
                self.stage_map = StageMap()
                self.nicknames = {}
                self._files = None
                self.use_index = None
                self._changers_on = False
                self._index_autoscroll()
            else:
                self.nicknames = workspace.project.nicknames
                self._following.follow(
                    workspace,
                    changed=self._workspace_changed,
                    inputs_changed=self._inputs_changed,
                )
                self._files = ProjectLevels(workspace)
                self.use_index = UseIndex(self._files)
                self._index_warps()
                self._arrivals_on = level_settings.feature_on(workspace)
                self._follow_features()
                self._index_landmarks()
                self._expandable = expandable(workspace.project)
                self._index_autoscroll()
                self._previews.regather()
                self._previews.gather_assets()
                self.stage_map = stage_map
                self._follow_set()
                self._reopen(workspace.project)
        finally:
            self._arranging = False
        self._index_changers()
        self._keep()
        self._followed()
        self._arrived()
        self.budget.set_workspace(workspace)
        self.workspace_set.emit()
        if self.tab is not None:
            self._load(self.tab, may_build=True)
        elif workspace is not None:
            self._loader.prepare(workspace.project, check=not self._current)

    def _reopen(self, project: Project) -> None:
        """Make again the tabs open in ``project`` last, the one current then
        current again."""
        hexes = {f"{level:02X}": level for level in level_ids(project)}
        remembered = load_str_setting(tabs_key(project))
        for name in remembered.split(",") if remembered else ():
            if name in hexes:
                self._add(hexes[name])
        chosen = self.tab_of(hexes.get(load_str_setting(level_key(project)), -1))
        if chosen is not None:
            self.setCurrentWidget(chosen)

    def open_level(self, level: int) -> None:
        """Show ``level`` of the open project in its tab, made if it has
        none, building the project first if its ROM is not current. Not a
        step on the trail: :meth:`go_to` is."""
        tab = self.tab_of(level)
        self._arranging = True
        try:
            if tab is None:
                tab = self._add(level)
                # Before its first load, which writes its warm-state file.
                self._keep()
            self.setCurrentWidget(tab)
        finally:
            self._arranging = False
        self._followed()
        self._load(tab, may_build=True)

    def reveal(
        self,
        level: int,
        objects: Iterable[int],
        sprites: Iterable[int],
        close: bool = False,
        exits: Iterable[int] = (),
        landmarks: Iterable[LandmarkKey] = (),
    ) -> None:
        """Go to ``level`` as :meth:`go_to` does, and select the records at
        ``objects``, indexes in its object stream, and ``sprites``, in its
        sprite stream, and the exits on ``exits``, screens, or the landmark
        of ``landmarks``, its key, the first brought into view: immediately when
        the level is loaded, else as its first picture lands. With
        ``close`` that record is put in the middle at ``JUMP_ZOOM``, or at
        the closer zoom the view has."""
        self._travel(
            level,
            lambda tab: tab.reveal(
                tuple(objects),
                tuple(sprites),
                close,
                tuple(exits),
                landmarks=tuple(landmarks),
            ),
        )

    def go_to(
        self,
        level: int,
        point: tuple[float, float] | None = None,
    ) -> None:
        """Go to ``level``, opening it as :meth:`open_level` does, with
        picture pixel ``point`` in the middle of its view at ``JUMP_ZOOM``,
        or at the closer zoom it has: immediately when it is loaded, else as its
        first picture lands. Without ``point`` the view stays. The one way
        the person goes to a level, and a step on the trail: the level picker,
        the Levels window, a search's reveal and a followed warp all come
        through here."""
        self._travel(level, lambda tab: point is not None and tab.centre_on(point))

    def _travel(self, level: int, arrive: Callable[[LevelTab], object]) -> None:
        """Leave the current place, open ``level``, ``arrive`` in its tab and
        step onto the trail where that leaves the view."""
        self._leave(self.level)
        self.open_level(level)
        arrive(self._tabs[level])
        self._arrived()

    def go_back(self) -> None:
        """Back to the place before this one on the trail, if any."""
        if self.trail.can_go_back:
            self._walk(self.trail.back)

    def go_forward(self) -> None:
        """Forward to the place a Back left, if any."""
        if self.trail.can_go_forward:
            self._walk(self.trail.forward)

    def _walk(self, step: Callable[[], Place | None]) -> None:
        """Note the view of where the person is, drop the places of levels
        the project no longer lists, and go where ``step`` moves the trail's
        cursor to: its level's tab, opened if closed, and its view."""
        current = self.trail.current
        if current is not None and current.level == self.level:
            self._leave(self.level)
        listed = set(level_ids(self._project))
        self.trail.retain(lambda place: place.level in listed)
        place = step()
        if place is not None:
            if place.level != self.level:
                self.open_level(place.level)
            if place.look is not None:
                zoom, x, y = place.look
                self._tabs[place.level].centre_on((x, y), zoom)
        self.trail_changed.emit()

    def _leave(self, level: int | None) -> None:
        """``level``'s tab is being left: the trail's current place is given
        its view as it is now, or, when the trail is not at that level, the
        place is stepped onto first."""
        tab = None if level is None else self._tabs.get(level)
        if tab is None:
            return
        here = Place(level, tab.aim)
        current = self.trail.current
        if current is None or current.level != level:
            self.trail.visit(here)
        elif here.look is not None:
            self.trail.update(here)

    def _arrived(self) -> None:
        """Step onto the trail at the current tab's place: nothing when it
        is the place the trail is at."""
        if self.tab is not None:
            self.trail.visit(Place(self.tab.level, self.tab.aim))
        self.trail_changed.emit()

    def step_level(self, by: int) -> None:
        """Make the tab ``by`` places along current, around the ends."""
        self.setCurrentIndex((self.currentIndex() + by) % self.count())

    def close_level(self, level: int) -> None:
        """Close ``level``'s tab, once its unsaved edits are saved or
        discarded: the person may keep the tab instead."""
        if self.unsaved(level) and not self._settle(level):
            return
        self._close([level])

    def close_staged(self, levels: Iterable[int]) -> None:
        """Close the tabs of ``levels`` that are open, asking nothing:
        something other than their editors staged those files (Project >
        Levels deleted them), so they hold no change of their own."""
        closed = [level for level in levels if level in self._tabs]
        if closed:
            self._close(closed)

    def _close(self, levels: Iterable[int]) -> None:
        """Close the tabs of ``levels``, asking nothing."""
        for level in levels:
            self._loader.forget(level)
            self._drop(self._tabs[level])
        self._keep()
        self._remember()
        self.level_changed.emit()

    def levels_changed(self) -> None:
        """The levels the project lists changed, as a features switch changes
        them: a level no longer listed has its tab closed as
        :meth:`close_level` closes it, and the stages are read again."""
        listed = set(level_ids(self._project))
        for level in [level for level in self._tabs if level not in listed]:
            self.close_level(level)
        self._reread_stages()
        self._files.relist()
        self._index_warps()
        was = self._arrivals_on
        self._arrivals_on = level_settings.feature_on(self._workspace)
        self._follow_features()
        self._index_landmarks()
        self._index_changers()
        self._expandable = expandable(self._project)
        self._index_autoscroll()
        if self._arrivals_on != was:
            # The documents carry their level's settings only while it is on,
            # given or dropped by the switch.
            for level, tab in self._tabs.items():
                if tab.editor.document is not None:
                    tab.editor.carry_settings(self._stored_settings(level))
        self.level_changed.emit()

    def reread(self, levels: Iterable[int]) -> None:
        """Open again, from their files as Save would leave them, the tabs of
        ``levels`` that are open: something other than their editors staged
        those files (Project > Levels). Each tab is made anew in its place,
        its document and undo history dropped, and the current one is asked
        for its picture."""
        reopened = [level for level in levels if level in self._tabs]
        if not reopened:
            return
        current = self.level
        self._arranging = True
        try:
            for level in reopened:
                index = self.indexOf(self._tabs[level])
                self._loader.forget(level)
                self._drop(self._tabs[level])
                self._add(level, index)
            self.setCurrentWidget(self._tabs[current])
        finally:
            self._arranging = False
        self._followed()
        if current in reopened:
            self._load(self.tab, may_build=False)

    def _add(self, level: int, index: int | None = None) -> LevelTab:
        """A tab for ``level``, at the end or at ``index``."""
        remembered = load_str_setting(view_key(self._project, level))
        look = tuple(map(float, remembered.split(","))) if remembered else None
        tab = LevelTab(level, self.canvas_color, look)
        tab.stored_settings = lambda: self._stored_settings(level)
        tab.view.viewed.connect(lambda: self._viewed(tab))
        tab.noticed.connect(self.noticed)
        for group in Group:
            tab.canvas.set_shown(group, self.shown(group))
        tab.editor.set_sprites_shown(self.shown(Group.SPRITES))
        for kind in RecordKind:
            tab.editor.set_editing(kind, self.editing(kind))
        tab.editor.set_autoscrollers(self.autoscrollers)
        tab.editor.window_keys = self._keys
        tab.editor.clock = self._workspace.clock
        tab.canvas.set_grid(self.grid.lattices(self.grid_color))
        self._set_modes(tab)
        tab.view.zoom_changed.connect(lambda zoom: self._zoomed(tab, zoom))
        tab.canvas.hovered.connect(lambda pixel: self._hovered(tab, pixel))
        editor = tab.editor
        editor.document_changed.connect(lambda: self._edited(tab))
        editor.changed.connect(lambda: self._editor_changed(tab))
        editor.reaching.connect(lambda: self._preview(tab))
        editor.said.connect(self.said)
        editor.warned.connect(self.warned)
        editor.start_asked.connect(lambda cell: self._start_asked(tab, cell))
        editor.editing_asked.connect(self.set_editing)
        editor.follow_asked.connect(self.go_to)
        editor.source_asked.connect(self._go_to_source)
        editor.sprite_asked.connect(
            lambda index: self.reveal(level, (), (index,), close=True)
        )
        editor.warp_asked.connect(self._edit_warp)
        editor.landmark_asked.connect(self._edit_landmark)
        editor.autoscroll_asked.connect(self._edit_autoscroll)
        editor.play_asked.connect(lambda start: self._play(tab, start))
        editor.world_map_asked.connect(self.world_map_asked)
        editor.area_picked.connect(self.area_picked)
        editor.picked_up.connect(self.picked_up)
        editor.set_arrivals(self.warps.into(level))
        editor.set_landmarks(into(self.landmarks, level))
        editor.set_autoscroll(self.autoscroll)
        tab.player = self._player
        tab.set_start(self.test_start(level))
        editor.withhold(self._unbuilt_sprites)
        tab.set_rates(self._rates[0])
        self._tabs[level] = tab
        if index is None:
            self.addTab(tab, "")
        else:
            self.insertTab(index, tab, "")
        self._title(tab)
        return tab

    def _keep(self) -> None:
        """Tell the emulator which levels have a tab: it keeps warm-state
        files for those alone (``docs/editor/canvas.md``, the tabs). Nothing
        with no project."""
        if self._workspace is not None:
            self._loader.keep(self._project, self._tabs)

    def _drop(self, tab: LevelTab) -> None:
        if tab is self._playing:
            self._stop_playing(STOPPED)
        del self._tabs[tab.level]
        self._previews.forget_drawn(tab.level)
        self.removeTab(self.indexOf(tab))
        tab.deleteLater()

    def _selected(self) -> None:
        """Another tab is current, or none is."""
        if self._arranging:
            return
        self._leave(self._shown)
        self._followed()
        self._arrived()
        if self.tab is not None:
            self._load(self.tab, may_build=False)
            self._pump(self.tab)

    def _followed(self) -> None:
        """Everything that shows the current tab, after it changed."""
        if self._playing is not None and self._playing is not self.tab:
            self._stop_playing(STOPPED)
        self._shown = self.level
        self._loader.prefer(self.level)
        self._hovered(None, None)
        self._remember()
        self.level_changed.emit()
        self.changed.emit()

    def _remember(self) -> None:
        if self._arranging or self._workspace is None:
            return
        save_str_setting(
            tabs_key(self._project),
            ",".join(f"{level:02X}" for level in self.open_levels),
        )
        if self.level is not None:
            save_str_setting(level_key(self._project), f"{self.level:02X}")

    def _title(self, tab: LevelTab) -> None:
        """The level's nickname or short name, and a ``*`` while it has
        unsaved edits; its long name, after any nickname, as the tooltip."""
        star = "*" if self.unsaved(tab.level) else ""
        tab.editor.set_names(LevelNames(self.stage_map, self.nicknames))
        index = self.indexOf(tab)
        name = short_name(self.stage_map, self.nicknames, tab.level)
        self.setTabText(index, f"{name}{star}")
        self.setTabToolTip(index, long_name(self.stage_map, self.nicknames, tab.level))

    def set_nickname(self, level: int, text: str) -> str:
        """Record ``text`` as ``level``'s nickname in the project, blank
        removing it, re-title the tabs, whose exits may lead to it, and say
        so (:attr:`nicknames_changed`); the nickname kept. Not an edit:
        written immediately, and no undo step. :attr:`nicknames` is replaced,
        the one held before left as it was."""
        name = self._workspace.project.set_nickname(level, text)
        nicknames = dict(self.nicknames)
        nicknames.pop(level, None)
        if name:
            nicknames[level] = name
        self.nicknames = nicknames
        for tab in self._tabs.values():
            self._title(tab)
        self.nicknames_changed.emit()
        return name

    def unsaved(self, level: int) -> bool:
        """Either of ``level``'s files as Save would leave it differs from
        the one on disk."""
        return any(
            self._workspace.unsaved_file(path) for path in level_files(level)
        ) or level_settings.tab_part_unsaved(self._workspace, level)

    # -- asking for a picture --------------------------------------------------

    def _load(self, tab: LevelTab, may_build: bool) -> None:
        """Ask for ``tab``'s picture if it needs one and none is on its way.
        A tab with one on its way may still be allowed to build."""
        if tab.level in self.loading:
            tab.may_build = tab.may_build or may_build
        elif tab.needs_load:
            tab.may_build = may_build
            self._request(tab)

    def _request(self, tab: LevelTab) -> None:
        """Ask for ``tab``'s level: its document redrawn when it has one,
        else the level opened from its file."""
        _, stream, sprites = self.held(tab.level)
        self._ask(
            tab.level,
            stream,
            tab.editor.document,
            check=not self._current,
            sprites=sprites,
        )
        tab.say(f"Loading level {label(tab.level)}...")

    def held(self, level: int) -> HeldLevel:
        """``level`` as the editor holds it: its tab's document when it has
        one, else its files as Save would leave them."""
        tab = self._tabs.get(level)
        document = None if tab is None else tab.editor.document
        if document is None:
            return HeldLevel(
                level,
                read_objects(self._workspace.read_file, level),
                read_sprites(self._workspace.read_file, level),
            )
        return HeldLevel(level, document.stream(), document.sprite_stream)

    @property
    def rom_current(self) -> bool:
        """Whether the project's ROM is known to show its levels as they are
        on disk, the preview's sets laid over it and the levels saved since
        the build held; when not, a load asks first
        (``shiny_egg.build.needs_build_to_show``)."""
        return self._current

    def saved_since_build(self) -> tuple[HeldLevel, ...]:
        """Every level whose file on disk is not the one the project's ROM
        was built from (``shiny_egg.build.levels_since_build``), ascending,
        each as :meth:`held` gives it: what a run holds besides the levels
        with unsaved edits, so it plays what is saved without a build. The
        levels are found, and each one's streams read, once until the disk's
        inputs change or a build lands; a level with a change pending is read
        as held each time. Empty for a build state that does not record its
        level files, whose ROM needs a build to show anything."""
        if self._since is None:
            found = levels_since_build(self._workspace.project)
            self._since = frozenset() if found is None else found
        pending = self._workspace.pending
        carried = []
        for level in sorted(self._since):
            if any(pending(path) for path in level_files(level)):
                carried.append(self.held(level))
                continue
            held = self._since_held.get(level)
            if held is None:
                held = self._since_held[level] = self.held(level)
            carried.append(held)
        return tuple(carried)

    def _forget_since(self) -> None:
        """The levels saved since the build are found again when next
        asked."""
        self._since = None
        self._since_held.clear()

    def _edited(self, tab: LevelTab) -> None:
        """A tab's document changed: hold its files for Save, each not when
        it is the saved file again, and redraw it by the loader alone; an
        edit that left what a picture depends on of the header and the
        objects as it was, of the sprites, the exits or the music, asks for
        the sprites' art alone."""
        document = tab.editor.document
        stream = document.stream()
        for path, data, read in (
            (object_file(document.level), stream, read_objects),
            (sprite_file(document.level), document.sprite_stream, read_sprites),
        ):
            # A blank level's file reads as the blank stream: opened and
            # undone back to it, it is the saved file again.
            if data == read(self._project.read, document.level):
                self._workspace.unstage(path)
            else:
                self._workspace.stage(path, data)
        if document.carries_settings:
            self._stage_settings(document)
        self._title(tab)
        changers = self._swaps(document)
        if (
            tab.snapshot is not None
            and tab.drawn_stream is not None
            and document.draws_as(tab.drawn_stream)
            and tab.drawn_changers == changers
            and tab.level not in self.loading
        ):
            # The header but its music, the records and the changers are as
            # drawn, whatever the exits and the other sprites: the picture
            # stands.
            tab.previewed = None
            self._pump(tab)
            return
        previewed, tab.previewed = tab.previewed, None
        if (
            previewed is not None
            and previewed[:2] == (stream, changers)
            and tab.level not in self.loading
        ):
            # The gesture ended where the loader last looked: no load.
            self._loader.forget(tab.level)
            if self._refused(tab, previewed[2]):
                return
            tab.show_picture(previewed[2], previewed[3], stream, document)
            tab.drawn_stream = stream
            tab.drawn_changers = changers
            # A preview of another set was dropped when the set changed.
            self._previews.drew(tab.level, self.picture_patches)
            self._pump(tab)
            if tab is self.tab:
                self.level_changed.emit()
        else:
            self._redraw(document)

    def _follow_settings(self) -> None:
        """Something other than their tabs wrote the levels' settings (the
        rings' population after a build, the records file reverted and
        saved): each open tab whose document carries others than the file now
        holds is read again from it, so it cannot write them back."""
        stale = [
            level
            for level, tab in self._tabs.items()
            if (document := tab.editor.document) is not None
            and document.carries_settings
            and (stored := self._stored_settings(level)) is not None
            and document.carrying(stored).stored_settings()
            != document.stored_settings()
        ]
        self.reread(stale)

    def _stage_settings(self, document: Level) -> None:
        """Hold ``document``'s part of its level's settings for Save in the
        records file; a file changed outside since its tab opened so that it
        cannot be read is said, and nothing is staged."""
        try:
            level_settings.stage_tab_part(self._workspace, document.stored_settings())
        except level_settings.LevelSettingsError as error:
            self.warned.emit(
                "The level's middle ring checkpoints, added music ID, pause menu "
                f"items and Rotating Doors' exits were not updated: {error}"
            )

    def _ask(
        self,
        level: int,
        stream: bytes,
        document: Level | None,
        check: bool,
        sprites: bytes,
    ) -> None:
        """Ask the loader to draw ``stream`` as ``level``: ``document``'s, or
        its file's when ``None``, with ``sprites``, its sprite stream.
        ``check`` asks first whether the ROM is current."""
        request = self._asking(level, stream, document, check=check, sprites=sprites)
        tab = self._tabs[level]
        tab.drawn_stream = stream
        tab.drawn_changers = request.changers
        self._loader.request(request)

    def _redraw(self, document: Level) -> None:
        """Ask the loader to draw ``document`` as it stands, of a ROM known
        to be current."""
        self._ask(
            document.level,
            document.stream(),
            document,
            check=False,
            sprites=document.sprite_stream,
        )

    def _asking(
        self,
        level: int,
        stream: bytes,
        document: Level | None,
        *,
        check: bool = False,
        sprites: bytes | None = None,
        preview: bool = False,
        art: bool = False,
        wanted: tuple[int, ...] = (),
        changed: Mapping[int, InEffect] = NO_CHANGES,
        bg2_rates: bytes = BUILT_RATES,
    ) -> Request:
        """A request for ``level`` of the project, with its seed and its
        world, and for a picture the changers of ``document``, else of
        ``sprites``: :class:`~shiny_egg.ui.level_loader.Request` says the
        rest."""
        if art:
            changers = ()
        elif document is not None:
            changers = self._swaps(document)
        else:
            changers = bg1_regions.stream_swaps(self.layer_1_changers, sprites)
        return Request(
            self._project,
            level,
            self.seed(level),
            stream,
            document,
            world=self.stage_map.world_of(level),
            check=check,
            preview=preview,
            sprites=sprites,
            art=art,
            wanted=wanted,
            changed=changed,
            bg2_rates=bg2_rates,
            patches=self.picture_patches,
            collision=self.shown(Group.COLLISION),
            changers=changers,
        )

    def _basis(self, tab: LevelTab) -> Basis:
        """What ``tab``'s sprite art is drawn of: the stream its picture is
        of, and its seed."""
        return tab.drawn_stream, self.seed(tab.level)

    def _bg2_rates(self, tab: LevelTab) -> bytes:
        """BG2's rates in the setting of ``tab``'s header, where the project's
        are not the built ROM's: what the art of the sprites they place is
        asked for under."""
        now, built = self._rates
        if now == built:
            return BUILT_RATES
        return edited_bg2_rates(now, built, tab.editor.document.field(SCROLL_RATE))

    def _pump(self, tab: LevelTab) -> None:
        """Ask for the next part of ``tab``'s sprite art, the records nearest
        the middle of its view first, once its picture stands and no part of
        it runs; the part waiting is replaced, so an edit or a scroll plans
        again. Only the current tab asks: another waits to be shown."""
        if (
            tab is not self.tab
            or self._landing
            or tab.needs_load
            or tab.drawn_stream is None
            or tab.level in self.loading
            or self._loader.drawing(tab.level)
        ):
            return
        document = tab.editor.document
        centre = None if tab.look is None else tab.view.centre
        changed, bg2_rates = self.past_changers(tab), self._bg2_rates(tab)
        wanted = tab.editor.art_plan.part(
            document.sprites, self._basis(tab), centre, changed, bg2_rates
        )
        if not wanted:
            self._loader.forget_art(tab.level)
            self._art_done(tab)
            return
        if tab.art_started is None:
            tab.art_started = monotonic()
        self._loader.request(
            self._asking(
                tab.level,
                tab.drawn_stream,
                document,
                sprites=document.sprite_stream,
                art=True,
                wanted=wanted,
                changed={
                    index: changed[placed.uid]
                    for index, placed in enumerate(document.sprites)
                    if placed.uid in changed
                },
                bg2_rates=bg2_rates,
            )
        )

    def _art_done(self, tab: LevelTab) -> None:
        """Every record of ``tab`` is drawn by its art: said once, when it
        took long enough to notice."""
        started, tab.art_started = tab.art_started, None
        if started is not None and monotonic() - started >= ART_NOTICE_S:
            self.said.emit(f"Level {label(tab.level)}: all sprites are drawn")

    def _preview(self, tab: LevelTab) -> None:
        """Ask what the level ``tab``'s gesture reaches for would stamp, of
        a ROM known to be the project's."""
        reached = tab.editor.reached
        if reached is None or tab.needs_load or not self._current:
            return
        if reached.placed == tab.editor.document.placed:
            # Only sprites would move: nothing the loader stamps changes.
            return
        self._loader.request(
            self._asking(tab.level, reached.stream(), reached, preview=True)
        )

    @property
    def catalog_basis(self) -> CatalogBasis | None:
        """What the lists' pictures are of: the current tab's level as its
        document stands, over the ROM and the part of the patch set a
        picture depends on; ``None`` with no picture: the lists draw nothing
        of a level the canvas does not draw."""
        editor = self.editor
        if editor is None or not editor.has_picture:
            return None
        return self._basis_of(editor.document)

    def _basis_of(self, document: Level) -> CatalogBasis:
        """What a list's pictures over ``document``'s level are of."""
        level = document.level
        return CatalogBasis(
            self._project,
            self._builds,
            level,
            self.stage_map.world_of(level),
            document.header,
            self.seed(level),
            self.picture_patches,
            document,
            self._previews.code_patches,
            self._previews.asset_patches,
        )

    def _level_facts(
        self, basis: CatalogBasis, read_unless: bytes | None
    ) -> FactsMeasure:
        """What makes ``basis``'s level's facts for the shared sprite
        pictures, on the loader's thread, of the workspace as it stands."""
        document = basis.document
        return FactsMeasure(
            self._workspace.view(),
            basis.level,
            basis.world,
            fields(document.header, document.header_bits),
            basis.project.rom,
            basis.code_patches,
            basis.asset_patches,
            rom_digest,
            read_unless,
        )

    def _portrait_place(self) -> PortraitPlace | None:
        """The open project as the sprite portraits are of it; ``None``
        with none, or while it is not built."""
        files = self._files
        if files is None or files.properties() is None:
            return None
        workspace = self._workspace
        # The custom sprites: a sprite's file is its custom sprite's.
        stamp = (
            workspace.revision,
            tuple(sorted(self.picture_patches.items())),
            tuple(sorted(sprite_catalog.customs().items())),
        )
        return PortraitPlace(self._project, self._builds, stamp, self._portrait_reading)

    def _portrait_reading(self) -> PortraitReading:
        """Each sprite's home and the basis of a home, as the workspace
        stands (:mod:`shiny_egg.sprite_home`)."""
        files, workspace = self._files, self._workspace
        files.check_stock()
        source = sprite_home.Source.read(workspace)
        placed = self.use_index.sprite_levels()
        sets = sprite_home.spritesets(source, files.read, files.levels())

        def census(id: int) -> tuple[int, ...]:
            return tuple(placed.get(id, ()))

        homes = sprite_home.homes(range(SPECIAL), sets, source.sprite_files, census)
        properties = files.properties()
        rom = self._project.rom
        return PortraitReading(
            homes,
            lambda level: self._basis_of(
                sprite_home.empty_level(source, files.read, level, properties)
            ),
            lambda: property_starts(rom),
            lambda id, file: sprite_home.home_for(id, file, sets, census),
        )

    def seed(self, level: int) -> int:
        """The seed ``level``'s random decorations are drawn with."""
        return load_int_setting(seed_key(self._project, level), SEED)

    def reroll(self) -> None:
        """Give the current tab's level the next seed and redraw it. Not an
        edit: the document, its history and the workspace are untouched."""
        tab = self.tab
        save_int_setting(
            seed_key(self._project, tab.level), next_seed(self.seed(tab.level))
        )
        self._redraw(tab.editor.document)
        self.catalog_previews.follow()
        self.said.emit("Rerolled decorations")

    # -- the test start --------------------------------------------------------

    def test_start(self, level: int) -> Start | None:
        """Where a test run of ``level`` starts; ``None`` for the level's own
        entrance."""
        return from_text(load_str_setting(start_key(self._project, level)))

    def place_start_mid_view(self) -> None:
        """Test > Place Test Start: R over the cell in the middle of the
        view, the menu having no pointer over the canvas."""
        x, y = self.view.centre
        self.editor.ask_start(cell_at(int(x), int(y)))

    def _start_asked(self, tab: LevelTab, cell: tuple[int, int]) -> None:
        """R over ``cell``: the player starts standing in it, or the test
        start goes away when its indicator is drawn over it. Not an edit: the
        document, its history and the workspace are untouched."""
        before = self.test_start(tab.level)
        x, y = cell
        if before is not None and cell in before.covers(self._player):
            start, said = None, "Test start removed"
        else:
            start = Start.standing_in(cell)
            if start is None:
                self.warned.emit(
                    f"No test start at cell {x}, {y}: it is above the level"
                )
                return
            said = f"Test start at cell {x}, {y}"
        save_str_setting(start_key(self._project, tab.level), to_text(start))
        tab.set_start(start)
        self.start_changed.emit()
        self.said.emit(said)

    def _player_drawn(self, player: SpriteArt) -> None:
        """The emulator drew the player: every test start is drawn with him."""
        self._player = player
        for tab in self._tabs.values():
            tab.set_player(player)

    def _player_failed(self, message: str) -> None:
        self.warned.emit(
            "The player could not be drawn with your changes, so the test start"
            f" shows him without them. {message}"
        )

    # -- the warps -------------------------------------------------------------

    @property
    def project_levels(self) -> ProjectLevels | None:
        """The workspace's one reader of its level files, which the warp
        index and the search read through; ``None`` with no project."""
        return self._files

    def _workspace_changed(self) -> None:
        """What is pending changed: the warps and the landmarks indexed
        again, the stages read again when the character table that spells
        their names changed, then the sources."""
        if self._workspace.read_file(STRINGS_TABLE) != self._stages_table:
            self._reread_stages(self._stages_saved, self._stages_saved_unread)
        self._index_warps()
        self._index_landmarks()
        self._index_changers()
        self._autoscroll_later.later()
        self._previews.sources_changed()
        self.sprite_portraits.follow()

    def _index_warps(self) -> None:
        """Read every warp in the project again, as Save would leave it, and
        hand each tab those into its level when they changed: a level whose
        files changed is parsed again, and an edit that left every exit as
        it was leaves :attr:`warps` the same object."""
        warps = index_warps(self._files)
        if warps == self.warps:
            return
        self.warps = warps
        for tab in self._tabs.values():
            tab.editor.set_arrivals(warps.into(tab.level))
        self.warps_changed.emit()

    def _edit_warp(self, warp: Warp, item: ScreenExit, verb: str) -> None:
        """An arrival marker changed ``warp``, of another level, to ``item``:
        a step of the project's history, made wherever that level is."""
        change = LandingChange(warp.source, warp.exit, item)
        problem = self._problem(change)
        if problem:
            raise ValueError(f"{verb} in level ${warp.source:02X}: {problem}")
        self._apply(change)
        self._workspace.history.record(change, verb)
        self.said.emit(self._named(change, verb))
        self.changed.emit()

    # -- the landmarks ---------------------------------------------------------

    def _index_landmarks(self) -> None:
        """Read the world map's entrances and checkpoints again where their
        files read otherwise, and hand each tab those into its level. Tables
        that cannot be read, or a file of them missing, are said by name,
        once, and none are drawn. The entrances carry their levels' map
        arrivals, read from the level settings while the feature is on;
        then the pages are left out, each middle ring's own checkpoint
        standing in, which each tab draws from its document."""
        workspace = self._workspace
        read = workspace.read_file
        found: tuple[Landmark, ...] = ()
        try:
            arrivals = level_settings.map_arrivals(workspace, self._arrivals_on)
            held: tuple[object, ...] | str = (
                *(read(path) for path in SOURCES),
                arrivals,
                self._arrivals_on,
            )
            if held == self._landmarks_read:
                return
            found = landmarks(
                world_map.read(read), arrivals, pages=not self._arrivals_on
            )
        except (OSError, ValueError) as error:
            held = failure_text(error, ValueError)
            if held != self._landmarks_read:
                self.warned.emit(f"The world map's entrances cannot be read: {held}")
        self._landmarks_read = held
        if found == self.landmarks:
            return
        self.landmarks = found
        for tab in self._tabs.values():
            tab.editor.set_landmarks(into(found, tab.level))

    def _follow_features(self) -> None:
        """Read whether the project has the changers, and which of their IDs
        its sprite patches have."""
        self._changers_on = custom_sprites.is_on(self._workspace.project)
        self._patched = (
            patched_ids(project_patches.enabled(self._project))
            if self._changers_on
            else frozenset()
        )

    def _index_changers(self) -> None:
        """Read both kinds of changer again. Where the Sprite Graphics
        Changers differ, the current tab asks the art of the records whose
        files or palette in effect did, and what follows the editor follows
        them; another tab asks when it is shown. Where the Graphic/Palette
        Changers do, the levels that place one that changed are drawn again
        (:meth:`_redraw_changed`). A table that cannot be read is said by
        name, once, and changes nothing."""
        rows = sprite_regions.NO_ROWS
        layer_1 = None
        if self._changers_on:
            rows = self._changers_read(
                f"{sprite_graphics_changers.NAME}s", sprite_regions.read_rows, rows
            )
            layer_1 = self._changers_read(
                f"{layer1_changers.NAME}s",
                lambda reads: bg1_regions.read_rows(reads, self._patched),
                LAYER_1_STOCK,
            )
        if layer_1 != self.layer_1_changers:
            self.layer_1_changers = layer_1
            self._redraw_changed()
        if rows == self.sprite_changers:
            return
        self.sprite_changers = rows
        if self.tab is not None:
            self._pump(self.tab)
            self.changed.emit()

    def _changers_read[T](
        self, called: str, read: Callable[[Workspace], T], unreadable: T
    ) -> T:
        """What ``read`` makes of a kind of changer's table, or
        ``unreadable``, the reason said when it is a new one."""
        try:
            rows = read(self._workspace)
        except (OSError, ValueError) as error:
            reason = failure_text(error, ValueError)
            if self._changers_unread.get(called) != reason:
                self._changers_unread[called] = reason
                self.warned.emit(f"The {called} cannot be read: {reason}")
            return unreadable
        self._changers_unread.pop(called, None)
        return rows

    def _swaps(self, document: Level) -> tuple[bg1_regions.Swap, ...]:
        """What ``document``'s Graphic/Palette Changers change, as the
        project has them."""
        return bg1_regions.swaps(
            self.layer_1_changers, (placed.sprite for placed in document.sprites)
        )

    def _redraw_changed(self) -> None:
        """The Graphic/Palette Changers' table changed: the current tab is
        drawn again where what its level's change did, and another such tab
        when it is next current. The sprites' art stays: it is captured with
        Layer 1 as the level's load leaves it."""
        for level, tab in self._tabs.items():
            if tab.drawn_stream is None:
                continue
            changers = bg1_regions.stream_swaps(
                self.layer_1_changers, self.held(level).sprites
            )
            if changers == tab.drawn_changers:
                continue
            self._loader.forget(level)
            tab.previewed = None
            if tab is not self.tab:
                tab.outdated = tab.snapshot is not None
            elif tab.editor.document is None or tab.outdated:
                self._request(tab)
            else:
                self._redraw(tab.editor.document)

    def past_changers(self, tab: LevelTab) -> Mapping[int, InEffect]:
        """What is in effect at each sprite record of ``tab``'s document
        where a changer makes it other than the level's own, by uid; none
        before the level has a picture, which says where it is entered."""
        if tab.snapshot is None:
            return NO_CHANGES
        return sprite_regions.past_changers(
            self.sprite_changers,
            self._workspace,
            tab.editor.document,
            tab.snapshot.entrance,
        )

    def _stored_settings(self, level: int) -> LevelSettings | None:
        """``level``'s settings, as Save would leave them, for its tab's
        document to carry while Advanced level settings is on;
        ``None`` while it is off, or while the records file cannot be read,
        whose reason the level pane's gather says in the status bar."""
        if not level_settings.feature_on(self._workspace):
            return None
        try:
            settings = level_settings.read_settings(self._workspace)
        except level_settings.LevelSettingsError:
            return None
        return level_settings.tab_part(settings, level)

    def _edit_landmark(self, after: Landmark) -> None:
        """A tab's landmark is to be ``after``: a step of the project's
        history, named as the World Map window names it, or for an
        entrance's map arrival :data:`~shiny_egg.level_settings.ARRIVAL_LABEL`,
        A ring's checkpoint is its tab's own edit."""
        before = next(mark for mark in self.landmarks if mark.key == after.key)
        if after.map_arrival != before.map_arrival:
            level_settings.set_map_arrival(
                self._workspace, after.level, after.map_arrival
            )
            self.said.emit(level_settings.ARRIVAL_LABEL)
        else:
            edit_files(
                self._workspace, edited(self._workspace.read_file, after), after.step
            )
            self.said.emit(after.step)
        self.changed.emit()

    # -- the autoscroll tracks --------------------------------------------------

    def _index_autoscroll(self) -> None:
        """Read the autoscroll tracks again where their files read
        otherwise, and hand them to each tab. Tables that cannot be read are
        said, once, and no track is drawn."""
        self._autoscroll_later.cancel()
        workspace = self._workspace
        found: Autoscroll | None = None
        if workspace is None:
            self._autoscroll_read = None
        else:
            read = workspace.read_file
            tail = self._expandable
            held: tuple[object, ...] | str = (tail, *autoscroll.inputs(read, tail))
            if held == self._autoscroll_read:
                return
            try:
                found = autoscroll.read(read, tail)
            except AutoscrollError as error:
                held = str(error)
                if held != self._autoscroll_read:
                    self.warned.emit(f"The autoscroll tracks cannot be read: {held}")
            self._autoscroll_read = held
        self.autoscroll = found
        for tab in self._tabs.values():
            tab.editor.set_autoscroll(found)

    def _edit_autoscroll(self, model: Autoscroll, label: str) -> None:
        """A tab's autoscroll edit: the tracks are to be ``model``, a step
        of the project's history called ``label``. A model the files cannot
        hold is said, and nothing is made."""
        try:
            autoscroll.edit(self._workspace, model, label)
        except AutoscrollError as error:
            self.warned.emit(f"{label}: {error}")
            return
        self._index_autoscroll()
        self.said.emit(label)
        self.changed.emit()

    def _play(self, tab: LevelTab, start: PlayFrom) -> None:
        """Play ``start``'s run on ``tab``'s view in Camera Preview, turned
        on if it is off."""
        model = self.autoscroll
        if start.number is None:
            x, y = start.cell
            camera = parallax.camera_at(
                x * CELL_SIDE + CELL_SIDE / 2, y * CELL_SIDE + CELL_SIDE / 2
            )
            run = CameraRun.from_camera(model, start.sprite, *camera)
        else:
            run = CameraRun.at_rest(model, start.sprite, start.number)
        if not self.camera_preview:
            self.set_camera_preview(True)
        self._playing = tab
        tab.play(run).ended.connect(self._stop_playing)
        self.playing_set.emit(True)

    @property
    def playing(self) -> bool:
        """Play Autoscroll drives a tab's view: the current tab's, since
        another tab stops it."""
        return self._playing is not None

    def stop_autoscroll(self) -> None:
        """Stop Play Autoscroll as Escape does."""
        self._playing.playback.interrupt()

    def _stop_playing(self, said: str) -> None:
        """Stop Play Autoscroll, if it plays, the view left where the camera
        was, turn Camera Preview off and say ``said``."""
        tab, self._playing = self._playing, None
        if tab is None:
            return
        tab.stop_playing()
        self.playing_set.emit(False)
        self.said.emit(said)
        self.set_camera_preview(False)

    # -- undo ------------------------------------------------------------------

    def _tab_history(self) -> History[Level] | None:
        """The current tab's history, while it has a document."""
        editor = self.editor
        return None if editor is None else editor.history

    def _tab_first(self, back: bool) -> bool | None:
        """Whether the next undo (``back``) or redo crosses the current
        tab's step rather than the project's: the newer to undo, the older
        to redo. ``None`` with neither."""
        tab = self._tab_history()
        mine = None if tab is None else (tab.undo_at if back else tab.redo_at)
        history = self._workspace.history if self._workspace else None
        project = None
        if history is not None:
            project = history.undo_at if back else history.redo_at
        return walks_first(mine, project, back)

    @property
    def can_undo(self) -> bool:
        return self._tab_first(back=True) is not None

    @property
    def can_redo(self) -> bool:
        return self._tab_first(back=False) is not None

    @property
    def undo_label(self) -> str:
        """What Undo crosses; ``""`` with nothing to."""
        first = self._tab_first(back=True)
        if first is None:
            return ""
        return (
            self._tab_history().undo_label
            if first
            else self._workspace.history.undo_label
        )

    @property
    def redo_label(self) -> str:
        first = self._tab_first(back=False)
        if first is None:
            return ""
        return (
            self._tab_history().redo_label
            if first
            else self._workspace.history.redo_label
        )

    def undo(self) -> None:
        self._walk_history(back=True)

    def redo(self) -> None:
        self._walk_history(back=False)

    def _walk_history(self, back: bool) -> None:
        """Cross the step :meth:`_tab_first` picks. A project step whose
        change no longer applies is dropped instead, and the status bar says
        why."""
        first = self._tab_first(back)
        if first is None:
            return
        if first:
            if back:
                self.editor.undo()
            else:
                self.editor.redo()
            return
        history = self._workspace.history
        change = history.peek_undo().inverse() if back else history.peek_redo()
        change = level_settings.rebased(change, self._workspace)
        named = self._named(change, history.undo_label if back else history.redo_label)
        problem = self._problem(change)
        if problem:
            if back:
                history.discard_undo()
            else:
                history.discard_redo()
            done = "undone" if back else "redone"
            self.warned.emit(f"{named} can no longer be {done}: {problem}")
        else:
            self._apply(change)
            if back:
                history.undo()
            else:
                history.redo()
            self.said.emit(walked(back, named))
        self.changed.emit()

    def _named(self, change: Change, label: str) -> str:
        """``label`` and, for a landing, the level it is in."""
        if isinstance(change, LandingChange):
            name = short_name(self.stage_map, self.nicknames, change.level)
            return f"{label} in {name}"
        return label

    def _problem(self, change: Change) -> str:
        """Why ``change`` cannot be made as the project stands; ``""`` when
        it can."""
        workspace = self._workspace
        if isinstance(change, TypingMarker):
            return ""
        if isinstance(change, FilesChange):
            moved, changed = change.moved(workspace.read_file)
            if not moved:
                return ""
            if not changed:
                return (
                    f"{', '.join(path.as_posix() for path in moved)} changed since then"
                )
            names = ", ".join(
                short_name(self.stage_map, self.nicknames, level) for level in changed
            )
            return f"level{'s' if len(changed) > 1 else ''} {names} changed since then"
        if isinstance(change, ScrollNicknameChange):
            applies = change.applies(workspace.project)
            return "" if applies else "the nickname changed since then"
        editor = self._documented(change.level)
        if editor is not None:
            applies = editor.lands(change.before)
        else:
            applies = self._relanded(change) is not None
        return "" if applies else "the exit changed since then"

    def _apply(self, change: Change) -> None:
        """Make ``change``, which :meth:`_problem` found nothing against: in
        the files, and the open tabs of its levels following. A
        :class:`TypingMarker` changes nothing here: its window puts its
        field back as the history removes it."""
        if isinstance(change, TypingMarker):
            return
        if isinstance(change, FilesChange):
            apply_files(self._workspace, change)
            self.follow_files(change.levels)
            return
        if isinstance(change, ScrollNicknameChange):
            change.apply(self._workspace.project)
            return
        editor = self._documented(change.level)
        if editor is not None:
            # Staged as an edit of the tab is, by its document_changed.
            editor.reland(change.before, change.after)
            return
        self._workspace.put(object_file(change.level), self._relanded(change))
        # A tab still loading was asked for the file before it.
        self.reread([change.level])

    def _documented(self, level: int) -> LevelEditor | None:
        """``level``'s tab's editor, while it has a document."""
        tab = self._tabs.get(level)
        if tab is None or tab.editor.document is None:
            return None
        return tab.editor

    def _relanded(self, change: LandingChange) -> bytes | None:
        """``change.level``'s object file with ``change`` made, as Save
        would leave it; ``None`` when its exit is not ``change.before``."""
        properties = self._files.properties()
        if properties is None:
            raise ValueError("a landing is changed only once the project is built")
        return relanded(
            self._workspace.read_file(object_file(change.level)),
            properties,
            change.before,
            change.after,
        )

    def follow_files(self, levels: Iterable[int]) -> None:
        """Something other than their editors staged ``levels``' files (the
        Levels window, or an undo of what it did): the open tab of a level
        now blank is closed, any other made anew from its files."""
        levels = list(levels)
        gone = [
            level for level in levels if blank_level(self._workspace.read_file, level)
        ]
        self.close_staged(gone)
        self.reread([level for level in levels if level not in gone])

    def _go_to_source(self, level: int, screen: int) -> None:
        """Go to the exit on ``screen`` of ``level``, centered on its screen,
        and select it."""
        self.go_to(level, middle(screen_box(screen)))
        self._tabs[level].reveal((), (), exits=(screen,))

    # -- the ROM ---------------------------------------------------------------

    def _inputs_changed(self) -> None:
        """Something the project is built from changed on disk, so its ROM
        may not show it, even with the preview's sets: the next load asks.
        The tabs' titles are compared with the files again, the levels saved
        since the build found again when asked, the stages read again, which
        a saved exit may regroup (:meth:`_stages_saved`), once a build that
        runs has landed, and the asset set gathered again."""
        self._current = False
        self._forget_since()
        if self.stage_map.stages:
            if self._building:
                # The ROM is being replaced; _rom_built reads them.
                self._stages_owed = True
            else:
                self._reread_stages(self._stages_saved, self._stages_saved_unread)
        for tab in self._tabs.values():
            self._title(tab)
        self._follow_settings()
        self._follow_features()
        self._index_changers()
        self._withhold()
        self._previews.gather_assets()
        self.sprite_portraits.follow()

    @property
    def builds(self) -> int:
        """How many builds have replaced the project's ROM: what is counted
        of the ROM before is not of this one."""
        return self._builds

    def build_started(self) -> None:
        """A build of the project runs: nothing is asked of the loader's
        thread until it ends in :meth:`rom_built` or :meth:`build_failed`,
        one of which the window calls whatever happens."""
        if self._building:
            raise RuntimeError("a build was started while one runs")
        self._building = True
        self._loader.hold()

    def _build_ended(self) -> None:
        self._building = False
        self._loader.release()

    def build_failed(self) -> None:
        """The build failed or was canceled, and its dialog has said so:
        what waits to ask whether the ROM is current is dropped, since it
        would only ask for the build again, and the current tab, if it has
        no picture to show, says it needs the build. Nothing builds again
        until asked."""
        try:
            self._loader.drop_checks()
            tab = self.tab
            if tab is not None and tab.needs_load and tab.level not in self.loading:
                tab.say(
                    f"Level {label(tab.level)} is not shown: build the project first.",
                    Kind.ERROR,
                )
        finally:
            self._build_ended()

    def rom_built(self, rebuilt: bool) -> None:
        """A build left the project's ROM current. One that ``rebuilt`` it
        replaced the file the emulator has open, so every picture drawn, or
        on its way, is of the old one: the current tab is loaded again, the
        others when they are next selected. The stages are read again from a
        rewritten ROM, or a first one, or under a set that moved their tables,
        and the titles follow them; the current tab is loaded once they land,
        in the world they give it. What the build held is sent then. A level
        budget that waited on a build is read again."""
        try:
            self._rom_built(rebuilt)
        finally:
            self._build_ended()

    def _withhold(self) -> None:
        """Draw the sprites whose custom sprite file or sprite patches
        changed since the build by their glyphs in every tab: the ROM draws
        them otherwise (:func:`shiny_egg.custom_sprites.unbuilt`)."""
        project = None if self._workspace is None else self._workspace.project
        self._unbuilt_sprites = (
            frozenset()
            if project is None
            else custom_sprites.unbuilt(project, project_patches.listed(project))
        )
        for tab in self._tabs.values():
            tab.editor.withhold(self._unbuilt_sprites)

    def _rom_built(self, rebuilt: bool) -> None:
        self._current = True
        self._forget_since()
        self._populate_checkpoints()
        self._withhold()
        # A first ROM, or another, has the property table the exits are read by.
        self._index_warps()
        # Against the new ROM: empty, or the edits not saved before it. The
        # stages are read under it, never under the set of the ROM before.
        shown = self._previews.built(rebuilt)
        self._follow_rates()
        self.budget.built()
        rereading = (
            rebuilt
            or not self.stage_map.stages
            or self._set_moved()
            or self._stages_owed
        )
        self._stages_owed = False
        if rereading:
            self._reread_stages()
        if rebuilt:
            self._loader.rom_replaced()
            self._builds += 1
        if rebuilt or shown:
            self._outdate()
        if self.tab is None:
            if rebuilt:
                # The build vouched for the ROM: no check.
                self._loader.prepare(self._project, check=False)
        elif not rereading:
            self._load(self.tab, self.tab.may_build)

    def _populate_checkpoints(self) -> None:
        """A project switched on before it was built, its rings not yet
        given theirs, has them given the stock game's once a
        build left a ROM to read them by, written to disk as switching the
        feature on writes them (:func:`~shiny_egg.ring_population.populate`).
        On a first build no tab has a document yet; one that has is read
        again (:meth:`_follow_settings`)."""
        workspace = self._workspace
        if not ring_population.owed(workspace):
            return
        if ring_population.populate(workspace, read_stage_map(self._project, {})):
            self._follow_settings()
            self.said.emit(ring_population.POPULATED)

    def _reread_stages(
        self,
        landed: Callable[[StageMap], None] | None = None,
        unread: Callable[[Exception], None] | None = None,
    ) -> None:
        """Read the stages again off the UI thread, under the project's patch
        set; the map in use stays until the new one lands, and
        ``landed``, :meth:`_stages_read` by default, takes it, or ``unread``,
        :meth:`_stages_unread`, why not. Only the newest reading lands."""
        project, patches = self._project, self._previews.patches
        # The names are spelled with the table pending, read off the thread
        # from a view that nothing changes.
        view = self._workspace.view()
        self._stages_set = patches
        self._stages_table = view.read_file(STRINGS_TABLE)
        self._stages.ask(
            lambda: read_stage_map(project, patches, view.read_file),
            landed or self._stages_read,
            unread or self._stages_unread,
        )

    def _stages_saved(self, stage_map: StageMap) -> None:
        """The stages read after the disk's inputs changed: taken as
        :meth:`_stages_read` takes them when they differ from the map in use;
        else nothing, so a plain save asks for no load."""
        if stage_map != self.stage_map:
            self._stages_read(stage_map)

    def _stages_saved_unread(self, error: Exception) -> None:
        """The stages could not be read after the disk's inputs changed: the
        map in use stays, and the status bar says why; nothing is loaded."""
        self.warned.emit(
            f"The level names could not be updated: {failure_text(error, OSError)}"
        )

    def _set_moved(self) -> bool:
        """Whether the project's patch set gives the tables the stages are
        read by other bytes than the set they were read under."""
        shown = self._previews.tables_shown
        return shown(STAGE_TABLES, self._stages_set) != shown(
            STAGE_TABLES, self._previews.patches
        )

    def _follow_set(self) -> None:
        """The project's patch set changed: the stages are read again when
        it moved the tables they are read by (:meth:`_set_moved`), and the
        BG scroll rates followed; not for a change anywhere else."""
        if self._set_moved():
            self._reread_stages()
        self._follow_rates()

    def _follow_rates(self) -> None:
        """Where the BG scroll rates moved, Camera Preview scrolls by them on
        every tab, and the current tab asks the art of the sprites they
        place again (:data:`~shiny_egg.sprite_art.SCROLLED_BY_BG2`), if its
        level's own changed; another tab asks when it is shown."""
        previews = self._previews
        rates = tuple(
            None if shown is None else shown[0]
            for shown in (
                previews.tables_shown((SCROLL_RATES,), patches)
                for patches in (previews.patches, {})
            )
        )
        if rates == self._rates:
            return
        self._rates = rates
        for tab in self._tabs.values():
            tab.set_rates(rates[0])
        if self.tab is not None:
            self._pump(self.tab)

    def _stages_read(self, stage_map: StageMap) -> None:
        """Use ``stage_map`` from now on, when it differs from the map in
        use: the tabs' titles and whoever names levels told, and a tab whose
        level it puts in another world loaded again."""
        if stage_map != self.stage_map:
            before, self.stage_map = self.stage_map, stage_map
            for tab in self._tabs.values():
                self._title(tab)
                if before.world_of(tab.level) != stage_map.world_of(tab.level):
                    # Its picture, drawn or on its way, is of the other world.
                    self._outdate_tab(tab)
            self.stages_changed.emit()
            self.level_changed.emit()
        self._load_current()

    def _stages_unread(self, error: Exception) -> None:
        """The stages could not be read again: the map in use stays, and
        the status bar says why."""
        self._stages_saved_unread(error)
        self._load_current()

    def _load_current(self) -> None:
        if self.tab is not None:
            self._load(self.tab, self.tab.may_build)

    def _outdate(self) -> None:
        """Every picture drawn, or on its way, is of what the emulator showed
        before: each tab is loaded again when it is next current, its art
        asked again."""
        for tab in self._tabs.values():
            self._outdate_tab(tab)
        self.catalog_previews.follow()
        self.sprite_portraits.follow()

    def _show_again(self) -> None:
        """The part of the patch set a picture depends on changed: every
        picture is of the set before, and the current tab is loaded again.
        That load may build only in place of one on its way that
        might, as a project's opening load is when its asset set lands."""
        tab = self.tab
        may_build = tab is not None and tab.level in self.loading and tab.may_build
        self._outdate()
        if tab is not None:
            self._load(tab, may_build)

    def _outdate_tab(self, tab: LevelTab) -> None:
        """``tab``'s picture, drawn or on its way, is not to be shown: it is
        loaded again when next current, its art asked again."""
        self._loader.forget(tab.level)
        tab.outdated = tab.snapshot is not None
        tab.previewed = None
        tab.editor.art_plan.outdate()

    @property
    def patches(self) -> dict[int, bytes]:
        """The project's patch set, which a test run carries and the stages
        are read under: a load carries :attr:`picture_patches`, the part a
        picture depends on. It is the ASM data the project's files, as Save
        would leave them, hold and its built ROM does not, over the list of
        level settings the next build writes, over what it writes of its
        graphics and tilemap files (``docs/editor/preview.md``)."""
        return self._previews.patches

    @property
    def picture_patches(self) -> dict[int, bytes]:
        """The part of :attr:`patches` a picture depends on
        (:attr:`PreviewSet.drawn_set`), which every load carries: a tab's, a
        count's, and those the lists' pictures and the portraits are of."""
        return self._previews.drawn_set

    @property
    def loader(self) -> LevelLoader:
        """The loader, for an asker with no tab: Level > Statistics' counts
        are heard on its signals."""
        return self._loader

    def ask_count(
        self,
        level: int,
        stream: bytes,
        measure: Callable[[LevelSnapshot], object],
        key: object = None,
    ) -> None:
        """Load ``level`` from ``stream`` with no tab, as a tab would load it,
        and answer what ``measure`` makes of its snapshot on the loader's
        thread (:class:`~shiny_egg.ui.level_loader.CountAsk`)."""
        self._loader.ask_count(
            CountAsk(
                self._project,
                level,
                self.stage_map.world_of(level),
                self.seed(level),
                stream,
                self.picture_patches,
                measure,
                key,
            )
        )

    def drawn_patches(self, level: int) -> Mapping[int, bytes] | None:
        """The patch set ``level``'s picture was loaded with; ``None``
        before its first picture."""
        return self._previews.drawn_patches(level)

    def drawn_data(self, level: int, table: SourceTable) -> bytes | None:
        """``table``'s bytes as ``level``'s picture was loaded with them;
        ``None`` before its first picture, or with no built ROM."""
        return self._previews.drawn_data(level, table)

    @property
    def gathering_assets(self) -> bool:
        """The asset set asked for has not landed yet."""
        return self._previews.gathering_assets

    @property
    def preview_set(self) -> PreviewSet:
        """The project's patch set and its parts, whose asset refusal the
        editor windows show while it stands."""
        return self._previews

    def _stale(self, request: Request) -> None:
        tab = self._tabs[request.level]
        if self._building:
            # The build that runs covers it: its rom_built loads the current
            # tab, its build_failed says why it is not shown, and another
            # tab loads when selected. Until then it shows what it showed.
            tab.say("")
            return
        if not tab.may_build:
            tab.say(
                f"Build the project to show level {label(request.level)}: choose "
                f"the level on the toolbar, or use File > Build."
            )
            return
        # The window calls rom_built on success, which loads the current
        # tab, and build_failed otherwise, which says why it is not shown; a
        # tab that is not current any more waits for its selection.
        self._build()

    def _unbuilt(self, project: Project) -> None:
        """``project`` was opened with no tab and its ROM is not current: it
        is built, unless it is no longer the open one, a tab has opened
        since, whose own load builds it, or a build already runs."""
        if (
            self._workspace is not None
            and self._workspace.project is project
            and self.tab is None
            and not self._building
        ):
            # A failed or canceled build is not tried again: rom_built,
            # which prepares anew, is called only on success.
            self._build()

    # -- an answer -------------------------------------------------------------

    def _loaded(
        self, request: Request, snapshot: LevelSnapshot, picture: Picture
    ) -> None:
        tab = self._tabs[request.level]
        if request.preview:
            tab.previewed = (request.stream, request.changers, snapshot, picture)
            tab.editor.show_reached(request.document, snapshot.footprints)
            return
        if request.check:
            # Only a load that asked vouches for the ROM: a redraw after a
            # save did not.
            self._current = True
        if request.document is not None and request.document is tab.editor.document:
            if snapshot.off_grid is not None and tab.editor.pull_in(snapshot.off_grid):
                # Shifted back toward the grid, and asked for again.
                return
            if self._refused(tab, snapshot):
                # Taken back, and the level before it asked for again.
                return
        # The view scrolls as the picture lands: the parts wait until it has.
        self._landing = True
        try:
            tab.show_picture(
                snapshot, picture, request.stream, request.document, request.sprites
            )
        finally:
            self._landing = False
        self._previews.drew(tab.level, request.patches)
        self._pump(tab)
        if tab is self.tab:
            self.level_changed.emit()
        if self._pointer is not None and self._pointer[0] is tab:
            # The screen's page and what is under the pointer follow the load.
            self._hovered(*self._pointer)

    @staticmethod
    def _refused(tab: LevelTab, snapshot: LevelSnapshot) -> bool:
        """Whether the edit that made ``tab``'s document, which ``snapshot``
        is a picture of, was taken back (:meth:`LevelEditor.refuse`): it
        used up the level's screen pages, and the picture before it, the one
        shown, had not. The picture shown stays, and the document before the
        edit is drawn again unless it is of that."""
        if snapshot.pages_spent is None:
            return False
        shown = tab.snapshot
        if shown is not None and shown.pages_spent is not None:
            return False
        return tab.editor.refuse(snapshot.pages_spent)

    def _drawn(self, request: Request, art: tuple) -> None:
        """What the game drew for a part of the request's document's sprite
        records: laid on the canvas, and the next part asked."""
        tab = self._tabs[request.level]
        tab.editor.show_art(
            request.document,
            request.wanted,
            art,
            (request.stream, request.seed),
            request.changed,
            request.bg2_rates,
        )
        # The properties panel says whether a selected sprite is hidden until
        # woken; a part without one leaves the panel be.
        sprites = request.document.sprites
        if tab.editor.selection & {sprites[index].uid for index in request.wanted}:
            self._editor_changed(tab)
        if tab is self.tab:
            self.art_arrived.emit()
        self._pump(tab)

    def _art_failed(self, request: Request, message: str) -> None:
        """The parts that arrived stay, the rest are drawn as they are and
        not asked again until they or the objects change, and the status bar
        says why."""
        tab = self._tabs[request.level]
        tab.art_started = None
        if tab.drawn_stream is not None:
            tab.editor.art_plan.give_up(
                tab.editor.document.sprites,
                self._basis(tab),
                self.past_changers(tab),
                self._bg2_rates(tab),
            )
        self.warned.emit(
            f"Level {label(request.level)}: some sprites could not be drawn and"
            f" are shown by their numbers. {message}"
        )

    def _failed(self, request: Request, message: str) -> None:
        if request.preview:
            # The gesture goes untinted; ended, its redraw says why.
            return
        tab = self._tabs[request.level]
        # The picture is not of that stream: the next edit loads again.
        tab.drawn_stream = None
        name = label(request.level)
        if request.document is None:
            tab.say(f"Level {name} could not be shown. {message}", Kind.ERROR)
        else:
            tab.say(
                f"Level {name} could not be redrawn. {message} The edit is kept "
                f"but not shown: undo removes it.",
                Kind.ERROR,
            )

    def _undrawn(
        self, request: Request, tables: LevelTables, mode: int, message: str
    ) -> None:
        """The worker does not draw the level's mode. A first load opens the
        level from its files with no picture; a redraw of a tab with none
        leaves its notice; a redraw of one with a picture fails as
        :meth:`_failed` says."""
        tab = self._tabs[request.level]
        if request.document is None:
            tab.drawn_stream = None
            tab.show_undrawn(tables, mode, request.stream, request.sprites)
            if tab is self.tab:
                self.level_changed.emit()
        elif tab.snapshot is None:
            tab.drawn_stream = None
        else:
            self._failed(request, message)

    # -- the view --------------------------------------------------------------

    def set_shown(self, group: Group, shown: bool) -> None:
        save_bool_setting(shown_key(group), shown)
        for tab in self._tabs.values():
            tab.canvas.set_shown(group, shown)
            if group is Group.SPRITES:
                tab.editor.set_sprites_shown(shown)
            elif group is Group.COLLISION and shown:
                tab.draw_collision()

    def set_render_only(self, on: bool) -> None:
        """Paint every tab's level as the game draws it and nothing of the
        editor's, no gesture editing it, or not."""
        self.render_only = on
        self._set_all_modes()

    def set_camera_preview(self, on: bool) -> None:
        """Show on every tab the game's screen at the camera centered on the
        middle of the view, the zoom pinned and no gesture editing the
        level, or not. Turning it off stops Play Autoscroll."""
        if not on:
            self._stop_playing(STOPPED)
        changed = on != self.camera_preview
        self.camera_preview = on
        self._set_all_modes()
        if changed:
            self.camera_preview_set.emit(on)

    def set_camera_zoom(self, zoom: int) -> None:
        """Pin every tab's view to ``zoom`` in Camera Preview, and remember
        it. Play Autoscroll stops first, since the zoom scrolls the view."""
        self._stop_playing(STOPPED)
        save_int_setting(CAMERA_ZOOM_KEY, zoom)
        self._set_all_modes()

    def set_camera_snap(self, snap: Snap) -> None:
        """Snap every tab's Camera Preview camera by ``snap``, and remember
        it."""
        save_enum_setting(CAMERA_SNAP_KEY, snap)
        self._set_all_modes()

    def set_camera_mask(self, mask: bool) -> None:
        """Mask, or dim, every tab's canvas outside Camera Preview's frame,
        and remember it."""
        save_bool_setting(CAMERA_MASK_KEY, mask)
        self._set_all_modes()

    def _set_all_modes(self) -> None:
        for tab in self._tabs.values():
            self._set_modes(tab)

    def _set_modes(self, tab: LevelTab) -> None:
        """Hand ``tab`` the view modes, and the lock they put on editing."""
        locked = (
            RENDER_ONLY_SAID
            if self.render_only
            else CAMERA_PREVIEW_SAID
            if self.camera_preview
            else None
        )
        camera = (
            CameraSettings(self.camera_zoom, self.camera_snap, self.camera_mask)
            if self.camera_preview
            else None
        )
        tab.set_modes(self.render_only, camera, locked)

    def set_grid(self, grid: Grid) -> None:
        save_enum_setting(GRID_KEY, grid)
        self._rule()

    def set_canvas_color(self, color: QColor) -> None:
        """Draw every tab's level on ``color``, and remember it."""
        save_color_setting(CANVAS_COLOR_KEY, color)
        for tab in self._tabs.values():
            tab.set_base(color)
        self.catalog_previews.set_base(color)
        self.colors_changed.emit()

    def set_grid_color(self, color: QColor) -> None:
        """Rule every tab's grid in ``color``, and remember it."""
        save_color_setting(GRID_COLOR_KEY, color)
        self._rule()
        self.colors_changed.emit()

    def _rule(self) -> None:
        """Hand every tab the grid as the settings say."""
        lattices = self.grid.lattices(self.grid_color)
        for tab in self._tabs.values():
            tab.canvas.set_grid(lattices)

    def set_editing(self, kind: RecordKind, editing: Editing) -> None:
        """Edit ``kind`` as ``editing`` says on every tab, and remember it."""
        save_enum_setting(editing_key(kind), editing)
        for tab in self._tabs.values():
            tab.editor.set_editing(kind, editing)
        self.editing_changed.emit(kind, editing)

    def set_autoscrollers(self, shown: Tracks) -> None:
        """Show the autoscrollers' tracks ``shown`` says on every tab, none
        always shown any more, and remember it."""
        save_enum_setting(AUTOSCROLLERS_KEY, shown)
        for tab in self._tabs.values():
            tab.editor.set_autoscrollers(shown)
        self.autoscrollers_set.emit()

    def show_autoscroller(self, uid: int) -> None:
        """Always show the track of the current tab's autoscroller record
        ``uid``, alone, on that tab; not remembered."""
        self.editor.set_always_shown(uid)
        self.autoscrollers_set.emit()

    def _viewed(self, tab: LevelTab) -> None:
        """Remember where ``tab``'s view is, while it is a tab of the
        project: one being closed still scrolls."""
        look = tab.look
        if tab is self.tab:
            self._pump(tab)
        if look is not None and self._tabs.get(tab.level) is tab:
            save_str_setting(
                view_key(self._project, tab.level),
                ",".join(repr(float(part)) for part in look),
            )

    def _zoomed(self, tab: LevelTab, zoom: float) -> None:
        if tab is self.tab:
            self.zoom_changed.emit(zoom)

    def _want_pictures(self) -> None:
        """Ask for the art of what the current tab's generators spawn, and
        hand it what has arrived."""
        editor = self.editor
        if editor is None or editor.document is None:
            return
        self.catalog_previews.want(
            all_pictured(placed.sprite.id for placed in editor.document.sprites)
        )
        self._hand_pictures()

    def _hand_pictures(self) -> None:
        """Give the current tab the sprites' art alone arrived over its
        basis."""
        tab = self.tab
        if tab is not None and tab.pictures is not self.catalog_previews.pictures:
            tab.set_pictures(self.catalog_previews.pictures)

    def _editor_changed(self, tab: LevelTab) -> None:
        if tab is self.tab:
            self.changed.emit()

    def _hovered(self, tab: LevelTab | None, pixel: QPoint | None) -> None:
        """What is under ``pixel`` of ``tab``'s picture, its cell, its
        screen and that screen's page; nothing where ``pixel`` is ``None``."""
        if pixel is None:
            self._pointer = None
            self.position.setText("")
            return
        self._pointer = (tab, QPoint(pixel))
        x, y = cell_at(pixel.x(), pixel.y())
        screen = screen_of(x, y)
        text = f"Cell {x}, {y}   Screen ${screen:02X}"
        if tab.snapshot is not None:
            text += f"   {page_text(tab.snapshot.screens[screen])}"
        under = tab.editor.described_at((pixel.x(), pixel.y()))
        self.position.setText(f"{under}   {text}" if under else text)

    # -- the end ---------------------------------------------------------------

    def close_emulator(self) -> None:
        """End the emulator and the thread it is asked on, waiting for both.
        A gesture's rest is stopped first: run out after this, it would ask
        for a preview and start a thread nothing ends."""
        for tab in self._tabs.values():
            tab.editor.rest.stop()
        self.catalog_previews.close()
        self.sprite_portraits.close()
        self._loader.close()
        self._stages.close()
        self._previews.close()
        self.budget.end()
