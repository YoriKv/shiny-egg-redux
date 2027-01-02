"""Editing a level's objects and sprites on the canvas: what a click, a drag
and a key mean, the selection, and the undo stack.

:class:`LevelEditor` holds the document (:class:`shiny_egg.edit.Level`) in a
:class:`~shiny_egg.history.History`, listens to the canvas's gestures and
hands it the marks to draw. It does not load or save: it says
:attr:`LevelEditor.document_changed`, and the pane redraws the picture and
stages the file. Shift adding to the selection and Ctrl on a move are read
through :func:`~shiny_egg.ui.keys.canvas_modifiers`, which Editor Settings may
swap; every other modifier is the key held.
``docs/editor/editing.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent

from shiny_egg import (
    autoscroll,
    catalog,
    generator_badges,
    header_catalog,
    object_collision,
    sprite_alerts,
    sprite_behavior,
    sprite_caps,
    sprite_catalog,
    sprite_spawns,
)
from shiny_egg.art_plan import ArtPlan, Basis
from shiny_egg.autoscroll import Autoscroll, AutoscrollError, Checkpoint, End
from shiny_egg.badges import Badge
from shiny_egg.edit import Item, Level, PlacedSprite, grouped, nominal, origin
from shiny_egg.exit_triggers import hosts, triggers
from shiny_egg.exits import arrival_text, arrives, described, label_text
from shiny_egg.header import MUSIC
from shiny_egg.history import Clock, History, walked
from shiny_egg.invisible import glyphs
from shiny_egg.landmarks import (
    Landmark,
    LandmarkKey,
    ring_links,
    ring_marks,
    target_of,
)
from shiny_egg.layer_area import Area
from shiny_egg.level import CELL_SIDE, SCREEN_SIDE, cell_at, screen_box, screen_corner
from shiny_egg.level_snapshot import (
    CELLS_WIDE,
    SCREEN_CELLS,
    SCREENS_WIDE,
    LevelSnapshot,
    cell_of,
    drawn_row,
    screen_of,
    shifted,
)
from shiny_egg.levels import label as level_label
from shiny_egg.marks import (
    Box,
    Edge,
    Grip,
    Wedge,
    bounds,
    boxed,
    grip_at,
    middle,
    moved,
    next_in_stack,
    overlapping,
    rows,
    shown_and_buried,
    spanned,
    touching,
    traced,
)
from shiny_egg.nicknames import LevelNames
from shiny_egg.objects import SCREENS, LevelObject, ScreenExit
from shiny_egg.play_start import arrival_point
from shiny_egg.record_wording import HIDDEN, describe, named, noun
from shiny_egg.sprite_art import InEffect, SpriteArt
from shiny_egg.sprite_neighbors import Need, Surroundings
from shiny_egg.sprite_neighbors import needs as judged
from shiny_egg.sprite_plane import Drawn, Piece, covers, under
from shiny_egg.sprite_variants import variant
from shiny_egg.sprites import LevelSprite
from shiny_egg.ui.behavior_marks import Drawing, drawing
from shiny_egg.ui.canvas import (
    BURIED,
    HOVERED,
    OUTLINE,
    PLACING,
    REACHING,
    SHOWN,
    Canvas,
    CanvasView,
    Label,
    Mark,
    Segment,
    Tint,
    ants,
    linked,
)
from shiny_egg.ui.editing_kinds import Editing, RecordKind, Tracks
from shiny_egg.ui.keys import ARROWS, canvas_modifiers
from shiny_egg.ui.level_autoscroll import (
    CheckpointKey,
    PlayFrom,
    add_step,
    checkpoints_under,
    copy_step,
    end_step,
    is_autoscroller,
    move_step,
    remove_step,
    speed_step,
    track_marks,
    track_numbers,
    track_step,
)
from shiny_egg.ui.neighbor_marks import need_marks
from shiny_egg.ui.walk_marks import box_mark
from shiny_egg.variant_badges import badges
from shiny_egg.warps import Warp, WarpKey, moved_landing
from yi_tools.advanced_level_settings import DoorWarp, LevelSettings

Cell = tuple[int, int]

FORWARD_KEYS = (Qt.Key.Key_Plus, Qt.Key.Key_Equal)
BACK_KEYS = (Qt.Key.Key_Minus, Qt.Key.Key_Underscore)
#: Places the test start under the pointer, or takes it away.
START_KEY = Qt.Key.Key_R
#: The editor's keys a lock refuses: all but the arrows.
LOCKED_KEYS = (
    Qt.Key.Key_Backspace,
    Qt.Key.Key_Escape,
    START_KEY,
    *FORWARD_KEYS,
    *BACK_KEYS,
)

#: The rows of a screen an exit's label may cover, at the smallest zoom
#: that still shows the label whole: a marker's label in them stops short of
#: the next screen's.
LABEL_ROWS = 4

#: How long a gesture rests, in milliseconds, before the loader is asked
#: what it would stamp: one in motion asks nothing.
REST_MS = 50

#: How many times an edit the loader left the grid at is shifted back
#: toward it before it is left as it is.
PULL_LIMIT = 8

#: Said when an area pick is taken in hand.
PICK_AREA = (
    "Drag across the level to pick the area to paint, or click one cell. "
    "Press Escape to cancel."
)

_CURSORS = {
    Grip.LEFT: Qt.CursorShape.SizeHorCursor,
    Grip.RIGHT: Qt.CursorShape.SizeHorCursor,
    Grip.TOP: Qt.CursorShape.SizeVerCursor,
    Grip.BOTTOM: Qt.CursorShape.SizeVerCursor,
    Grip.LEFT | Grip.TOP: Qt.CursorShape.SizeFDiagCursor,
    Grip.RIGHT | Grip.BOTTOM: Qt.CursorShape.SizeFDiagCursor,
    Grip.LEFT | Grip.BOTTOM: Qt.CursorShape.SizeBDiagCursor,
    Grip.RIGHT | Grip.TOP: Qt.CursorShape.SizeBDiagCursor,
}


def _cell(pixel: QPoint) -> Cell:
    return cell_at(pixel.x(), pixel.y())


def _adds(modifiers: Qt.KeyboardModifier) -> bool:
    """Whether a click or a drag adds to the selection: Shift, or Ctrl where
    Editor Settings swaps them."""
    return bool(canvas_modifiers(modifiers) & Qt.KeyboardModifier.ShiftModifier)


def _pixels[Cells: Box | Cell](cells: Cells) -> Cells:
    """A box or a cell, or how far one goes, in picture pixels."""
    return tuple(part * CELL_SIDE for part in cells)


@dataclass(frozen=True)
class _Moving:
    """A drag of the selection: the cell it was taken by, how far it has
    gone, and what Ctrl held at the press asks: that the autoscroller
    selected takes its track with it, else that the drag keeps to one axis,
    which is ``axis`` (0 across, 1 down) once the pointer has left the cell
    it began in."""

    start: Cell
    step: Cell = (0, 0)
    track: bool = False
    locked: bool = False
    axis: int | None = None


@dataclass(frozen=True)
class _Pulling:
    """A drag of one object's edges: the cell it began on and the object as
    it would become."""

    uid: int
    grip: Grip
    start: Cell
    item: LevelObject


@dataclass(frozen=True)
class _Placing:
    """A drag placing the one object in hand: the cell pressed, the object
    as it would be placed, whether Shift keeps it in hand after, and whether
    the pointer has left that cell."""

    start: Cell
    item: LevelObject
    keep: bool
    followed: bool = False


@dataclass(frozen=True)
class _MovingExit:
    """A drag of a screen exit's label: the exit and the screen it would
    land on."""

    uid: int
    screen: int


@dataclass(frozen=True)
class _MovingMarker:
    """A drag of an arrival marker or a landmark: its key, the cell it was
    taken by and how far it has gone."""

    key: WarpKey | LandmarkKey
    start: Cell
    step: Cell = (0, 0)


@dataclass(frozen=True)
class _MovingCheckpoint:
    """A drag of an autoscroll checkpoint, as grabbed: its key, how far its
    box's middle is from the pointer, and the cell it is held at (``None``
    until the pointer has moved it)."""

    key: CheckpointKey
    offset: tuple[int, int]
    to: Cell | None = None


@dataclass(frozen=True)
class _Sweep:
    """A drag picking an area: the cells at its two corners."""

    start: Cell
    end: Cell


@dataclass(frozen=True)
class _Marquee:
    """A drag over bare level: its two corners in picture pixels and the
    selection it adds to."""

    start: QPoint
    end: QPoint
    kept: frozenset[int]


@dataclass(frozen=True)
class _Reached:
    """What a gesture would make of the level: the document, the records it
    is about, and how far it has carried them."""

    document: Level
    uids: frozenset[int]
    carried: Cell


@dataclass(frozen=True)
class _Stamped:
    """What the loader says the records of a :class:`_Reached` stamp: the
    cells that show and the ones a later record stamps over, where they were
    ``carried`` to when it was asked."""

    shown: frozenset[Cell]
    buried: frozenset[Cell]
    carried: Cell


class LevelEditor(QObject):
    #: The document is another one: an edit, an undo or a redo.
    document_changed = Signal()
    #: The gesture has rested on :attr:`LevelEditor.reached`.
    reaching = Signal()
    #: The selection, what can be undone, what is in hand, or how a level
    #: is named (:meth:`set_names`) changed.
    changed = Signal()
    #: A sentence for the status bar.
    said = Signal(str)
    #: A sentence for the status bar that is an error: what the person did
    #: was refused, taken back or corrected, or what was asked was not done.
    warned = Signal(str)
    #: The document's sprites or their art changed: what is drawn of them.
    sprites_changed = Signal()
    #: A load said again which objects its picture shows nothing of, and
    #: what terrain the sprites stand on.
    objects_drawn = Signal()
    #: R, over the cell given: place the test start there, or take it away
    #: when it is drawn over that cell.
    start_asked = Signal(object)
    #: A :class:`RecordKind` was taken in hand or revealed while it could not be
    #: edited, and this editor set it to the :class:`Editing` given: the
    #: setting is the window's, for every tab.
    editing_asked = Signal(object, object)
    #: A warp was followed: the level it leads to and the picture pixel to
    #: center there, as ``(level, (x, y))``.
    follow_asked = Signal(int, object)
    #: An arrival marker was followed: the level its warp is in and the
    #: screen its exit is on.
    source_asked = Signal(int, int)
    #: The view is to jump to a sprite of this level and select it: its index
    #: in the sprite stream.
    sprite_asked = Signal(int)
    #: A warp from another level, the :class:`Warp` given, is to have the
    #: :class:`~shiny_egg.objects.ScreenExit` given, as a step of the
    #: project's history called the ``str``.
    warp_asked = Signal(object, object, str)
    #: A landmark is to be the :class:`~shiny_egg.landmarks.Landmark` given,
    #: as a step of the project's history.
    landmark_asked = Signal(object)
    #: Project > World Map is to open on the slot given.
    world_map_asked = Signal(int)
    #: The autoscroll tracks are to be the
    #: :class:`~shiny_egg.autoscroll.Autoscroll` given, as a step of the
    #: project's history called the ``str``.
    autoscroll_asked = Signal(object, str)
    #: Play Autoscroll, from the :class:`~shiny_egg.ui.level_autoscroll.PlayFrom`
    #: given.
    play_asked = Signal(object)
    #: The markers drawn changed: the warps, the landmarks, or whether they
    #: show.
    markers_changed = Signal()
    #: An area pick in hand was let go over the :class:`~shiny_egg.layer_area.Area`
    #: given.
    area_picked = Signal(object)
    #: What is in hand would land elsewhere (:attr:`landing`): taken, put
    #: down, or carried by the pointer.
    hand_moved = Signal()
    #: A right-click took a copy of the record given in hand, with the rest
    #: of the selection when it was selected.
    picked_up = Signal(object)

    def __init__(self, view: CanvasView, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._view = view
        self._canvas: Canvas = view.canvas
        self._history: History[Level] | None = None
        self._selection: frozenset[int] = frozenset()
        #: The cells each record stamped at the last load, moved along with
        #: a record that has moved since.
        self._footprints: dict[int, frozenset[Cell]] = {}
        #: The object records the last load's picture showed nothing of,
        #: drawn by their glyphs until the next load judges them again.
        self._invisible: frozenset[int] = frozenset()
        #: What the game drew for each sprite record, by uid, relative to
        #: the record's cell, and which records still need asking: kept
        #: across edits, so a moved sprite keeps its picture until the next
        #: art arrives.
        self.art_plan = ArtPlan()
        #: Whether each kind is edited, and whether the Sprites group shows:
        #: see :meth:`pickable`.
        self._editing = dict.fromkeys(RecordKind, Editing.ON)
        self._sprites_shown = True
        #: The outlines of the records no gesture carries, and the records
        #: it carries, drawn apart: built again only when the level, what
        #: it stamps or draws, a kind's editing or what is carried changes.
        self._resting: tuple[frozenset[int], tuple[Mark, ...]] | None = None
        #: The window's bare keys, by Qt key: what each does on this canvas
        #: (:meth:`key_pressed`). The pane's table, shared by every tab.
        self.window_keys: Mapping[int, Callable[[], object]] = {}
        #: What every history this editor opens ticks by: the workspace's,
        #: handed by the pane, so one Undo walks the project's steps and its.
        self.clock = Clock()
        #: The records in hand, a group a click places, and what placing
        #: them is called.
        self._armed: tuple[Item, ...] = ()
        self._placing = "Place"
        #: :attr:`landing` as :attr:`hand_moved` last said it.
        self._landed: tuple[Item, ...] = ()
        #: A screen exit is in hand: the next click adds one.
        self._placing_exit = False
        #: An area pick is in hand: the next drag or click picks the cells.
        self._picking_area = False
        #: Why no gesture may edit, which the first one refused says, and
        #: whether it has; ``None`` while they edit.
        self._locked: str | None = None
        self._lock_said = False
        #: What the screen exits' labels name a level by.
        self._names = LevelNames()
        #: The last picture's snapshot, which the sprites' behavior probes
        #: read (:meth:`show_load`).
        self._terrain: LevelSnapshot | None = None
        #: The object records' uids in the stream that snapshot was taken
        #: of: its footprints' order.
        self._terrain_uids: tuple[int, ...] = ()
        #: Each sprite's alert (:meth:`alerts`), with the document and the
        #: terrain it was judged on: judged again only when either changes.
        self._alerts: tuple[Level, LevelSnapshot | None, dict] | None = None
        #: The record a click would take, its outline drawn in
        #: :data:`HOVERED` while its kind is outlined (:meth:`_hover_outline`).
        self._hovering: int | None = None
        #: The warps that land in this level, from any level, drawn as
        #: arrival markers, and the world map's entrances and checkpoints
        #: into it, drawn as landmarks; the marker selected, alone, by its
        #: key.
        self._warps: tuple[Warp, ...] = ()
        self._landmarks: tuple[Landmark, ...] = ()
        #: The document the rings' landmarks were last made from, and them.
        self._rings_marked: tuple[Level | None, tuple[Landmark, ...]] = (None, ())
        #: The autoscroll tracks, as the project's files hold them; ``None``
        #: while they cannot be read; which of them show, and the uid of the
        #: sprite record whose track always does, kept while an undo may
        #: bring the record back (:attr:`always_shown`). A checkpoint
        #: selected is the marker, and the sprite record a track was last
        #: reached from is remembered.
        self._autoscroll: Autoscroll | None = None
        self._tracks_shown = Tracks.OFF
        self._always_shown: int | None = None
        self._track_from: int | None = None
        self._marker: WarpKey | LandmarkKey | CheckpointKey | None = None
        #: The labels last handed the canvas, by key: a link ends on one.
        self._labels: dict[object, Label] = {}
        self._pointer: Cell | None = None
        self._gesture: (
            _Moving
            | _Pulling
            | _Placing
            | _MovingExit
            | _MovingMarker
            | _MovingCheckpoint
            | _Marquee
            | _Sweep
            | None
        ) = None
        #: What the gesture under way would make of the level, and what the
        #: loader last said of one.
        self._reached: _Reached | None = None
        self._stamped: _Stamped | None = None
        #: The records the last edit moved, added or resized, and how many
        #: times they have been shifted back onto the grid since.
        self._edited: frozenset[int] = frozenset()
        self._pulls = 0
        #: The document is what the last step of the history made it, by an
        #: edit here: not by an undo, a redo or the project's history, and
        #: not the level as opened (:meth:`refuse`).
        self._by_edit = False
        #: Runs out once the gesture has rested.
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(REST_MS)
        self.rest.timeout.connect(self.reaching)

        canvas = self._canvas
        canvas.clicked.connect(self._clicked)
        canvas.right_clicked.connect(self._right_clicked)
        canvas.padding_clicked.connect(self._padding_clicked)
        canvas.drag_begun.connect(self._drag_begun)
        canvas.drag_moved.connect(self._drag_moved)
        canvas.drag_ended.connect(self._drag_ended)
        canvas.hovered.connect(self._hovered)
        canvas.double_clicked.connect(self._double_clicked)
        view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        view.installEventFilter(self)

    # -- what is held ----------------------------------------------------------

    @property
    def document(self) -> Level | None:
        return None if self._history is None else self._history.document

    @property
    def has_picture(self) -> bool:
        """Whether a picture of the level has landed (:meth:`show_load`): a
        level the canvas does not draw is edited with none, by its header
        and its graphics alone."""
        return self._terrain is not None

    @property
    def history(self) -> History[Level] | None:
        return self._history

    @property
    def selection(self) -> frozenset[int]:
        return self._selection

    @property
    def armed(self) -> tuple[Item, ...]:
        """The objects in hand, as :func:`shiny_egg.edit.grouped` leaves
        them; none when the hand is empty."""
        return self._armed

    @property
    def landing(self) -> tuple[Item, ...]:
        """What is in hand where a click would land it, under the pointer;
        during a drag placing it, the object as it would be placed. None
        with nothing in hand or the pointer off the level."""
        gesture = self._gesture
        if isinstance(gesture, _Placing):
            return (gesture.item,)
        if not self._armed or self._pointer is None:
            return ()
        return self.document.landing(self._armed, *self._pointer)

    @property
    def reached(self) -> Level | None:
        """The level the gesture under way would make: a move or a resize
        that has left where it began, or what is in hand put down where it
        would land (:attr:`landing`). ``None`` with no such gesture."""
        return None if self._reached is None else self._reached.document

    def show_reached(
        self, document: Level, footprints: Sequence[Iterable[int]]
    ) -> None:
        """Take the cells a load says each record of ``document`` stamped,
        and tint the ones the gesture is about. Dropped unless ``document``
        is still :attr:`reached`."""
        reached = self._reached
        if reached is None or document is not reached.document:
            return
        records = {
            index for index, uid in enumerate(document.uids) if uid in reached.uids
        }
        shown, buried = shown_and_buried(footprints, records)
        self._stamped = _Stamped(
            frozenset(cell_of(index) for index in shown),
            frozenset(cell_of(index) for index in buried),
            reached.carried,
        )
        self._redraw()

    def _reach(self) -> None:
        """Keep :attr:`reached` in step with the gesture, and say
        :attr:`reaching` once it has stayed on one level for
        :data:`REST_MS`."""
        reached = self._reaching()
        before = self._reached
        if reached is None:
            self._stamped = self._standing()
            self.rest.stop()
        elif before is not None and reached.document == before.document:
            # The same level: the answer on its way is still the one wanted.
            reached = replace(reached, document=before.document)
        else:
            self.rest.start()
        self._reached = reached

    def _standing(self) -> _Stamped | None:
        """What the records of a drag stamp where they are, by the cells the
        last load gave them: the tint a drag begins with."""
        gesture = self._gesture
        if isinstance(gesture, _Moving):
            uids = self._selection
        elif isinstance(gesture, _Pulling):
            uids = {gesture.uid}
        else:
            return None
        order = self.document.uids
        shown, buried = shown_and_buried(
            [self._footprints.get(uid, ()) for uid in order],
            {index for index, uid in enumerate(order) if uid in uids},
        )
        return _Stamped(frozenset(shown), frozenset(buried), (0, 0))

    def _reaching(self) -> _Reached | None:
        document, gesture = self.document, self._gesture
        if isinstance(gesture, _Moving):
            if gesture.step == (0, 0):
                return None
            return _Reached(
                document.moved(self._selection, *gesture.step),
                self._selection,
                gesture.step,
            )
        if isinstance(gesture, _Pulling):
            if gesture.item == document.object(gesture.uid):
                return None
            return _Reached(
                document.replaced(gesture.uid, gesture.item),
                frozenset({gesture.uid}),
                (0, 0),
            )
        landed = self.landing
        if landed and (gesture is None or isinstance(gesture, _Placing)):
            return _Reached(
                document.added(landed),
                frozenset(range(document.next_uid, document.next_uid + len(landed))),
                origin(landed),
            )
        return None

    def held(self) -> tuple[Item, ...]:
        """The selected records: the objects in stream order, then the
        sprites in theirs."""
        document = self.document
        return (
            *(
                placed.object
                for placed in document.placed
                if placed.uid in self._selection
            ),
            *(
                placed.sprite
                for placed in document.sprites
                if placed.uid in self._selection
            ),
        )

    def open(self, document: Level) -> None:
        """Edit ``document``, with nothing selected and nothing to undo."""
        self._history = History(document, self.clock)
        self._by_edit = False
        self.art_plan = ArtPlan(self.art_plan.withheld)
        self._reset()
        self.sprites_changed.emit()

    def _reset(self) -> None:
        self._selection = frozenset()
        self._marker = None
        self._always_shown = None
        self._footprints = {}
        self._invisible = frozenset()
        self._resting = None
        self._hovering = None
        self._armed = ()
        self._placing_exit = False
        self._picking_area = False
        self._gesture = None
        self._canvas.unsetCursor()
        self._redraw()
        self.changed.emit()

    # -- sprites ---------------------------------------------------------------

    def withhold(self, ids: frozenset[int]) -> None:
        """Draw the records of sprite ``ids`` by their glyphs, whatever art
        arrived for them (:attr:`shiny_egg.art_plan.ArtPlan.withheld`)."""
        if ids != self.art_plan.withheld:
            self.art_plan.withheld = ids
            self._redraw()

    def drawn(self) -> tuple[Drawn, ...]:
        """Each sprite record and its art, in stream order."""
        return tuple(
            (placed.sprite, self.art_plan.art(placed))
            for placed in self.document.sprites
        )

    def show_art(
        self,
        document: Level,
        wanted: Sequence[int],
        art: Sequence[SpriteArt | None],
        basis: Basis,
        changed: Mapping[int, InEffect],
        bg2_rates: bytes,
    ) -> None:
        """Take what the game drew over ``basis``, with ``changed`` in effect
        at the records it names by index and BG2 at ``bg2_rates``, for
        the sprite records of ``document`` at the first indexes of
        ``wanted``, one an entry of ``art``: a record still in the document
        is drawn by its art from here on, or by its glyph where it drew
        nothing. A part that brings back the art already shown redraws
        nothing."""
        sent = [document.sprites[index] for index in wanted]
        by_uid = {document.sprites[index].uid: one for index, one in changed.items()}
        if self.art_plan.took(sent, art, basis, by_uid, bg2_rates):
            self._resting = None
            self._redraw()
            self.sprites_changed.emit()

    def set_sprites_shown(self, shown: bool) -> None:
        """Whether the Sprites group shows: hidden, a sprite can be picked
        only while the sprites are outlined (:meth:`pickable`)."""
        self._sprites_shown = shown
        self._hovering = None
        self._prune()
        # The alert badges are worn where a sprite can be picked, the
        # generators' emblems where it is drawn.
        self.sprites_changed.emit()

    # -- what can be picked ----------------------------------------------------

    def editing(self, kind: RecordKind) -> Editing:
        return self._editing[kind]

    def set_editing(self, kind: RecordKind, editing: Editing) -> None:
        """Edit ``kind`` as ``editing`` says: a kind that cannot be picked
        leaves the selection, and an outlined kind is outlined whole."""
        if editing is not self._editing[kind]:
            self._editing[kind] = editing
            self._resting = None
            self._hovering = None
            if not self.pickable(RecordKind.EXITS):
                self._put_exit_down()
            self._prune()
            self._redraw()
            if kind is RecordKind.EXITS:
                self.markers_changed.emit()
            elif kind is RecordKind.SPRITES:
                # The variant badges are worn with the outlines.
                self.sprites_changed.emit()

    def pickable(self, kind: RecordKind) -> bool:
        """Whether a click, a marquee or Select All takes a record of
        ``kind``: never while its editing is off; a sprite only while the
        sprites show, or are outlined, which says where one is. A screen
        exit shows while it can be picked, and only a click takes one."""
        editing = self._editing[kind]
        if editing is Editing.OFF:
            return False
        return (
            kind is not RecordKind.SPRITES
            or self._sprites_shown
            or editing is Editing.OUTLINES
        )

    def kind_of(self, uid: int) -> RecordKind:
        document = self.document
        if uid in document.sprite_uids:
            return RecordKind.SPRITES
        return RecordKind.EXITS if uid in document.exit_uids else RecordKind.OBJECTS

    def _prune(self) -> None:
        """Let go of the selected records that cannot be picked, of the
        marker while the exits are hidden, and of a checkpoint whose track
        no longer shows."""
        if self.document is None:
            return
        marker = self._marker
        if isinstance(marker, CheckpointKey):
            if marker.sprite not in self.shown_tracks:
                self.select(())
        elif marker is not None and not self.pickable(RecordKind.EXITS):
            self.select(())
        kept = self._pickable(self._selection)
        if kept != self._selection:
            self.select(kept)

    def _pickable(self, uids: Iterable[int]) -> frozenset[int]:
        """Those of ``uids`` that can be picked."""
        return frozenset(uid for uid in uids if self.pickable(self.kind_of(uid)))

    def _unlock(self, kinds: Iterable[RecordKind]) -> None:
        """Turn on the editing of each of ``kinds`` that is off, and ask the
        window to, for every tab: the person is reaching for one."""
        for kind in set(kinds):
            if self._editing[kind] is Editing.OFF:
                self.set_editing(kind, Editing.ON)
                self.editing_asked.emit(kind, Editing.ON)

    def cover(self, uid: int) -> Box:
        """What sprite ``uid`` covers, in picture pixels."""
        sprite = self.document.sprite(uid)
        return covers(sprite, self.art_plan.art(PlacedSprite(uid, sprite)))

    def box(self, uid: int) -> Box:
        """What ``uid`` is outlined around, in picture pixels: a sprite's
        cover, the box of an object's cells, a screen exit's screen."""
        document = self.document
        if uid in document.sprite_uids:
            return self.cover(uid)
        if uid in document.exit_uids:
            return screen_box(document.exit(uid).screen)
        return _pixels(bounds(self.cells(uid)))

    def reveal(self, uids: Collection[int]) -> None:
        """Select ``uids`` and nothing else, putting down what is in hand: a
        search found them. A kind whose editing is off is turned on; a
        sprite is still left out while the sprites are hidden and not
        outlined, as a click would leave it, and the status bar says so."""
        self._unlock(self.kind_of(uid) for uid in uids)
        shown = self._pickable(uids)
        if len(shown) < len(uids):
            self.warned.emit("The sprites are hidden: View > Sprites shows them")
        self.disarm()
        self.select(shown)

    def show_load(self, snapshot: LevelSnapshot, invisible: Collection[int]) -> None:
        """Take a load's answer for the document: the cells its footprints
        say each record stamped, in stream order, the records, by index, its
        picture shows nothing of, and the snapshot as the terrain the
        sprites' behavior is measured on from here on. A load that stopped
        at a record off the grid has no footprint for it or for those after
        it."""
        uids = self.document.uids
        self._footprints = {
            uid: frozenset(cell_of(index) for index in cells)
            for uid, cells in zip(uids, snapshot.footprints, strict=False)
        }
        self._invisible = frozenset(uids[index] for index in invisible)
        self._resting = None
        self._terrain = snapshot
        self._terrain_uids = tuple(uids)
        self._redraw()
        # The glyphs, and the alert badges judged on the terrain.
        self.objects_drawn.emit()
        # What the Properties page reads off the terrain follows it.
        self.changed.emit()

    def object_glyphs(self) -> tuple[Piece, ...]:
        """A glyph at the cell of each object the last load showed nothing
        of, in stream order."""
        return glyphs(self.document, self._invisible)

    def variant_badges(self) -> tuple[Badge, ...]:
        """While the sprites are outlined, a badge at the corner of the
        outline of each sprite that has a variant."""
        if self._editing[RecordKind.SPRITES] is not Editing.OUTLINES:
            return ()
        return badges(
            (placed.sprite, self.cover(placed.uid)) for placed in self.document.sprites
        )

    def generator_badges(self) -> tuple[Badge, ...]:
        """While the sprites are drawn, the emblem of each generator, and of
        each sprite pouring out copies of itself from a pipe mouth."""
        if not self._sprites_shown:
            return ()
        piped = {uid for uid, alert in self.alerts().items() if alert.generator}
        return generator_badges.badges(self.document.sprites, piped)

    def alerts(self) -> Mapping[int, sprite_alerts.Alert]:
        """Each sprite's alert that has one, by uid: judged on the last
        picture and the document, once for each."""
        document, terrain = self.document, self._terrain
        kept = self._alerts
        if kept is None or kept[0] is not document or kept[1] is not terrain:
            kept = (document, terrain, sprite_alerts.alerts(document.sprites, terrain))
            self._alerts = kept
        return kept[2]

    def alert_badges(self) -> tuple[Badge, ...]:
        """While sprites can be picked, a badge at the bottom-left corner of
        the outline of each sprite with an alert."""
        if not self.pickable(RecordKind.SPRITES):
            return ()
        return sprite_alerts.badges(
            ((placed.uid, self.cover(placed.uid)) for placed in self.document.sprites),
            self.alerts(),
        )

    def cells(self, uid: int) -> frozenset[Cell]:
        """The cells record ``uid`` is selected and outlined by: the ones it
        stamped, and its own where it stamped none or its glyph is drawn
        there."""
        found = self._footprints.get(uid, frozenset())
        if found and uid not in self._invisible:
            return found
        return found | {self._anchor(uid)}

    def stack_at(self, pixel: tuple[int, int]) -> list[int]:
        """Every record under picture pixel ``pixel`` that can be picked,
        the one on top first: the sprites that cover its cell, over the objects
        whose glyph is at its cell, as they are painted, over the other
        objects with its cell, over, while the objects are outlined, those
        whose outline's box alone holds it."""
        document = self.document
        sprites = document.sprite_uids
        cell = cell_at(*pixel)
        found = (
            [sprites[index] for index in under(self.drawn(), cell)]
            if self.pickable(RecordKind.SPRITES)
            else []
        )
        objects = (
            [uid for uid in reversed(document.uids) if cell in self.cells(uid)]
            if self.pickable(RecordKind.OBJECTS)
            else []
        )
        glyphed = [
            uid
            for uid in objects
            if uid in self._invisible and self._anchor(uid) == cell
        ]
        # Outlined, an object is also picked anywhere inside its box, under
        # every object whose stamped cells are there.
        boxed_only = (
            [
                uid
                for uid in reversed(document.uids)
                if uid not in objects
                and touching([cell], nominal(document.object(uid)))
            ]
            if self.pickable(RecordKind.OBJECTS)
            and self._editing[RecordKind.OBJECTS] is Editing.OUTLINES
            else []
        )
        return (
            found
            + glyphed
            + [uid for uid in objects if uid not in glyphed]
            + boxed_only
        )

    def _anchor(self, uid: int) -> Cell:
        """Object ``uid``'s own cell, held on the level's last row."""
        item = self.document.object(uid)
        return item.x, drawn_row(item.y)

    def described_at(self, pixel: tuple[int, int]) -> str:
        """The screen exit whose label is under the pointer, else the
        marker whose label is, else the autoscroll checkpoint, the marker
        or the topmost record at picture pixel ``pixel``, in words; or
        ``""``. With sprites in hand or dragged, the variant the first of
        them with one would be there, before it."""
        hand = self._variant_in_hand(cell_at(*pixel))
        under = self._described_under(pixel)
        return f"{hand}   {under}" if hand and under else hand or under

    def _variant_in_hand(self, cell: Cell) -> str:
        """The variant the first sprite in hand, or of a drag of the
        selection, with one would be put down as with the pointer at
        ``cell``; ``""`` for none."""
        gesture = self._gesture
        if self._armed:
            held = self.document.landing(self._armed, *cell)
        elif isinstance(gesture, _Moving):
            step = self._drag_step(gesture, cell)
            sprites = (
                self.document.sprite(uid)
                for uid in self.document.sprite_uids
                if uid in self._selection
            )
            held = tuple(
                sprite.moved(sprite.x + step[0], sprite.y + step[1])
                for sprite in sprites
            )
        else:
            return ""
        for item in held:
            if isinstance(item, LevelSprite) and (found := variant(item)):
                name = sprite_catalog.info(item.id).name
                return f"{name} here: {found.described()}"
        return ""

    def _described_under(self, pixel: tuple[int, int]) -> str:
        exit_uid = self._exit_under_pointer()
        if exit_uid is not None:
            return described(self.document.exit(exit_uid), self._names)
        key = self._marker_label_under_pointer()
        if key is None:
            found = self._checkpoints_picked(pixel)
            if found:
                here = self.checkpoint(found[0])
                return f"{found[0].name}, cell {here.x}, {here.y}, speed {here.speed}"
            keys = self._markers_under(cell_at(*pixel))
            key = keys[0] if keys else None
        if isinstance(key, LandmarkKey):
            return self._landmark(key).described()
        if key is not None:
            warp = self._warp(key)
            return arrives(warp.source, warp.exit, self._names)
        stack = self.stack_at(pixel)
        if not stack:
            return ""
        item = self.document.item(stack[0])
        words = describe(item)
        if self.hidden(stack[0]):
            words = f"{words}, {HIDDEN}"
        found = variant(item) if isinstance(item, LevelSprite) else None
        if found is not None:
            words = f"{words}, {found.described()}"
        does = sprite_spawns.said(item.id) if isinstance(item, LevelSprite) else ""
        if does:
            words = f"{words}, {does[0].lower()}{does[1:]}"
        alert = self.alerts().get(stack[0]) if isinstance(item, LevelSprite) else None
        said = "" if alert is None else alert.said()
        return f"{words}: {said}" if said else words

    def hidden(self, uid: int) -> bool:
        """Whether record ``uid`` is a sprite drawn by art the game does not
        show until the player wakes or reveals it."""
        item = self.document.item(uid)
        if not isinstance(item, LevelSprite):
            return False
        art = self.art_plan.art(PlacedSprite(uid, item))
        return art is not None and art.hidden

    # -- edits -----------------------------------------------------------------

    def _commit(
        self, document: Level, label: str, selection: Iterable[int] | None = None
    ) -> bool:
        """Make ``document`` the level, as one undo step."""
        before = self.document
        if not self._history.commit(document, label):
            return False
        # A record is the edit's when its bytes changed: a header edit
        # across BG1 tileset 2 reads other widths from the same bytes.
        was = {
            placed.uid: placed.object.record(before.unsigned_widths)
            for placed in before.placed
        }
        self._edited = frozenset(
            placed.uid
            for placed in document.placed
            if was.get(placed.uid) != placed.object.record(document.unsigned_widths)
        )
        self._pulls = 0
        self._by_edit = True
        self._settle(before, selection)
        self._say_caps(before)
        return True

    def _say_caps(self, before: Level) -> None:
        """Warn when an edit takes a sprite group past its placement cap."""
        was = sprite_caps.caps(before)
        for id, count in sprite_caps.caps(self.document).items():
            earlier = was.get(id)
            if count.exceeded and (earlier is None or not earlier.exceeded):
                name = sprite_catalog.info(id).name
                self.warned.emit(f"{name}: {count.said}")
                return

    def pull_in(self, record: int) -> bool:
        """The loader left the grid at the document's record ``record``. If
        the last edit put it there, shift what that edit touched a step back
        toward the grid, inside the same undo step, and answer ``True``:
        the document is another one. ``False`` when it is not the edit's
        doing or shifting has not helped."""
        before = self.document
        if before.uids[record] not in self._edited or self._pulls == PULL_LIMIT:
            return False
        shifted = before.pulled_in(self._edited)
        if shifted is before:
            return False
        self._pulls += 1
        self._history.amend(shifted)
        self._settle(before)
        self.warned.emit(
            f"Moved the {noun(len(self._edited)).lower()} back so the level still loads"
        )
        return True

    def refuse(self, record: int) -> bool:
        """The loader stopped at the document's record ``record`` because the
        level used up its screen pages. If an edit made the document, take
        that edit back, with nothing to redo, and answer ``True``: the
        document is the one before it. ``False`` when an undo, a redo or the
        project's history made it, or it is the level as opened."""
        if not self._by_edit:
            return False
        before = self.document
        step = self._history.undo()
        self._history.discard_redo()
        # The document now is the far side of the step before, an edit's,
        # unless it is the level as opened.
        self._by_edit = self._history.can_undo
        self._edited = frozenset()
        self._pulls = 0
        self._settle(before)
        self.warned.emit(
            f"Level {level_label(before.level)}: {step} was undone: the level "
            f"would run out of screen pages, and the game would stop loading at "
            f"object {record}"
        )
        return True

    def _settle(self, before: Level, selection: Iterable[int] | None = None) -> None:
        """After the document changed from ``before``: carry the footprints
        along, drop what is gone from the selection, and tell everyone."""
        document = self.document
        was = {placed.uid: placed.object for placed in before.placed}
        carried = {}
        for placed in document.placed:
            old, cells = was.get(placed.uid), self._footprints.get(placed.uid)
            if old is None or cells is None:
                continue
            dx, dy = placed.object.x - old.x, placed.object.y - old.y
            carried[placed.uid] = frozenset(shifted(cells, (dx, dy)))
        self._footprints = carried
        self._resting = None
        self._hovering = None
        if selection is not None:
            self._selection = frozenset(selection)
        self._selection &= frozenset(
            (*document.uids, *document.sprite_uids, *document.exit_uids)
        )
        if isinstance(self._marker, LandmarkKey) and self._marker not in {
            mark.key for mark in self.landmarks
        }:
            # A ring's checkpoint goes with its ring.
            self._marker = None
        if (
            isinstance(self._marker, CheckpointKey)
            and self._marker.sprite not in self.shown_tracks
        ):
            # The record always shown went or came back.
            self._marker = None
        self._redraw()
        if document.sprites != before.sprites:
            self.sprites_changed.emit()
        self.document_changed.emit()
        self.changed.emit()

    def undo(self) -> None:
        self._walk(back=True)

    def redo(self) -> None:
        self._walk(back=False)

    def _walk(self, back: bool) -> None:
        before = self.document
        label = self._history.undo() if back else self._history.redo()
        self._edited = frozenset()
        self._by_edit = False
        self._settle(before)
        self.said.emit(walked(back, label))

    def delete(self, verb: str = "Delete") -> None:
        """Take the selection out of the level, as a step called ``verb``.
        A landmark is the world map's, and is not taken out here; a
        checkpoint is taken out of its track."""
        mark = self.selected_landmark
        if isinstance(self._marker, CheckpointKey):
            self.remove_checkpoint()
        elif mark is not None:
            self.warned.emit(_kept(mark))
        elif self.selected_exit is not None:
            self._commit(self.document.without(self._selection), f"{verb} Exit")
        elif self._selection:
            self._commit(
                self.document.without(self._selection), f"{verb} {named(self.held())}"
            )

    def duplicate(self) -> None:
        """Put a copy of the selection a cell down and right of it, on top
        and selected; a copy of the screen exit selected on the next free
        screen."""
        uid = self.selected_exit
        if uid is not None:
            document = self.document
            self._commit(
                document.exit_duplicated(uid), "Duplicate Exit", {document.next_uid}
            )
            return
        items = self.held()
        if items:
            left, top = origin(items)
            self._add(
                self.document.landing(grouped(items), left + 1, top + 1), "Duplicate"
            )

    def _add(self, items: Sequence[Item], verb: str) -> bool:
        """Put ``items`` on top of the level, selected."""
        document = self.document
        uids = range(document.next_uid, document.next_uid + len(items))
        return self._commit(document.added(items), f"{verb} {named(items)}", uids)

    def reorder(self, forward: bool) -> None:
        """Bring the selection one object forward, or send it one back."""
        if self._selection:
            self._commit(
                self.document.reordered(self._selection, forward),
                "Bring Forward" if forward else "Send Back",
            )

    def move(self, dx: int, dy: int) -> None:
        """Move the selection ``dx``, ``dy`` cells; a screen exit, as many
        screens; a marker or a checkpoint, as many cells."""
        if isinstance(self._marker, CheckpointKey):
            self._move_checkpoint(dx, dy)
        elif isinstance(self._marker, LandmarkKey):
            self._move_landmark(dx, dy)
        elif self._marker is not None:
            self._move_landing(dx, dy)
        elif self.selected_exit is not None:
            self._move_exit(dx, dy)
        elif self._selection:
            self._move_records(dx, dy)

    def _move_records(self, dx: int, dy: int) -> bool:
        """Move the records selected ``dx``, ``dy`` cells; whether they
        went anywhere."""
        made = self._commit(
            self.document.moved(self._selection, dx, dy), f"Move {named(self.held())}"
        )
        if made:
            self._say_needs()
        return made

    def replace_sprite(self, item: LevelSprite) -> None:
        """Make the one selected sprite ``item``: another ID or another cell."""
        (uid,) = self._selection
        before = self.document.sprite(uid)
        verb = "Move Sprite" if item.id == before.id else "Change Sprite"
        self._commit(self.document.replaced(uid, item), verb)

    def change_object(self, item: LevelObject) -> None:
        """Make the one selected object ``item``, another ID of the same
        record length."""
        (uid,) = self._selection
        self._commit(self.document.replaced(uid, item), "Change Object")

    def retile(self, word: int) -> None:
        """Make the one selected object place cell word ``word``: a record
        that carries one, the direct tile's."""
        (uid,) = self._selection
        item = self.document.object(uid).retiled(word)
        self._commit(self.document.replaced(uid, item), "Change Tile")

    def pull(self, dx: int, dy: int) -> None:
        """Move the far ends of the sizes of the object in hand, else of the
        one selected object. A sprite has no size."""
        if len(self._armed) == 1:
            if isinstance(self._armed[0], LevelSprite):
                return
            item, reach = self.document.pulled_in_hand(self._armed[0], dx, dy)
            if reach != (0, 0):
                self.change_in_hand(item)
                self.said.emit(describe(item))
        elif not self._armed:
            self.resize(dx, dy)

    def resize(self, dx: int, dy: int) -> None:
        """Move the far ends of the sizes of the one selected object, as one
        undo step."""
        if len(self._selection) == 1 and self._selection <= set(self.document.uids):
            (uid,) = self._selection
            item = self.document.pulled(uid, dx, dy)
            self._commit(self.document.replaced(uid, item), "Resize Object")

    def reindex(self, index: int) -> None:
        """Put the one selected object at place ``index`` of the stream."""
        (uid,) = self._selection
        forward = index > self.document.index(uid)
        self._commit(
            self.document.reindexed(uid, index),
            "Bring Forward" if forward else "Send Back",
        )

    def set_header_field(self, index: int, value: int) -> None:
        """Make the header's field ``index`` hold ``value``, as a step named
        for the field."""
        label = header_catalog.field(index).label
        self._commit(self.document.with_field(index, value), f"Change {label}")

    def set_music(self, music: int) -> None:
        """Make the level play music ID ``music``, the header's or an added
        one (:meth:`~shiny_egg.edit.Level.with_music`), as the step
        :meth:`set_header_field` of the Music field is."""
        label = header_catalog.field(MUSIC).label
        self._commit(self.document.with_music(music), f"Change {label}")

    def set_pause_items(self, locked: bool | None) -> None:
        """Lock or unlock the pause menu's items in the level by its own
        settings, or with ``None`` by its music ID
        (:meth:`~shiny_egg.edit.Level.with_pause_items`)."""
        self._commit(self.document.with_pause_items(locked), "Change Pause Menu Items")

    def set_doors(self, doors: tuple[DoorWarp, ...] | None, verb: str) -> None:
        """Have the level's Rotating Doors lead to ``doors`` by its own
        settings, or with ``None`` where the game's do
        (:meth:`~shiny_egg.edit.Level.with_doors`), as a step called
        ``verb``."""
        self._commit(self.document.with_doors(doors), verb)

    def select(self, uids: Iterable[int]) -> None:
        """Select ``uids``: records, or one screen exit alone. A marker
        selected is let go."""
        uids = frozenset(uids)
        if len(uids) > 1 and uids & set(self.document.exit_uids):
            raise ValueError(
                f"a screen exit is selected alone, not among {sorted(uids)}"
            )
        if uids != self._selection or self._marker is not None:
            self._selection = uids
            self._marker = None
            self._redraw()
            self.changed.emit()
            self._say_needs()

    def select_all(self) -> None:
        """Select every record of each kind that can be picked."""
        document = self.document
        self.disarm()
        objects = document.uids if self.pickable(RecordKind.OBJECTS) else ()
        sprites = document.sprite_uids if self.pickable(RecordKind.SPRITES) else ()
        self.select((*objects, *sprites))

    # -- in hand ---------------------------------------------------------------

    def arm(self, items: Sequence[Item], placing: str = "Place") -> None:
        """Take copies of ``items`` in hand as one group: the next click
        puts them down with the group's first cell under the pointer, as a
        step called ``placing``. What was selected is let go, and the keys
        are the canvas's. A kind of them whose editing is off is turned
        on."""
        self._unlock(
            RecordKind.SPRITES if isinstance(item, LevelSprite) else RecordKind.OBJECTS
            for item in items
        )
        self._armed = grouped(items)
        self._placing = placing
        self._placing_exit = False
        self._picking_area = False
        self._in_hand()

    def _in_hand(self) -> None:
        """Something was taken in hand: let go of what was selected, and
        give the canvas the keys and the cross cursor."""
        self._selection = frozenset()
        self._marker = None
        self._view.setFocus(Qt.FocusReason.OtherFocusReason)
        self._canvas.setCursor(Qt.CursorShape.CrossCursor)
        self._redraw()
        self.changed.emit()

    def change_in_hand(self, item: Item) -> None:
        """Make the one record in hand ``item``: another size, ID or cell
        word. The level and its history are not touched; what placing it is
        called, the selection and the keys stay as they are."""
        self._armed = (item,)
        self._redraw()
        self.changed.emit()

    def disarm(self) -> None:
        """Put down what is in hand: records, a screen exit or an area
        pick."""
        if self._armed:
            self._armed = ()
            self._canvas.unsetCursor()
            self._redraw()
            self.changed.emit()
        self._put_exit_down()
        self._put_area_down()

    def _place(self, cell: Cell, keep: bool) -> None:
        landed = self._add(self.document.landing(self._armed, *cell), self._placing)
        if landed:
            self._say_needs()
        if landed and not keep:
            self.disarm()

    # -- the screen exits ------------------------------------------------------

    @property
    def selected_exit(self) -> int | None:
        """The uid of the screen exit selected; ``None`` while records or
        nothing are. An exit is selected alone."""
        found = self._selection & set(self.document.exit_uids)
        return next(iter(found)) if found else None

    @property
    def placing_exit(self) -> bool:
        """A screen exit is in hand: the next click adds one."""
        return self._placing_exit

    def _records_selected(self) -> frozenset[int]:
        """The selection while it is of records; nothing while an exit is."""
        return frozenset() if self.selected_exit is not None else self._selection

    @property
    def names(self) -> LevelNames:
        """What the screen exits and the arrivals name a level by: the
        pane's."""
        return self._names

    def set_names(self, names: LevelNames) -> None:
        """Name the levels the exits lead to and the arrivals come from as
        ``names`` does, and say so (:attr:`changed`) when that differs."""
        if names != self._names:
            self._names = names
            self._resting = None
            self._redraw()
            self.changed.emit()

    def arm_exit(self) -> None:
        """Take a screen exit in hand: the next click on a screen with none
        adds a warp to this level, landing on the cell clicked; on one with
        an exit, selects that. The exits are shown if they were not."""
        self._unlock([RecordKind.EXITS])
        self._armed = ()
        self._picking_area = False
        self._placing_exit = True
        self._in_hand()

    def _put_exit_down(self) -> None:
        if self._placing_exit:
            self._placing_exit = False
            self._canvas.unsetCursor()
            self._redraw()
            self.changed.emit()

    def _place_exit(self, cell: Cell, keep: bool) -> None:
        """A click with an exit in hand, on ``cell``."""
        document = self.document
        screen = screen_of(*cell)
        found = document.exit_on(screen)
        if found is not None:
            self.select({found})
        else:
            self._commit(
                document.exit_added(ScreenExit.warp(screen, document.level, *cell)),
                "Add Exit",
                {document.next_uid},
            )
        if not keep:
            self._put_exit_down()

    # -- an area to paint --------------------------------------------------------

    @property
    def picking_area(self) -> bool:
        """An area pick is in hand: the next drag or click picks cells."""
        return self._picking_area

    def arm_area(self, saying: str = PICK_AREA) -> None:
        """Take an area pick in hand, saying ``saying``: the next left drag
        sweeps whole cells, a click picks the one under it, and letting go
        says :attr:`area_picked` and puts the pick down."""
        self._armed = ()
        self._placing_exit = False
        self._picking_area = True
        self._in_hand()
        self.said.emit(saying)

    def _put_area_down(self) -> None:
        if self._picking_area:
            self._picking_area = False
            self._gesture = None
            self._canvas.unsetCursor()
            self._redraw()
            self.changed.emit()

    def _pick_area(self, start: Cell, end: Cell) -> None:
        """The pick let go over the cells from ``start`` to ``end``."""
        self._put_area_down()
        self.area_picked.emit(Area.spanning(start, end))

    def change_exit(self, item: ScreenExit, verb: str) -> None:
        """Make the screen exit selected ``item``, as a step called
        ``verb``."""
        self._commit(self.document.exit_replaced(self.selected_exit, item), verb)

    def _move_exit(self, dx: int, dy: int) -> None:
        """The selected exit ``dx`` screens across and ``dy`` down, refused
        at the level's edge and at a screen with an exit."""
        uid = self.selected_exit
        screen = self.document.exit(uid).screen
        x, y = screen % SCREENS_WIDE + dx, screen // SCREENS_WIDE + dy
        if not (0 <= x < SCREENS_WIDE and 0 <= y < SCREENS // SCREENS_WIDE):
            self.warned.emit("The exit is at the level's edge")
            return
        self._move_exit_to(uid, y * SCREENS_WIDE + x)

    def _move_exit_to(self, uid: int, screen: int) -> None:
        document = self.document
        if screen == document.exit(uid).screen:
            return
        if document.exit_on(screen) is not None:
            self.warned.emit(f"Screen ${screen:02X} already has an exit")
            return
        self._commit(document.exit_moved(uid, screen), "Move Exit")

    def _label_under_pointer(self, kind: str) -> object:
        """What the label of ``kind``, ``"exit"``, ``"arrival"`` or
        ``"landmark"``, that the pointer is on names, while the exits show;
        else ``None``."""
        if not self.pickable(RecordKind.EXITS):
            return None
        label = self._canvas.label_under_pointer()
        if label is None or label.key[0] != kind:
            return None
        return label.key[1]

    def _exit_under_pointer(self) -> int | None:
        """The screen exit whose label the pointer is on, while the exits
        show."""
        return self._label_under_pointer("exit")

    def _marker_label_under_pointer(self) -> WarpKey | LandmarkKey | None:
        """The marker whose label the pointer is on, while the exits
        show."""
        key = self._label_under_pointer("arrival")
        return self._label_under_pointer("landmark") if key is None else key

    def follow(self, uid: int) -> None:
        """Go where warp ``uid`` leads: its level, centered on the two cells
        the player lands in. A mini-battle leads to no level."""
        item = self.document.exit(uid)
        if item.is_battle:
            return
        self.follow_asked.emit(item.destination, arrival_point(item.landing))

    def follow_door(self, door: DoorWarp) -> None:
        """Go where the Rotating Door of warp ``door`` leads, as
        :meth:`follow` does."""
        self.follow_asked.emit(door.level, arrival_point((door.x, door.y)))

    def _exit_labels(self) -> list[Label]:
        """A label beside each marker's badge, right of it where it reaches
        past its cell, and one in the corner of each exit's screen, while
        they show: the exits' last, over the markers' where they meet, as a
        click takes them. Markers on one cell stack their labels in the
        order they are drawn, the arrivals' first."""
        if not self.pickable(RecordKind.EXITS):
            return []
        labels = []
        stacked: dict[Cell, int] = {}
        markers = [
            (warp.cell, arrival_text(warp.source, self._names), ("arrival", warp))
            for warp in self._warps
        ] + [(mark.cell, mark.label(), ("landmark", mark)) for mark in self.landmarks]
        for cell, (text, short), (kind, marker) in markers:
            x, y = cell
            row = stacked.get(cell, 0)
            stacked[cell] = row + 1
            labels.append(
                Label(
                    ((x + 1) * CELL_SIDE, y * CELL_SIDE),
                    text,
                    self._room(cell),
                    short=short,
                    row=row,
                    key=(kind, marker.key),
                    after=(kind, marker.key),
                )
            )
        for placed in self.document.exits:
            text, short = label_text(placed.exit, self._names)
            labels.append(
                Label(
                    screen_corner(placed.exit.screen),
                    text,
                    SCREEN_SIDE,
                    short=short,
                    key=("exit", placed.uid),
                )
            )
        return labels

    def _room(self, cell: Cell) -> int:
        """How far, in picture pixels, the label of the marker on ``cell``
        may reach right of its cell: to the next marker on its row, to the
        next screen's corner when that screen's exit label is level with it,
        and no further than a screen."""
        x, y = cell
        stops = [
            other.cell[0]
            for other in (*self._warps, *self.landmarks)
            if other.cell[0] > x and other.cell[1] == y
        ]
        across = SCREEN_CELLS
        right = (x // across + 1) * across
        if y % across < LABEL_ROWS and right < CELLS_WIDE:
            if self.document.exit_on(screen_of(right, y)) is not None:
                stops.append(right)
        stop = min(stops, default=x + 1 + across)
        return min(SCREEN_SIDE, (stop - x - 1) * CELL_SIDE)

    # -- the arrival markers ---------------------------------------------------

    def set_arrivals(self, warps: Sequence[Warp]) -> None:
        """Draw a marker for each of ``warps``, those that land in this
        level. A marker selected stays so while its warp is among them."""
        warps = tuple(warps)
        if warps == self._warps:
            return
        before = self.selected_arrival
        self._warps = warps
        if before is not None and before.key not in {warp.key for warp in warps}:
            self._marker = None
        self._markers_set()
        if before is not None and before != self.selected_arrival:
            self.changed.emit()

    def _markers_set(self) -> None:
        self._resting = None
        self._redraw()
        self.markers_changed.emit()

    @property
    def warps(self) -> tuple[Warp, ...]:
        """The warps that land in this level, drawn or not."""
        return self._warps

    def arrivals_drawn(self) -> tuple[Warp, ...]:
        """The warps whose markers are drawn: all of them while the exits
        show, else none."""
        return self._warps if self.pickable(RecordKind.EXITS) else ()

    @property
    def selected_arrival(self) -> Warp | None:
        """The warp whose arrival marker is selected, alone; ``None`` while
        records, an exit, a landmark, a checkpoint or nothing are."""
        key = self._marker
        return self._warp(key) if isinstance(key, tuple) else None

    def _warp(self, key: WarpKey) -> Warp:
        return next(warp for warp in self._warps if warp.key == key)

    def select_arrival(self, key: WarpKey) -> None:
        """Select the arrival marker of the warp ``key`` names, and nothing
        else."""
        self._select_marker(key)

    def _select_marker(self, key: WarpKey | LandmarkKey | CheckpointKey) -> None:
        if key != self._marker or self._selection:
            self._selection = frozenset()
            self._marker = key
            self._redraw()
            self.changed.emit()

    def reveal_arrival(self, key: WarpKey) -> Box:
        """Select the arrival marker of the warp ``key`` names, putting down
        what is in hand, the exits shown if they were not: the Exits Map
        asked for it. What its marker covers."""
        self._unlock([RecordKind.EXITS])
        self.disarm()
        self.select_arrival(key)
        return self._warp(key).box()

    def _markers_under(self, cell: Cell) -> list[WarpKey | LandmarkKey]:
        """The markers under the pointer, while the exits show: those on its
        ``cell`` and those whose badge is drawn under it, so one enlarged
        past its cell where the level is shrunk is picked where it is seen.
        The one drawn last, on top, first; the landmarks over the
        arrivals."""
        drawn = {badge.key for badge in self._canvas.badges_under_pointer()}
        return [
            marker.key
            for marker in reversed((*self.arrivals_drawn(), *self.landmarks_drawn()))
            if marker.covers(cell) or marker.badge().key in drawn
        ]

    def move_landing_to(self, x: int, y: int) -> None:
        """Land the selected marker's warp on cell ``x``, ``y``."""
        warp = self.selected_arrival
        self._edit_warp(warp, warp.exit.with_cell(x, y), "Move Landing")

    def change_arrival(self, arrival: int) -> None:
        """Give the selected marker's warp the arrival state ``arrival``."""
        warp = self.selected_arrival
        self._edit_warp(warp, warp.exit.with_arrival(arrival), "Change Exit Arrival")

    def _move_landing(self, dx: int, dy: int) -> None:
        """The selected marker's landing ``dx``, ``dy`` cells along, refused
        past what the exit's X and Y hold."""
        warp = self.selected_arrival
        moved = moved_landing(warp.exit, dx, dy)
        if moved is None:
            self.warned.emit("The landing cannot go any farther")
            return
        self._edit_warp(warp, moved, "Move Landing")

    def _edit_warp(self, warp: Warp, item: ScreenExit, verb: str) -> None:
        """Make ``warp``'s exit ``item``, as a step called ``verb``: of this
        level's history when it is this level, else of the project's, which
        the pane is asked to make."""
        if item == warp.exit:
            return
        document = self.document
        if warp.source != document.level:
            self.warp_asked.emit(warp, item, verb)
            return
        uid = document.exit_on(warp.exit.screen)
        self._commit(document.exit_replaced(uid, item), verb)

    def lands(self, before: ScreenExit) -> bool:
        """Whether the document's exit on ``before``'s screen is ``before``."""
        uid = self.document.exit_on(before.screen)
        return uid is not None and self.document.exit(uid) == before

    def reland(self, before: ScreenExit, after: ScreenExit) -> None:
        """Make the exit ``before`` ``after`` in every document of the
        history that has it, no step of its own: the project's history
        changed it. Settled as an undo is. ``before`` is the document's
        exit (:meth:`lands`)."""
        if not self.lands(before):
            raise ValueError(f"level ${self.document.level:02X} has no {before}")

        def relanded(document: Level) -> Level:
            uid = document.exit_on(before.screen)
            if uid is None or document.exit(uid) != before:
                return document
            return document.exit_replaced(uid, after)

        was = self.document
        self._history.rewrite(relanded)
        self._edited = frozenset()
        self._by_edit = False
        self._settle(was)

    def carry_settings(self, stored: LevelSettings | None) -> None:
        """Make every document of the history carry ``stored``, its level's
        settings, or none for ``None``
        (:meth:`~shiny_egg.edit.Level.carrying`): Advanced level settings was
        switched. No step of its own; settled as an undo is."""
        was = self.document
        self._history.rewrite(lambda document: document.carrying(stored))
        self._edited = frozenset()
        self._by_edit = False
        self._settle(was)

    def follow_source(self, key: WarpKey) -> None:
        """Go to the exit an arrival marker is the landing of."""
        self.source_asked.emit(*key)

    # -- the landmarks -----------------------------------------------------------

    def set_landmarks(self, marks: Sequence[Landmark]) -> None:
        """Draw a landmark for each of ``marks``, those into this level. One
        selected stays so while its key is among them."""
        marks = tuple(marks)
        if marks == self._landmarks:
            return
        before = self.selected_landmark
        self._landmarks = marks
        if before is not None and before.key not in {
            mark.key for mark in self.landmarks
        }:
            self._marker = None
        self._markers_set()
        if before is not None and before != self.selected_landmark:
            self.changed.emit()

    @property
    def landmarks(self) -> tuple[Landmark, ...]:
        """The world map's entrances and checkpoints into this level, and
        the checkpoints of its middle rings the document carries, drawn or
        not."""
        document = self.document
        if document is None or document.ring_targets is None:
            return self._landmarks
        if self._rings_marked[0] is not document:
            self._rings_marked = (
                document,
                ring_marks(document.level, document.ring_checkpoints()),
            )
        return self._landmarks + self._rings_marked[1]

    def landmarks_drawn(self) -> tuple[Landmark, ...]:
        """The landmarks drawn: all of them while the exits show, else
        none."""
        return self.landmarks if self.pickable(RecordKind.EXITS) else ()

    def marker_badges(self) -> tuple[Badge, ...]:
        """The badges of the arrival markers and the landmarks drawn, the
        landmarks over the arrivals."""
        return tuple(
            marker.badge()
            for marker in (*self.arrivals_drawn(), *self.landmarks_drawn())
        )

    @property
    def selected_landmark(self) -> Landmark | None:
        """The landmark selected, alone; ``None`` while anything else or
        nothing is."""
        key = self._marker
        return self._landmark(key) if isinstance(key, LandmarkKey) else None

    def _landmark(self, key: LandmarkKey) -> Landmark:
        return next(mark for mark in self.landmarks if mark.key == key)

    def select_landmark(self, key: LandmarkKey) -> None:
        """Select the landmark ``key`` names, and nothing else."""
        self._select_marker(key)

    def reveal_landmark(self, key: LandmarkKey) -> Box:
        """Select the landmark ``key`` names, putting down what is in hand,
        the exits shown if they were not: the World Map window asked for it.
        What its marker covers."""
        self._unlock([RecordKind.EXITS])
        self.disarm()
        self.select_landmark(key)
        return self._landmark(key).box()

    def move_landmark_to(self, x: int, y: int) -> None:
        """Put the selected landmark on cell ``x``, ``y``."""
        self._edit_landmark(replace(self.selected_landmark, x=x, y=y))

    def change_landmark_state(self, state: int) -> None:
        """Give the selected checkpoint the arrival state ``state``."""
        self._edit_landmark(replace(self.selected_landmark, state=state))

    def change_map_arrival(self, arrival: int | None) -> None:
        """Give the selected entrance's level the map arrival ``arrival``,
        ``None`` for the level intro."""
        self._edit_landmark(replace(self.selected_landmark, map_arrival=arrival))

    def _move_landmark(self, dx: int, dy: int) -> None:
        """The selected landmark ``dx``, ``dy`` cells along, refused past
        what the record's X and Y hold."""
        mark = self.selected_landmark
        moved = mark.moved(dx, dy)
        if (moved.x - mark.x, moved.y - mark.y) != (dx, dy):
            what = "entrance" if mark.is_entrance else "checkpoint"
            whose = "The ring's" if mark.is_ring else f"{mark.stage}'s"
            self.warned.emit(f"{whose} {what} cannot go any farther")
            return
        self._edit_landmark(moved)

    def _edit_landmark(self, after: Landmark) -> None:
        """Make the landmark ``after`` names ``after``: a ring's checkpoint
        as a step of the document, any other as a step of the project's
        history, which the pane is asked to make."""
        if after == self._landmark(after.key):
            return
        if after.is_ring:
            self._commit(
                self.document.with_ring_target(after.ring[0], target_of(after)),
                after.step,
            )
            return
        self.landmark_asked.emit(after)

    def show_in_world_map(self, key: LandmarkKey) -> None:
        """Open Project > World Map on the slot of the landmark ``key``
        names; for a ring's checkpoint, go to its ring."""
        if key.ring is None:
            self.world_map_asked.emit(key.slot)
            return
        self.go_to_sprite(key.ring)

    def go_to_sprite(self, uid: int) -> None:
        """Jump to sprite ``uid`` of this level and select it."""
        self.sprite_asked.emit(self.document.sprite_uids.index(uid))

    # -- the autoscroll tracks ---------------------------------------------------

    def set_autoscroll(self, model: Autoscroll | None) -> None:
        """Draw the tracks of ``model``, ``None`` for none. A checkpoint
        selected stays so while its track has one of its number, else the
        last of the track is."""
        if model == self._autoscroll:
            return
        self._autoscroll = model
        key = self._marker
        if isinstance(key, CheckpointKey):
            count = 0 if model is None else len(model.track(key.sprite))
            self._marker = (
                CheckpointKey(key.sprite, min(key.number, count - 1)) if count else None
            )
        self._redraw()
        self.changed.emit()

    @property
    def autoscroll(self) -> Autoscroll | None:
        """The autoscroll tracks; ``None`` while they cannot be read."""
        return self._autoscroll

    def set_autoscrollers(self, shown: Tracks) -> None:
        """Show the tracks ``shown`` says, and none always. A checkpoint of
        a track that no longer shows is let go."""
        self._show_tracks(shown, None)

    def set_always_shown(self, uid: int) -> None:
        """Always show the track of the autoscroller record ``uid``, alone,
        until :meth:`set_autoscrollers`. A checkpoint of another track is
        let go."""
        self._show_tracks(self._tracks_shown, uid)

    def _show_tracks(self, shown: Tracks, always: int | None) -> None:
        if (shown, always) == (self._tracks_shown, self._always_shown):
            return
        self._tracks_shown, self._always_shown = shown, always
        self._prune()
        self._redraw()

    @property
    def placed_autoscrollers(self) -> tuple[PlacedSprite, ...]:
        """The level's autoscroller records, in stream order."""
        if self.document is None:
            return ()
        return tuple(
            placed
            for placed in self.document.sprites
            if is_autoscroller(placed.sprite.id)
        )

    @property
    def always_shown(self) -> int | None:
        """The uid of the autoscroller record whose track always shows,
        alone; ``None`` for none, or while the level does not place it."""
        uids = {placed.uid for placed in self.placed_autoscrollers}
        return self._always_shown if self._always_shown in uids else None

    @property
    def edited_track(self) -> int | None:
        """The autoscroller the Properties panel and the edits act on: the
        checkpoint selected's, or the one sprite selected, whether or not
        its track shows; ``None`` for neither, or while the tracks cannot be
        read."""
        if self._autoscroll is None:
            return None
        if isinstance(self._marker, CheckpointKey):
            return self._marker.sprite
        uid = self._autoscroll_uid()
        return None if uid is None else self.document.sprite(uid).id

    @property
    def shown_tracks(self) -> tuple[int, ...]:
        """The autoscrollers whose tracks are drawn and can be picked, in
        order: :attr:`always_shown`'s; or with :attr:`Tracks.ON`, every one the
        level places, and the checkpoint selected's; or with
        :attr:`Tracks.OFF`, :attr:`edited_track` while Sprite Editing is
        on."""
        if self._autoscroll is None:
            return ()
        always = self.always_shown
        if always is not None:
            return (self.document.sprite(always).id,)
        if self._tracks_shown is Tracks.ON:
            found = {placed.sprite.id for placed in self.placed_autoscrollers}
            if isinstance(self._marker, CheckpointKey):
                found.add(self._marker.sprite)
            return tuple(sorted(found))
        track = self.edited_track
        if track is None or self._editing[RecordKind.SPRITES] is Editing.OFF:
            return ()
        return (track,)

    def _autoscroll_uid(self) -> int | None:
        """The one sprite selected, while it is an autoscroller."""
        if len(self._selection) != 1:
            return None
        (uid,) = self._selection
        if uid not in self.document.sprite_uids:
            return None
        return uid if is_autoscroller(self.document.sprite(uid).id) else None

    @property
    def track_uid(self) -> int | None:
        """The uid of the sprite record :attr:`edited_track` is drawn from
        (:meth:`_record_of`)."""
        track = self.edited_track
        return None if track is None else self._record_of(track)

    def _record_of(self, sprite: int) -> int | None:
        """The uid of the record autoscroller ``sprite``'s track is drawn
        from: the one always shown, else the one last selected, else the
        level's first; ``None`` where the level does not place it."""
        uids = [
            placed.uid for placed in self.document.sprites if placed.sprite.id == sprite
        ]
        for uid in (self._always_shown, self._track_from):
            if uid in uids:
                return uid
        return next(iter(uids), None)

    @property
    def selected_checkpoint(self) -> CheckpointKey | None:
        """The checkpoint selected, alone; ``None`` while anything else or
        nothing is."""
        key = self._marker
        return key if isinstance(key, CheckpointKey) else None

    def checkpoint(self, key: CheckpointKey) -> Checkpoint:
        return self._autoscroll.track(key.sprite)[key.number]

    def select_checkpoint(self, key: CheckpointKey) -> None:
        """Select the checkpoint ``key`` names, of a track that shows, and
        nothing else: the track stays shown."""
        self._select_marker(key)

    def _checkpoints_under(self, pixel: tuple[int, int]) -> list[CheckpointKey]:
        """The checkpoints of the tracks shown under ``pixel``, the last
        track's and the last number first."""
        scale = self._canvas.magnification.logical
        return [
            CheckpointKey(sprite, number)
            for sprite in reversed(self.shown_tracks)
            for number in checkpoints_under(
                self._autoscroll.track(sprite), pixel, scale
            )
        ]

    def _checkpoints_picked(self, pixel: tuple[int, int]) -> list[CheckpointKey]:
        """The checkpoints under ``pixel`` as a press or a click goes down
        them: :meth:`_checkpoints_under`'s, with :attr:`edited_track`'s
        first while the selected marker is not one of them, since its track
        is the one drawn on top."""
        found = self._checkpoints_under(pixel)
        if self._marker in found:
            return found
        edited = self.edited_track
        return sorted(found, key=lambda key: key.sprite != edited)

    def _edit_autoscroll(
        self, edit: Callable[[Autoscroll], Autoscroll], label: str
    ) -> None:
        """Ask for the tracks as ``edit`` makes them, a step called
        ``label``; what the model refuses is said and nothing is made."""
        try:
            after = edit(self._autoscroll)
        except AutoscrollError as error:
            self.warned.emit(f"{label}: {error}")
            return
        if after != self._autoscroll:
            self.autoscroll_asked.emit(after, label)

    def move_checkpoint_to(self, x: int, y: int) -> None:
        """Put the selected checkpoint on cell ``x``, ``y``."""
        key = self.selected_checkpoint
        self._edit_autoscroll(
            lambda model: autoscroll.move(model, key.sprite, key.number, x, y),
            move_step(key),
        )

    def _move_checkpoint(self, dx: int, dy: int) -> None:
        self.move_checkpoint_to(
            *autoscroll.nudged(self.checkpoint(self.selected_checkpoint), dx, dy)
        )

    @property
    def _carried_track(self) -> int | None:
        """The autoscroller whose track Ctrl carries along: the one
        selected, while its track is shown; ``None`` while one of its
        checkpoints is selected instead."""
        if self._autoscroll_uid() is None or self.edited_track not in self.shown_tracks:
            return None
        return self.edited_track

    def _step_with_track(self, dx: int, dy: int) -> Cell:
        """How far the autoscroller selected and its track both go, of
        ``dx``, ``dy`` cells."""
        dx, dy = self.document.step(self._selection, dx, dy)
        sprite = self._carried_track
        if sprite is None:
            return dx, dy
        return autoscroll.track_held(self._autoscroll.track(sprite), dx, dy)

    def move_with_track(self, dx: int, dy: int) -> None:
        """Move the autoscroller selected and every checkpoint of its track
        by the same ``dx``, ``dy`` cells, as far as both go: the level's
        step, then the project's. A selection with no track shown, as a
        delete or an undo during the drag leaves, moves as :meth:`move`
        does."""
        sprite = self._carried_track
        if sprite is None:
            self.move(dx, dy)
            return
        dx, dy = self._step_with_track(dx, dy)
        if self._move_records(dx, dy):
            self._edit_autoscroll(
                lambda model: autoscroll.move_track(model, sprite, dx, dy),
                track_step(sprite),
            )

    def set_checkpoint_speed(self, speed: int) -> None:
        key = self.selected_checkpoint
        self._edit_autoscroll(
            lambda model: autoscroll.set_speed(model, key.sprite, key.number, speed),
            speed_step(key),
        )

    def add_checkpoint(self) -> None:
        """A checkpoint after the one selected, or after the last of the
        track of the autoscroller selected; the one added is selected, where
        the track shows."""
        key = self.selected_checkpoint
        if key is None:
            sprite = self.edited_track
            key = CheckpointKey(sprite, len(self._autoscroll.track(sprite)) - 1)
        added = CheckpointKey(key.sprite, key.number + 1)
        before = self._autoscroll
        self._edit_autoscroll(
            lambda model: autoscroll.insert(model, key.sprite, key.number),
            add_step(added),
        )
        if self._autoscroll is not before and added.sprite in self.shown_tracks:
            self.select_checkpoint(added)

    def remove_checkpoint(self) -> None:
        """Take the selected checkpoint out of its track: the one that takes
        its number is selected, or the last."""
        key = self.selected_checkpoint
        self._edit_autoscroll(
            lambda model: autoscroll.remove(model, key.sprite, key.number),
            remove_step(key),
        )

    def set_track_end(self, end: End) -> None:
        """End :attr:`edited_track`'s path with ``end``."""
        sprite = self.edited_track
        self._edit_autoscroll(
            lambda model: autoscroll.set_end(model, sprite, end), end_step(sprite)
        )

    def own_copy(self) -> None:
        """Give :attr:`edited_track` its own copy of the records it
        visits."""
        sprite = self.edited_track
        self._edit_autoscroll(
            lambda model: autoscroll.own_copy(model, sprite), copy_step(sprite)
        )

    def play_autoscroll(self) -> None:
        """Play Autoscroll: from the checkpoint selected, at rest on it, or
        from the autoscroller selected, the camera middled on its cell."""
        key = self.selected_checkpoint
        if key is not None:
            self.play_asked.emit(PlayFrom(key.sprite, key.number))
            return
        sprite = self.document.sprite(self._autoscroll_uid())
        self.play_asked.emit(PlayFrom(sprite.id, cell=(sprite.x, sprite.y)))

    def select_track_sprite(self) -> None:
        """Go to the sprite record the checkpoint selected's track is drawn
        from, turning Sprite Editing on where it is off."""
        self.go_to_sprite(self.track_uid)

    def _remember_track(self) -> None:
        """Remember the autoscroller selected as the record its track's
        checkpoints are reached from."""
        uid = self._autoscroll_uid()
        if uid is not None:
            self._track_from = uid

    def _track_drawing(self) -> tuple[list[Mark], list[Label]]:
        """Each shown track, numbered, as the gesture under way would leave
        it, :attr:`edited_track` over the others; the dashed line from its
        sprite record, carried with a drag of it; and the record of the
        checkpoint selected's outlined."""
        gesture, key = self._gesture, self.selected_checkpoint
        edited = self.edited_track
        marks: list[Mark] = []
        numbers: list[Label] = []
        model = self._tracks_reached()
        for sprite in sorted(self.shown_tracks, key=lambda one: one == edited):
            track = model.track(sprite)
            selected = key.number if key is not None and key.sprite == sprite else None
            uid = self._record_of(sprite)
            start = None
            if uid is not None:
                carried = isinstance(gesture, _Moving) and uid in self._selection
                step = gesture.step if carried else (0, 0)
                box = moved(self.cover(uid), _pixels(step))
                start = (int(middle(box)[0]), int(middle(box)[1]))
                if selected is not None:
                    marks.append(box_mark(box))
            marks += track_marks(track, start, selected)
            numbers += track_numbers(sprite, track)
        return marks, numbers

    def _tracks_reached(self) -> Autoscroll | None:
        """The tracks as the gesture under way would leave them: a drag's
        checkpoint where it is held, or the track a Ctrl-drag takes along,
        and with either the tracks that share its records."""
        model, gesture = self._autoscroll, self._gesture
        if isinstance(gesture, _MovingCheckpoint) and gesture.to is not None:
            key = gesture.key
            return autoscroll.move(model, key.sprite, key.number, *gesture.to)
        if isinstance(gesture, _Moving) and gesture.track:
            sprite = self._carried_track
            if sprite is not None:
                return autoscroll.move_track(model, sprite, *gesture.step)
        return model

    # -- the links ---------------------------------------------------------------

    def _links(self) -> list[Mark]:
        """A dashed line from a selected screen exit's label to each record
        on its screen that starts it, or from a record selected alone that
        starts one to its screen's exit: while the exits show and no gesture
        is under way. A pipe whose cells hold an entrance sprite is linked
        as that sprite is. A middle ring selected alone is linked to its
        checkpoint's marker, and a ring's checkpoint selected to its ring
        (:func:`~shiny_egg.landmarks.ring_links`)."""
        if self._gesture is not None or not self.pickable(RecordKind.EXITS):
            return []
        document = self.document
        segments = []
        exit_uid = self.selected_exit
        entrances = [
            placed.sprite for placed in document.sprites if triggers(placed.sprite)
        ]
        if exit_uid is not None:
            label = self._labels["exit", exit_uid]
            screen = document.exit(exit_uid).screen
            for uid in (*document.uids, *document.sprite_uids):
                item = document.item(uid)
                if (triggers(item) and _screen_of_item(item) == screen) or any(
                    _screen_of_item(sprite) == screen
                    for sprite in self._hosted(uid, entrances)
                ):
                    segments.append(Segment(label, middle(self.outline(uid)[0])))
        elif len(self._selection) == 1:
            (uid,) = self._selection
            item = document.item(uid)
            starting = [item] if triggers(item) else self._hosted(uid, entrances)
            found = next(
                (
                    on
                    for record in starting
                    if (on := document.exit_on(_screen_of_item(record))) is not None
                ),
                None,
            )
            if found is not None:
                label = self._labels["exit", found]
                segments.append(Segment(label, middle(self.outline(uid)[0])))
        for uid, mark in ring_links(
            self._selection, self.selected_landmark, self.landmarks_drawn()
        ):
            segments.append(Segment(middle(mark.box()), middle(self.outline(uid)[0])))
        return list(linked(tuple(segments))) if segments else []

    def _hosted(self, uid: int, entrances: list[LevelSprite]) -> list[LevelSprite]:
        """The ``entrances`` standing in the cells record ``uid`` stamped,
        where it is a pipe that starts no exit itself
        (:func:`~shiny_egg.exit_triggers.hosts`)."""
        item = self.document.item(uid)
        if isinstance(item, LevelSprite) or not hosts(item):
            return []
        cells = self.cells(uid)
        return [sprite for sprite in entrances if (sprite.x, sprite.y) in cells]

    # -- the pointer -----------------------------------------------------------

    def _pressed(self, pixel: QPoint, modifiers: Qt.KeyboardModifier) -> Cell | None:
        """A click or a drag begins at ``pixel``: the canvas takes the keys,
        and what is in hand is put down there, the Shift key keeping it in
        hand. ``None`` once it is; else the cell."""
        self._view.setFocus(Qt.FocusReason.MouseFocusReason)
        cell = _cell(pixel)
        keep = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        if self._armed:
            # A drag of anything but one sized object (_drag_begun) is still
            # one placement, where it was aimed.
            self._place(cell, keep=keep)
            return None
        if self._placing_exit:
            self._place_exit(cell, keep=keep)
            return None
        return cell

    def lock(self, reason: str | None) -> None:
        """Refuse every gesture that selects, places, moves or resizes, the
        first one refused saying ``reason`` in the status bar; ``None``, let
        them edit again."""
        if reason != self._locked:
            self._lock_said = False
        self._locked = reason
        if reason is not None:
            self._canvas.unsetCursor()
            self._hover(None)

    def _refused(self) -> bool:
        """Whether a gesture is refused, saying why the first time."""
        if self._locked is None:
            return False
        if not self._lock_said:
            self._lock_said = True
            self.said.emit(self._locked)
        return True

    def _clicked(self, pixel: QPoint, modifiers: Qt.KeyboardModifier) -> None:
        if self._refused():
            return
        if self._picking_area:
            self._pick_area(_cell(pixel), _cell(pixel))
            return
        cell = self._pressed(pixel, modifiers)
        if cell is None:
            return
        adding = _adds(modifiers)
        exit_uid = self._exit_under_pointer()
        if exit_uid is not None:
            # A label is over everything, and is selected alone.
            self.select({exit_uid})
            return
        key = self._marker_label_under_pointer()
        if key is not None and not adding:
            self._select_marker(key)
            return
        stack = self.stack_at(_point(pixel))
        if adding:
            if stack:
                self.select(self._records_selected() ^ {stack[0]})
            return
        # The checkpoints of the tracks shown and the markers are over the
        # records, as the markers' labels are.
        picks: list[int | WarpKey | LandmarkKey | CheckpointKey] = [
            *self._checkpoints_picked(_point(pixel)),
            *self._markers_under(cell),
            *stack,
        ]
        if not picks:
            self.select(())
            return
        chosen = next_in_stack(picks, {*self._selection, self._marker})
        if isinstance(chosen, int):
            self.select({chosen})
        else:
            self._select_marker(chosen)

    def _padding_clicked(self, modifiers: Qt.KeyboardModifier) -> None:
        """A click outside the level is one on a cell that holds nothing: it
        lets go of what is selected, unless the click adds (:func:`_adds`).
        What is in hand stays there."""
        if self._refused():
            return
        if self._armed or self._placing_exit or self._picking_area:
            return
        self._view.setFocus(Qt.FocusReason.MouseFocusReason)
        if not _adds(modifiers):
            self.select(())

    def _double_clicked(self, pixel: QPoint) -> None:
        """A double-click on a warp's label follows it; on an arrival
        marker, goes to the exit it is the landing of; on a landmark, opens
        Project > World Map on its slot, or selects a ring's checkpoint's
        ring. An autoscroll checkpoint, which is over the markers, takes the
        double-click and does nothing with it."""
        if self._refused():
            return
        if self._placing_exit or self._armed or self._picking_area:
            return
        exit_uid = self._exit_under_pointer()
        if exit_uid is not None:
            self.follow(exit_uid)
            return
        key = self._marker_label_under_pointer()
        if key is None:
            if self.selected_checkpoint in self._checkpoints_under(_point(pixel)):
                return
            keys = self._markers_under(_cell(pixel))
            # The first press selected one of them: that one.
            key = self._marker if self._marker in keys else next(iter(keys), None)
        if isinstance(key, LandmarkKey):
            self.show_in_world_map(key)
        elif key is not None:
            self.follow_source(key)

    def _right_clicked(self, pixel: QPoint, modifiers: Qt.KeyboardModifier) -> None:
        """Take a copy of the record under the pointer in hand, the selected
        one when clicks have gone down the stack to it, and the rest of the
        selection with it; over nothing, or with a screen exit or an area
        pick in hand, put down what is in hand."""
        if self._refused():
            return
        if self._placing_exit or self._picking_area:
            self.disarm()
            return
        stack = self.stack_at(_point(pixel))
        if stack:
            uid = next((uid for uid in stack if uid in self._selection), stack[0])
            item = self.document.item(uid)
            self.arm(self.held() if uid in self._selection else [item])
            self._pointer = _cell(pixel)
            self._redraw()
            self.picked_up.emit(item)
        else:
            self.disarm()

    def _grip(self, pixel: QPoint) -> tuple[int, Grip] | None:
        """The one selected object and which of its far edges ``pixel`` is
        on."""
        if len(self._selection) != 1 or self._armed:
            return None
        (uid,) = self._selection
        if uid not in self.document.uids:
            # A sprite has no size.
            return None
        item = self.document.object(uid)
        if item.width is None and item.height is None:
            return None
        found = grip_at(
            (pixel.x(), pixel.y()),
            _pixels(self._held_box(uid)),
            item.width is not None,
            item.height is not None,
            self._canvas.magnification.logical,
            CELL_SIDE // 2,
        )
        # Only the ends a size reaches to: the others are the record's cell.
        far = Grip(0)
        if item.width is not None:
            far |= Grip.RIGHT if item.width > 0 else Grip.LEFT
        if item.height is not None:
            far |= Grip.BOTTOM if item.height > 0 else Grip.TOP
        found &= far
        return (uid, found) if found else None

    def _held_box(self, uid: int) -> Box:
        """The box, in cells, object ``uid`` is held by: its outline's while
        the objects are outlined, else the box of the cells it stamped."""
        if self._editing[RecordKind.OBJECTS] is Editing.OUTLINES:
            return nominal(self.document.object(uid))
        return bounds(self.cells(uid))

    def _drag_begun(self, pixel: QPoint, modifiers: Qt.KeyboardModifier) -> None:
        if self._refused():
            return
        if self._picking_area:
            self._view.setFocus(Qt.FocusReason.MouseFocusReason)
            self._gesture = _Sweep(_cell(pixel), _cell(pixel))
            self._redraw()
            return
        armed = self._armed
        if (
            len(armed) == 1
            and isinstance(armed[0], LevelObject)
            and (armed[0].width is not None or armed[0].height is not None)
        ):
            # Placed where a click would put it, its size following the
            # pointer until the release.
            self._view.setFocus(Qt.FocusReason.MouseFocusReason)
            cell = _cell(pixel)
            (item,) = self.document.landing(armed, *cell)
            keep = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
            self._gesture = _Placing(cell, item, keep=keep)
            self._redraw()
            return
        cell = self._pressed(pixel, modifiers)
        if cell is None:
            return
        adding = _adds(modifiers)
        exit_uid = self._exit_under_pointer()
        if exit_uid is not None:
            self.select({exit_uid})
            self._gesture = _MovingExit(exit_uid, self.document.exit(exit_uid).screen)
            self._redraw()
            return
        key = None if adding else self._marker_label_under_pointer()
        if key is not None:
            self._take_marker(key, cell)
            return
        found = [] if adding else self._checkpoints_picked(_point(pixel))
        if found:
            self._take_checkpoint(
                self._marker if self._marker in found else found[0], pixel
            )
            return
        grip = self._grip(pixel)
        if grip is not None:
            uid, edges = grip
            self._gesture = _Pulling(uid, edges, cell, self.document.object(uid))
            self._redraw()
            return
        stack = self.stack_at(_point(pixel))
        keys = [] if adding else self._markers_under(cell)
        if self._marker in keys:
            self._take_marker(self._marker, cell)
            return
        if keys and not self._selection.intersection(stack):
            self._take_marker(keys[0], cell)
            return
        if stack and not adding:
            if not self._selection.intersection(stack):
                self.select({stack[0]})
            ctrl = bool(
                canvas_modifiers(modifiers) & Qt.KeyboardModifier.ControlModifier
            )
            track = ctrl and self._carried_track is not None
            self._gesture = _Moving(cell, track=track, locked=ctrl and not track)
        else:
            self._gesture = _Marquee(
                pixel, pixel, self._records_selected() if adding else frozenset()
            )
        self._redraw()

    def _drag_step(self, gesture: _Moving, cell: Cell) -> Cell:
        """How far the selection's drag has gone with the pointer in
        ``cell``."""
        dx, dy = cell[0] - gesture.start[0], cell[1] - gesture.start[1]
        if gesture.axis == 0:
            dy = 0
        elif gesture.axis == 1:
            dx = 0
        if gesture.track:
            return self._step_with_track(dx, dy)
        return self.document.step(self._selection, dx, dy)

    def _drag_moved(self, pixel: QPoint) -> None:
        gesture = self._gesture
        cell = _cell(pixel)
        if isinstance(gesture, _Moving):
            if gesture.locked and gesture.axis is None and cell != gesture.start:
                # The first cell the pointer reaches picks the axis, across
                # where it went no further down than across.
                dx, dy = cell[0] - gesture.start[0], cell[1] - gesture.start[1]
                gesture = replace(gesture, axis=int(abs(dy) > abs(dx)))
                self._gesture = gesture
            step = self._drag_step(gesture, cell)
            if step != gesture.step:
                self._gesture = replace(gesture, step=step)
                self._redraw()
        elif isinstance(gesture, _Pulling):
            dx = (
                cell[0] - gesture.start[0]
                if gesture.grip & (Grip.LEFT | Grip.RIGHT)
                else 0
            )
            dy = (
                cell[1] - gesture.start[1]
                if gesture.grip & (Grip.TOP | Grip.BOTTOM)
                else 0
            )
            item = self.document.pulled(gesture.uid, dx, dy)
            if item != gesture.item:
                self._gesture = replace(gesture, item=item)
                self._redraw()
        elif isinstance(gesture, _Placing):
            if not gesture.followed and cell == gesture.start:
                # A press that wobbled places the size that was in hand.
                return
            item = self.document.stretched(gesture.item, *cell)
            self._gesture = replace(gesture, item=item, followed=True)
            if item != gesture.item:
                self._redraw()
                self.said.emit(describe(item))
        elif isinstance(gesture, _MovingExit):
            screen = screen_of(*cell)
            if screen != gesture.screen:
                self._gesture = replace(gesture, screen=screen)
                self._redraw()
        elif isinstance(gesture, _MovingCheckpoint):
            to = autoscroll.pointed(
                pixel.x() + gesture.offset[0],
                pixel.y() + gesture.offset[1],
            )
            if to != gesture.to:
                self._gesture = replace(gesture, to=to)
                self._redraw()
        elif isinstance(gesture, _MovingMarker):
            step = (cell[0] - gesture.start[0], cell[1] - gesture.start[1])
            if step != gesture.step:
                self._gesture = replace(gesture, step=step)
                self._redraw()
        elif isinstance(gesture, _Sweep):
            if cell != gesture.end:
                self._gesture = replace(gesture, end=cell)
                self._redraw()
        elif isinstance(gesture, _Marquee):
            self._gesture = replace(gesture, end=pixel)
            box = spanned(_cell(gesture.start), cell)
            caught = (
                {uid for uid in self.document.uids if touching(self.cells(uid), box)}
                if self.pickable(RecordKind.OBJECTS)
                else set()
            )
            if self.pickable(RecordKind.SPRITES):
                caught |= {
                    uid
                    for uid in self.document.sprite_uids
                    if overlapping(self.cover(uid), _pixels(box))
                }
            self._selection = gesture.kept | caught
            self._marker = None
            self._redraw()
            self.changed.emit()

    def _drag_ended(self, pixel: QPoint) -> None:
        gesture, self._gesture = self._gesture, None
        if isinstance(gesture, _Moving):
            if gesture.track:
                self.move_with_track(*gesture.step)
            else:
                self.move(*gesture.step)
        elif isinstance(gesture, _Pulling):
            self._commit(
                self.document.replaced(gesture.uid, gesture.item), "Resize Object"
            )
        elif isinstance(gesture, _Placing):
            # What is in hand is not read: Escape may have put it down.
            if self._add((gesture.item,), self._placing) and not gesture.keep:
                self.disarm()
        elif isinstance(gesture, _MovingExit):
            self._move_exit_to(gesture.uid, gesture.screen)
        elif isinstance(gesture, _MovingMarker) and gesture.step != (0, 0):
            if isinstance(gesture.key, LandmarkKey):
                self._edit_landmark(self._landmark(gesture.key).moved(*gesture.step))
            else:
                warp = self._warp(gesture.key)
                self._edit_warp(warp, _landed(warp, gesture.step).exit, "Move Landing")
        elif isinstance(gesture, _MovingCheckpoint) and gesture.to is not None:
            self.move_checkpoint_to(*gesture.to)
        elif isinstance(gesture, _Sweep):
            self._pick_area(gesture.start, _cell(pixel))
            return
        self._redraw()

    def _take_checkpoint(self, key: CheckpointKey, pixel: QPoint) -> None:
        """Select a checkpoint and begin dragging it as grabbed at
        ``pixel``."""
        self.select_checkpoint(key)
        x, y = self.checkpoint(key).middle
        self._gesture = _MovingCheckpoint(key, (x - pixel.x(), y - pixel.y()))
        self._redraw()

    def _take_marker(self, key: WarpKey | LandmarkKey, cell: Cell) -> None:
        """Select a marker and begin dragging it from ``cell``."""
        self._select_marker(key)
        self._gesture = _MovingMarker(key, cell)
        self._redraw()

    def _hovered(self, pixel: QPoint | None) -> None:
        cell = None if pixel is None else _cell(pixel)
        if self._locked is not None:
            # Nothing is drawn of what the pointer would grip or take.
            self._pointer = cell
            self._hover(None)
            return
        if self._armed or self._placing_exit or self._picking_area:
            self._hovering = None
            if cell != self._pointer:
                self._pointer = cell
                self._redraw()
            return
        self._pointer = cell
        if self._gesture is not None:
            return
        if pixel is not None and (
            self._exit_under_pointer() is not None
            or self._marker_label_under_pointer() is not None
            or self._checkpoints_under(_point(pixel))
        ):
            self._hover(None)
            self._canvas.setCursor(Qt.CursorShape.PointingHandCursor)
            return
        self._hover(None if pixel is None else self._taken_at(_point(pixel)))
        grip = None if pixel is None else self._grip(pixel)
        if grip is None:
            self._canvas.unsetCursor()
        else:
            self._canvas.setCursor(_CURSORS[grip[1]])

    def _taken_at(self, pixel: tuple[int, int]) -> int | None:
        """The record a plain click at ``pixel`` would select; ``None`` for
        nothing, or a marker."""
        picks = [
            *self._checkpoints_under(pixel),
            *self._markers_under(cell_at(*pixel)),
            *self.stack_at(pixel),
        ]
        if not picks:
            return None
        chosen = next_in_stack(picks, {*self._selection, self._marker})
        return chosen if isinstance(chosen, int) else None

    def _hover(self, uid: int | None) -> None:
        """Draw ``uid``'s outline in :data:`HOVERED`, the one before's no
        longer; redrawn only when it is another record."""
        if uid != self._hovering:
            self._hovering = uid
            self._redraw()

    def _hover_outline(self) -> list[Mark]:
        """The hovered record's outline while its kind is outlined, unless a
        gesture is under way or something is in hand."""
        uid = self._hovering
        if uid is None or self._gesture is not None or self._armed:
            return []
        if self._editing[self.kind_of(uid)] is not Editing.OUTLINES:
            return []
        box, wedge = self.outline(uid)
        return [Mark(boxed(box), HOVERED, wedges=(wedge,))]

    def _tags(self, records: Iterable[tuple[int, Item]]) -> list[Label]:
        """A label inside the top-left corner of each of ``records``'
        outline: its catalog name, or where that does not fit, its ID; a
        generator's right of its emblem."""
        tags = []
        for uid, item in records:
            box, _ = self.outline(uid, item)
            emblem = None
            if isinstance(item, LevelSprite):
                name, short = sprite_catalog.info(item.id).name, f"{item.id:03X}"
                emblem = generator_badges.key(uid)
            else:
                name = catalog.info(item.extended, item.id).name
                short = f"{item.id:02X}"
            tags.append(
                Label(
                    (box[0], box[1]),
                    name,
                    box[2],
                    short,
                    key=("outline", uid),
                    after=emblem,
                )
            )
        return tags

    # -- the keys --------------------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if event.type() == QEvent.Type.KeyPress and self.key_pressed(event):
            return True
        return super().eventFilter(watched, event)

    def key_pressed(self, event: QKeyEvent) -> bool:
        """A bare key on the canvas's view; ``True`` when it was this
        editor's or one of :attr:`window_keys`. An arrow with nothing to
        move or resize is left to scroll."""
        key = event.key()
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if not modifiers and key in self.window_keys:
            self.window_keys[key]()
            return True
        shift = modifiers == Qt.KeyboardModifier.ShiftModifier
        if (
            canvas_modifiers(modifiers) == Qt.KeyboardModifier.ControlModifier
            and key in ARROWS
            and self._locked is None
            and self._carried_track is not None
        ):
            self.move_with_track(*ARROWS[key])
            return True
        if self.document is None or (modifiers and not shift):
            return False
        if self._locked is not None:
            # The arrows scroll; the rest of the editor's keys are refused.
            if key not in LOCKED_KEYS:
                return False
            return self._refused()
        if key in ARROWS and shift and (self._armed or self._selection):
            self.pull(*ARROWS[key])
        elif key in ARROWS and not shift and (self._selection or self._marker):
            self.move(*ARROWS[key])
        elif key == Qt.Key.Key_Backspace and not shift:
            self.delete()
        elif key == Qt.Key.Key_Escape and not shift:
            if isinstance(self._gesture, _MovingCheckpoint):
                # The drag is let go of where it began: nothing is made.
                self._gesture = None
                self._redraw()
            elif self._armed or self._placing_exit or self._picking_area:
                self.disarm()
            else:
                if isinstance(self._gesture, _Moving):
                    self._gesture = None
                self.select(())
        elif key in FORWARD_KEYS:
            self.reorder(forward=True)
        elif key in BACK_KEYS:
            self.reorder(forward=False)
        elif key == START_KEY and not shift and self._pointer is not None:
            self.start_asked.emit(self._pointer)
        else:
            return False
        return True

    def ask_start(self, cell: Cell) -> None:
        """R over ``cell``, asked without the key; refused under a lock."""
        if not self._refused():
            self.start_asked.emit(cell)

    # -- what is drawn ---------------------------------------------------------

    def _tints(self) -> list[Tint]:
        """What the gesture's records were last known to stamp, carried
        along with it until the loader answers for where it is now."""
        reached, stamped = self._reached, self._stamped
        if stamped is None:
            return []
        carried = (0, 0) if reached is None else reached.carried
        by = (carried[0] - stamped.carried[0], carried[1] - stamped.carried[1])
        return [
            Tint(rows(shifted(cells, by), CELL_SIDE), color)
            for cells, color in ((stamped.shown, SHOWN), (stamped.buried, BURIED))
            if cells
        ]

    def outline(self, uid: int, item: Item | None = None) -> tuple[Box, Wedge]:
        """Record ``uid``'s outline, in picture pixels: the box and its
        origin's wedge, a corner of the record's own cell. ``item`` is the
        record as a gesture would make it; by default, as it is.

        A sprite's box is what it covers. An object's is the span its sizes
        declare, :func:`nominal`, one cell on an axis it has no size for:
        what it stamps is no measure of it, as that changes with the records
        around it (``docs/editor/editing.md``). The wedge is in the corner of
        its cell that a size grows from: right of a width that grows left,
        below a height that grows up."""
        if item is None:
            item = self.document.item(uid)
        cell = (item.x, drawn_row(item.y))
        if isinstance(item, LevelSprite):
            art = self.art_plan.art(PlacedSprite(uid, item))
            return covers(item, art), Wedge(_pixels((*cell, 1, 1)))
        return _pixels(nominal(item)), Wedge(
            _pixels((*cell, 1, 1)),
            right=item.width is not None and item.width < 0,
            bottom=item.height is not None and item.height < 0,
        )

    def collision(self, uid: int) -> object_collision.Summary | None:
        """What object ``uid``'s cells are to the player on the last
        picture; ``None`` for a record that picture has no cells of."""
        if self._terrain is None or uid not in self._terrain_uids:
            return None
        return object_collision.object_collision(
            self._terrain_uids.index(uid), self._terrain
        )

    def behaviour(self, sprite: LevelSprite) -> tuple[sprite_behavior.Mark, ...]:
        """What ``sprite`` does, measured on the last picture."""
        return sprite_behavior.marks(sprite, self._terrain)

    def _behaviour_drawing(self) -> Drawing:
        """The behavior marks of the selected sprites while Sprite
        Editing is on, carried with a drag, and of the sprites in hand
        where they would land."""
        document, gesture = self.document, self._gesture
        held: list[LevelSprite] = []
        if self._editing[RecordKind.SPRITES] is not Editing.OFF:
            step = gesture.step if isinstance(gesture, _Moving) else (0, 0)
            for placed in document.sprites:
                if placed.uid in self._selection:
                    sprite = placed.sprite
                    held.append(sprite.moved(sprite.x + step[0], sprite.y + step[1]))
        held += (item for item in self.landing if isinstance(item, LevelSprite))
        return drawing(mark for sprite in held for mark in self.behaviour(sprite))

    # -- the neighbors -----------------------------------------------------------

    def needs(self, uid: int) -> tuple[Need, ...]:
        """What sprite ``uid`` needs beside it, judged on the last picture
        and the document's sprites."""
        return judged(self.document.sprite(uid), self._surroundings({}))

    def _surroundings(self, held: Mapping[int, LevelSprite]) -> Surroundings:
        """The last picture and the document's sprites, those of ``held``
        where it puts them."""
        return Surroundings(
            self._terrain,
            {
                placed.uid: held.get(placed.uid, placed.sprite)
                for placed in self.document.sprites
            },
        )

    def _need_marks(self) -> list[Mark]:
        """The needs of the selected sprites while Sprite Editing is on,
        carried with a drag."""
        if self._editing[RecordKind.SPRITES] is Editing.OFF:
            return []
        gesture = self._gesture
        dx, dy = gesture.step if isinstance(gesture, _Moving) else (0, 0)
        held = {
            placed.uid: placed.sprite.moved(placed.sprite.x + dx, placed.sprite.y + dy)
            for placed in self.document.sprites
            if placed.uid in self._selection
        }
        around = self._surroundings(held)

        def cover(uid: int) -> Box:
            sprite = around.sprites[uid]
            return covers(sprite, self.art_plan.art(PlacedSprite(uid, sprite)))

        marks: list[Mark] = []
        for uid, sprite in held.items():
            marks += need_marks(cover(uid), judged(sprite, around), cover)
        return marks

    def _say_needs(self) -> None:
        """Say in the status bar the first need a selected sprite misses."""
        if self._editing[RecordKind.SPRITES] is Editing.OFF:
            return
        document = self.document
        for uid in document.sprite_uids:
            if uid not in self._selection:
                continue
            for need in self.needs(uid):
                if need.required and not need.met:
                    name = sprite_catalog.info(document.sprite(uid).id).name
                    self.said.emit(f"{name}: {need.missing}")
                    return

    def _carried(self) -> frozenset[int]:
        """The records the gesture under way draws away from where they
        are."""
        gesture = self._gesture
        if isinstance(gesture, _Moving):
            return self._selection
        if isinstance(gesture, _Pulling):
            return frozenset({gesture.uid})
        return frozenset()

    def _outlined(self, carried: bool) -> list[tuple[int, Item]]:
        """Each record whose kind is outlined, by uid, as the gesture under
        way would make it: those it carries, or those it does not."""
        document, gesture, moved = self.document, self._gesture, self._carried()
        records: list[tuple[int, Item]] = []
        for kind, placed in (
            (RecordKind.OBJECTS, ((each.uid, each.object) for each in document.placed)),
            (
                RecordKind.SPRITES,
                ((each.uid, each.sprite) for each in document.sprites),
            ),
        ):
            if self._editing[kind] is Editing.OUTLINES:
                records += (
                    (uid, item) for uid, item in placed if (uid in moved) == carried
                )
        if carried and isinstance(gesture, _Pulling):
            records = [
                (uid, gesture.item if uid == gesture.uid else item)
                for uid, item in records
            ]
        return records

    def _outlines(
        self, records: Iterable[tuple[int, Item]], step: Cell = (0, 0)
    ) -> list[Mark]:
        """One gray mark around ``records``, each box and wedge ``step``
        cells along."""
        by = _pixels(step)
        edges: list[Edge] = []
        wedges: list[Wedge] = []
        for uid, item in records:
            box, wedge = self.outline(uid, item)
            edges += boxed(moved(box, by))
            wedges.append(replace(wedge, box=moved(wedge.box, by)))
        return [Mark(tuple(edges), OUTLINE, wedges=tuple(wedges))] if edges else []

    def _redraw(self) -> None:
        document = self.document
        if document is None:
            self._canvas.set_outlines(())
            self._canvas.set_marks(())
            self._canvas.set_tints(())
            return
        self._reach()
        self._remember_track()
        landed = self.landing
        if landed != self._landed:
            self._landed = landed
            self.hand_moved.emit()
        behaviour = self._behaviour_drawing()
        self._canvas.set_tints([*self._tints(), *behaviour.tints])
        gesture = self._gesture
        step = gesture.step if isinstance(gesture, _Moving) else (0, 0)
        carried = self._carried()
        if self._resting is None or self._resting[0] != carried:
            still = self._outlined(carried=False)
            resting = self._outlines(still)
            self._resting = (carried, tuple(resting))
            labels = self._exit_labels()
            self._labels = {label.key: label for label in labels}
            self._canvas.set_outlines(resting, labels, self._tags(still))
        marks: list[Mark] = self._outlines(self._outlined(carried=True), step)
        marks += self._hover_outline()
        marks += self._links()
        marks += self._need_marks()
        track, numbers = self._track_drawing()
        marks += track
        for uid in document.uids:
            if uid in self._selection:
                cells = {(x + step[0], y + step[1]) for x, y in self.cells(uid)}
                marks += ants(traced(cells, CELL_SIDE))
        for uid in document.sprite_uids:
            if uid in self._selection:
                by = _pixels(step)
                marks += ants(boxed(moved(self.cover(uid), by)))
        if isinstance(gesture, _Pulling):
            marks += ants(boxed(_pixels(nominal(gesture.item))), REACHING)
        elif isinstance(gesture, _Marquee):
            box = spanned(
                (gesture.start.x(), gesture.start.y()),
                (gesture.end.x(), gesture.end.y()),
            )
            marks += ants(boxed(box), REACHING)
        exit_uid = self.selected_exit
        if exit_uid is not None:
            # A drag carries the ants to a screen with no exit, where letting
            # go moves it; over one with an exit they stay where it stays.
            screen = document.exit(exit_uid).screen
            if (
                isinstance(gesture, _MovingExit)
                and document.exit_on(gesture.screen) is None
            ):
                screen = gesture.screen
            marks += ants(boxed(screen_box(screen)))
        warp, mark = self.selected_arrival, self.selected_landmark
        if warp is not None or mark is not None:
            # A drag carries the selection's ants, as a record's are carried.
            there = warp or mark
            if isinstance(gesture, _MovingMarker):
                there = (
                    _landed(warp, gesture.step)
                    if mark is None
                    else mark.moved(*gesture.step)
                )
            marks += ants(boxed(there.box()))
        if self._placing_exit and self._pointer is not None:
            marks += ants(boxed(screen_box(screen_of(*self._pointer))), PLACING)
        if isinstance(gesture, _Sweep):
            area = Area.spanning(gesture.start, gesture.end)
            marks += ants(
                boxed(_pixels((area.x, area.y, area.width, area.height))), REACHING
            )
        elif self._picking_area and self._pointer is not None:
            marks += ants(boxed(_pixels((*self._pointer, 1, 1))), PLACING)
        for ghost in landed:
            box = (
                covers(ghost, None)
                if isinstance(ghost, LevelSprite)
                else _pixels(nominal(ghost))
            )
            marks += ants(boxed(box), PLACING)
        self._canvas.set_marks(
            [*marks, *behaviour.marks], [*behaviour.labels, *numbers]
        )


def _point(pixel: QPoint) -> tuple[int, int]:
    return pixel.x(), pixel.y()


def _landed(warp: Warp, step: Cell) -> Warp:
    """``warp`` landing ``step`` cells from where it does, held inside what
    its exit's X and Y hold."""
    x, y = warp.exit.landing
    moved = warp.exit.with_cell(
        max(0, min(0xFF, x + step[0])), max(0, min(0xFF, y + step[1]))
    )
    return replace(warp, exit=moved)


def _screen_of_item(item: Item) -> int:
    """The screen a record's own cell is on, held on the level's last row."""
    return screen_of(item.x, drawn_row(item.y))


def _kept(mark: Landmark) -> str:
    """Why Delete takes ``mark`` out of nothing: where it is changed."""
    if mark.is_ring:
        return "A middle ring's checkpoint cannot be deleted alone: delete the ring"
    if mark.is_entrance:
        return (
            f"{mark.stage}'s entrance cannot be deleted: change it in "
            "Project > World Map"
        )
    return f"Clear {mark.stage}'s checkpoint in Project > World Map"
