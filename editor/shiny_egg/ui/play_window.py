"""The window a level, the world map or the whole ROM is tested in: its
picture, Restart, Pause, Mute, the debug controls and Test Options on its
toolbar, every action on its menu bar, and the keyboard and gamepads that
drive the pad.

It is handed a :class:`~shiny_egg.ui.play_controller.PlayController` and never ends one:
the session is the editor's (:mod:`shiny_egg.ui.testing`), and closing the
window only idles it. Restart asks the editor for the run again, so it
carries the edits held at that moment.

**Two devices, one pad.** Keys arrive as Qt events
(:func:`~shiny_egg.ui.qt_keys.mesen_codes`) and gamepads are polled
(:func:`~shiny_egg.pads.open_pads`); both become Mesen codes answered by the
stored bindings (:mod:`shiny_egg.ui.controls_dialog`), and the pad is told
what is held, recomputed from everything down. A key no binding uses falls
through to the window's shortcuts.

**Behind another window** the run is muted or paused, as Test Options
say: the window reads them itself at each activation change, and
again when they are stored while it is open (:meth:`PlayWindow.reload_options`).
A pause it made is the only one its coming back resumes, and a mute the
person made outlasts both.
``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QKeyEvent, QKeySequence, QShowEvent
from PySide6.QtWidgets import QLabel, QMainWindow, QToolBar, QWidget

from shiny_egg import APP_NAME
from shiny_egg.crash import CrashReport
from shiny_egg.pads import PadReader, open_pads
from shiny_egg.play_request import (
    OVERWORLD,
    RUN_LEVEL,
    TITLE_MODES,
    Buttons,
    Entry,
    Item,
    Kind,
)
from shiny_egg.test_options import Unfocused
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
from shiny_egg.ui.settings import (
    load_bool_setting,
    load_bytes_setting,
    save_bool_setting,
    save_bytes_setting,
)
from shiny_egg.ui.test_options_dialog import options

#: The window's keys, which the shortcut guide lists by hand.
RESTART_KEY = "Ctrl+R"
PAUSE_KEY = "F6"
ADVANCE_KEY = "F7"
MUTE_KEYS = ("F5", "M")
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
#: Whether the person muted the window's runs, remembered for the next window.
MUTED_KEY = "test/muted"


@dataclass(frozen=True)
class Row:
    """A row of the window's menu bar: the window's action of that name, and
    for a row with a key, the key it is made with and how Help > Shortcuts
    says it."""

    action: str
    key: str | tuple[str, ...] | QKeySequence.StandardKey | None = None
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
                "Restart with your latest edits",
            ),
            Row("pause_action", PAUSE_KEY, "Pause or resume"),
            Row("advance_action", ADVANCE_KEY, "Pause and advance one frame"),
            Row("mute_action", MUTE_KEYS, "Mute or unmute"),
            None,
            Row("close_action", QKeySequence.StandardKey.Close, "Close the window"),
        ),
    ),
    (
        "&Debug",
        (
            Row("egg_action", GIVE_EGG_KEY, "Give Yoshi a green egg"),
            Row("key_action", GIVE_KEY_KEY, "Give Yoshi a key"),
            Row(
                "invincible_action",
                INVINCIBLE_KEY,
                "Turn invincibility on or off",
            ),
            Row("stars_action", STARS_KEY, "Fill the star counter to 30"),
            None,
            Row("ram_watch_action", RAM_WATCH_KEY, "Show or hide RAM Watch"),
        ),
    ),
    ("&Options", (Row("options_action"), Row("controls_action"))),
)

#: The window's toolbar: the actions it carries as buttons, ``None`` a
#: separator. Each is a row of :data:`MENUS` too.
TOOLBAR: tuple[str | None, ...] = (
    "restart_action",
    "pause_action",
    "mute_action",
    None,
    "egg_action",
    "key_action",
    "invincible_action",
    "stars_action",
    None,
    "options_action",
)


class PlayWindow(QMainWindow):
    """A running level, Restart, Pause, Mute and the debug controls, and what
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
        #: What is tested, which Restart keeps; the level tested, ``None``
        #: for any other kind; and its name as the title says it.
        self.kind = Kind.LEVEL
        self.level: int | None = None
        self._name = ""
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
        #: The window paused the run as it left the front: its coming back
        #: resumes it. Dropped by Restart, the person pausing or resuming,
        #: and the run idled or stopped.
        self._paused_behind = False
        #: The Pause action is being toggled on the window's own account,
        #: not the person's.
        self._pausing = False
        #: The run was idled at a stop the cartridge made, until Restart:
        #: nothing to pause or resume.
        self._idle = False
        #: The crash report is open over the window: its coming and going is
        #: not the window leaving the front.
        self._asking = False

        self.picture = PlayPicture()
        self.setCentralWidget(self.picture)
        # Hidden until asked for: nothing is read while it is.
        self.ram_watch = RamWatch(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.ram_watch)
        self.ram_watch.hide()
        self._build_actions()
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

    def _build_actions(self) -> None:
        """Every action of the window, which :data:`TOOLBAR` and :data:`MENUS`
        lay out."""
        self.restart_action = self._action(
            "&Restart",
            RESTART_KEY,
            "Restart with your latest edits",
            self.restart,
        )
        self.pause_action = self._action("&Pause", PAUSE_KEY, "Pause or resume", None)
        self.pause_action.setCheckable(True)
        self.pause_action.toggled.connect(self._set_paused)
        self.mute_action = self._action("M&ute", MUTE_KEYS, "Mute or unmute", None)
        self.mute_action.setCheckable(True)
        self.mute_action.setChecked(load_bool_setting(MUTED_KEY, False))
        self._name_mute()
        self.mute_action.toggled.connect(self._set_muted)
        self.advance_action = self._action(
            "&Frame Advance",
            ADVANCE_KEY,
            "Pause and advance one frame",
            self._advance,
        )
        self.egg_action = self._action(
            "&Egg",
            GIVE_EGG_KEY,
            "Give Yoshi a green egg",
            lambda: self._control(self._session.give, Item.EGG),
        )
        self.key_action = self._action(
            "&Key",
            GIVE_KEY_KEY,
            "Give Yoshi a key",
            lambda: self._control(self._session.give, Item.KEY),
        )
        self.invincible_action = self._action(
            "&Invincible",
            INVINCIBLE_KEY,
            "Make Yoshi invincible",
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
        self.ram_watch_action = self.ram_watch.toggleViewAction()
        self.ram_watch_action.setText("&RAM Watch")
        self.ram_watch_action.setShortcut(QKeySequence(RAM_WATCH_KEY))
        self.ram_watch_action.setToolTip(
            keyed("Watch RAM values while the game runs", self.ram_watch_action)
        )
        self.close_action = QAction("&Close", self)
        self.close_action.setShortcuts(QKeySequence.StandardKey.Close)
        self.close_action.setToolTip(keyed("Close the window", self.close_action))
        self.close_action.triggered.connect(self.close)
        self.options_action = QAction("Test &Options...", self)
        self.options_action.setToolTip(
            "Change the test options.\n"
            "• Window loses focus: applies right away\n"
            "• Everything else: applies on the next restart"
        )
        self.options_action.triggered.connect(lambda: self.options_requested.emit())
        self.controls_action = QAction("Edit Test &Controls...", self)
        self.controls_action.setToolTip(
            "Change the keys and gamepad buttons used to play."
        )
        self.controls_action.triggered.connect(lambda: self.controls_requested.emit())

    def _build_toolbar(self) -> None:
        """The toolbar, from :data:`TOOLBAR`."""
        bar = QToolBar("Test", self)
        bar.setObjectName("play-bar")
        bar.setMovable(False)
        bar.toggleViewAction().setVisible(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)
        for name in TOOLBAR:
            if name is None:
                bar.addSeparator()
            else:
                bar.addAction(getattr(self, name))

    def _action(self, text: str, key: str | tuple[str, ...], tip: str, act) -> QAction:
        """An action on ``key``, or on each of several, its tooltip naming
        them; ``act`` runs when it is triggered."""
        action = QAction(text, self)
        keys = (key,) if isinstance(key, str) else key
        action.setShortcuts([QKeySequence(one) for one in keys])
        action.setToolTip(keyed(tip, action))
        if act is not None:
            action.triggered.connect(act)
        return action

    def _build_menus(self) -> None:
        """The menu bar, from :data:`MENUS`: the toolbar's actions, and the
        rows no button carries. A menu opening lets go of the keyboard, as
        the window leaving the front does, and a row acting gives it back to
        the picture."""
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
        self, kind: Kind, name: str, level: int | None = None, clean: bool = False
    ) -> None:
        """Test what ``kind`` names, ``level`` for a level's run, called
        ``name``, replacing whatever runs; its runs clean when ``clean``."""
        self.kind = kind
        self.level = level
        self._name = name
        self.clean = clean
        self.setWindowTitle(f"Testing {name} - {APP_NAME}")
        self._passed.clear()
        self.restart()

    def restart(self) -> None:
        """Enter the level, the world map or the title again, with the edits
        held now; the ROM powers on again."""
        self.statusBar().showMessage(f"Loading {self._name}...")
        self._set_in_level(False)
        self.pause_action.setChecked(False)
        self._paused_behind = self._idle = False
        self._release_keys()
        self._sync_pads()
        # Asked first, so the run entered next starts as quiet as wanted.
        self._session.set_muted(self._mute_wanted())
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
        if not self._pausing:
            # The person's: a pause the window made is theirs now.
            self._paused_behind = False
        self.pause_action.setText("Resu&me" if paused else "&Pause")
        if paused:
            # Released before the game stops reading, or it is still held
            # when the game starts again.
            self._release_keys()
        self._session.set_paused(paused)
        self.picture.setFocus()

    def _set_muted(self, muted: bool) -> None:
        """The person's mute, remembered for the next window."""
        self._name_mute()
        save_bool_setting(MUTED_KEY, muted)
        self._session.set_muted(self._mute_wanted())
        self.picture.setFocus()

    def _name_mute(self) -> None:
        """Mute reads Unmute while it is on, as Pause reads Resume."""
        self.mute_action.setText("&Unmute" if self.mute_action.isChecked() else "M&ute")

    def _advance(self) -> None:
        """Pause, the action showing it, then one frame. Held, the key
        repeats. The person's pause, as Pause would be."""
        self._paused_behind = False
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
        elif game_mode in TITLE_MODES:
            where = "on the title screen"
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
            self._ask(report, how)
            self.close()
            return
        if how == AT_BREAK and report.place in self._passed:
            self.statusBar().showMessage(
                f"Continued past {report.headline} again", DECLINED_MS
            )
            self._session.pass_break()
            return
        self._release_keys()
        chosen = self._ask(report, how)
        if chosen == CONTINUE:
            self._passed.add(report.place)
            self._session.pass_break()
            self.picture.setFocus()
            return
        self._session.idle()
        self._paused_behind = False
        self._idle = True
        if chosen == RESTART:
            self.restart()
            return
        self._set_in_level(False)
        self._readout.setText("stopped")
        self.statusBar().showMessage(
            f"The game stopped at {report.headline}. Restart to test again."
        )

    def _ask(self, report: CrashReport, how: str) -> str | None:
        """:meth:`_ask_crash`, the window's activation changes ignored while
        it is open: the run stands stopped under it, and what was paused
        behind another window stays so."""
        self._asking = True
        try:
            return self._ask_crash(report, how)
        finally:
            self._asking = False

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
        self._set_pad_polling(not self._closing and self._in_front())

    def _set_pad_polling(self, on: bool) -> None:
        """Start or stop asking the reader. It is opened the first time the
        window is in front and kept while the window is behind: a reader
        takes each axis' rest as it opens, so one opened again on every
        return would take a direction held then as the rest, and hold the
        opposite one from there on."""
        if on == self._pad_timer.isActive():
            return
        if on:
            if self._pads is None:
                self._pads = open_pads(int(self.winId()), stored_deadzone())
            self._pad_timer.start(PAD_POLL_MS)
            return
        self._pad_timer.stop()
        if self._pad:
            self._pad = frozenset()
            self._send()

    def _close_pads(self) -> None:
        self._set_pad_polling(False)
        if self._pads is not None:
            self._pads.close()
            self._pads = None

    def reload_controls(self) -> None:
        """Take up bindings stored while the window was open; what was down
        under the old ones is let go."""
        self._bindings = stored_bindings()
        self._keys.clear()
        # Reopened: the deadzone came with the bindings.
        self._close_pads()
        self._sync_pads()
        self._send()

    def reload_options(self) -> None:
        """Take up test options stored while the window was open: what the
        run does when the window loses focus applies immediately."""
        self._follow_front()

    def _in_front(self) -> bool:
        """The window is the active one and not minimized: a window is made
        active as it is minimized, which is nobody playing."""
        return self.isActiveWindow() and not self.isMinimized()

    def _mute_wanted(self) -> bool:
        """Muted by the person, or by the options behind another window: the
        one answer every path sends, so none unmutes the person's mute."""
        if self.mute_action.isChecked():
            return True
        return options().unfocused == Unfocused.MUTE and not self._in_front()

    def _follow_front(self) -> None:
        """Mute the run, or pause or resume it, as the options ask for the
        window in front or behind. Only a run going by the Pause action is
        paused, and only the window's own pause resumed, so the person's
        pause stays and an idled run is never run."""
        if self._closing or self._asking:
            return
        self._session.set_muted(self._mute_wanted())
        behind = options().unfocused == Unfocused.PAUSE and not self._in_front()
        if behind and not (self._idle or self.pause_action.isChecked()):
            self._pause_for_window(True)
            self._paused_behind = True
        elif not behind and self._paused_behind:
            self._paused_behind = False
            self._pause_for_window(False)

    def _pause_for_window(self, paused: bool) -> None:
        """Check or uncheck Pause, the one path that pauses, on the window's
        own account."""
        self._pausing = True
        try:
            self.pause_action.setChecked(paused)
        finally:
            self._pausing = False

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt override
        """The window coming to the front or leaving it: the keyboard is let
        go on the way out, the pads follow, and the run is muted or paused
        as the options ask (:meth:`_follow_front`). Activation, not focus:
        the toolbar taking the keyboard is still somebody playing. Minimized
        or restored is the same question asked again (:meth:`_in_front`)."""
        super().changeEvent(event)
        if event.type() in (
            QEvent.Type.ActivationChange,
            QEvent.Type.WindowStateChange,
        ):
            if not self._in_front():
                self._release_keys()
            self._sync_pads()
            self._follow_front()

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
            self._close_pads()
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
