"""Project > Title Screen's screen and Play: the whole screen as the
cartridge draws it (:func:`shiny_egg.title_view.frame`) on a
:class:`~shiny_egg.ui.canvas.Canvas`, each world's star outlined and
numbered, over the
:class:`~shiny_egg.ui.title_preview_controls.PreviewControls` that change
only what it shows.

:class:`ScreenPreview` draws each screen off the UI thread, the newest asked
for once the one in flight lands. While Play is on, a screen drawn waits for
the next tick to be shown, and a tick whose screen is still being drawn
waits too, so the screen changes only on ticks and skips none. The objects
the slots move (:mod:`shiny_egg.title_behaviors`) are at the tick shown:
moved there from the flat island's records when the world, the island's
records, the angle or the tick is changed, and a tick on at each of Play's
ticks. The window lays out its canvas and controls and tells it what it
draws from; it says back the object a click on the screen picks, a failure
and why Play stops.

``docs/editor/title-screen.md`` "The window" is the design.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor

from shiny_egg import title_behaviors, title_view
from shiny_egg import title_island as island
from shiny_egg import title_scene as scene_model
from shiny_egg import title_screen as model
from shiny_egg.marks import boxed
from shiny_egg.raster import Raster
from shiny_egg.ui.canvas import ZOOM_STEPS, Canvas, Label, Mark
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.render import black_image, raster_to_image
from shiny_egg.ui.title_island_view import IslandEditor
from shiny_egg.ui.title_preview_controls import DRIFTS, PreviewControls

#: A star's outline, over a dark casing as the World Map's stages are.
STAR_COLOR = QColor(0xFF, 0xFF, 0xFF)
#: The screen's size before it arrives.
SCREEN = (title_view.WIDTH, title_view.LINES)
#: Play's tick: four frames at the NTSC rate, in milliseconds.
TICK_MS = round(1000 * scene_model.FRAMES_PER_TICK / scene_model.FRAME_RATE)
#: Layer 3 X is a 16-bit register, and the cloud bands read past its low
#: 9 bits.
LAYER3_X_MASK = 0xFFFF
#: What Play says when it stops for want of the scene.
CANNOT_PLAY = "The title's scene cannot be read, so it cannot play."


def draw_frame(
    still: title_view.Still,
    records: Sequence[island.Record],
    angle: int,
    drift: int,
    tick: int | None,
    gradient: Sequence[int],
    stars: int,
) -> Raster:
    """The screen: run on the reader's thread."""
    return title_view.frame(still, records, angle, drift, tick, gradient, stars)


def pick(
    still: title_view.Still,
    records: Sequence[island.Record],
    angle: int,
    x: int,
    y: int,
) -> int | None:
    """The record whose pixel is at ``x``, ``y`` of the screen."""
    return title_view.object_at(still, records, angle, x, y)


class ScreenPreview(QObject):
    """The screen, its controls and Play. The window sets :attr:`still`,
    :attr:`gradient` and :attr:`slot_tables`, gives the world by
    :meth:`show_world` and the scene by :meth:`set_scene`, and calls
    :meth:`ask_frame` when what the screen draws from changed; the flat
    island's records come from ``islands``."""

    #: A click on the screen picked a record, or none: its index.
    picked = Signal(object)
    #: A screen could not be drawn: the exception.
    failed = Signal(object)
    #: Play stopped for a reason to say: the text.
    said = Signal(str)

    def __init__(
        self, islands: IslandEditor, framer: Reader, zoom: int, parent: QObject
    ) -> None:
        super().__init__(parent)
        self._islands = islands
        self._framer = framer
        self.world = 1
        #: What the shown world's screen draws from, once its pictures are
        #: in; ``None`` until then.
        self.still: title_view.Still | None = None
        #: The scene as last read; ``None`` where it cannot be.
        self.scene: scene_model.Scene | None = None
        #: The band's gradient colors.
        self.gradient: tuple[int, ...] = ()
        #: The tables the slots' behaviors read; ``None`` until the sources
        #: are in.
        self.slot_tables: title_behaviors.Tables | None = None
        #: The moving objects at tick 0, as last laid from the flat island,
        #: and at the tick shown; ``None`` to lay them again.
        self._start: title_behaviors.Moving | None = None
        self._moving: title_behaviors.Moving | None = None
        #: A screen was asked for while one was being drawn.
        self._frame_wanted = False
        #: What the last screen asked for was drawn from, so the same one is
        #: not drawn again: an edit of what it does not show, such as the
        #: walk, asks for none.
        self._framed: tuple | None = None
        #: A screen drawn while Play is on, shown at the next tick.
        self._held: Raster | None = None
        #: Layer 3 X, 16 bits as the cartridge holds it: the Sky drift
        #: slider shows it modulo its width and sets it when moved by hand.
        self._layer3_x = 0
        self._playing = QTimer(self)
        self._playing.setTimerType(Qt.TimerType.PreciseTimer)
        self._playing.setInterval(TICK_MS)
        self._playing.timeout.connect(self._tick)

        self.canvas = Canvas()
        self.canvas.set_picture(black_image(*SCREEN), QColor(Qt.GlobalColor.black))
        self.canvas.clicked.connect(self._screen_clicked)
        self.canvas.set_zoom(zoom)
        self.controls = controls = PreviewControls()
        controls.zoom.set_zoom(zoom)
        controls.zoom.activated.connect(lambda at: self.canvas.set_zoom(ZOOM_STEPS[at]))
        controls.play.toggled.connect(self._play_toggled)
        controls.angle.valueChanged.connect(self._restart)
        controls.tick.valueChanged.connect(self._restart)
        controls.drift.valueChanged.connect(self._drift_moved)
        controls.star_count.valueChanged.connect(self.ask_frame)
        controls.stars_box.toggled.connect(self._draw_marks)
        controls.band_box.toggled.connect(self.ask_frame)

    @property
    def reading(self) -> bool:
        """A screen is being drawn."""
        return self._framer.reading

    def show_world(self, world: int, still: title_view.Still | None) -> None:
        """Show world ``world``, whose screen draws from ``still`` where its
        pictures are kept: the screen black until it is drawn."""
        self.world = world
        self.still = still
        self.canvas.set_picture(black_image(*SCREEN), QColor(Qt.GlobalColor.black))
        self._framed = None

    def set_scene(self, scene: scene_model.Scene | None) -> None:
        """The scene as read, ``None`` where it cannot be: the Tick slider
        runs through its band's cycle."""
        self.scene = scene
        if scene is None:
            return
        ticks = scene_model.cycle(scene.color_band)
        tick = self.controls.tick
        tick.setRange(0, ticks - 1)
        tick.setToolTip(
            f"The tick shown: the band's, of its cycle of {ticks}, and the "
            f"objects', moved there from tick 0"
        )

    def stop(self) -> None:
        """Turn Play off."""
        self.controls.play.setChecked(False)

    def _records(self) -> tuple[island.Record, ...] | None:
        """The records the screen shows: the flat island's as drawn, those
        the slots move at the tick shown. Laid again from the flat island's
        when they changed."""
        islands, tables = self._islands, self.slot_tables
        if islands.found is None or islands.world != self.world or tables is None:
            return None
        start = title_behaviors.from_records(
            tuple(one.record for one in islands.placed()),
            islands.found,
            self.world,
            islands.final_cleared,
        )
        if start != self._start or self._moving is None:
            self._start = start
            controls = self.controls
            self._moving = title_behaviors.stepped(
                start, tables, controls.angle.value(), controls.tick.value()
            )
        return self._moving.placed()

    def _drift_moved(self, value: int) -> None:
        """The Sky drift slider moved by hand: Layer 3 X is what it shows."""
        self._layer3_x = value
        self.ask_frame()

    def _restart(self) -> None:
        """Move the objects from tick 0 to the tick and angle shown."""
        self._moving = None
        self.ask_frame()

    def ask_frame(self) -> None:
        """Draw the screen at the controls' values, or once the one in
        flight lands."""
        still = self.still
        records = self._records()
        if still is None or records is None:
            return
        if self._framer.reading:
            self._frame_wanted = True
            return
        self._frame_wanted = False
        controls = self.controls
        angle, drift = controls.angle.value(), self._layer3_x
        tick = controls.tick.value() if controls.band_box.isChecked() else None
        gradient, stars = self.gradient, controls.star_count.value()
        asked = (still, records, angle, drift, tick, gradient, stars)
        last = self._framed
        if last is not None and last[0] is still and last[1:] == asked[1:]:
            return
        self._framed = asked
        self._framer.ask(
            lambda: draw_frame(still, records, angle, drift, tick, gradient, stars),
            lambda frame: self._frame_drawn(still, frame),
            self._frame_failed,
        )

    def _frame_drawn(self, still: title_view.Still, frame: Raster) -> None:
        """Show the screen, or hold it for the next tick while Play is on;
        one asked for meanwhile replaces it. A screen drawn from another
        world's still than the one shown is dropped."""
        if self.still is still:
            if self._playing.isActive():
                self._held = frame
            else:
                self._show_frame(frame)
        if self._frame_wanted:
            self.ask_frame()

    def _show_frame(self, frame: Raster) -> None:
        self.canvas.set_picture(raster_to_image(frame), QColor(Qt.GlobalColor.black))
        self._draw_marks()

    def _frame_failed(self, error: Exception) -> None:
        self._framed = None
        self.stop()
        self.failed.emit(error)

    def _draw_marks(self) -> None:
        if not self.controls.stars_box.isChecked() or self.scene is None:
            self.canvas.set_outlines((), ())
            return
        marks, labels = [], []
        for world in range(1, island.WORLDS + 1):
            box = model.star_box(world, self.scene.stars)
            marks.append(Mark(boxed(box), STAR_COLOR, cased=True))
            labels.append(Label((box[0], box[1] - 1), str(world), key=("star", world)))
        self.canvas.set_outlines(marks, labels)

    def _play_toggled(self, on: bool) -> None:
        if on:
            self._playing.start()
            return
        self._playing.stop()
        if self._held is not None:
            self._show_frame(self._held)
            self._held = None

    def _tick(self) -> None:
        """Play's tick: show the screen held, then :meth:`advance`. A tick
        whose screen is still being drawn does nothing, so playback runs late
        rather than skipping a tick."""
        if self._framer.reading:
            return
        if self._held is not None:
            self._show_frame(self._held)
            self._held = None
        self.advance()

    def advance(self) -> None:
        """One tick: the angle by the idle turn step as read, the objects a
        tick at that angle, the band a tick, and the sky by what four frames
        of that step add to Layer 3 X."""
        if self.scene is None:
            self.stop()
            self.said.emit(CANNOT_PLAY)
            return
        controls = self.controls
        step = self.scene.turns[scene_model.IDLE_TURN]
        moving = self._records() is not None
        self._layer3_x = (
            self._layer3_x + scene_model.FRAMES_PER_TICK * step
        ) & LAYER3_X_MASK
        controls.step_to(
            (controls.angle.value() + step) % title_view.ANGLES,
            (controls.tick.value() + 1) % (controls.tick.maximum() + 1),
            self._layer3_x % DRIFTS,
        )
        if moving:
            self._moving = title_behaviors.step(
                self._moving, self.slot_tables, controls.angle.value()
            )
        self.ask_frame()

    def _screen_clicked(self, pixel: QPoint, _modifiers: Qt.KeyboardModifier) -> None:
        """Pick the object whose pixel is under the click, or none."""
        still = self.still
        records = self._records()
        if still is None or records is None:
            return
        self.picked.emit(
            pick(still, records, self.controls.angle.value(), pixel.x(), pixel.y())
        )
