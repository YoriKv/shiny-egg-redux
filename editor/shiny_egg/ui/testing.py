"""The Test menu: the session a run is played in, what a run carries, the
window it is shown in, and the runs in the person's own emulator.

**The session is booted before anybody asks for a run**: when the project's
first level lands on the canvas, so Test Level costs the entry alone. Closing
the window idles it; the project's ROM being rebuilt, the project closing or
being replaced and the editor closing end it (:meth:`Testing.end`), and the
next level to land boots another. A failure ends it too, and the next run
boots its own.

**The run Test Level would ask for is prepared ahead of the key**: once the
changes to it rest for :data:`PREPARE_DELAY_MS`, while no window is open and
the ROM is known to be current, so the press is a kept state's restore.

**Both are Editor Settings' Prepare Test Level in the background**
(:meth:`Testing.prepare_ahead`). Off, the run asked for boots the session,
nothing is prepared, and closing the window ends the session.

**A run carries what the editor holds** (:meth:`Testing.run_of`): the tested
level, every other open level with unsaved edits and every level saved since
the build, the level's world, world-map slot and seed, its test start, the
canvas's patch set, and the eggs, keys, tutorials and egg throwing of Test >
Test Options.
It plays the project's built ROM, built first when the canvas's own load
would build it, or when the levels saved since the build do not fit the free
room beside the others. Test World Map (:meth:`Testing.map_run`) carries the
same levels, the patch set and the egg throwing to the world map, the
options' worlds unlocked; the Title Screen window's Test Title Screen
(:meth:`Testing.title_run`) the same levels and patch set to a world's title.
Test ROM is the same window and session on the built ROM from power-on, the
same levels held and the patch set shown. With
the debug free movement on, every run's patch set carries its patch
(:meth:`Testing.patches`).

**The external runs** open the external emulator, chosen with Test >
External Emulator and kept with the person's preferences. Test ROM
Externally builds as an export does and opens the built ROM in any emulator;
Test Level Externally and Test World Map Externally hand the run their
in-editor row would ask for to :mod:`shiny_egg.external_run` on a thread of
its own, which needs Mesen or BizHawk. With none chosen, the rows are
disabled.

``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal, Slot
from PySide6.QtWidgets import QFileDialog, QWidget

from shiny_egg import APP_NAME
from shiny_egg.build import needs_build_to_show
from shiny_egg.external_emulator import Kind, LaunchError, kind_of, launch
from shiny_egg.external_run import ExternalError, forget, free_room, play_level
from shiny_egg.nicknames import long_name
from shiny_egg.play_request import HeldLevel, MapRun, RomRun, Run, TitleRun
from shiny_egg.play_request import Kind as RunKind
from shiny_egg.preview import layer
from shiny_egg.project import OUTPUT_DIR, Project
from shiny_egg.run_layout import PAD, Refused, free_movement
from shiny_egg.ui.controls_dialog import ControlsDialog
from shiny_egg.ui.editor_settings_dialog import preferences as editor_preferences
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import bring_forward, failure_text, warn
from shiny_egg.ui.play_controller import PlayController, RunSupervisor
from shiny_egg.ui.play_window import PlayWindow
from shiny_egg.ui.settings import load_str_setting, save_str_setting
from shiny_egg.ui.test_options_dialog import TestOptionsDialog, options

_log = logging.getLogger(__name__)

#: Milliseconds the run Test Level would ask for rests unchanged before it is
#: prepared, so a drag or a burst of edits prepares once.
PREPARE_DELAY_MS = 300
#: Where the external emulator's executable is kept; empty until chosen.
EMULATOR_KEY = "test/external-emulator"
#: What the emulator picker offers: any file, since any program that opens
#: the ROM named on its command line is an emulator here. Windows alone marks
#: a program by its name.
EMULATOR_FILTER = (
    "Programs (*.exe);;All files (*)" if os.name == "nt" else "All files (*)"
)
#: The folder in a project's build output an external level run's files go.
EXTERNAL_FOLDER = "external-test"
#: What a failure an external run can meet is: the person is told it as it is.
EXTERNAL_FAILURES = (ExternalError, LaunchError, Refused)


def external_emulator() -> Path | None:
    """The external emulator, if one is chosen."""
    stored = load_str_setting(EMULATOR_KEY).strip()
    return Path(stored) if stored else None


class _External(QObject):
    """One Test Level or Test World Map Externally, on a Python thread of its
    own: it outlives nothing it needs, and a run in flight as the editor
    closes ends with it. Parentless, so it lives while its thread does.
    ``level`` is the tested level, ``None`` for the world map."""

    #: The project's ROM is not built from what is on disk: nothing started.
    stale = Signal()
    #: The emulator is in the level.
    done = Signal()
    #: In words: a failure the person can meet, or a bug.
    failed = Signal(str)

    def __init__(
        self, emulator: Path, level: int | None, name: str, work: Callable[[], bool]
    ) -> None:
        super().__init__()
        self.emulator = emulator
        self.level = level
        self.name = name
        self._work = work
        self._thread = threading.Thread(
            target=self._run, name="shiny-egg-external", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def _run(self) -> None:
        try:
            started = self._work()
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            if not isinstance(error, EXTERNAL_FAILURES):
                _log.exception("an external test run failed")
            self.failed.emit(failure_text(error, EXTERNAL_FAILURES))
            return
        (self.done if started else self.stale).emit()


class Testing(QObject):
    """The main window's test runs: one session, one window. A ``QObject``
    on the UI thread, so the session's signals reach its slots there.

    It is handed the window's level pane, the open project, the play
    supervisor's maker, the build, which answers whether it built, and the
    status bar's sentence; its dialogs and the test window are
    ``window``'s."""

    #: Another external emulator was chosen.
    emulator_changed = Signal()

    def __init__(
        self,
        pane: LevelPane,
        project: Callable[[], Project],
        make_supervisor: Callable[[Path], RunSupervisor],
        build: Callable[[], bool],
        say: Callable[[str], None],
        window: QWidget,
    ) -> None:
        super().__init__(window)
        self._pane = pane
        self._project = project
        self._make_supervisor = make_supervisor
        self._build = build
        self._say = say
        self._window = window
        #: The Test Level Externally under way, and the folder of the last.
        self._external: _External | None = None
        self._external_folder: Path | None = None
        self.session: PlayController | None = None
        self.play: PlayWindow | None = None
        #: The session is booted and the run prepared before a run is asked.
        self._ahead = editor_preferences().prepare_ahead
        #: The next level to land boots a session, while :attr:`_ahead`.
        self._waiting = True
        #: The debug free movement's patch for the built ROM, made at the
        #: first run that asks for it after :meth:`end`.
        self._free_movement: dict[int, bytes] | None = None
        #: The bytes of free room the built ROM holds a run's levels in,
        #: read at the first run that asks for it after :meth:`end`; ``-1``
        #: for a ROM the play worker refuses by name at its open, where no
        #: build makes room.
        self._room: int | None = None
        #: What Test Title Screen asked last, which Restart enters again.
        self._title: TitleRun | None = None
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(PREPARE_DELAY_MS)
        self._later.timeout.connect(self._prepare)

    def landed(self) -> None:
        """The pane's level changed: while preparing ahead, a session is
        booted once a level has its picture, if one is waited for, and the
        run prepared."""
        tab = self._pane.tab
        if (
            self._ahead
            and self._waiting
            and tab is not None
            and tab.snapshot is not None
        ):
            self._ready()
        self.changed()

    def changed(self) -> None:
        """What Test Level would run may have changed: while preparing
        ahead, it is prepared once the changes rest."""
        if self._ahead:
            self._later.start()

    def prepare_ahead(self, on: bool) -> None:
        """Editor Settings' Prepare Test Level in the background, applied
        now. Switched on, the current level is taken as just landed; switched
        off, nothing more is prepared and an idle session ends, one in the
        window when it closes."""
        if on == self._ahead:
            return
        self._ahead = on
        if on:
            self._waiting = True
            self.landed()
            return
        self._later.stop()
        if self.play is None:
            self._drop()

    def test_level(self, clean: bool = False) -> None:
        """Play the current tab's level in the test window; entered as the
        cartridge enters it, without the short cuts, when ``clean``."""
        self._show(RunKind.LEVEL, self._pane.level, clean)

    def test_rom(self) -> None:
        """Play the built ROM from power-on in the test window."""
        self._show(RunKind.ROM)

    def test_map(self) -> None:
        """Play the world map, unlocked as Test Options says, in the test
        window."""
        self._show(RunKind.WORLD_MAP)

    def test_title(self, asked: TitleRun) -> None:
        """Play the title ``asked`` names in the test window: its world, its
        stars and its flags. The run's levels and patch set are the editor's
        when it starts (:meth:`title_run`)."""
        self._title = asked
        self._show(RunKind.TITLE)

    def edit_options(self, over: QWidget | None = None) -> None:
        """Test > Test Options, over ``over`` or the editor; stored options
        change the run prepared, and an open window takes up what its run
        does when it loses focus at once."""
        if TestOptionsDialog(self._window if over is None else over).exec():
            if self.play is not None:
                self.play.reload_options()
            self.changed()

    def edit_controls(self, over: QWidget | None = None) -> None:
        """Test > Edit Test Controls, over ``over`` or the editor; an open
        window takes up what is stored."""
        dialog = ControlsDialog(self._window if over is None else over)
        if dialog.exec() and self.play is not None:
            self.play.reload_controls()

    def run_of(self, level: int) -> Run:
        """A run of ``level`` as the editor holds it: the level first, then
        every other level it carries (:meth:`_carried`), so an exit to one
        loads it as held; its world and world-map slot, its seed, its test
        start, the run's patch set (:meth:`patches`), and the eggs, keys,
        tutorials and egg throwing of the test options."""
        pane = self._pane
        start = pane.test_start(level)
        chosen = options()
        return Run(
            pane.stage_map.world_of(level),
            pane.stage_map.slot_of(level),
            pane.seed(level),
            (pane.held(level), *self._carried(level)),
            None if start is None else start.cell,
            self.patches(),
            eggs=chosen.eggs,
            keys=chosen.keys,
            no_tutorials=chosen.no_tutorials,
            hasty=chosen.hasty,
        )

    def map_run(self) -> MapRun:
        """The world map's run as the editor holds it: the test options'
        worlds unlocked, opened on the current tab's level's world when that
        is one of them, else on the highest; every level a run carries
        (:meth:`_carried`), so one chosen on the map loads as held; the run's
        patch set (:meth:`patches`) and the options' egg throwing."""
        pane = self._pane
        chosen = options()
        level = pane.level
        world = 1 if level is None else pane.stage_map.world_of(level)
        return MapRun(
            chosen.world_for(world),
            chosen.worlds,
            self._carried(),
            self.patches(),
            chosen.hasty,
        )

    def patches(self) -> dict[int, bytes]:
        """The patch set every kind of run plays: the canvas's, with the
        debug free movement's over it when the options ask for it."""
        shown = self._pane.patches
        if not options().free_movement:
            return shown
        return layer(shown, self._free_movement_patch())

    def _free_movement_patch(self) -> dict[int, bytes]:
        """The free movement's patch for the project's built ROM, which
        every run plays and this session opened: made once until
        :meth:`end`, which a build replacing the ROM calls. A ROM not built
        yet has none, and the run asked builds it first and is gathered
        again. One whose switch a patch rewrote has none either, and that is
        said."""
        if self._free_movement is None:
            project = self._project()
            if not project.built:
                return {}
            try:
                self._free_movement = free_movement(project.rom)
            except Refused as refused:
                self._say(f"Debug free movement is not available: {refused}")
                self._free_movement = {}
        return self._free_movement

    def title_run(self) -> TitleRun:
        """Test Title Screen's run as the editor holds it: what was asked
        last (:meth:`test_title`), every level a run carries
        (:meth:`_carried`), so a level played after Start loads as held, and
        the run's patch set (:meth:`patches`)."""
        return replace(self._title, levels=self._carried(), patches=self.patches())

    def rom_run(self) -> RomRun:
        """Test ROM's run as the editor holds it: every level a run carries
        (:meth:`_carried`) and the run's patch set (:meth:`patches`)."""
        return RomRun(self._carried(), self.patches())

    def _carried(self, but: int | None = None) -> tuple[HeldLevel, ...]:
        """Every level but ``but`` a run carries as held: each open level
        with unsaved edits, then each level saved since the build not among
        them (:meth:`LevelPane.saved_since_build`)."""
        pane = self._pane
        unsaved = tuple(
            pane.held(other)
            for other in pane.open_levels
            if other != but and pane.unsaved(other)
        )
        have = {but, *(held.level for held in unsaved)}
        return unsaved + tuple(
            held for held in pane.saved_since_build() if held.level not in have
        )

    def _needs_room(self, run: Run | MapRun | TitleRun | RomRun) -> bool:
        """Whether ``run``'s held levels pass the built ROM's free room
        while one of them is held only for being saved since the build: a
        build puts it in the ROM, and the run gathered again holds it no
        more. Unsaved levels alone passing the room are the run's to
        refuse."""
        pane = self._pane
        saved = {held.level for held in pane.saved_since_build()}
        if not saved:
            return False
        tested = run.level if isinstance(run, Run) else None
        unsaved = {other for other in pane.open_levels if pane.unsaved(other)}
        if not (saved - unsaved - {tested}) & {held.level for held in run.levels}:
            return False
        room = self._free_room()
        needed = sum(
            len(held.objects) + len(PAD) + len(held.sprites) for held in run.levels
        )
        return room >= 0 and needed > room

    def _free_room(self) -> int:
        """The built ROM's free room (:attr:`_room`), read once until
        :meth:`end`, which a build replacing the ROM calls."""
        if self._room is None:
            try:
                self._room = free_room(self._project().rom)
            except Refused:
                self._room = -1
        return self._room

    def end(self) -> None:
        """The window closed and the session shut down, the next level to
        land booting another: the ROM it opened is being replaced, or the
        project or the editor is closing. The last external level run's
        files go too."""
        if self.play is not None:
            self.play.close()
        self._drop()
        self._waiting = True
        self._free_movement = None
        self._room = None
        if self._external_folder is not None:
            forget(self._external_folder)
            self._external_folder = None

    # -- the external emulator -------------------------------------------------

    @property
    def enters_levels_externally(self) -> bool:
        """Whether the chosen emulator runs the harness Test Level and Test
        World Map Externally need: Mesen or BizHawk."""
        emulator = external_emulator()
        return emulator is not None and kind_of(emulator) is not Kind.OTHER

    def choose_emulator(self) -> Path | None:
        """Test > External Emulator: ask for the executable and keep it;
        ``None`` when the person cancels."""
        current = external_emulator()
        chosen = self._pick_emulator("" if current is None else str(current))
        if not chosen:
            return None
        save_str_setting(EMULATOR_KEY, chosen)
        self.emulator_changed.emit()
        path = Path(chosen)
        kind = kind_of(path)
        self._say(
            f"External emulator: {path.name}"
            + ("" if kind is Kind.OTHER else f" ({kind.value})")
        )
        return path

    def test_rom_externally(self) -> None:
        """Build as an export does, then open the built ROM in the external
        emulator and leave it."""
        emulator = external_emulator()
        if not self._build():
            return
        rom = self._project().rom
        try:
            launch(emulator, rom)
        except LaunchError as error:
            self._alert(f"{emulator.name} could not be started.", str(error))
            return
        self._say(f"Opened {rom.name} in {emulator.name}")

    def test_level_externally(self) -> None:
        """Have the external emulator enter the current tab's level as Test
        Level would, off the UI thread; a ROM not built from what is on disk
        is built first, as for Test Level. Its row is enabled only while the
        emulator runs a harness (:attr:`enters_levels_externally`)."""
        self._external_run(self._pane.level)

    def test_map_externally(self) -> None:
        """Have the external emulator open the world map as Test World Map
        would, off the UI thread, as :meth:`test_level_externally` does."""
        self._external_run(None)

    def _external_run(self, level: int | None) -> None:
        """Start the external run of ``level``, or of the world map for
        ``None``, unless one is still being started."""
        emulator = external_emulator()
        if self._external is not None:
            self._say(f"{emulator.name} is still starting")
            return
        self._start_external(emulator, level, not self._pane.rom_current)

    def _start_external(self, emulator: Path, level: int | None, check: bool) -> None:
        project = self._project()
        if level is None:
            run = self.map_run()
            name = f"{project.name}'s world map"
        else:
            run = self.run_of(level)
            name = long_name(self._pane.stage_map, self._pane.nicknames, level)
        folder = project.root / OUTPUT_DIR / EXTERNAL_FOLDER
        self._external_folder = folder
        short = self._needs_room(run)

        def work() -> bool:
            if short or (check and needs_build_to_show(project)):
                return False
            play_level(emulator, project.rom, run, folder)
            return True

        # Bound slots of this object, so each answer arrives on the UI thread.
        job = self._external = _External(emulator, level, name, work)
        job.done.connect(self._external_done)
        job.stale.connect(self._external_stale)
        job.failed.connect(self._external_failed)
        self._say(f"Starting {emulator.name} on {name}...")
        job.start()

    @Slot()
    def _external_done(self) -> None:
        job, self._external = self._external, None
        self._say(f"Testing {job.name} in {job.emulator.name}")

    @Slot()
    def _external_stale(self) -> None:
        """Built as Test Level builds; then asked again of what the build
        left."""
        job, self._external = self._external, None
        if self._build():
            self._start_external(job.emulator, job.level, False)

    @Slot(str)
    def _external_failed(self, said: str) -> None:
        job, self._external = self._external, None
        self._alert(f"{job.name} could not be tested externally.", said)

    def _pick_emulator(self, start: str) -> str:
        """The file picker, a method so the tests replace it."""
        chosen, _ = QFileDialog.getOpenFileName(
            self._window, f"{APP_NAME} - External Emulator", start, EMULATOR_FILTER
        )
        return chosen

    def _alert(self, message: str, detail: str) -> None:
        """The modal, a method so the tests replace it."""
        warn(self._window, message, detail)

    # -- the window ------------------------------------------------------------

    def _show(
        self, kind: RunKind, level: int | None = None, clean: bool = False
    ) -> None:
        """The window, testing what ``kind`` names: ``level`` for a level's
        run, the title :attr:`_title` names for the title's."""
        project = self._project().name
        if kind is RunKind.LEVEL:
            name = long_name(self._pane.stage_map, self._pane.nicknames, level)
        elif kind is RunKind.WORLD_MAP:
            name = f"{project}'s world map"
        elif kind is RunKind.TITLE and self._title.cleared:
            name = f"{project}'s island after World {self._title.world}"
        elif kind is RunKind.TITLE:
            name = f"{project}'s title screen"
        else:
            name = f"{project}'s ROM"
        if self.play is None:
            self.play = PlayWindow(self._ready(), self._window)
            self.play.restart_requested.connect(self._enter)
            self.play.closed.connect(self._forget_play)
            play = self.play
            play.options_requested.connect(lambda: self.edit_options(play))
            play.controls_requested.connect(lambda: self.edit_controls(play))
            self.play.show()
        else:
            bring_forward(self.play)
        self.play.test(kind, name, level, clean)

    def _enter(self) -> None:
        """Enter what the window tests as it is held now, as the kind of run
        the window was opened with, checking the ROM first unless it is
        known to be current."""
        kind = self.play.kind
        if kind is RunKind.LEVEL:
            run = replace(self.run_of(self.play.level), clean=self.play.clean)
        elif kind is RunKind.WORLD_MAP:
            run = self.map_run()
        elif kind is RunKind.TITLE:
            run = self.title_run()
        else:
            run = self.rom_run()
        if self._needs_room(run):
            # As the session's stale answer arrives: after this call.
            QTimer.singleShot(0, self._stale)
            return
        self.session.enter(run, None if self._pane.rom_current else self._project())

    def _forget_play(self) -> None:
        """The window closed; the session stays, idle, and the run current
        now is prepared; or, not preparing ahead, the session ends."""
        self.play = None
        if not self._ahead:
            self._drop()
        self.changed()

    def _prepare(self) -> None:
        """Prepare the run Test Level would ask for now, when there is a
        session and no window, the ROM is known to be current and the run
        needs no build to make room: one not known is asked
        ``needs_build_to_show`` by the run alone."""
        pane = self._pane
        tab = pane.tab
        if (
            self.session is None
            or self.play is not None
            or not pane.rom_current
            or tab is None
            or tab.snapshot is None
        ):
            return
        run = self.run_of(tab.level)
        if not self._needs_room(run):
            self.session.prepare(run)

    # -- the session -----------------------------------------------------------

    def _ready(self) -> PlayController:
        """The session, booted now if there is none."""
        if self.session is None:
            self.session = PlayController(self._make_supervisor(self._project().rom))
            self.session.failed.connect(self._failed)
            self.session.stale.connect(self._stale)
            self.session.boot()
            self._waiting = False
        return self.session

    @Slot(str)
    def _failed(self, _message: str) -> None:
        """The window says what happened; the session is not asked again."""
        self._drop()

    def _drop(self) -> None:
        """Shut the session down, if there is one."""
        session, self.session = self.session, None
        if session is not None:
            session.shutdown()

    @Slot()
    def _stale(self) -> None:
        """The ROM is not built from what is on disk, or the levels saved
        since it do not fit beside the others: the window closes, the
        project is built as a load would build it, and the run is asked
        again of what the build left. A window closed meanwhile asked for
        nothing more."""
        if self.play is None:
            return
        kind, level, clean = self.play.kind, self.play.level, self.play.clean
        self.play.close()
        if self._build():
            self._show(kind, level, clean)
