"""The window a level, the world map or the whole ROM is tested in: its
picture, Restart, Pause and the debug controls on its toolbar and menu bar,
and the keyboard and gamepads that drive the pad.

It is handed a :class:`~shiny_egg.ui.play_controller.PlayController` and never ends one:
the session is the editor's (:mod:`shiny_egg.ui.testing`), and closing the
window only idles it. Restart asks the editor for the run again, so it
carries the edits held at that moment.

**Two devices, one pad.** Keys arrive as Qt events
(:func:`~shiny_egg.ui.qt_keys.mesen_codes`) and gamepads are polled
(:func:`~shiny_egg.pads.open_pads`); both become Mesen codes answered by the
stored bindings (:mod:`shiny_egg.ui.controls_dialog`), and the pad is told
what is held, recomputed from everything down. A key no binding uses falls
through to the window's shortcuts. ``docs/editor/test-level.md`` is the
design.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QKeyEvent, QKeySequence, QShowEvent
from PySide6.QtWidgets import QLabel, QMainWindow, QToolBar, QWidget

from shiny_egg import APP_NAME
from shiny_egg.crash import CrashReport
from shiny_egg.pads import PadReader, open_pads
from shiny_egg.play_request import OVERWORLD, RUN_LEVEL, Buttons, Entry, Item
from shiny_egg.ui.controls_dialog import bindings as stored_bindings
from shiny_egg.ui.controls_dialog import deadzone as stored_deadzone
from shiny_egg.ui.crash_dialog import CONTINUE, RESTART, CrashDialog
from shiny_egg.ui.keys import keyed
from shiny_egg.ui.messages import warn
from shiny_egg.ui.play_controller import (
    AT_BREAK,
    ENDED_ENTRY,
    PlayController,
)
from shiny_egg.ui.play_picture import PlayPicture
from shiny_egg.ui.qt_keys import mesen_codes
from shiny_egg.ui.ram_watch import RamWatch
from shiny_egg.ui.settings import load_bytes_setting, save_bytes_setting

#: The window's keys, which the shortcut guide lists by hand.
RESTART_KEY = "Ctrl+R"
PAUSE_KEY = "F6"
ADVANCE_KEY = "F7"
GIVE_EGG_KEY = "F8"
GIVE_KEY_KEY = "F9"
INVINCIBLE_KEY = "F10"
STARS_KEY = "F11"
RAM_WATCH_KEY = "F12"

#: How long the status bar says why a debug control did nothing.
DECLINED_MS = 4000

#: How often the gamepads are read while a run is played: half a frame, so a
#: tap shorter than one still lands.
PAD_POLL_MS = 8

#: The window's frame, remembered as it closes.
GEOMETRY_KEY = "test/geometry"


@dataclass(frozen=True)
class Row:
    """A row of the window's menu bar: the window's action of that name, and
    for a row with a key, the key it is made with and how Help > Shortcuts
    says it."""

    action: str
    key: str | QKeySequence.StandardKey | None = None
    guide: str = ""


#: The window's menu bar: each menu's title and its rows, ``None`` a
#: separator. Every action of the window is a row of one menu; the guide
#: lists the rows with a key, in this order.
MENUS: tuple[tuple[str, tuple[Row | None, ...]], ...] = (
    (
        "&Run",
        (
            Row(
                "restart_action",
                RESTART_KEY,
                "Restart the run with the edits held now",
            ),
            Row("pause_action", PAUSE_KEY, "Pause or resume the run"),
            Row("advance_action", ADVANCE_KEY, "Pause and run one frame"),
            None,
            Row("close_action", QKeySequence.StandardKey.Close, "Close the window"),
        ),
    ),
    (
        "&Debug",
        (
            Row("egg_action", GIVE_EGG_KEY, "Give Yoshi one more green egg"),
            Row("key_action", GIVE_KEY_KEY, "Give Yoshi one more key"),
            Row(
                "invincible_action",
                INVINCIBLE_KEY,
                "Keep enemies from hurting Yoshi, or not",
            ),
            Row("stars_action", STARS_KEY, "Fill the star counter to 30"),
        ),
    ),
    ("&View", (Row("ram_watch_action", RAM_WATCH_KEY, "Show or hide RAM Watch"),)),
    ("&Options", (Row("options_action"), Row("controls_action"))),
)


class PlayWindow(QMainWindow):
    """A running level, Restart, Pause and the debug controls, and what
    drives its pad."""

    #: Restart was asked for: the editor enters the window's level again.
    restart_requested = Signal()
    #: The window closed; the session it showed is idle.
    closed = Signal()
    #: Options > Test Options or Edit Test Controls was chosen: the editor
    #: opens the dialog its Test menu opens, over this window.
    options_requested = Signal()
    controls_requested = Signal()

    def __init__(self, session: PlayController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        #: The level tested, ``None`` for the world map or the ROM from
        #: power-on, and its name as the title says it.
        self.level: int | None = None
        self._name = ""
        #: Whether the world map is tested. Restart keeps it.
        self.world_map = False
        #: Whether its runs are clean: entered as the cartridge enters
        #: them, without the short cuts. Restart keeps it.
        self.clean = False
        #: What the pad is told is held, and the two sources it is worked out
        #: from, kept apart so letting go of one does not let go of the other.
        self._buttons = Buttons.NONE
        self._bindings = stored_bindings()
        self._keys: set[int] = set()
        self._pad: frozenset[int] = frozenset()
        self._pads: PadReader | None = None
        self._closing = False
        #: The addresses of the breaks Continue was chosen for since the
        #: window was given a run: one reached again is passed again, and
        #: said in the status bar.
        self._passed: set[int] = set()

        self.picture = PlayPicture()
        self.setCentralWidget(self.picture)
        # Hidden until asked for: nothing is read while it is.
        self.ram_watch = RamWatch(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.ram_watch)
        self.ram_watch.hide()
        self._build_toolbar()
        self._build_menus()
        self._readout = QLabel()
        self.statusBar().addPermanentWidget(self._readout)
        # The picture takes the keyboard, and passes on what it does not use.
        self.picture.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.picture.setFocus()
        stored = load_bytes_setting(GEOMETRY_KEY)
        if stored is None or not self.restoreGeometry(stored):
            self.resize(self.sizeHint())

        # Started and stopped by _set_pad_polling alone.
        self._pad_timer = QTimer(self)
        self._pad_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._pad_timer.timeout.connect(self._poll_pads)

        self._session = session
        session.entered.connect(self._entered)
        session.frame.connect(self.picture.set_frame)
        session.status.connect(self._show_status)
        session.refused.connect(self._not_tested)
        session.failed.connect(self._not_tested)
        session.declined.connect(self._declined)
        session.broke.connect(self._broke)
        self.ram_watch.reads_changed.connect(session.set_reads)
        session.read.connect(self.ram_watch.show_reads)

    def _build_toolbar(self) -> None:
        bar = QToolBar("Test", self)
        bar.setObjectName("play-bar")
        bar.setMovable(False)
        bar.toggleViewAction().setVisible(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)
        self.restart_action = self._action(
            "&Restart",
            RESTART_KEY,
            "Restart the run with the edits held now",
            self.restart,
        )
        bar.addAction(self.restart_action)
        self.pause_action = self._action("&Pause", PAUSE_KEY, "Pause the run", None)
        self.pause_action.setCheckable(True)
        self.pause_action.toggled.connect(self._set_paused)
        bar.addAction(self.pause_action)
        self.advance_action = self._action(
            "&Frame Advance",
            ADVANCE_KEY,
            "Pause the run and run one frame of it",
            self._advance,
        )
        bar.addAction(self.advance_action)
        bar.addSeparator()
        self.egg_action = self._action(
            "&Egg",
            GIVE_EGG_KEY,
            "Give Yoshi one more green egg",
            lambda: self._control(self._session.give, Item.EGG),
        )
        self.key_action = self._action(
            "&Key",
            GIVE_KEY_KEY,
            "Give Yoshi one more key",
            lambda: self._control(self._session.give, Item.KEY),
        )
        self.invincible_action = self._action(
            "&Invincible",
            INVINCIBLE_KEY,
            "Keep enemies from hurting Yoshi",
            None,
        )
        self.invincible_action.setCheckable(True)
        self.invincible_action.toggled.connect(
            lambda on: self._control(self._session.set_invincible, on)
        )
        self.stars_action = self._action(
            "&Stars",
            STARS_KEY,
            "Fill the star counter to 30",
            lambda: self._control(self._session.fill_stars),
        )
        #: Enabled exactly while the game is in a level.
        self._level_actions = (
            self.egg_action,
            self.key_action,
            self.invincible_action,
            self.stars_action,
        )
        for action in self._level_actions:
            action.setEnabled(False)
            bar.addAction(action)
        bar.addSeparator()
        self.ram_watch_action = self.ram_watch.toggleViewAction()
        self.ram_watch_action.setText("&RAM Watch")
        self.ram_watch_action.setShortcut(QKeySequence(RAM_WATCH_KEY))
        self.ram_watch_action.setToolTip(
            keyed("Watch and view RAM as the run goes", self.ram_watch_action)
        )
        bar.addAction(self.ram_watch_action)

    def _action(self, text: str, key: str, tip: str, act) -> QAction:
        """A toolbar action on ``key``, its tooltip naming it; ``act`` runs
        when it is triggered."""
        action = QAction(text, self)
        action.setShortcut(QKeySequence(key))
        action.setToolTip(keyed(tip, action))
        if act is not None:
            action.triggered.connect(act)
        return action

    def _build_menus(self) -> None:
        """The menu bar, from :data:`MENUS`: the toolbar's actions, and the
        rows no button carries. A menu opening lets go of the keyboard, as
        the window leaving the front does, and a row acting gives it back to
        the picture."""
        self.close_action = QAction("&Close", self)
        self.close_action.setShortcuts(QKeySequence.StandardKey.Close)
        self.close_action.setToolTip(keyed("Close the window", self.close_action))
        self.close_action.triggered.connect(self.close)
        self.options_action = QAction("Test &Options...", self)
        self.options_action.setToolTip("Change the test options, from the next entry")
        self.options_action.triggered.connect(lambda: self.options_requested.emit())
        self.controls_action = QAction("Edit Test &Controls...", self)
        self.controls_action.setToolTip("Change what drives the pad")
        self.controls_action.triggered.connect(lambda: self.controls_requested.emit())
        for title, rows in MENUS:
            menu = self.menuBar().addMenu(title)
            menu.setToolTipsVisible(True)
            menu.aboutToShow.connect(self._release_keys)
            menu.triggered.connect(lambda _row: self.picture.setFocus())
            for row in rows:
                if row is None:
                    menu.addSeparator()
                else:
                    menu.addAction(getattr(self, row.action))

    # -- the run ---------------------------------------------------------------

    def test(
        self, level: int | None, name: str, clean: bool = False, world_map: bool = False
    ) -> None:
        """Test ``level``, the world map when ``world_map``, or the ROM for
        neither, called ``name``, replacing whatever runs; its runs clean
        when ``clean``."""
        self.level = level
        self._name = name
        self.clean = clean
        self.world_map = world_map
        self.setWindowTitle(f"Testing {name} - {APP_NAME}")
        self._passed.clear()
        self.restart()

    def restart(self) -> None:
        """Enter the level or the world map again, with the edits held now;
        the ROM powers on again."""
        self.statusBar().showMessage(f"Loading {self._name}...")
        self._set_in_level(False)
        self.pause_action.setChecked(False)
        self._release_keys()
        self._sync_pads()
        self.restart_requested.emit()

    def _entered(self, entry: Entry) -> None:
        how = "restored" if entry.reused else "loaded"
        if self.clean:
            how += " clean"
        self.statusBar().showMessage(
            f"{self._name} {how} in {entry.duration * 1000:.0f} ms", 4000
        )
        self.picture.setFocus()

    def _set_paused(self, paused: bool) -> None:
        self.pause_action.setText("Resu&me" if paused else "&Pause")
        if paused:
            # Released before the game stops reading, or it is still held
            # when the game starts again.
            self._release_keys()
        self._session.set_paused(paused)
        self.picture.setFocus()

    def _advance(self) -> None:
        """Pause, the action showing it, then one frame. Held, the key
        repeats."""
        self.pause_action.setChecked(True)
        self._control(self._session.advance)

    def _control(self, ask, *arguments) -> None:
        """Ask a debug control of the session, and give the keyboard back to
        the picture."""
        ask(*arguments)
        self.picture.setFocus()

    def _declined(self, why: str) -> None:
        self.statusBar().showMessage(why[:1].upper() + why[1:], DECLINED_MS)

    def _set_in_level(self, in_level: bool) -> None:
        for action in self._level_actions:
            action.setEnabled(in_level)

    def _show_status(
        self, paused: bool, game_mode: int, fps: float, lag: int = 0
    ) -> None:
        self._set_in_level(game_mode == RUN_LEVEL)
        if game_mode == RUN_LEVEL:
            where = "in the level"
        elif game_mode == OVERWORLD:
            where = "on the world map"
        else:
            where = f"game mode ${game_mode:02X}"
        rate = "paused" if paused else f"{fps:.0f} fps"
        self._readout.setText(f"{where}    {rate}    {lag} lag frames")

    def _broke(self, report: CrashReport, how: str) -> None:
        """The cartridge stopped the run. At a break, Continue passes it
        and Stop Run or closing the dialog idles the run, which Restart
        enters again; a break passed before is passed again. Hung, Stop Run
        idles and Restart enters again. An entry it ended is shown, and the
        window closes."""
        if self._closing:
            return
        if how == ENDED_ENTRY:
            self._ask_crash(report, how)
            self.close()
            return
        if how == AT_BREAK and report.place in self._passed:
            self.statusBar().showMessage(f"Passed {report.headline} again", DECLINED_MS)
            self._session.pass_break()
            return
        self._release_keys()
        chosen = self._ask_crash(report, how)
        if chosen == CONTINUE:
            self._passed.add(report.place)
            self._session.pass_break()
            self.picture.setFocus()
            return
        self._session.idle()
        if chosen == RESTART:
            self.restart()
            return
        self._set_in_level(False)
        self._readout.setText("stopped")
        self.statusBar().showMessage(
            f"The run is stopped at {report.headline}. Restart to test again."
        )

    def _ask_crash(self, report: CrashReport, how: str) -> str | None:
        """Show ``report`` with the choices ``how`` leaves; the one made,
        ``None`` for stopping. A method so the tests replace it."""
        return CrashDialog(report, how, self).ask()

    def _not_tested(self, message: str) -> None:
        """The run was refused or the session lost: said, and the window
        closes. Nothing while it is closing: that is the close, not a fault."""
        if self._closing:
            return
        self.statusBar().clearMessage()
        self._alert(f"{self._name} could not be tested.", message)
        self.close()

    # -- the keyboard and the pads ---------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.isAutoRepeat() or not self._hold(event, True):
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.isAutoRepeat() or not self._hold(event, False):
            super().keyReleaseEvent(event)

    def _hold(self, event: QKeyEvent, down: bool) -> bool:
        """Press or release a key; ``False`` when no binding uses it, so it
        reaches the window's shortcuts."""
        keypad = bool(event.modifiers() & Qt.KeyboardModifier.KeypadModifier)
        bound = self._bindings.bound_codes()
        codes = [code for code in mesen_codes(event.key(), keypad) if code in bound]
        if not codes:
            return False
        if down:
            self._keys.update(codes)
        else:
            self._keys.difference_update(codes)
        self._send()
        return True

    def _send(self) -> None:
        """Tell the pad what both devices hold, when that changed."""
        held = self._bindings.held(self._keys | self._pad)
        if held != self._buttons:
            self._buttons = held
            self._session.set_buttons(held)

    def _release_keys(self) -> None:
        """Let go of the keyboard: nothing else would say a key came up once
        the window stops hearing it."""
        if self._keys:
            self._keys.clear()
            self._send()

    def _poll_pads(self) -> None:
        held = self._pads.poll()
        if held != self._pad:
            self._pad = held
            self._send()

    def _sync_pads(self) -> None:
        """Read the gamepads exactly while the window is open and in front,
        paused or not: a button held while paused is what a frame advance
        runs with."""
        self._set_pad_polling(not self._closing and self.isActiveWindow())

    def _set_pad_polling(self, on: bool) -> None:
        if on == (self._pads is not None):
            return
        if on:
            self._pads = open_pads(stored_deadzone())
            self._pad_timer.start(PAD_POLL_MS)
            return
        self._pad_timer.stop()
        self._pads.close()
        self._pads = None
        if self._pad:
            self._pad = frozenset()
            self._send()

    def reload_controls(self) -> None:
        """Take up bindings stored while the window was open; what was down
        under the old ones is let go."""
        self._bindings = stored_bindings()
        self._keys.clear()
        # Reopened: the deadzone came with the bindings.
        self._set_pad_polling(False)
        self._sync_pads()
        self._send()

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt override
        """The window coming to the front or leaving it: the keyboard is let
        go on the way out, and the pads follow. Activation, not focus: the
        toolbar taking the keyboard is still somebody playing."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange:
            if not self.isActiveWindow():
                self._release_keys()
            self._sync_pads()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        """Open with the picture at its default scale or larger: a frame
        remembered under fewer bars, or dragged smaller, is grown by what
        the picture is short of."""
        super().showEvent(event)
        self.layout().activate()
        short = (self.picture.sizeHint() - self.picture.size()).expandedTo(QSize())
        if short.width() or short.height():
            self.resize(self.size() + short)

    # -- the end ---------------------------------------------------------------

    def _alert(self, message: str, detail: str) -> None:
        """The window's one modal, a method so the tests replace it."""
        warn(self, message, detail)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        """Idle the session and hand it back, once, taking the window off its
        signals first so a picture in flight lands nowhere."""
        if not self._closing:
            self._closing = True
            self._set_pad_polling(False)
            session = self._session
            session.entered.disconnect(self._entered)
            session.frame.disconnect(self.picture.set_frame)
            session.status.disconnect(self._show_status)
            session.refused.disconnect(self._not_tested)
            session.failed.disconnect(self._not_tested)
            session.declined.disconnect(self._declined)
            session.broke.disconnect(self._broke)
            self.ram_watch.reads_changed.disconnect(session.set_reads)
            session.read.disconnect(self.ram_watch.show_reads)
            session.set_reads(())
            session.idle()
            save_bytes_setting(GEOMETRY_KEY, self.saveGeometry())
            self.closed.emit()
        super().closeEvent(event)
