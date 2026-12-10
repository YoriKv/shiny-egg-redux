"""The window a level, the world map or the whole ROM is tested in: its
picture, Restart
and Pause, and the keyboard and gamepads that drive the pad.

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

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QLabel, QMainWindow, QToolBar, QWidget

from shiny_egg import APP_NAME
from shiny_egg.pads import PadReader, open_pads
from shiny_egg.play_request import OVERWORLD, RUN_LEVEL, Buttons, Entry
from shiny_egg.ui.controls_dialog import bindings as stored_bindings
from shiny_egg.ui.controls_dialog import deadzone as stored_deadzone
from shiny_egg.ui.keys import keyed
from shiny_egg.ui.messages import warn
from shiny_egg.ui.play_controller import PlayController
from shiny_egg.ui.play_picture import PlayPicture
from shiny_egg.ui.qt_keys import mesen_codes
from shiny_egg.ui.settings import load_bytes_setting, save_bytes_setting

#: The window's keys, which the shortcut guide lists by hand.
RESTART_KEY = "Ctrl+R"
PAUSE_KEY = "F6"

#: How often the gamepads are read while a run is played: half a frame, so a
#: tap shorter than one still lands.
PAD_POLL_MS = 8

#: The window's frame, remembered as it closes.
GEOMETRY_KEY = "test/geometry"


class PlayWindow(QMainWindow):
    """A running level, Restart and Pause, and what drives its pad."""

    #: Restart was asked for: the editor enters the window's level again.
    restart_requested = Signal()
    #: The window closed; the session it showed is idle.
    closed = Signal()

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
        self._paused = False
        self._closing = False

        self.picture = PlayPicture()
        self.setCentralWidget(self.picture)
        self._build_toolbar()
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

    def _build_toolbar(self) -> None:
        bar = QToolBar("Test", self)
        bar.setObjectName("play-bar")
        bar.setMovable(False)
        bar.toggleViewAction().setVisible(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)
        self.restart_action = QAction("&Restart", self)
        self.restart_action.setShortcut(QKeySequence(RESTART_KEY))
        self.restart_action.setToolTip(
            keyed("Restart the run with the edits held now", self.restart_action)
        )
        self.restart_action.triggered.connect(self.restart)
        bar.addAction(self.restart_action)
        self.pause_action = QAction("&Pause", self)
        self.pause_action.setShortcut(QKeySequence(PAUSE_KEY))
        self.pause_action.setToolTip(keyed("Pause the run", self.pause_action))
        self.pause_action.setCheckable(True)
        self.pause_action.toggled.connect(self._set_paused)
        bar.addAction(self.pause_action)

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
        self.restart()

    def restart(self) -> None:
        """Enter the level or the world map again, with the edits held now;
        the ROM powers on again."""
        self.statusBar().showMessage(f"Loading {self._name}...")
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
        self._paused = paused
        self.pause_action.setText("Resu&me" if paused else "&Pause")
        if paused:
            # Released before the game stops reading, or it is still held
            # when the game starts again.
            self._release_keys()
        self._sync_pads()
        self._session.set_paused(paused)
        self.picture.setFocus()

    def _show_status(self, paused: bool, game_mode: int, fps: float) -> None:
        if game_mode == RUN_LEVEL:
            where = "in the level"
        elif game_mode == OVERWORLD:
            where = "on the world map"
        else:
            where = f"game mode ${game_mode:02X}"
        rate = "paused" if paused else f"{fps:.0f} fps"
        self._readout.setText(f"{where}    {rate}")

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
        """Read the gamepads exactly while somebody plays: the window open,
        the run not paused, the window in front."""
        self._set_pad_polling(
            not self._closing and not self._paused and self.isActiveWindow()
        )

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
            session.idle()
            save_bytes_setting(GEOMETRY_KEY, self.saveGeometry())
            self.closed.emit()
        super().closeEvent(event)
