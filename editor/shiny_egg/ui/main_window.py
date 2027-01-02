"""The main window and the project it works in.

**The game data and a project are required before the window shows**
(:meth:`require_setup`), so everything after construction can assume both.
File > Close Project is the one exception: it leaves the window empty, as it
starts, under the modal project chooser, which ends with a project open or the
window closed. The project is open as a
:class:`~shiny_egg.workspace.Workspace`, which holds the changes not yet saved;
the window keeps the flows around it. Save writes them, and anything that would
replace or close the project or close the window asks Save / Discard / Cancel
first. Closing one level's tab asks the same of that level's changes alone.

Build and the three exports assemble what is on disk, through one
:class:`~shiny_egg.ui.build_dialog.BuildDialog`; with unsaved changes they ask
Save / Discard / Cancel, where Discard leaves the changes out of this build
and keeps them. Closing Project > Features, Project > Patches or Project >
Sprites runs that same Build when the project asks for other features,
patches or custom sprites than its cartridge was built with; a build that
leaves two patches writing the same
bytes says so. File > Import ROM writes what a person accepts of a
foreign image (:mod:`~shiny_egg.ui.rom_import_dialog`), opens the project
again so every window reads it, builds it and checks the build. Opening a
project does not build it; it reads the project's stages off the UI thread,
the window taking no input until they land.

The center is a :class:`~shiny_egg.ui.level_pane.LevelPane`, a tab per open
level, which owns the emulator: the window gives it the workspace and the
build, tells it when the ROM is built, and closes its emulator as the window
closes. The Edit rows, the toolbar
(:class:`~shiny_egg.ui.main_bar.MainBar`), the object and sprite lists, the
properties panel, the minimap, Level > Level Header, Level > Level Graphics,
Level > Custom Tiles and Level > Exits Map follow the current tab; the
Search dock follows the workspace. Panels > Reset Layout puts the docks back
as the window first lays them out.

Project > Memory Map, Project > Files, Project > Levels, Project > BG Scroll
Settings, Project > Palettes, Project > Graphics, Project > Tilemaps,
Project > World Map, Project > Title Screen, Project > Strings,
Project > Sprites, Level > Level Header, Level > Level Graphics, Level >
Custom Tiles and Level > Exits Map are modeless windows the window keeps,
each closed with the project, and so is the editor window opened from them
(Tilemap Editor in Tiles, Pixel Editor in Pixels), whose edits are staged as
every other window's and whose undo is its own. All but the Level Header,
Level Graphics and Custom Tiles, made with the window, are made as first
asked for and kept in :attr:`project_windows`.
Panels > Status Log, also the status bar's button, is kept for the session:
every sentence :meth:`_say` shows, and every tab's notice, is recorded in
:attr:`status_log` with its kind. The Test menu is
:class:`~shiny_egg.ui.testing.Testing`'s, whose session ends with the project
and when a build replaces the ROM.

Every modal goes through a method -- :meth:`_alert`, :meth:`_ask_to_save`,
:meth:`_confirm`, :meth:`_choose_export`, :meth:`_extract_assets` -- or a dialog's
``ask``/``run``, so the tests replace them rather than block on one.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QMainWindow,
    QTabWidget,
    QWidget,
)

from shiny_egg import (
    APP_NAME,
    changer_kinds,
    custom_sprites,
    level_settings,
    patches,
    project_upgrade,
    ring_population,
    sprite_graphics_changers,
)
from shiny_egg.build import Build, as_switched, disown
from shiny_egg.built_symbols import lacking
from shiny_egg.crash import CrashReport
from shiny_egg.editor_settings import ThumbnailSize
from shiny_egg.emu import EmulatorSupervisor, PlaySupervisor
from shiny_egg.export import (
    PATCH_SUFFIX,
    Exported,
    ExportError,
    export,
    export_patch,
    put,
    suffix,
)
from shiny_egg.graphics import GraphicsError, GraphicsFile
from shiny_egg.graphics_rows import NO_USAGE
from shiny_egg.layer_area import Area, LayerArea
from shiny_egg.level_icons import LevelIcons
from shiny_egg.level_usage import revert
from shiny_egg.levels import label, level_files
from shiny_egg.nicknames import long_name, short_name
from shiny_egg.play_request import TitleRun
from shiny_egg.project import Project, ProjectError, projects, projects_root
from shiny_egg.setup import Readiness, assets_ready, readiness
from shiny_egg.source_files import Kind as DataKind
from shiny_egg.stages import StageMap
from shiny_egg.status_log import Entry, Kind, StatusLog
from shiny_egg.tilemap_layers import EditRequest
from shiny_egg.ui import menus
from shiny_egg.ui.area_pick_mode import AreaPickMode
from shiny_egg.ui.audio_window import AudioWindow
from shiny_egg.ui.audition_player import AuditionPlayer
from shiny_egg.ui.backup_dialog import BackupDialog, Backups
from shiny_egg.ui.build_dialog import BuildDialog
from shiny_egg.ui.canvas import ZOOM_STEPS
from shiny_egg.ui.catalog_previews import Listing
from shiny_egg.ui.crash_dialog import CrashDialog
from shiny_egg.ui.custom_tiles_panel import TITLE as CUSTOM_TILES_TAB
from shiny_egg.ui.custom_tiles_panel import CustomTilesPanel
from shiny_egg.ui.custom_tiles_window import TAKE_SAYING, CustomTilesWindow
from shiny_egg.ui.editor_settings_dialog import EditorSettingsDialog
from shiny_egg.ui.editor_settings_dialog import preferences as editor_preferences
from shiny_egg.ui.editor_window import EditorWindow
from shiny_egg.ui.exit_map_window import ExitMapWindow
from shiny_egg.ui.extract_dialog import ROM_FILTER, ExtractDialog
from shiny_egg.ui.features_dialog import FeaturesDialog
from shiny_egg.ui.gradient_window import GradientWindow
from shiny_egg.ui.graphics_window import PNG_FILTER, GraphicsWindow
from shiny_egg.ui.header_dialog import HeaderDialog
from shiny_egg.ui.help_dialogs import AboutDialog, ShortcutGuide, shortcut_sections
from shiny_egg.ui.intro_check import IntroCheck
from shiny_egg.ui.level_editing import PICK_AREA
from shiny_egg.ui.level_graphics_window import LevelGraphicsWindow
from shiny_egg.ui.level_loader import LevelSupervisor
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.level_stats_window import LevelStatsWindow
from shiny_egg.ui.levels_dialog import LevelsDialog, TargetPicker, duplicate_asking
from shiny_egg.ui.main_bar import MainBar
from shiny_egg.ui.memory_map_dialog import MemoryMapDialog
from shiny_egg.ui.messages import (
    Choice,
    ask_to_save,
    bring_forward,
    confirm,
    failure_text,
    offer,
    warn,
    warn_aside,
)
from shiny_egg.ui.minimap import Minimap
from shiny_egg.ui.object_panel import ObjectPanel
from shiny_egg.ui.palette_window import ALL_TAB, LEVEL_TAB, PaletteWindow
from shiny_egg.ui.patches_dialog import PatchesDialog
from shiny_egg.ui.play_controller import RunSupervisor
from shiny_egg.ui.project_dialog import ChooseProjectDialog, NameDialog, reveal_projects
from shiny_egg.ui.project_windows import ProjectWindows, W
from shiny_egg.ui.properties_panel import PropertiesPanel
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.render import png_bytes
from shiny_egg.ui.report_source import ReportSource
from shiny_egg.ui.rom_import_dialog import (
    PlanDialog,
    ResultDialog,
    check_build,
    read_plan,
    write_plan,
)
from shiny_egg.ui.scroll_window import ScrollWindow
from shiny_egg.ui.search_panel import SearchPanel
from shiny_egg.ui.settings import (
    load_bytes_setting,
    load_folder_setting,
    load_str_setting,
    save_bytes_setting,
    save_enum_setting,
    save_folder_setting,
    save_str_setting,
)
from shiny_egg.ui.side_buttons import SideButtons
from shiny_egg.ui.source_files_window import SourceFilesWindow
from shiny_egg.ui.sprite_panel import SpritePanel
from shiny_egg.ui.sprites_window import SpritesWindow
from shiny_egg.ui.status_log_view import StatusLogButton, StatusLogWindow
from shiny_egg.ui.stock_dialog import StockDialog
from shiny_egg.ui.strings_window import StringsWindow
from shiny_egg.ui.testing import Testing, external_emulator
from shiny_egg.ui.theme import THEME_KEY, Theme, apply_theme
from shiny_egg.ui.tilemap_window import TilemapWindow
from shiny_egg.ui.title_screen_window import TitleScreenWindow
from shiny_egg.ui.update_check import UpdateCheck
from shiny_egg.ui.validation_panel import ValidationPanel
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.ui.world_map_window import WorldMapWindow
from shiny_egg.ui.yoshi_window import YoshiWindow
from shiny_egg.uses import Target, target_of
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace, saved
from yi_tools.patches import PatchError

#: The project last worked in, preselected the next time.
PROJECT_KEY = "project/current"
#: The folder the last ROM was exported to: where a built cartridge goes is a
#: habit, and nowhere near the projects folder.
EXPORT_KEY = "export/folder"
PATCH_FILTER = "BPS patches (*.bps);;All files (*)"
#: The folder the last ROM imported was chosen from.
IMPORT_ROM_KEY = "import-rom/folder"
#: The window's frame, and where its docks and toolbar sit.
GEOMETRY_KEY = "window/geometry"
STATE_KEY = "window/state"
#: The docks' arrangement :data:`STATE_KEY` holds: a state saved under another
#: is not restored, so a change of docks starts from the default layout.
LAYOUT_VERSION = 4

#: What Discard means before the work is replaced or closed: the changes are
#: lost.
REPLACING = "Discarded changes are lost."
#: Said when an area pick is let go and Project > Graphics cannot read it:
#: the window closed, or reading its catalog again.
AREA_UNREAD = (
    "The level area was not opened: Project > Graphics no longer shows this "
    "level. Pick the area again."
)
#: What Discard means before a build, which reads the overlay off disk: the
#: changes are left out of this build and kept.
BUILDING = "If you discard them, the build leaves them out; they stay unsaved."
#: Offered after an Import Image the level shows only once built
#: (:meth:`MainWindow.offer_build`).
IMPORTED = (
    "The imported picture shows in the level once the project is saved and built."
)
IMPORTED_DETAIL = "Saving writes every unsaved change in the project."
SAVE_AND_BUILD = "Save and Build"
NOT_NOW = "Not Now"
#: What Discard means before an import, which writes into the project as
#: saved and opens it again: the changes are lost once it imports.
IMPORTING = "The import starts from the saved project, so discarded changes are lost."

#: Milliseconds a status-bar line shows: a pane's passing sentence, and the
#: outcome of a project flow (open, close, save, build, export).
SAID_MS = 4000
DONE_MS = 6000


def exported_text(written: Exported) -> str:
    """What the status bar says once ``written`` has landed: it and the
    files beside it, each with its size, and its tracks as one with their
    count and their bytes."""
    files = [
        f"{path.name} - {path.stat().st_size:,} bytes"
        for path in (written.path, *written.beside)
    ]
    if written.tracks:
        size = sum(path.stat().st_size for path in written.tracks)
        files.append(f"{quantity(len(written.tracks), 'track')} - {size:,} bytes")
    return f"Exported {', '.join(files)}"


def file_names(paths: Sequence[Path]) -> str:
    """``paths``, overlay-relative, by name, or by path where two share one."""
    shared = Counter(path.name for path in paths)
    return ", ".join(
        path.name if shared[path.name] == 1 else path.as_posix() for path in paths
    )


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.resize(1280, 800)
        self._workspace: Workspace | None = None
        #: The changers' tables the catalog was made from
        #: (:meth:`_read_changers`).
        self._changer_tables: tuple[bytes, ...] | None = None
        #: Whether the project has Custom sprites on, as the catalog was last
        #: made: an edit does not read the project's file again.
        self._changers_on = False
        # Follows the workspace's changes.
        self._following = WorkspaceFollower(self)
        # A project's stages are being read for it to open: see use_project.
        self._opening = False
        # A build's dialog is up: see build_project.
        self._building = False
        # The project's windows are being closed with it: see
        # _sprites_closed.
        self._closing_windows = False
        #: Project > Memory Map, Levels, Palettes and the others, and the two
        #: editors: made as first asked for, closed with the project.
        self.project_windows = ProjectWindows(lambda: self._workspace)
        # Reads a build's patch conflicts: see _say_patch_conflicts.
        self._conflicts = Reader(self)
        # Backs the open project up: see docs/editor/backups.md.
        self.backups = Backups(self)
        self.backups.warned.connect(self._warn)
        self.level_pane = LevelPane(
            lambda: self.build_project(),
            self._make_supervisor,
            self._settle_level,
        )
        self.setCentralWidget(self.level_pane)
        # Both on the left, in the order added: the lists over the minimap.
        # The two lists and the custom tiles' legend are tabs of one dock,
        # so they cannot be parted.
        self.object_panel = ObjectPanel(self.level_pane)
        self.sprite_panel = SpritePanel(self.level_pane)
        self.custom_tiles_panel = CustomTilesPanel(self.level_pane)
        self.list_tabs = QTabWidget()
        self.list_tabs.setDocumentMode(True)
        self.list_tabs.addTab(self.object_panel, "Objects")
        self.list_tabs.addTab(self.sprite_panel, "Sprites")
        self.list_tabs.addTab(self.custom_tiles_panel, CUSTOM_TILES_TAB)
        self.custom_tiles_panel.offer_changed.connect(self._offer_custom_tiles)
        self._offer_custom_tiles()
        self.custom_tiles_panel.wanted.connect(
            lambda: self.list_tabs.setCurrentWidget(self.custom_tiles_panel)
        )
        left, right = (
            Qt.DockWidgetArea.LeftDockWidgetArea,
            Qt.DockWidgetArea.RightDockWidgetArea,
        )
        self.list_dock = self._dock(
            "Objects and Sprites", "lists-dock", self.list_tabs, left
        )
        self.minimap = Minimap()
        self.minimap_dock = self._dock("Minimap", "minimap-dock", self.minimap, left)
        #: The current level's statistics and findings, which Level >
        #: Statistics and the Validation dock show, read while either shows.
        self.report_source = ReportSource(self.level_pane, self)
        # A tab of the minimap's dock, behind it.
        self.validation_panel = ValidationPanel(self.level_pane, self.report_source)
        self.validation_dock = self._dock(
            "Validation", "validation-dock", self.validation_panel, left
        )
        self.validation_dock.visibilityChanged.connect(
            self.validation_panel.set_in_view
        )
        self.tabifyDockWidget(self.minimap_dock, self.validation_dock)
        # Saved with the default layout, so Reset Layout puts it in front too.
        self.minimap_dock.raise_()
        self.properties_panel = PropertiesPanel(self.level_pane)
        self.properties_panel.strings_asked.connect(self.show_in_strings)
        self.properties_panel.slot_asked.connect(self.show_message_slot)
        self.properties_panel.sprite_asked.connect(self.show_in_sprites)
        self.properties_dock = self._dock(
            "Properties", "properties-dock", self.properties_panel, right
        )
        # Under the properties.
        self.search_panel = SearchPanel(self.level_pane)
        self.search_dock = self._dock("Search", "search-dock", self.search_panel, right)
        for panel in (self.object_panel, self.sprite_panel):
            panel.sought.connect(self.find_uses)
        self._size_thumbnails()
        self.level_pane.catalog_previews.serve(Listing.OBJECTS, self.object_panel)
        self.level_pane.catalog_previews.serve(Listing.SPRITES, self.sprite_panel)
        self.statusBar().addPermanentWidget(self.level_pane.position)
        # What the status bar said this session, and its window and button.
        self.status_log = StatusLog()
        self.status_log.on_recorded(self._recorded)
        self._status_log_window = StatusLogWindow(self.status_log, self)
        self.status_log_button = StatusLogButton()
        self.status_log_button.opened.connect(self.view_status_log)
        self.statusBar().addPermanentWidget(self.status_log_button)
        # The Test menu's session and window.
        self.testing = Testing(
            self.level_pane,
            lambda: self.project,
            self._make_play_supervisor,
            lambda: self.build_project() is not None,
            self._say,
            self,
        )
        self.testing.emulator_changed.connect(self._sync)
        self.level_pane.level_changed.connect(self.testing.landed)
        self.level_pane.changed.connect(self.testing.changed)
        self.level_pane.start_changed.connect(self.testing.changed)
        self.menu_actions = menus.build(self)
        # The one audition, which Project > Audio and the header's Music row
        # share: the last Play wins, either Stop stops.
        self.audition = AuditionPlayer(self)
        # Level > Level Header, kept for the window's life: see view_header.
        self._level_header = HeaderDialog(self.level_pane, self.audition, self)
        self._level_header.scroll_requested.connect(self.edit_scroll_setting)
        # A header edit is an undo step.
        self._undoable(self._level_header)
        # Level > Level Graphics, kept alike: see view_level_graphics.
        self._level_graphics = LevelGraphicsWindow(self.level_pane, self)
        self._level_graphics.features_requested.connect(self.edit_features)
        self._level_graphics.build_offered.connect(self.offer_build)
        self._level_graphics.edit_requested.connect(self.edit_pixels)
        self._level_graphics.tilemap_requested.connect(self.edit_tilemap)
        # A choice of file, and a tileset edit, is an undo step.
        self._undoable(self._level_graphics)
        # Level > Custom Tiles, kept alike: see view_custom_tiles. Each of
        # its edits is an undo step.
        self._custom_tiles = CustomTilesWindow(self.level_pane, self)
        self._custom_tiles.features_requested.connect(self.edit_features)
        self._custom_tiles.place_requested.connect(lambda: bring_forward(self))
        self._custom_tiles.cell_wanted.connect(self.pick_cell)
        self._undoable(self._custom_tiles)
        # The tab's legend opens the window, and the two keep one collision
        # view.
        legend = self.custom_tiles_panel
        legend.opened.connect(self.edit_custom_tile)
        legend.window_requested.connect(self.view_custom_tiles)
        legend.collision.toggled.connect(self._custom_tiles.collision.setChecked)
        self._custom_tiles.collision.toggled.connect(legend.collision.setChecked)
        #: Who takes the next area pick let go on the canvas: Project >
        #: Graphics' Edit Level Area, or Custom Tiles' Take from Level.
        self._area_for: Callable[[Area], None] = self.edit_area
        # Level > Exits Map, kept for the window's life: see view_exit_map.
        self._exit_map = ExitMapWindow(self.level_pane, self)
        self._exit_map.warned.connect(self._warn)
        self.main_bar = MainBar(self.menu_actions, self.level_pane, self)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.main_bar)
        # Not offered by the window's context menu: it is the only bar.
        self.main_bar.toggleViewAction().setVisible(False)
        picker = self.main_bar.picker
        picker.chosen.connect(self.level_pane.go_to)
        self.level_pane.nicknames_changed.connect(self._sync)
        self.main_bar.zoom.activated.connect(
            lambda row: self.level_pane.view.set_zoom(ZOOM_STEPS[row])
        )
        self.level_pane.zoom_changed.connect(self.main_bar.zoom.set_zoom)
        # Camera Preview pins the zoom: the zoom rows and box are off.
        self.menu_actions.camera_preview.toggled.connect(self._sync)
        self.level_pane.level_changed.connect(self._sync)
        self.level_pane.changed.connect(self._sync)
        self.level_pane.trail_changed.connect(self._sync)
        self.level_pane.said.connect(self._say)
        self.level_pane.warned.connect(self._warn)
        # A pick let go says changed before area_picked: the other windows
        # are back before whoever takes the pick comes forward.
        rows = self.menu_actions
        self._picking = AreaPickMode(
            self, (rows.zoom_in, rows.zoom_out, rows.actual_size)
        )
        self.level_pane.changed.connect(self._pick_changed)
        self.level_pane.area_picked.connect(lambda area: self._area_for(area))
        self.level_pane.world_map_asked.connect(self.show_in_world_map)
        # Already over the canvas, so kept and not shown in the bar.
        self.level_pane.noticed.connect(self.status_log.record)
        # Where a failed load stopped: a window once per address, the bar
        # after.
        self.level_pane.loader.broke.connect(self._crash_found)
        self.level_pane.loader.broke_again.connect(
            lambda report: self._warn(f"The game stopped again: {report.headline}")
        )
        #: The level intro checked on the project's own numbers for Yoshi.
        self.intro_check = IntroCheck(self.level_pane.loader, self)
        self.intro_check.missed.connect(self._intro_missed)
        #: The startup check, which the application starts, and Help > Check
        #: for Updates.
        self.updates = UpdateCheck(self, self._say)
        SideButtons(self, self.level_pane.go_back, self.level_pane.go_forward)
        # Taken before a saved layout is restored: Panels > Reset Layout.
        self._default_layout = self.saveState(LAYOUT_VERSION)
        self._sync()

    # -- what is open --------------------------------------------------------

    @property
    def workspace(self) -> Workspace | None:
        """The open project and its unsaved changes."""
        return self._workspace

    @property
    def project(self) -> Project | None:
        return None if self._workspace is None else self._workspace.project

    @property
    def _unsaved(self) -> bool:
        return self._workspace is not None and self._workspace.unsaved

    def use_project(self, project: Project) -> None:
        """Make ``project`` the one worked in, with nothing unsaved, once its
        stages are read; the window takes no input meanwhile. A reading that
        fails is reported and leaves the project before open. The caller has
        already asked about unsaved work. Everything that follows the
        workspace before stops following it."""
        self._close_windows()
        # Before anything reads the ROM: one built by another version of the
        # editor, lacking a label it reads, is forgotten as a build.
        disowned = bool(lacking(project))
        if disowned:
            disown(project)
        # Before anything reads the project: its steps bring its files to
        # this version, and its copies of source files take in what this
        # version changed in the stock ones.
        try:
            upgraded = project_upgrade.upgrade(project)
        except (ProjectError, OSError) as error:
            self._alert(
                f"The project {project.name} could not be opened.",
                failure_text(error, (ProjectError, OSError)),
            )
            return
        self._opening = True
        self.setEnabled(False)
        try:
            stage_map = self.level_pane.read_stages(project)
        except Exception as error:  # noqa: BLE001 - reported, by name if a bug
            self._alert(
                f"The project {project.name} could not be opened.",
                failure_text(error, OSError),
            )
            return
        finally:
            self._opening = False
            self.setEnabled(True)
        populated = self._populate_checkpoints(project, stage_map)
        self._follow(Workspace(project))
        workspace = self._workspace
        workspace.history.on_changed(self._sync)
        self.backups.follow(workspace)
        save_str_setting(PROJECT_KEY, project.name)
        self._sync()
        self._say(f"Opened project {project.name}", DONE_MS)
        if disowned:
            self._say(
                f"{project.rom.name} was built by another version of Shiny Egg"
                " and is rebuilt when a level opens"
            )
        if populated:
            self._say(ring_population.POPULATED)
        self._said_upgraded(project, upgraded)
        self._hand_workspace(workspace)
        self.level_pane.set_workspace(workspace, stage_map)

    def _said_upgraded(
        self, project: Project, upgraded: project_upgrade.Upgraded
    ) -> None:
        """Say what bringing ``project`` to this version changed: its steps
        and the source files that took in this version's changes; and alert
        those that could not."""
        for line in upgraded.said(project.name):
            self._say(line)
        if upgraded.music_refused is not None:
            self._alert(
                f"The songs of {project.name} could not be brought up to this "
                "version of Shiny Egg.",
                f"{upgraded.music_refused}\n\nThe project's music folder is left as "
                "it was. Correct the file, then open the project again.",
            )
        updated = upgraded.updated
        if updated.files:
            self._say(
                f"Updated {quantity(len(updated.files), 'project file')} to this "
                f"version of the game's source: {file_names(updated.files)}"
            )
        if updated.conflicts:
            lines = "\n".join(
                f"{relative.as_posix()}: {conflict.value}"
                for relative, conflict in updated.conflicts
            )
            self._alert(
                f"{project.name} keeps its own copy of "
                f"{quantity(len(updated.conflicts), 'source file')} this version "
                "of Shiny Egg changed, and may not build.",
                (
                    f"{lines}\n\n"
                    "To settle it, do one of these:\n"
                    "• Project > Files > Revert puts the stock file back, losing the "
                    "project's changes to it\n"
                    "• Edit the copy so that these lines match the game's"
                ),
            )

    def _populate_checkpoints(self, project: Project, stage_map: StageMap) -> bool:
        """Give each middle ring of ``project`` the stock game's checkpoint
        on disk, before anything is pending, when its Advanced level
        settings are on and its rings were not yet given theirs
        (:func:`shiny_egg.ring_population.populate_on_open`). Whether it
        did; a file that could not be written is said, and the project
        opens as it is. The project as it was is backed up first."""
        if ring_population.owed(saved(project)):
            self.backups.keep_before_writing(project)
        try:
            return ring_population.populate_on_open(project, stage_map)
        except (ProjectError, OSError) as error:
            self._alert(
                f"The middle ring checkpoints of {project.name} could not be set up.",
                str(error),
            )
            return False

    def _hand_workspace(self, workspace: Workspace | None) -> None:
        """Hand the windows beside the level ``workspace``, or ``None``, and
        the catalog and the sprite list its custom sprites."""
        self._refresh_catalog(workspace)
        self.sprite_panel.refill()
        for window in (self._level_header, self._level_graphics, self._custom_tiles):
            window.set_workspace(workspace)
        self.search_panel.set_workspace(workspace)
        self.report_source.set_workspace(workspace)
        self._exit_map.set_project(None if workspace is None else workspace.project)

    def _follow(self, workspace: Workspace | None) -> None:
        """Work in ``workspace``, following its changes and no longer the
        one before's."""
        self._following.follow(workspace, changed=self._workspace_changed)
        self.intro_check.follow(workspace)
        self._workspace = workspace

    def _refresh_catalog(self, workspace: Workspace | None) -> None:
        """Make ``workspace``'s project's custom sprites, nicknames, coded
        command sprites and changers the catalog's."""
        self._changers_on = workspace is not None and custom_sprites.is_on(
            workspace.project
        )
        self._changer_tables = self._read_changers(workspace)
        if workspace is None:
            custom_sprites.refresh_catalog(None)
            return
        custom_sprites.refresh_catalog(
            workspace.project,
            sprite_graphics_changers.ids(workspace),
            changer_kinds.unpatched(workspace),
        )

    def _workspace_changed(self) -> None:
        """An edit, an undo, a redo or a save: where it changed a changers'
        table, the names and the properties panel follow."""
        if self._read_changers(self._workspace) != self._changer_tables:
            self._custom_sprites_changed()
        self._sync()

    def _read_changers(self, workspace: Workspace | None) -> tuple[bytes, ...] | None:
        """The two changers' tables as Save would leave them; ``None`` with no
        project open or the feature off."""
        if workspace is None or not self._changers_on:
            return None
        return tuple(workspace.read_file(model.TABLE) for model in changer_kinds.MODELS)

    def _sync(self) -> None:
        """The title, the toolbar, the minimap and the rows that follow the
        project and the current tab, after anything that moves them."""
        pane = self.level_pane
        if self.minimap.view is not pane.view:
            self.minimap.set_view(pane.view)
        level = pane.level
        picker = self.main_bar.picker
        if (
            picker.stage_map is not pane.stage_map
            or picker.nicknames is not pane.nicknames
        ):
            picker.set_stage_map(pane.stage_map, pane.nicknames)
        picker.set_current(level)
        picker.setEnabled(self.project is not None)
        zoom = self.main_bar.zoom
        zooms = level is not None and not pane.camera_preview
        zoom.setEnabled(zooms)
        if level is not None:
            zoom.set_zoom(pane.canvas.zoom)
        project = self.project
        if project is None:
            self.setWindowTitle(APP_NAME)
        elif level is None:
            self.setWindowTitle(f"{project.name}[*] - {APP_NAME}")
        else:
            name = long_name(pane.stage_map, pane.nicknames, level)
            self.setWindowTitle(f"{project.name}[*] - {name} - {APP_NAME}")
        self.setWindowModified(self._unsaved)
        self.menu_actions.save.setEnabled(self._unsaved)
        self._sync_edit()
        for row in self.menu_actions.needs_project:
            row.setEnabled(project is not None)
        for row in self.menu_actions.needs_tab:
            row.setEnabled(level is not None)
        for row in (
            self.menu_actions.zoom_in,
            self.menu_actions.zoom_out,
            self.menu_actions.actual_size,
        ):
            row.setEnabled(zooms)
        self.menu_actions.revert_level.setEnabled(pane.revertible)
        self.menu_actions.back.setEnabled(pane.trail.can_go_back)
        self.menu_actions.forward.setEnabled(pane.trail.can_go_forward)
        editor = pane.editor
        drawn = editor is not None and editor.has_picture
        self.menu_actions.reroll.setEnabled(drawn)
        self.menu_actions.export_png.setEnabled(drawn)
        self.menu_actions.place_start.setEnabled(drawn)
        self.menu_actions.test_rom_externally.setEnabled(
            project is not None and external_emulator() is not None
        )
        self.menu_actions.test_level_externally.setEnabled(
            level is not None and self.testing.enters_levels_externally
        )
        self.menu_actions.test_map_externally.setEnabled(
            project is not None and self.testing.enters_levels_externally
        )

    def _sync_edit(self) -> None:
        """The Edit rows: each enabled while the current tab has something
        for it to act on, Undo and Redo while the tab or the project has a
        step, naming the step they would cross."""
        rows = self.menu_actions
        pane = self.level_pane
        editor = pane.editor
        for row, verb, step in (
            (rows.undo, "&Undo", pane.undo_label),
            (rows.redo, "&Redo", pane.redo_label),
        ):
            row.setText(f"{verb} {step}" if step else verb)
        rows.undo.setEnabled(pane.can_undo)
        rows.redo.setEnabled(pane.can_redo)
        # A level the canvas does not draw has a document and no record the
        # person can see to act on.
        opened = editor is not None and editor.has_picture
        # A screen exit is deleted and duplicated; the clipboard, the stream's
        # order and the records' details are the records'. An arrival marker
        # is another level's exit seen from here, edited only by its landing;
        # a landmark the world map's, which Delete says it does not delete;
        # an autoscroll checkpoint its track's, which Delete takes out.
        exit_held = opened and editor.selected_exit is not None
        arrival_held = opened and editor.selected_arrival is not None
        landmark_held = opened and editor.selected_landmark is not None
        checkpoint_held = opened and editor.selected_checkpoint is not None
        held = opened and bool(editor.selection) and not exit_held
        rows.paste.setEnabled(
            opened
            and bool(self.level_pane.clipboard)
            and not exit_held
            and not arrival_held
            and not landmark_held
            and not checkpoint_held
        )
        for row in (
            rows.cut,
            rows.copy,
            rows.copy_info,
            rows.bring_forward,
            rows.send_back,
        ):
            row.setEnabled(held)
        rows.duplicate.setEnabled(held or exit_held)
        rows.delete.setEnabled(held or exit_held or landmark_held or checkpoint_held)
        rows.add_exit.setEnabled(opened)
        rows.select_all.setEnabled(opened)
        rows.find_uses.setEnabled(held and target_of(editor.held()) is not None)

    # -- the first run -------------------------------------------------------

    def require_setup(self, named: str | None = None) -> bool:
        """Get the game data extracted and a project open, before the window
        is shown: the project ``named`` on the command line, if one was.
        ``False`` when the answer to either was to quit. The disk is asked on
        every pass (:func:`shiny_egg.setup.readiness`)."""
        while readiness() is not Readiness.READY or self.project is None:
            if not self._have_assets() or not self.require_project(named):
                return False
        return True

    def _have_assets(self) -> bool:
        """Whether the game data is extracted, asking for the cartridge image
        when it is not. The one place the window decides it: the first run,
        opening or making a project, and a build all ask here."""
        return assets_ready() or self._extract_assets()

    def require_project(self, named: str | None = None) -> bool:
        """Open or make the project to work in, before the window is shown.
        ``False`` when the answer was to quit.

        The project ``named``, or else the one last worked in, is opened
        without asking while it is still there and readable; the chooser is
        for every other launch."""
        last = named or load_str_setting(PROJECT_KEY) or None
        for listed in projects():
            if listed.name == last and not listed.problem:
                self._open_project(listed.root)
        return self._choose_project(last)

    def _choose_project(self, current: str | None) -> bool:
        """Offer the chooser, ``current`` preselected, until a project is
        open. ``False`` when the answer was to quit."""
        while self.project is None:
            answer = ChooseProjectDialog.ask(projects(), current, self)
            if answer is None:
                return False
            if answer is True:
                self._create_project()
            else:
                self._open_project(answer)
        return True

    # -- File ----------------------------------------------------------------

    def new_project(self) -> None:
        if self._settle_editors() and self._may_go_on(REPLACING):
            self._create_project()

    def open_project(self, folder: Path) -> None:
        if self.project is not None and folder == self.project.root:
            return
        if self._settle_editors() and self._may_go_on(REPLACING):
            self._open_project(folder)

    def close_project(self) -> None:
        """Put the project away and offer the chooser over the empty window,
        the project just closed preselected. It is no longer remembered, so
        the next launch offers the chooser too. Quit there closes the window."""
        if not self._settle_editors() or not self._may_go_on(REPLACING):
            return
        name = self.project.name
        self._close_windows()
        self._follow(None)
        self.backups.close()
        save_str_setting(PROJECT_KEY, "")
        self._hand_workspace(None)
        self.level_pane.set_workspace(None, None)
        self._sync()
        self._say(f"Closed project {name}", DONE_MS)
        if not self._choose_project(name):
            self.close()

    def _create_project(self) -> None:
        if not self._have_assets():
            return
        name = NameDialog.ask(projects_root(), self)
        if name is None:
            return
        try:
            project = Project.create(name)
        except (ProjectError, OSError) as error:
            self._alert(f"The project {name} could not be created.", str(error))
            return
        self.use_project(project)

    def _open_project(self, folder: Path) -> None:
        if not self._have_assets():
            return
        try:
            project = Project.open(folder)
        except ProjectError as error:
            self._alert(f"The project {folder.name} could not be opened.", str(error))
            return
        self.use_project(project)

    def save(self) -> bool:
        """Write the pending changes. ``False``, having said why, when they
        could not be."""
        if not self._write(None):
            return False
        self._say(f"Saved project {self.project.name}", DONE_MS)
        return True

    def _write(self, paths: list[Path] | None) -> bool:
        """Write the pending changes of ``paths``, or all of them. ``False``,
        having said why, when they could not be."""
        try:
            self._workspace.save(paths)
        except (ProjectError, OSError) as error:
            self._alert(
                f"The project {self.project.name} could not be saved.", str(error)
            )
            return False
        return True

    def _settle_level(self, level: int) -> bool:
        """Ask about a level's unsaved edits before its tab closes. ``True``
        to close: Save writes that level alone and stops if the write
        failed, Discard puts it back as it was last saved, Cancel keeps the
        tab."""
        answer = self._ask_to_save(
            f"Level {label(level)} has unsaved changes.",
            REPLACING,
        )
        if answer is Choice.CANCEL:
            return False
        if answer is Choice.DISCARD:
            for path in level_files(level):
                self._workspace.unstage(path)
            level_settings.discard_tab_part(self._workspace, level)
            return True
        paths = [
            path for path in level_files(level) if self._workspace.unsaved_file(path)
        ]
        if not self._write(paths):
            return False
        try:
            level_settings.save_tab_part(self._workspace, level)
        except (ProjectError, OSError) as error:
            self._alert(
                f"The level settings of level {label(level)} could not be saved.",
                str(error),
            )
            return False
        self._say(f"Saved level {label(level)}", DONE_MS)
        return True

    def build_project(self) -> Build | None:
        """Assemble the open project, saying what came of it. Asked for
        while a build runs, as an answer heard in its dialog asks, it starts
        nothing and answers ``None``: the running build covers it. The level
        pane is told it runs, and then how it ended, on every way out."""
        if self._building:
            return None
        project = self.project
        pane = self.level_pane
        self._building = True
        pane.build_started()
        result = None
        try:
            try:
                if self._have_assets() and self._may_go_on(BUILDING):
                    result = BuildDialog.run(project, self)
            finally:
                self._building = False
            if result is not None:
                self._say(
                    f"Built {project.name}: {result.rom.name}"
                    if result.rebuilt
                    else f"{project.name}'s ROM is already up to date",
                    DONE_MS,
                )
                if result.rebuilt:
                    # The test session has the ROM just replaced open.
                    self.testing.end()
                    self._say_patch_conflicts(project)
        finally:
            if result is None:
                pane.build_failed()
            else:
                pane.rom_built(result.rebuilt)
        if result is not None:
            self.project_windows.built()
            self.intro_check.built()
            self.report_source.built()
            shown = self.project_windows.shown(MemoryMapDialog)
            if shown is not None:
                shown.show_project(project)
        return result

    def offer_build(self) -> None:
        """Offer to save and build once an Import Image the level shows only
        after a build is staged: Save and Build saves as File > Save does
        and, if that wrote, builds as File > Build does."""
        if self._offer(IMPORTED, IMPORTED_DETAIL, SAVE_AND_BUILD, NOT_NOW):
            if self.save():
                self.build_project()

    def export_rom(self, *, with_header: bool = False) -> None:
        """Build the open project, then copy its cartridge where the person
        asks, behind a copier header if ``with_header``."""
        project = self.project
        if self.build_project() is None:
            return
        self._export(
            f"Export {'Headered ' if with_header else ''}ROM",
            f"{project.name}{suffix(with_header)}",
            ROM_FILTER,
            lambda chosen: export(project, chosen, with_header),
        )

    def export_patch(self) -> None:
        """Build the open project, then write the BPS patch from the stock
        cartridge, built the first time, to its cartridge where the person
        asks."""
        project = self.project
        if self.build_project() is None:
            return
        source = StockDialog.run(project, self)
        if source is None:
            return
        self._export(
            "Export BPS Patch",
            f"{project.name}{PATCH_SUFFIX}",
            PATCH_FILTER,
            lambda chosen: export_patch(project, chosen, source),
        )

    def export_level_png(self) -> None:
        """Write the current tab's level, whole and at actual size, as
        Render Only shows it, to a PNG where the person asks."""
        pane = self.level_pane

        def write(chosen: Path) -> Exported:
            put(chosen, png_bytes(pane.canvas.rendered()))
            return Exported(chosen)

        self._export(
            "Export Level as PNG",
            f"{self.project.name} - Level {pane.level:02X}.png",
            PNG_FILTER,
            write,
        )

    def _export(
        self,
        title: str,
        name: str,
        file_filter: str,
        write: Callable[[Path], Exported],
    ) -> None:
        """Ask where an export goes, offering ``name`` in the folder last
        exported to, and ``write`` it there, saying what landed."""
        chosen = self._choose_export(
            f"{APP_NAME} - {title}",
            load_folder_setting(EXPORT_KEY) / name,
            file_filter,
        )
        if chosen is None:
            return
        try:
            written = write(chosen)
        except ExportError as error:
            self._alert(str(error), str(error.reason))
            return
        # Remembered only once it has landed.
        save_folder_setting(EXPORT_KEY, written.path)
        self._say(exported_text(written), DONE_MS)

    def import_rom(self) -> None:
        """Read a foreign image, show what importing it would do, and on
        Import write it, save, open the project again so every window reads
        it, build, and check the build against the image."""
        if not self._have_assets() or not self._settle_editors():
            return
        if not self._may_go_on(IMPORTING):
            return
        chosen = self._choose_import()
        if chosen is None:
            return
        save_folder_setting(IMPORT_ROM_KEY, chosen)
        project = self.project
        read = read_plan(project, chosen, self)
        if read is None:
            return
        found, planner, plan = read
        plan = PlanDialog.ask(plan, project.name, planner.plan, self)
        if plan is None:
            return
        try:
            imported = Project.open(project.root)
        except ProjectError as error:
            self._alert(f"The project {project.name} could not be opened.", str(error))
            return
        # Nothing is asked of the emulator until the import's own build has
        # ended: the opening load of the project waits for it, rather than
        # racing it for the files.
        loader = self.level_pane.loader
        loader.hold()
        try:
            # A build asked for while the files are written, as the pane's of
            # the project before may ask, starts nothing: the import's own
            # follows.
            self._building = True
            try:
                written = write_plan(plan, imported, self)
            finally:
                self._building = False
            # What was written, even part-way, is what every window reads now.
            self.use_project(imported)
            built = written is not None and self.build_project() is not None
        finally:
            loader.release()
        if written is None:
            return
        checked = check_build(plan, imported, found, self) if built else None
        ResultDialog.show_result(plan.name, imported.name, written, checked, self)

    def fill_project_menu(self) -> None:
        """Rebuild File > Open Project from what is on disk, as it opens: a
        project folder can appear or vanish while the editor runs."""
        menu = self.menu_actions.open_project
        menu.clear()
        found = projects()
        if not found:
            menu.addAction("No projects yet").setEnabled(False)
            return
        for listed in found:
            row = menu.addAction(listed.name)
            row.setCheckable(True)
            row.setChecked(
                self.project is not None and listed.root == self.project.root
            )
            if listed.problem:
                row.setText(f"{listed.name} (cannot be opened)")
                row.setEnabled(False)
                row.setToolTip(listed.problem)
            row.triggered.connect(
                lambda _checked=False, folder=listed.root: self.open_project(folder)
            )

    def reveal_projects(self) -> None:
        reveal_projects(self)

    def backup_settings(self) -> None:
        """File > Backup Settings: OK restarts the short-term backups'
        timer; the long term reads them at its next check."""
        if BackupDialog(self.project, self).exec():
            self.backups.restart()

    def editor_settings(self) -> None:
        """File > Editor Settings: OK applies Prepare Test Level in the
        background and the lists' thumbnails now; the build's processes are
        read by the next build, and the canvas's wheel at its next turn."""
        if EditorSettingsDialog(self).exec():
            self.testing.prepare_ahead(editor_preferences().prepare_ahead)
            self._size_thumbnails()

    def _size_thumbnails(self) -> None:
        """Draw the lists' thumbnails at the stored size, and fill them in
        the background unless the size is None."""
        size = editor_preferences().thumbnail_size
        for panel in (self.object_panel, self.sprite_panel):
            panel.set_thumbnail_size(size)
        sprites = self.project_windows.get(SpritesWindow)
        if sprites is not None:
            sprites.set_thumbnail_size(size)
        self.level_pane.catalog_previews.fill(size is not ThumbnailSize.NONE)

    # -- Project -------------------------------------------------------------

    def edit_features(self) -> None:
        """Show the open project's features, saying so if the set changed. A
        feature may change which levels the project lists, so those are read
        again first; then, if the project now asks for other features or
        cartridge RAM than its cartridge was built with, it is built as
        File > Build builds it."""
        project = self.project
        workspace = self._workspace
        records = project.read(level_settings.RECORDS)
        if FeaturesDialog.run(project, self, workspace.view().changes):
            if project.read(level_settings.RECORDS) != records:
                # A migration wrote the file as Save would have left it.
                workspace.unstage(level_settings.RECORDS)
            workspace.inputs_changed()
            # Custom sprites makes $1F5 a sprite, or takes it away.
            self._custom_sprites_changed()
            self.level_pane.levels_changed()
            levels = self.project_windows.shown(LevelsDialog)
            if levels is not None:
                levels.refresh()
            self._features_changed()

    def _features_changed(self) -> None:
        """Say that the project's features changed, and build it if it asks
        for others than its cartridge was built with."""
        self._say(
            f"{self.project.name}'s features changed: the next build includes them",
            DONE_MS,
        )
        if not as_switched(self.project):
            self.build_project()

    def edit_patches(self) -> None:
        """Show the open project's patches; then, if what the built cartridge
        holds would change and the project applies other than its cartridge
        was built with, build it as File > Build does. A patch may have been
        edited outside, so the next load or test asks whether the ROM is
        current, whatever the dialog answers."""
        project = self.project
        changed = PatchesDialog.run(project, self, self.level_pane.level)
        # A sprite patch gives a new command sprite code, or takes it away.
        self._custom_sprites_changed()
        self._workspace.inputs_changed()
        if changed and self._applies_otherwise(project):
            self.build_project()

    @staticmethod
    def _applies_otherwise(project: Project) -> bool:
        """Whether ``project`` applies other patches or custom sprites than
        its cartridge was built with (:func:`shiny_egg.patches.as_built`): a
        build state that records no patches, a project never built among
        them, applies otherwise."""
        return not patches.as_built(project)

    def _placed(self, id: int) -> tuple[int, ...]:
        """The level of each record of the project's levels placing sprite
        ``id``: the census of Find Uses."""
        index = self.level_pane.use_index
        return tuple(use.level for use in index.uses(Target.of_sprite(id)))

    def _custom_sprites_changed(self) -> None:
        """The project's custom sprites, sprite nicknames or sprite patches
        may have changed in Project > Sprites or Project > Patches: the
        catalog, the sprite list and the properties panel read them again.
        No count or reading off the UI thread spans the catalog's swap
        (:func:`shiny_egg.sprite_catalog.use_custom`): the loader's counts
        are dropped and the statistics are counted again
        (:meth:`ReportSource.recount`). Opening a project closes the
        project's windows first, so only the catalog and the list follow
        there (:meth:`_hand_workspace`)."""
        self._refresh_catalog(self._workspace)
        # The portraits' stamp covers the custom sprites: they look again.
        self.level_pane.sprite_portraits.follow()
        self.sprite_panel.refill()
        self.properties_panel.names_changed()
        self.report_source.recount()

    def _sprites_closed(self) -> None:
        """Project > Sprites was closed or hidden: a file may have been
        edited outside, so the next load or test asks whether the ROM is
        current; and if a sprite file or an enabled sprite patch was written
        and the project builds other than its cartridge was built with, it
        is built as File > Build does. Not while the project's windows are
        closed with it."""
        window = self.project_windows.get(SpritesWindow)
        written, window.written = window.written, False
        if self._closing_windows:
            return
        project = self.project
        self._workspace.inputs_changed()
        if written and self._applies_otherwise(project):
            self.build_project()

    def _say_patch_conflicts(self, project: Project) -> None:
        """Say, after a build, that two enabled patches wrote the same bytes:
        the first, the count, and where they are listed. The symbol file is
        megabytes, so it is read off the UI thread, and only where two
        patches were applied."""
        if len(patches.built(project) or ()) < 2:
            return
        self._conflicts.ask(
            lambda: patches.last_build(project),
            lambda report: self._conflicts_read(project, report),
            lambda error: self._warn(
                f"{project.name}'s patch conflicts could not be read: "
                f"{failure_text(error, (PatchError, OSError))}"
            ),
        )

    def _conflicts_read(
        self, project: Project, report: patches.ConflictReport | None
    ) -> None:
        if report is None or not report.conflicts:
            return
        names = {patch.id: patch.name for patch in patches.listed(project)}
        first = report.conflicts[0]
        more = len(report.conflicts) - 1
        self._say(
            f"Built {project.name}, but the patches "
            f"{' and '.join(names.get(i, i) for i in first.patches)} change the same "
            f"bytes at {first.place}{f' (and {more} more)' if more else ''}: "
            f"see Project > Patches",
            DONE_MS,
        )

    def _close_windows(self) -> None:
        """Put the kept windows away with the project they were read from:
        every modeless window the window keeps is closed here, the test
        session with its window, and the audition child. A reading of patch
        conflicts is forgotten, and the statistics' reader ends. The
        editors' documents are settled first (:meth:`_settle_editors`), so
        closing them asks nothing."""
        self._closing_windows = True
        try:
            for kept in (
                self._conflicts,
                self.report_source,
                self.project_windows,
                self._level_header,
                self._level_graphics,
                self._custom_tiles,
                self._exit_map,
            ):
                kept.close()
        finally:
            self._closing_windows = False
        self.testing.end()
        self.audition.close()

    def view_memory_map(self) -> None:
        """Open the map of the project's last build, or bring it forward and
        read it again. One window, kept while the project is open: it is
        something to keep beside the work."""
        shown = self.project_windows.window(
            MemoryMapDialog, lambda: MemoryMapDialog(self)
        )
        shown.show_project(self.project)
        bring_forward(shown)

    def view_audio(self) -> AudioWindow:
        """Open the project's audio, or bring it forward and read it again.
        One window, kept while the project is open."""
        shown = self.project_windows.show(AudioWindow, self._make_audio)
        bring_forward(shown)
        return shown

    def _make_audio(self) -> AudioWindow:
        window = AudioWindow(self.audition, self)
        window.features_changed.connect(self._audio_features_changed)
        return window

    def _audio_features_changed(self) -> None:
        """Adding a song switched a feature on, as Project > Features
        would: the project is built as it is there, when it now asks for
        other features than its cartridge was built with."""
        self._workspace.inputs_changed()
        self.level_pane.levels_changed()
        self._features_changed()

    def add_song(self) -> None:
        """File > Add Song...: the Audio window's, on its first tab."""
        self.view_audio().add_song()

    def view_files(self) -> None:
        """Open the project's source files and its overlay, or bring them
        forward and read them again. One window, kept while the project is
        open, as the Levels window is."""
        bring_forward(self.project_windows.show(SourceFilesWindow, self._make_files))

    def _make_files(self) -> SourceFilesWindow:
        files = SourceFilesWindow(self)
        views = {
            DataKind.GRAPHICS: self.view_graphics,
            DataKind.TILEMAPS: self.view_tilemaps,
            DataKind.LEVELS: self.view_levels,
        }
        files.window_requested.connect(lambda kind: views[kind]())
        return files

    def view_levels(self) -> None:
        """Open the project's levels and the ROM each takes, or bring them
        forward and read them again. One window, kept while the project is
        open, as the memory map is."""
        bring_forward(self.project_windows.show(LevelsDialog, self._make_levels))

    def _make_levels(self) -> LevelsDialog:
        pane = self.level_pane
        levels = LevelsDialog(
            lambda: pane.stage_map,
            pane.go_to,
            pane.follow_files,
            lambda: pane.nicknames,
            pane.set_nickname,
            lambda: pane.level,
            self,
            pane.stages_changed,
        )
        levels.features_requested.connect(self.edit_features)
        # Delete and Revert are undo steps.
        return self._undoable(levels)

    def view_palettes(self, tab: int = ALL_TAB) -> None:
        """Open the project's colors on ``tab``, or bring them forward and
        read them again. One window, kept while the project is open, as the
        Levels window is."""
        palettes = self.project_windows.show(PaletteWindow, self._make_palettes)
        palettes.show_tab(tab)
        bring_forward(palettes)

    def _make_palettes(self) -> PaletteWindow:
        palettes = PaletteWindow(self.level_pane, self)
        palettes.gradient_requested.connect(self.edit_gradient)
        # A color's change is an undo step.
        return self._undoable(palettes)

    def edit_gradient(self, title: str) -> None:
        """Open the palette catalog's gradient ``title``, or turn the
        gradient window to it and bring it forward. One window, kept while
        the project is open, as the Palettes window is."""
        gradient = self.project_windows.show(
            GradientWindow, lambda: self._undoable(GradientWindow(self))
        )
        gradient.show_entry(title)
        bring_forward(gradient)

    def view_level_colors(self) -> None:
        """Open the project's colors on the current level's."""
        self.view_palettes(LEVEL_TAB)

    def view_palette_entry(self, title: str) -> None:
        """Open the project's colors on the palette catalog's entry
        ``title``."""
        self.view_palettes()
        self.project_windows.get(PaletteWindow).show_entry(title)

    def view_graphics(self) -> None:
        """Open the project's graphics files, or bring them forward and read
        them again. One window, kept while the project is open, as the
        Palettes window is."""
        bring_forward(self.project_windows.show(GraphicsWindow, self._make_graphics))

    def _make_graphics(self) -> GraphicsWindow:
        graphics = GraphicsWindow(self.level_pane, self)
        graphics.edit_requested.connect(self.edit_pixels)
        graphics.area_pick_requested.connect(self.pick_area)
        graphics.layer_requested.connect(self.edit_layer)
        graphics.usage_changed.connect(self._usage_changed)
        graphics.features_requested.connect(self.edit_features)
        graphics.editing = self._pixels_editing
        return graphics

    def _pixels_editing(self) -> frozenset[Path]:
        """The overlay paths the editor window's Pixels mode is read from,
        a tilemap session's included: what Project > Graphics' Delete
        refuses to take away."""
        editor = self.project_windows.get(EditorWindow)
        return frozenset() if editor is None else editor.pixel_paths()

    def _usage_changed(self) -> None:
        """Project > Graphics counted the current level's usage again: the
        editor window's Automatic follows it."""
        editor = self.project_windows.get(EditorWindow)
        if editor is not None:
            editor.usage_moved()

    def _usage_of(self, file: GraphicsFile, level: int) -> Mapping[int, int]:
        """The palettes ``file`` is drawn with in ``level``, as Project >
        Graphics last counted them: what the editor window resolves
        Automatic by."""
        graphics = self.project_windows.get(GraphicsWindow)
        return NO_USAGE if graphics is None else graphics.usage_for(file, level)

    def view_tilemaps(self) -> None:
        """Open the project's tilemap files, or bring them forward and read
        them again. One window, kept while the project is open, as the
        Graphics window is."""
        bring_forward(self.project_windows.show(TilemapWindow, self._make_tilemaps))

    def _make_tilemaps(self) -> TilemapWindow:
        tilemaps = TilemapWindow(self.level_pane, self)
        tilemaps.edit_requested.connect(self.edit_tilemap)
        tilemaps.features_requested.connect(self.edit_features)
        tilemaps.build_offered.connect(self.offer_build)
        tilemaps.editing = self._tilemaps_editing
        return tilemaps

    def _tilemaps_editing(self) -> frozenset[Path]:
        """The overlay paths the editor window's tilemap session holds: what
        Project > Tilemaps' Delete refuses to take away."""
        editor = self.project_windows.get(EditorWindow)
        return frozenset() if editor is None else editor.tilemap_paths()

    def view_world_map(self) -> None:
        """Open what the world map says about each level, or bring it
        forward and read it again. One window, kept while the project is
        open, as the Palettes window is."""
        bring_forward(self.project_windows.show(WorldMapWindow, self._make_world_map))

    def show_in_world_map(self, slot: int) -> None:
        """Open Project > World Map on ``slot``, selected."""
        self.view_world_map()
        self.project_windows.get(WorldMapWindow).select(slot)

    def _make_world_map(self) -> WorldMapWindow:
        world_map = WorldMapWindow(self.level_pane, self)
        world_map.edit_requested.connect(self.edit_tilemap)
        world_map.icons_requested.connect(self.edit_level_icons)
        # An edit is an undo step.
        return self._undoable(world_map)

    def view_title_screen(self) -> None:
        """Open the title screen, or bring it forward and read it again. One
        window, kept while the project is open, as the World Map is."""
        bring_forward(
            self.project_windows.show(TitleScreenWindow, self._make_title_screen)
        )

    def _make_title_screen(self) -> TitleScreenWindow:
        title_screen = TitleScreenWindow(self)
        title_screen.edit_requested.connect(self.edit_tilemap)
        title_screen.graphics_requested.connect(self.edit_pixels)
        title_screen.palette_requested.connect(self.view_palette_entry)
        title_screen.test_requested.connect(self.test_title_screen)
        # A band color's change is an undo step.
        return self._undoable(title_screen)

    def view_yoshi(self) -> None:
        """Open the Yoshi modes, or bring them forward and read them again.
        One window, kept while the project is open, as the World Map is."""
        bring_forward(self.project_windows.show(YoshiWindow, self._make_yoshi))

    def _make_yoshi(self) -> YoshiWindow:
        yoshi = YoshiWindow(self)
        yoshi.features_requested.connect(self.edit_features)
        # Each of its edits is an undo step.
        return self._undoable(yoshi)

    def test_title_screen(self, asked: TitleRun) -> None:
        """Play the title ``asked`` names in the test window. Unsaved edits
        are built first, through the build's own question about them: the
        island's tables show only in a build. With nothing unsaved the run's
        own check builds when the disk is ahead of the ROM."""
        if self._unsaved and self.build_project() is None:
            return
        self.testing.test_title(asked)

    def view_scroll_settings(self) -> None:
        """Open the BG scroll settings on the one last selected, or bring them
        forward and read them again. One window, kept while the project is
        open, as the World Map is."""
        bring_forward(
            self.project_windows.show(ScrollWindow, self._make_scroll_settings)
        )

    def _make_scroll_settings(self) -> ScrollWindow:
        # Each of its edits is an undo step.
        return self._undoable(ScrollWindow(self.level_pane, self))

    def edit_scroll_setting(self, number: int) -> None:
        """Level Header's Edit beside the scroll rate: open Project > BG
        Scroll Settings on ``number``."""
        self.view_scroll_settings()
        self.project_windows.get(ScrollWindow).select(number)

    def view_strings(self) -> None:
        """Open the project's text, or bring it forward and read it again.
        One window, kept while the project is open, as the Palettes window
        is."""
        # An edit is an undo step.
        bring_forward(
            self.project_windows.show(
                StringsWindow, lambda: self._undoable(StringsWindow(self))
            )
        )

    def show_in_strings(self, slot: int) -> None:
        """Open Project > Strings on the message slot ``slot`` shows."""
        self.view_strings()
        self.project_windows.get(StringsWindow).edit_slot_message(slot)

    def show_message_slot(self, slot: int) -> None:
        """Open Project > Strings on message slot ``slot``'s row in Message
        Slots."""
        self.view_strings()
        self.project_windows.get(StringsWindow).show_slot(slot)

    def view_sprites(self) -> None:
        """Open the sprites, or bring them forward and read them
        again. One window, kept while the project is open, as the Palettes
        window is."""
        bring_forward(self.project_windows.show(SpritesWindow, self._make_sprites))

    def _make_sprites(self) -> SpritesWindow:
        sprites = SpritesWindow(
            self.level_pane.sprite_portraits, self._placed, self.level_pane, self
        )
        sprites.sprites_changed.connect(self._custom_sprites_changed)
        sprites.closed.connect(self._sprites_closed)
        sprites.graphics_requested.connect(self.edit_pixels)
        # Applied, a sprite's properties are an undo step; the keys undo
        # the pending changes first.
        rows = self.menu_actions
        sprites.use_project_actions(rows.undo, rows.redo, rows.save)
        return sprites

    def show_in_sprites(self, sprite: int) -> None:
        """Open Project > Sprites on sprite ``sprite``."""
        self.view_sprites()
        self.project_windows.get(SpritesWindow).select(sprite)

    def edit_tilemap(self, request: EditRequest) -> None:
        """Open the editor window on ``request``'s file, in Tiles: Project >
        Tilemaps' Edit, Project > World Map's Edit Map Tilemap, Project >
        Title Screen's Edit Tilemap and Edit Graphics (in Pixels) and a
        Level > Level Graphics tilemap row's Edit. One
        window, kept while the project is open, as the Tilemaps window
        is."""
        editor = self.project_windows.show(EditorWindow, self._editor_window)
        editor.open_tilemap(request)
        bring_forward(editor)

    def _editor_window(self) -> EditorWindow:
        return EditorWindow(self.level_pane, self, self._usage_of)

    def edit_pixels(self, file: GraphicsFile, chosen: str) -> None:
        """Open the editor window on ``file`` alone under the palette entry
        ``chosen``: Project > Graphics' Edit Pixels, Level > Level
        Graphics' Edit and Project > Sprites' Graphics file Edit. Its
        document, its undo and its Save are its own. A file it cannot open,
        said, leaves the window as it was."""
        editor = self.project_windows.show(EditorWindow, self._editor_window)
        if editor.open_file(file, chosen):
            bring_forward(editor)

    def pick_area(self) -> None:
        """Take an area pick in hand on the current tab's canvas, Project >
        Graphics' Edit Level Area, with this window brought forward alone to
        take it (:meth:`_pick`)."""
        self._area_for = self.edit_area
        self._pick(PICK_AREA)

    def pick_cell(self) -> None:
        """Take a pick of one cell in hand on the current tab's canvas,
        Level > Custom Tiles' Take from Level, as :meth:`pick_area` does; the
        window is handed the pick."""
        self._area_for = self._custom_tiles.take_cell
        self._pick(TAKE_SAYING)

    def _pick(self, saying: str) -> None:
        """Take an area pick in hand saying ``saying``, the other windows
        hidden and the input the canvas's until it is put down
        (:class:`AreaPickMode`, ended by :meth:`_pick_changed`)."""
        self.level_pane.editor.arm_area(saying)
        self._picking.start(self.level_pane.view)
        bring_forward(self)

    def _pick_changed(self) -> None:
        if self._picking.active and not self.level_pane.editor.picking_area:
            self._picking.end()

    def edit_area(self, area: Area) -> None:
        """Open the editor window on ``area`` of Layer 1 of the current
        tab's level as its picture stands, the pick let go. Where Project >
        Graphics no longer has the level's picture and its catalog to read
        the area by, the status bar says so."""
        self._open_area(lambda graphics: graphics.read_area(area))

    def edit_layer(self, layer: int) -> None:
        """Open the editor window on the whole of Layer 2 or 3 of the current
        tab's level, Project > Graphics' Edit Level Area, as :meth:`edit_area`
        opens an area of Layer 1."""
        self._open_area(lambda graphics: graphics.read_layer(layer))

    def _open_area(
        self, read: Callable[[GraphicsWindow], tuple[LayerArea, str] | None]
    ) -> None:
        graphics = self.project_windows.get(GraphicsWindow)
        try:
            found = None if graphics is None else read(graphics)
        except GraphicsError as error:
            self._warn(f"The level area cannot be read: {error}")
            return
        if found is None:
            self._warn(AREA_UNREAD)
            return
        self.edit_layer_area(*found)

    def edit_layer_area(self, picked: LayerArea, heading: str) -> None:
        """Open the editor window on ``picked`` alone, under ``heading``: a
        level's layer read by Project > Graphics."""
        editor = self.project_windows.show(EditorWindow, self._editor_window)
        if editor.open_area(picked, heading):
            bring_forward(editor)

    def edit_level_icons(self, icons: LevelIcons) -> None:
        """Open the editor window on the world map's level pictures,
        ``icons``, Project > World Map's Edit Level Icons."""
        editor = self.project_windows.show(EditorWindow, self._editor_window)
        if editor.open_icons(icons):
            bring_forward(editor)

    # -- Level ---------------------------------------------------------------

    def find_level(self) -> None:
        """Level > Open Level: the toolbar's stage combo, open."""
        self.main_bar.picker.start_picking()

    def view_header(self) -> None:
        """Level > Level Header: open the current tab's header, or bring it
        forward. One window, following the current tab while it is open and
        closed with the project, as the memory map is."""
        bring_forward(self._level_header)

    def view_level_graphics(self) -> None:
        """Level > Level Graphics: the files the current tab's level loads,
        opened or brought forward. One window, following the current tab
        while it is open and closed with the project, as the Level Header
        is."""
        bring_forward(self._level_graphics)

    def view_custom_tiles(self) -> None:
        """Level > Custom Tiles: the project's custom tiles in the current
        tab's level's graphics, opened or brought forward. One window,
        following the current tab while it is open and closed with the
        project, as Level Graphics is."""
        bring_forward(self._custom_tiles)

    def edit_custom_tile(self, word: int) -> None:
        """Level > Custom Tiles with the tile ``word`` selected: a double
        click on the Custom Tiles tab's legend."""
        self.view_custom_tiles()
        self._custom_tiles.select_word(word)

    def _offer_custom_tiles(self) -> None:
        """The Custom Tiles tab grayed where it has nothing to place, its
        tooltip saying why."""
        on, tip = self.custom_tiles_panel.offer
        index = self.list_tabs.indexOf(self.custom_tiles_panel)
        self.list_tabs.setTabEnabled(index, on)
        self.list_tabs.setTabToolTip(index, tip)

    def view_exit_map(self) -> None:
        """Level > Exits Map: the warps of the current tab's stage, opened
        or brought forward. One window, following the current tab while it
        is open and closed with the project, as the Level Header is."""
        bring_forward(self._exit_map)

    def view_statistics(self) -> None:
        """Level > Statistics: the current tab's level and its stages
        counted, opened or brought forward and read again. One window, kept
        while the project is open, as the Levels window is."""
        bring_forward(
            self.project_windows.show(
                LevelStatsWindow,
                lambda: LevelStatsWindow(self.level_pane, self.report_source, self),
            )
        )

    def revert_level(self) -> None:
        """Level > Revert Level: the current tab's level back to the
        cartridge's once asked, as Project > Levels' Revert puts it, one
        step of the project's history; the tab is made anew from the stock
        files."""
        pane = self.level_pane
        level = pane.level
        name = f"{label(level)} {short_name(pane.stage_map, pane.nicknames, level)}"
        if not self._confirm(
            f"Revert level {name}?",
            "Its edits, saved and unsaved, are lost: its header, music, pause "
            "menu items, objects and sprites go back to the original game's. "
            "You can undo this.",
            "Revert",
        ):
            return
        revert(self._workspace, level)
        pane.follow_files([level])
        self._say(f"Reverted level {name}", DONE_MS)

    def duplicate_level(self) -> None:
        """Level > Duplicate Level: the current tab's level copied into the
        level asked for, as Project > Levels' Duplicate copies it, one step
        of the project's history; the copy's tab is made anew and current."""
        pane = self.level_pane
        source = pane.level
        target = duplicate_asking(
            self._workspace,
            pane.stage_map,
            pane.nicknames,
            source,
            self._choose_target,
            self._confirm,
            self._alert,
        )
        if target is None:
            return
        pane.follow_files([target])
        pane.go_to(target)
        self._say(f"Duplicated level {label(source)} into {label(target)}", DONE_MS)

    def _make_supervisor(self, rom: Path) -> LevelSupervisor:
        """The emulator for a project's ROM. Called on the loader's thread;
        a method so a test can give a stand-in."""
        return EmulatorSupervisor(rom)

    def _make_play_supervisor(self, rom: Path) -> RunSupervisor:
        """The emulator a test run plays a project's ROM in; a method so a
        test can give a stand-in."""
        return PlaySupervisor(rom)

    # -- View ----------------------------------------------------------------

    def set_theme(self, theme: Theme) -> None:
        apply_theme(theme)
        save_enum_setting(THEME_KEY, theme)

    # -- Search and Panels ---------------------------------------------------

    def find(self) -> None:
        """Edit > Find: the Search dock shown, its field open to type in."""
        self._show_search()
        self.search_panel.start()

    def find_uses(self, target: Target) -> None:
        """Every use of ``target``, in the Search dock."""
        self._show_search()
        self.search_panel.search(target)

    def find_selection_uses(self) -> None:
        """Edit > Find Uses of Selection: every use of what is selected, all
        of one object or sprite."""
        self.find_uses(target_of(self.level_pane.editor.held()))

    def _show_search(self) -> None:
        self.search_dock.show()
        self.search_dock.raise_()

    def view_status_log(self) -> None:
        """Panels > Status Log, or the status bar's button: the sentences
        said this session, brought forward. Opening it sees every error."""
        self.status_log_button.set_unseen(False)
        bring_forward(self._status_log_window)

    def _recorded(self, entry: Entry) -> None:
        """An error said while the log is not open marks its button."""
        if entry.kind is Kind.ERROR and not self._status_log_window.isVisible():
            self.status_log_button.set_unseen(True)

    def reset_layout(self) -> None:
        """Panels > Reset Layout: every dock shown and docked where the window
        first puts it, at its first size."""
        self.restoreState(self._default_layout, LAYOUT_VERSION)

    # -- Help ----------------------------------------------------------------

    def show_shortcuts(self) -> None:
        """Help > Shortcuts, read from the menu bar as it stands."""
        ShortcutGuide(shortcut_sections(self), self).exec()

    def check_for_updates(self) -> None:
        self.updates.check()

    def show_about(self) -> None:
        AboutDialog(self).exec()

    # -- unsaved work --------------------------------------------------------

    def _may_go_on(self, detail: str) -> bool:
        """Ask about unsaved work, ``detail`` saying what Discard does with
        it. ``True`` to go on: Save writes first and stops if the write
        failed, Discard goes on without writing, Cancel leaves everything as
        it was."""
        if not self._unsaved:
            return True
        answer = self._ask_to_save(
            f"The project {self.project.name} has unsaved changes.", detail
        )
        if answer is Choice.CANCEL:
            return False
        return True if answer is Choice.DISCARD else self.save()

    def _settle_editors(self) -> bool:
        """Ask about the editor window's unsaved documents, Project >
        Sprites' pending changes and Project > Audio's drafts before the
        project is replaced or closed.
        ``True`` to go on; ``False`` on a Cancel, a save that failed or an
        Apply refused. A build or a test run does not ask: a document not
        saved, or a change not applied, is left out of it, as it is of the
        preview."""
        editor = self.project_windows.get(EditorWindow)
        if editor is not None and not editor.settle():
            return False
        sprites = self.project_windows.get(SpritesWindow)
        if sprites is not None and not sprites.settle():
            return False
        audio = self.project_windows.get(AudioWindow)
        return audio is None or audio.settle()

    def _undoable(self, window: W) -> W:
        """``window``, its edits undo steps: Undo, Redo and Save work while
        it is active."""
        rows = self.menu_actions
        window.addActions([rows.undo, rows.redo, rows.save])
        return window

    def closeEvent(self, event) -> None:  # noqa: N802, ANN001 - Qt override
        if self._picking.active:
            # Put down first, so the other windows are back to be closed.
            self.level_pane.editor.disarm()
        if (
            self._opening
            or not self._settle_editors()
            or not self._may_go_on(REPLACING)
        ):
            event.ignore()
            return
        # While still shown, so the docks are saved as they are on screen.
        save_bytes_setting(GEOMETRY_KEY, self.saveGeometry())
        save_bytes_setting(STATE_KEY, self.saveState(LAYOUT_VERSION))
        # Hidden first: a load in flight is waited for, and a window that
        # does not answer meanwhile reads as hung.
        self.hide()
        self.updates.stop()
        self._close_windows()
        self.level_pane.close_emulator()
        self.backups.close()
        super().closeEvent(event)

    def restore_layout(self) -> None:
        """Put the window and its docks back as the last session closed them.
        Called just before the window shows: a dock left floating is a window
        of its own and shows as it is restored, which must not be beside the
        first run's dialogs. A layout absent or not restored leaves the one
        built here, as does one saved under another :data:`LAYOUT_VERSION`."""
        for key, restore in (
            (GEOMETRY_KEY, self.restoreGeometry),
            (STATE_KEY, lambda state: self.restoreState(state, LAYOUT_VERSION)),
        ):
            stored = load_bytes_setting(key)
            if stored is not None:
                restore(stored)

    def _say(
        self, text: str, shown_ms: int = SAID_MS, kind: Kind = Kind.STATUS
    ) -> None:
        """A passing sentence in the status bar, for ``shown_ms``, and kept
        in the status log as ``kind``. Qt's hover tips reach the bar by
        another way and are not kept."""
        self.status_log.record(text, kind)
        self.statusBar().showMessage(text, shown_ms)

    def _warn(self, text: str) -> None:
        """An error in the status bar: :meth:`_say` of :attr:`Kind.ERROR`."""
        self._say(text, kind=Kind.ERROR)

    def _crash_found(self, report: CrashReport) -> None:
        """Said, and shown in a window of its own that does not wait."""
        self._warn(f"The game stopped: {report.headline}")
        dialog = CrashDialog(report, None, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.show()

    def _intro_missed(self, message: str, detail: str) -> None:
        """Said, and shown in a window of its own that does not wait."""
        self._warn(message)
        warn_aside(self, message, detail)

    def _dock(
        self, title: str, name: str, widget: QWidget, area: Qt.DockWidgetArea
    ) -> QDockWidget:
        """A dock called ``title`` holding ``widget``, in ``area``; ``name``
        is what a saved layout knows it by."""
        dock = QDockWidget(title, self)
        dock.setObjectName(name)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    # -- modals, one method each so tests can replace them -------------------

    def _alert(self, message: str, detail: str) -> None:
        warn(self, message, detail)

    def _confirm(self, message: str, detail: str, action: str) -> bool:
        return confirm(self, message, detail, action)

    def _offer(self, message: str, detail: str, action: str, decline: str) -> bool:
        return offer(self, message, detail, action, decline)

    def _choose_target(self, source: int) -> int | None:
        """The level to duplicate ``source`` into, or ``None`` if canceled."""
        pane = self.level_pane
        return TargetPicker.run(
            self, self._workspace, pane.stage_map, pane.nicknames, source
        )

    def _ask_to_save(self, message: str, detail: str) -> Choice:
        return ask_to_save(self, message, detail)

    def _extract_assets(self) -> bool:
        """Ask for the cartridge image and extract it. ``False`` if dismissed:
        Quit before the window shows, Cancel once it has."""
        return ExtractDialog.run(self, "Cancel" if self.isVisible() else "Quit")

    def _choose_import(self) -> Path | None:
        """The image to import, or ``None`` if the chooser was canceled."""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            f"{APP_NAME} - Import ROM",
            str(load_folder_setting(IMPORT_ROM_KEY)),
            ROM_FILTER,
        )
        return Path(chosen) if chosen else None

    def _choose_export(
        self, title: str, suggested: Path, file_filter: str
    ) -> Path | None:
        """The file to export to, or ``None`` if the chooser was canceled."""
        chosen, _ = QFileDialog.getSaveFileName(
            self, title, str(suggested), file_filter
        )
        return Path(chosen) if chosen else None
