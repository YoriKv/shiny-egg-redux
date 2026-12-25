"""The Properties panel's autoscroll fields: a checkpoint's page, and the
rows an autoscroller's sprite page adds for its track.

A field edit is the canvas's own operation on the tab's
:class:`~shiny_egg.ui.level_editing.LevelEditor`, one step of the project's
history, refused as the model refuses it. ``docs/editor/autoscroll.md`` is
the design.
"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from shiny_egg import autoscroll
from shiny_egg.autoscroll import (
    FREE_VERTICAL,
    MAX_SPEED,
    MAX_X,
    MAX_Y,
    MIN_SPEED,
    End,
)
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.level_autoscroll import CheckpointKey, speed_words
from shiny_egg.ui.messages import push_button
from shiny_egg.ui.panel_rows import (
    NarrowCombo,
    WrappedLabel,
    column,
    form_layout,
    pair,
    show_value,
    spin_box,
)

#: The track's end's two choices, in the combo's order.
ENDS = ((End.LOCK, "Lock the camera"), (End.FREE, "Free the camera"))
ADD_POINT = "Add Point"
REMOVE_POINT = "Remove Point"
PLAY = "Play Autoscroll"
STOP = "Stop Autoscroll"
PLAY_TIP = (
    "Play the camera's path in Camera Preview at game speed, to the track's"
    " end. Scrolling or Escape stops it."
)
STOP_TIP = "Stop the camera and leave Camera Preview, as Escape does."
SELECT_AUTOSCROLLER = "Select Autoscroller"
MAKE_OWN_COPY = "Make Own Copy"
#: Said of an autoscroller that leaves Y to the player.
FREE_VERTICAL_LINE = (
    "Leaves vertical scrolling to the player: the camera follows the track across only."
)


class PlayButton(QPushButton):
    """Play Autoscroll, worded Stop Autoscroll while a run plays, which
    it stops: it follows the pane's :attr:`~Editors.playing`."""

    def __init__(self, editors: Editors) -> None:
        super().__init__()
        self.setAutoDefault(False)
        self._editors = editors
        self.clicked.connect(lambda _=False: self._pressed())
        editors.playing_set.connect(self._follow)
        self._follow(editors.playing)

    def _follow(self, playing: bool) -> None:
        self.setText(STOP if playing else PLAY)
        self.setToolTip(STOP_TIP if playing else PLAY_TIP)

    def _pressed(self) -> None:
        editors = self._editors
        if editors.playing:
            editors.stop_autoscroll()
        else:
            editors.editor.play_autoscroll()


class CheckpointPage(QWidget):
    """One checkpoint: its track and number, read-only; its cell and speed,
    which edit its record; Add Point, Remove Point, Select Autoscroller and
    Play Autoscroll."""

    def __init__(self, editors: Editors) -> None:
        super().__init__()
        self._editors = editors
        self.track = WrappedLabel()
        self.track.setToolTip(
            "The autoscroller this track belongs to. The track is the same in"
            " every level."
        )
        self.number = WrappedLabel()
        self.number.setToolTip("Its position along the track, counted from the start.")
        self.x = spin_box(
            "Across, in cells: the camera's left edge on arriving.", self._moved
        )
        self.y = spin_box(
            "Down, in cells: the camera's top edge on arriving, 28 pixels below"
            " the cell's top.",
            self._moved,
        )
        self.speed = spin_box(
            "How fast the camera moves here from the previous checkpoint: 16 is"
            " one pixel a frame along its main direction.",
            self._speed_changed,
        )
        self.pixels = QLabel()
        speed = QWidget()
        row = QHBoxLayout(speed)
        row.setContentsMargins(0, 0, 0, 0)
        # The box keeps the width of its widest value, whatever the words say.
        self.speed.setRange(MIN_SPEED, MAX_SPEED)
        self.speed.setFixedWidth(self.speed.sizeHint().width())
        row.addWidget(self.speed)
        row.addWidget(self.pixels, 1)
        self.add = push_button(
            ADD_POINT,
            lambda: editors.editor.add_checkpoint(),
            "Add a checkpoint after this one: halfway to the next, or one screen"
            " further after the last.",
        )
        self.remove = push_button(
            REMOVE_POINT,
            lambda: editors.editor.remove_checkpoint(),
            "Remove this checkpoint from the track. Delete does the same.",
        )
        self.owner = push_button(
            SELECT_AUTOSCROLLER,
            lambda: editors.editor.select_track_sprite(),
            "Select the autoscroller this track came from, at the other end of"
            " the dashed line.",
        )
        self.play = PlayButton(editors)
        form = form_layout()
        for text, field in (
            ("Track", self.track),
            ("Checkpoint", self.number),
            ("X", pair(self.x, self.y)),
            ("Speed", speed),
        ):
            form.addRow(text, field)
        self.setLayout(column(form, self.add, self.remove, self.owner, self.play))

    def show_checkpoint(self, key: CheckpointKey) -> None:
        editor = self._editors.editor
        here = editor.checkpoint(key)
        self.track.setText(f"${key.sprite:03X}")
        count = len(editor.autoscroll.track(key.sprite))
        self.number.setText(f"{key.number + 1} of {count}")
        show_value(self.x, here.x, 0, MAX_X)
        show_value(self.y, here.y, 0, MAX_Y)
        show_value(self.speed, here.speed, MIN_SPEED, MAX_SPEED)
        self.pixels.setText(speed_words(here.speed))
        self.owner.setEnabled(editor.track_uid is not None)

    def _moved(self) -> None:
        self._editors.editor.move_checkpoint_to(self.x.value(), self.y.value())

    def _speed_changed(self) -> None:
        self._editors.editor.set_checkpoint_speed(self.speed.value())


class TrackRows(QWidget):
    """An autoscroller's track, under its sprite page: its end, its
    checkpoints' count, the bytes free, what it leaves to the player, the
    other levels that place it, the tracks it shares records with and Make
    Own Copy, Add Point and Play Autoscroll."""

    def __init__(self, editors: Editors) -> None:
        super().__init__()
        self._editors = editors
        self.end = NarrowCombo()
        for end, text in ENDS:
            self.end.addItem(text, end)
        self.end.setToolTip(
            "What the camera does at the track's last checkpoint: stay locked"
            " there, or follow the player again. Every track that shares these"
            " checkpoints ends the same way."
        )
        self.end.activated.connect(lambda _row: self._end_changed())
        self.count = QLabel()
        self.count.setToolTip("How many checkpoints the track has.")
        self.free = WrappedLabel()
        self.free.setToolTip(
            "Space left for the checkpoints of all tracks: each checkpoint takes"
            " 3 bytes, each track end 1."
        )
        self.vertical = WrappedLabel(FREE_VERTICAL_LINE)
        self.placing = WrappedLabel()
        self.placing.setToolTip("The other levels that place this autoscroller.")
        self.sharing = WrappedLabel()
        self.copy = push_button(
            MAKE_OWN_COPY,
            lambda: editors.editor.own_copy(),
            "Give this track its own copy of the checkpoints, so editing them"
            " changes only this track.",
        )
        self.add = push_button(
            ADD_POINT,
            lambda: editors.editor.add_checkpoint(),
            "Add a checkpoint one screen past the track's last.",
        )
        self.play = PlayButton(editors)
        form = form_layout()
        form.addRow("Track End", self.end)
        form.addRow("Checkpoints", self.count)
        form.addRow("Free", self.free)
        self.setLayout(
            column(
                form,
                self.vertical,
                self.placing,
                self.sharing,
                self.copy,
                self.add,
                self.play,
            )
        )

    def show_track(self, sprite: int, level: int) -> None:
        """``sprite``'s track, its sprite placed in ``level``."""
        editors = self._editors
        model = editors.editor.autoscroll
        self.end.setCurrentIndex(
            next(row for row, (end, _) in enumerate(ENDS) if end == model.end(sprite))
        )
        self.count.setText(str(len(model.track(sprite))))
        self.free.setText(f"{model.free} bytes")
        self.vertical.setVisible(sprite in FREE_VERTICAL)
        names = editors.editor.names
        others = [
            names.short(other)
            for other in autoscroll.placing(editors.use_index, sprite)
            if other != level
        ]
        self.placing.setText(
            "Placed in no other level."
            if not others
            else f"Also placed in {', '.join(others)}. The track is the same in"
            " every level, so edits change it there too."
        )
        sharing = model.sharing(sprite)
        self.sharing.setText(
            f"Shares checkpoints with {', '.join(f'${one:03X}' for one in sharing)}:"
            " editing a shared checkpoint changes both."
        )
        self.sharing.setVisible(bool(sharing))
        self.copy.setVisible(bool(sharing))

    def _end_changed(self) -> None:
        self._editors.editor.set_track_end(self.end.currentData())
