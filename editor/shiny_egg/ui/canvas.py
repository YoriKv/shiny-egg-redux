"""A picture on screen, scrolled and zoomed.

:class:`Canvas` paints a :class:`Stack` of images it is handed and knows
nothing about levels or the emulator: the stack, a base color under it, the
groups of it shown, the grid's lattices and the outlines and marks drawn
over it all arrive as plain values. It says
what the pointer did, as a click or a drag in picture pixels, and not what
that means. It is as big as its picture and a margin of
padding around it; :class:`CanvasView` is the scroll area around it, and owns
everything about navigating: the margins, the scroll bars, the zoom steps
and the wheel's zoom.

The zoom is one of :data:`ZOOM_STEPS`, landed on a whole ratio of physical
pixels to picture pixels (:mod:`shiny_egg.ui.device_pixels`), so the art
stays even on a display scaled by a fraction. ``docs/editor/canvas.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from math import ceil, floor

from PySide6.QtCore import (
    QEvent,
    QLineF,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QRegion,
    QResizeEvent,
    QTransform,
)
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from shiny_egg.badges import Badge, Role, Shape
from shiny_egg.marks import Box, Edge, Wedge
from shiny_egg.ui.badge_layout import Laid, laid_out
from shiny_egg.ui.device_pixels import Magnification
from shiny_egg.ui.picture_view import (
    Panner,
    PictureArea,
    block_average,
    padding,
    past_drag,
)

#: Every zoom there is, smallest first: a zoom in or out is the next one.
ZOOM_STEPS = (1 / 8, 1 / 4, 1 / 2, 1, 2, 3, 4, 5, 6, 7, 8)
MIN_ZOOM = ZOOM_STEPS[0]
MAX_ZOOM = ZOOM_STEPS[-1]
DEFAULT_ZOOM = 2
#: The least zoom a jump to a place in a level leaves the view at.
JUMP_ZOOM = 2

#: How wide :func:`column_brush` widens a backdrop's column.
_COLUMN_WIDTH = 64

#: The padding around a picture: what is outside it.
SURROUND = QColor(0x2B, 0x2B, 0x2B)
#: A lattice fades as its cells get small on screen, and is dropped once they
#: are too small to see between: at full strength from cells of
#: ``GRID_FADE_PX`` physical pixels up, in proportion below that, which keeps
#: the ink it lays over the picture (strength times coverage) the same; left
#: out under ``GRID_MIN_ALPHA``, cells of four physical pixels. A screen is
#: 32 physical pixels at the smallest zoom, so its lines never fade.
GRID_FADE_PX = 16
GRID_MIN_ALPHA = 64


def grid_alpha(cell: int) -> int:
    """The strength, out of 255, of a lattice of cells ``cell`` physical
    pixels apart; 0 is not drawn."""
    alpha = min(255, 255 * cell // GRID_FADE_PX)
    return alpha if alpha >= GRID_MIN_ALPHA else 0


#: The line under every dashed mark, and the three things a dash says: white
#: is held, blue is what a gesture reaches for, cyan is not in the level yet.
LINE = QColor(0x00, 0x00, 0x00)
HELD = QColor(0xFF, 0xFF, 0xFF)
REACHING = QColor(0x00, 0x00, 0xFF)
PLACING = QColor(0x28, 0xE0, 0xFF)
#: A dash and a gap, each this many picture pixels and never under two
#: physical ones.
DASH_LENGTH = 2


def dashed_pen(color: QColor, scale: Magnification) -> QPen:
    """A one-pixel pen of ``color`` in dashes of :data:`DASH_LENGTH` at
    ``scale``, cut square at each dash's end."""
    dash = max(2, DASH_LENGTH * scale.across // scale.per)
    pen = QPen(color, 1)
    pen.setDashPattern((dash, dash))
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    return pen


#: A cased mark's line of :data:`LINE` reaches this many physical pixels past
#: its stroke on either side.
CASING = 1

#: Every record's outline while its kind is outlined: opaque, solid, the
#: same gray for objects and sprites. Furniture rather than a marker, around
#: everything at once, so it stays quiet and leaves the ants the one mark
#: that means something.
OUTLINE = QColor(0xA0, 0xA0, 0xA0)
#: The outline of the record a click would take, under the pointer while its
#: kind is outlined: the one bright outline among the gray.
HOVERED = QColor(0xFF, 0xE0, 0x40)
#: An outlined record's label, its ID or name: dark and translucent, a
#: readout that stays quieter than the exits' orange.
OUTLINE_NOTE = QColor(0x20, 0x20, 0x20, 0xC0)
#: How many physical pixels a picture pixel must be for an outline's label
#: to be written as its ID; its name is written wherever it fits whole.
TAG_ID_ACROSS = 2

#: A wedge's legs, in logical pixels: as long on any screen, whatever the
#: zoom. Never over half its box's side, so a cell magnified little keeps
#: most of its picture, and never under ``WEDGE_LEAST`` physical
#: pixels, so it is still there where the level is shrunk.
WEDGE = 10
WEDGE_LEAST = 3


def wedge_legs(side: int, ratio: float) -> int:
    """How many physical pixels a wedge's legs run, in a box whose shorter
    side is ``side`` physical pixels on a screen of ``ratio``."""
    return max(WEDGE_LEAST, min(round(WEDGE * ratio), side // 2))


@dataclass(frozen=True)
class Mark:
    """Lines over the picture: ``edges`` in picture pixels, stroked one
    physical pixel wide inside the shape they close, solid or dashed;
    ``wedges``, corners filled with the same color, sized in physical
    pixels (:func:`wedge_legs`); and ``segments``, straight lines at any
    angle, one physical pixel wide, solid or dashed as the edges are.
    ``cased`` strokes the edges and segments over a solid line of
    :data:`LINE` a physical pixel wider either side, so a bright mark
    shows on any picture."""

    edges: tuple[Edge, ...]
    color: QColor
    dashed: bool = False
    wedges: tuple[Wedge, ...] = ()
    segments: tuple[Segment, ...] = ()
    cased: bool = False


#: A label's box and its text: an orange note and white ink over it, both a
#: little translucent so the picture under a label is not lost.
NOTE = QColor(239, 140, 41, 214)
NOTE_INK = QColor(255, 255, 255, 214)
#: A label's text, in points of the widget's font, and the space either side
#: of it in its box, in logical pixels: the same size at every zoom.
LABEL_POINT_SIZE = 8
LABEL_PADDING = 2
#: How far inside its corner a label hangs, in logical pixels.
LABEL_INSET = 1
#: What a label cut short ends in.
ELLIPSIS = "\u2026"


class LabelMeter:
    """What labels are written in where the widget's font is ``base``, and
    the sizes of their texts, each measured once."""

    def __init__(self, base: QFont) -> None:
        self.base = QFont(base)
        self.font = QFont(base)
        self.font.setPointSize(LABEL_POINT_SIZE)
        self.metrics = QFontMetrics(self.font)
        self.height = self.metrics.height()
        self._widths: dict[str, int] = {}

    def width(self, text: str) -> int:
        width = self._widths.get(text)
        if width is None:
            width = self._widths[text] = self.metrics.horizontalAdvance(text)
        return width


@dataclass(frozen=True)
class Label:
    """``text`` in a square-cornered box of :data:`NOTE`, hung just inside picture
    pixel ``corner``: a readout about the picture rather than a part of it,
    so the same logical size at every zoom and never left out at a small one
    (:meth:`Canvas.label_rect`). With ``room``, the box stays inside that
    many picture pixels across from the corner, so labels side by side never
    cover each other: where ``text`` would not fit, ``short`` is written,
    and where neither would, ``short`` cut with an ellipsis. ``row`` hangs
    the box that many boxes' heights below the corner, so labels at one
    corner stack. ``key`` is whatever its maker tells it apart by."""

    corner: tuple[int, int]
    text: str
    room: int | None = None
    short: str | None = None
    row: int = 0
    key: Hashable = None
    #: The key of a badge the box hangs right of, where the badge reaches
    #: past ``corner``: a marker enlarged on a shrunk level, a generator's
    #: emblem at its outline's corner.
    after: Hashable = None
    #: Its box's color, where not the one its slot paints labels in.
    fill: QColor | None = None


#: An end of a :class:`Segment`: a picture pixel, fractions allowed, or the
#: middle of a label's box as it is painted.
type End = tuple[float, float] | Label


@dataclass(frozen=True)
class Segment:
    """A straight line from ``start`` to ``end``, at any angle: an end on a
    label follows the label's box, which keeps its logical size whatever
    the zoom."""

    start: End
    end: End


#: The tints of what a gesture would stamp: the cells that would show, and
#: the ones a later object would stamp over.
SHOWN = QColor(0x50, 0xE0, 0x50, 0x60)
BURIED = QColor(0xF0, 0x40, 0x40, 0x70)


@dataclass(frozen=True)
class Tint:
    """Boxes of the picture, in its pixels, washed with ``color``."""

    boxes: tuple[Box, ...]
    color: QColor


#: The group of a picture handed alone (:meth:`Canvas.set_picture`).
PICTURE = "picture"

_Mode = QPainter.CompositionMode


@dataclass(frozen=True)
class Plane:
    """One image of a :class:`Stack`. ``strip``: the image with its bottom
    on the picture's, repeated across from the picture's left edge and not
    up; else once with its top-left at picture pixel ``at``. ``subtract``:
    what is under it less the image, channel by channel, stopping at black,
    where it is not transparent; else painted over."""

    image: QImage
    group: Hashable
    strip: bool = False
    subtract: bool = False
    at: tuple[int, int] = (0, 0)
    #: Painted in the image's place where the canvas shrinks the picture,
    #: below one physical pixel a picture pixel: detail that is legible
    #: only whole, such as a glyph's digits, left out.
    shrunk: QImage | None = None
    #: The editor's own drawing, not the picture's: left out while the
    #: canvas is bare and inside a :class:`Preview`'s frame.
    editor: bool = False


@dataclass(frozen=True)
class Backdrop:
    """Behind every plane: one color, or a column image whose rows are
    stretched across the picture's width and down its height."""

    fill: QColor | QImage
    group: Hashable


@dataclass(frozen=True)
class Stack:
    """What a canvas paints, back to front: the backdrop, ``under``, the
    picture, ``over``. The picture's image is the canvas's size and what
    every hit-test is in."""

    picture: Plane
    under: tuple[Plane, ...] = ()
    over: tuple[Plane, ...] = ()
    backdrop: Backdrop | None = None

    @property
    def planes(self) -> tuple[Plane, ...]:
        return (*self.under, self.picture, *self.over)


#: Laid over the canvas outside a preview's frame.
DIM = QColor(0, 0, 0, 0x90)


@dataclass(frozen=True)
class Preview:
    """A part of the picture shown as another view of it would show it.
    Inside ``frame``, picture pixels: the planes of each group ``scrolls``
    names are placed by that scroll, the frame's top-left pixel showing
    their image's pixel there and the image repeating on both axes;
    ``backdrop``, a column of a row per frame row, stands for the stack's;
    the editor's own planes and everything drawn over the stack are left
    out; and ``bars`` rows at the frame's top and its bottom are black.
    Outside it the canvas is dimmed by :data:`DIM`, or with ``mask`` black.
    Never shown where the canvas shrinks the picture."""

    frame: QRect
    scrolls: Mapping[Hashable, tuple[int, int]]
    backdrop: QImage | None = None
    bars: int = 0
    mask: bool = False


def ants(edges: tuple[Edge, ...], color: QColor = HELD) -> tuple[Mark, Mark]:
    """A black line with dashes of ``color`` over it, which shows on any
    picture."""
    return Mark(edges, LINE), Mark(edges, color, dashed=True)


#: A link's dashes: the screen exits' labels' orange, opaque.
LINK = QColor(0xEF, 0x8C, 0x29)


def linked(segments: tuple[Segment, ...]) -> tuple[Mark, Mark]:
    """``segments`` as the ants are drawn: a black line with dashes of
    :data:`LINK` over it, which shows on any picture."""
    return (
        Mark((), LINE, segments=segments),
        Mark((), LINK, dashed=True, segments=segments),
    )


#: What a sprite does (``shiny_egg.sprite_behavior``): its lines' violet, its
#: zones' faint wash of it, and its labels' box.
BEHAVIOUR = QColor(0xB4, 0x8C, 0xFF)
BEHAVIOUR_FILL = QColor(0xB4, 0x8C, 0xFF, 0x30)
BEHAVIOUR_NOTE = QColor(0x6A, 0x3F, 0xC8, 214)

#: Where a sprite's need was looked for and not found
#: (``shiny_egg.sprite_neighbors``): the error ink of the dark theme.
WARNING = QColor(0xFF, 0x7A, 0x75)

#: A generator's emblem's disc: the blue of a generator's glyph
#: (``shiny_egg.glyphs.GLYPHS``), lighter, so it stands off a dark ground.
GENERATOR_BLUE = QColor(0x2E, 0x6C, 0xE6)

#: Each badge role's two colors (``shiny_egg.badges``): a pill's or an
#: emblem's fill and its ink, a marker's symbol and its halo. A fault in
#: :data:`WARNING`, a cap in amber, each with dark ink, which reads on a
#: light fill; a variant in the labels' orange with white ink; a generator
#: in :data:`GENERATOR_BLUE` with white ink; an entrance green and a
#: checkpoint violet, apart from each other and from an arrival's orange.
INK = QColor(0x10, 0x10, 0x10)
HALO = QColor(0x10, 0x10, 0x10, 0xE0)
BADGE_COLORS: dict[Role, tuple[QColor, QColor]] = {
    Role.VARIANT: (LINK, QColor(Qt.GlobalColor.white)),
    Role.GENERATOR: (GENERATOR_BLUE, QColor(Qt.GlobalColor.white)),
    Role.WARNING: (WARNING, INK),
    Role.CAP: (QColor(0xFF, 0xC0, 0x40), INK),
    Role.ENTRANCE: (QColor(0x40, 0xD0, 0x40), HALO),
    Role.CHECKPOINT: (QColor(0xB0, 0x60, 0xF0), HALO),
    Role.ARRIVAL: (LINK, HALO),
}
#: A pill's edge, a physical pixel wide; a marker's halo, in the share of
#: its side it reaches past the symbol.
BADGE_EDGE = QColor(0, 0, 0, 0xA6)
HALO_SHARE = 0.12


def column_brush(column: QImage, height: int) -> QBrush:
    """A backdrop's ``column`` as a brush: its rows repeated across and
    stretched down ``height`` picture pixels. The same pixels as the column
    drawn stretched over the picture, several times faster; the column is
    widened first, since a brush one pixel wide is filled a pixel at a
    time."""
    brush = QBrush(column.scaled(_COLUMN_WIDTH, column.height()))
    brush.setTransform(QTransform.fromScale(1, height / column.height()))
    return brush


def nearest_zoom(zoom: float) -> float:
    """The step nearest ``zoom``."""
    return min(ZOOM_STEPS, key=lambda step: abs(step - zoom))


class Canvas(QWidget):
    #: The picture pixel under the pointer as a ``QPoint``, or ``None`` when
    #: the pointer is off the picture.
    hovered = Signal(object)
    #: A left press that did not travel, at the picture pixel it was made on,
    #: with the modifiers held.
    clicked = Signal(QPoint, Qt.KeyboardModifier)
    #: A left drag: the picture pixel it was pressed on and the modifiers,
    #: then each pixel it reaches and the one it ends on, held inside the
    #: picture.
    drag_begun = Signal(QPoint, Qt.KeyboardModifier)
    drag_moved = Signal(QPoint)
    drag_ended = Signal(QPoint)
    #: A right press that did not travel, as :attr:`clicked`.
    right_clicked = Signal(QPoint, Qt.KeyboardModifier)
    #: A left press in the padding that did not travel, with the modifiers
    #: held.
    padding_clicked = Signal(Qt.KeyboardModifier)
    #: A left double-click, at the picture pixel of its second press. Its
    #: first press was a click.
    double_clicked = Signal(QPoint)
    #: The picture was replaced, or the base under it changed.
    picture_changed = Signal()
    #: The zoom or the device ratio changed, and with it the magnification.
    rescaled = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stack: Stack | None = None
        #: The stack's backdrop column as a brush (:func:`column_brush`).
        self._column: QBrush | None = None
        #: The stack painted whole, shrunk to one physical pixel every
        #: ``per`` picture pixels, with the ``per`` and the groups hidden it
        #: was made for: made on the first draw that needs it.
        self._shrunk: tuple[int, frozenset, QImage] | None = None
        self._base = QColor(Qt.GlobalColor.black)
        self._hidden: set[Hashable] = set()
        self._zoom = DEFAULT_ZOOM
        self._ratio = 0.0
        #: The padding on each side of the picture, in logical pixels.
        self._margins = (0, 0)
        self._grid: tuple[tuple[int, QColor], ...] = ()
        self._outlines: tuple[Mark, ...] = ()
        self._labels: tuple[Label, ...] = ()
        self._meter: LabelMeter | None = None
        #: The outlined records' labels, never hit-tested.
        self._tags: tuple[Label, ...] = ()
        self._marks: tuple[Mark, ...] = ()
        #: Labels drawn with the marks, never hit-tested.
        self._notes: tuple[Label, ...] = ()
        self._tints: tuple[Tint, ...] = ()
        self._badges: tuple[Badge, ...] = ()
        #: The badges laid out, with the magnification and the font family
        #: they were laid out for, and the keyed ones' rectangles by key:
        #: made on the first draw or hit that needs it, kept until the
        #: badges, the zoom or the ratio change.
        self._laid: (
            tuple[Magnification, str, tuple[Laid, ...], dict[Hashable, QRectF]] | None
        ) = None
        #: Painted over the stack, whichever stack it is.
        self._overlay: tuple[Plane, ...] = ()
        #: Only the picture's planes, nothing of the editor's.
        self._bare = False
        self._preview: Preview | None = None
        #: The preview's frame painted, a pixel a picture pixel.
        self._framed: QImage | None = None
        #: The gesture in flight: its button, where it was pressed in this
        #: widget, the picture pixel there, the modifiers, and whether it
        #: has traveled.
        self._button: Qt.MouseButton | None = None
        self._press = QPointF()
        self._press_pixel = QPoint()
        self._modifiers = Qt.KeyboardModifier.NoModifier
        self._dragging = False
        #: Where a left press in the padding was made and the modifiers
        #: held, until it comes up.
        self._padding_press: tuple[QPointF, Qt.KeyboardModifier] | None = None
        #: Where in this widget the gesture or the hover just said was, in
        #: logical pixels: what a label is hit at (:meth:`label_under_pointer`).
        self._pointer: QPointF | None = None
        #: The view has the pointer, to pan with: nothing is hovered, pressed
        #: or dragged here.
        self.passive = False
        self.setMouseTracking(True)
        self._fit()

    # -- what is shown ---------------------------------------------------------

    @property
    def image(self) -> QImage | None:
        """The stack's picture."""
        return None if self._stack is None else self._stack.picture.image

    @property
    def base(self) -> QColor:
        """The color under the whole stack, whatever of it is hidden."""
        return QColor(self._base)

    def set_base(self, base: QColor) -> None:
        """Paint the stack shown on ``base``."""
        self._base = QColor(base)
        self._shrunk = None
        self._framed = None
        self.update()
        self.picture_changed.emit()

    def set_stack(self, stack: Stack, base: QColor) -> None:
        """Show ``stack``, on ``base``."""
        self._stack = stack
        fill = None if stack.backdrop is None else stack.backdrop.fill
        self._column = (
            column_brush(fill, stack.picture.image.height())
            if isinstance(fill, QImage)
            else None
        )
        self._shrunk = None
        self._framed = None
        self._base = QColor(base)
        self._fit()
        self.update()
        self.picture_changed.emit()

    def set_picture(self, image: QImage, base: QColor) -> None:
        """Show ``image`` alone, in the group :data:`PICTURE`, on ``base``."""
        self.set_stack(Stack(Plane(image, PICTURE)), base)

    @property
    def overlay(self) -> tuple[Plane, ...]:
        return self._overlay

    def set_overlay(self, planes: Sequence[Plane]) -> None:
        """Paint ``planes`` over every stack this canvas is handed, in order,
        in place of the ones before: small images placed by ``at`` that
        change without the picture under them."""
        self._overlay = tuple(planes)
        self._shrunk = None
        self._framed = None
        self.update()

    @property
    def bare(self) -> bool:
        return self._bare

    def set_bare(self, bare: bool) -> None:
        """Paint the picture's planes alone, or with the editor's: the
        planes marked :attr:`Plane.editor`, the tints, the grid, the
        outlines, the labels and the marks. Every gesture stays."""
        if bare != self._bare:
            self._bare = bare
            self.update()

    @property
    def preview(self) -> Preview | None:
        return self._preview

    def set_preview(self, preview: Preview | None) -> None:
        """Show ``preview`` in place of the one before; ``None``, none."""
        if preview != self._preview:
            self._preview = preview
            self._framed = None
            self.update()

    def rendered(self) -> QImage:
        """The shown groups' planes painted whole on the base, an image
        pixel a picture pixel, as a bare canvas shows them with no
        preview, whatever this canvas's zoom, bareness and preview."""
        whole = QImage(self.image.size(), QImage.Format.Format_ARGB32_Premultiplied)
        whole.fill(self._base)
        painter = QPainter(whole)
        self._paint_stack(painter, whole.rect(), bare=True)
        painter.end()
        return whole.convertToFormat(QImage.Format.Format_RGB32)

    def set_marks(self, marks: Sequence[Mark], notes: Sequence[Label] = ()) -> None:
        """Draw ``marks`` over the picture and the outlines, in order, in
        place of the ones before, and ``notes`` over them: labels in
        :data:`BEHAVIOUR_NOTE` or their own fill, that are never hit, and
        are left out where neither their text nor their short one fits their
        room."""
        marks, notes = tuple(marks), tuple(notes)
        if (marks, notes) != (self._marks, self._notes):
            self._marks, self._notes = marks, notes
            self.update()

    @property
    def notes(self) -> tuple[Label, ...]:
        return self._notes

    @property
    def marks(self) -> tuple[Mark, ...]:
        return self._marks

    def set_outlines(
        self,
        marks: Sequence[Mark],
        labels: Sequence[Label] = (),
        tags: Sequence[Label] = (),
    ) -> None:
        """Draw ``marks``, then ``tags`` and ``labels`` over them, over the
        picture and the grid and under :attr:`marks`, in place of the ones
        before: the slot for what changes with the level and not with the
        pointer, kept apart so the pointer's marks are compared and replaced
        without it. ``tags`` are never hit: each is written whole, its text
        where that fits, else its short one where a picture pixel is
        :data:`TAG_ID_ACROSS` physical ones, else left out, and none where
        the picture is shrunk."""
        self._outlines = tuple(marks)
        self._labels = tuple(labels)
        self._tags = tuple(tags)
        self.update()

    @property
    def tags(self) -> tuple[Label, ...]:
        return self._tags

    @property
    def outlines(self) -> tuple[Mark, ...]:
        return self._outlines

    @property
    def labels(self) -> tuple[Label, ...]:
        return self._labels

    def label_font(self) -> QFont:
        """The widget's font at :data:`LABEL_POINT_SIZE`: what every label is
        written and measured in."""
        return self._label_meter().font

    def _label_meter(self) -> LabelMeter:
        """The meter of the widget's font, made again when that changes."""
        if self._meter is None or self._meter.base != self.font():
            self._meter = LabelMeter(self.font())
        return self._meter

    def label_rect(self, label: Label) -> QRect:
        """Where ``label``'s box is painted, in physical pixels of this
        widget: one piece of arithmetic for the paint and the hit, so what is
        aimed at is what is seen."""
        scale = self.magnification
        ratio = scale.ratio
        left, top = self._physical_origin()
        meter = self._label_meter()
        inset = max(1, round(LABEL_INSET * ratio))
        x, y = label.corner

        def boxed(text: str) -> int:
            return round((meter.width(text) + 2 * LABEL_PADDING) * ratio)

        start = scale.start(x) + inset
        shifted = start
        if label.after is not None:
            beside = self._laid_out()[3].get(label.after)
            if beside is not None:
                shifted = max(start, ceil(beside.right()) + inset)
        width = boxed(label.text)
        if label.room is not None:
            room = scale.start(x + label.room) - start - inset - (shifted - start)
            if width > room and label.short is not None:
                width = boxed(label.short)
            width = min(width, max(room, boxed(ELLIPSIS)))
        height = round(meter.height * ratio)
        return QRect(
            left + shifted,
            top + scale.start(y) + inset + label.row * height,
            width,
            height,
        )

    def label_shown(self, label: Label) -> str:
        """``label``'s text as it is written in its box: whole, else its
        short text, else that cut short with an ellipsis to fit."""
        width = self.label_rect(label).width() / self.magnification.ratio
        meter = self._label_meter()
        room = ceil(width - 2 * LABEL_PADDING)
        elide = Qt.TextElideMode.ElideRight
        for text in (label.text, label.short):
            # Measured as the box is: elidedText wants a pixel or so more.
            if text is not None and meter.width(text) <= room:
                return text
        return meter.metrics.elidedText(label.short or label.text, elide, room)

    def label_at(self, pos: QPointF) -> Label | None:
        """The label whose box holds ``pos``, a position in this widget as
        Qt reports it; the one painted last where two overlap."""
        ratio = self.magnification.ratio
        x, y = floor(pos.x() * ratio), floor(pos.y() * ratio)
        for label in reversed(self._labels):
            if self.label_rect(label).contains(x, y):
                return label
        return None

    def label_under_pointer(self) -> Label | None:
        """The label under the position the pointer signal being handled was
        made at: a press for a click, a double-click or a drag's beginning,
        the pointer for a hover or a drag's step."""
        return None if self._pointer is None else self.label_at(self._pointer)

    def set_badges(self, badges: Sequence[Badge]) -> None:
        """Paint ``badges`` over the outlines and under the labels, in order,
        in place of the ones before (``docs/editor/canvas.md`` "Badges").
        The same badges again change nothing."""
        badges = tuple(badges)
        if badges != self._badges:
            self._badges = badges
            self._laid = None
            self.update()

    @property
    def badges(self) -> tuple[Badge, ...]:
        return self._badges

    def laid_badges(self) -> tuple[Laid, ...]:
        """The badges drawn at this magnification, placed in physical pixels
        from the picture's corner."""
        return self._laid_out()[2]

    def _laid_out(
        self,
    ) -> tuple[Magnification, str, tuple[Laid, ...], dict[Hashable, QRectF]]:
        scale, family = self.magnification, self.font().family()
        if self._laid is None or self._laid[:2] != (scale, family):
            laid = laid_out(self._badges, scale, family)
            keyed = {
                each.badge.key: each.rect for each in laid if each.badge.key is not None
            }
            self._laid = (scale, family, laid, keyed)
        return self._laid

    def badge_rect(self, badge: Badge) -> QRectF | None:
        """Where ``badge`` is painted, in physical pixels of this widget;
        ``None`` where it is not drawn at this magnification."""
        left, top = self._physical_origin()
        for laid in self.laid_badges():
            if laid.badge == badge:
                return laid.rect.translated(left, top)
        return None

    def badges_at(self, pos: QPointF) -> list[Badge]:
        """The keyed badges painted under ``pos``, a position in this widget
        as Qt reports it, the one painted last first."""
        ratio = self.magnification.ratio
        left, top = self._physical_origin()
        at = QPointF(pos.x() * ratio - left, pos.y() * ratio - top)
        return [
            laid.badge
            for laid in reversed(self.laid_badges())
            if laid.badge.key is not None and laid.rect.contains(at)
        ]

    def badges_under_pointer(self) -> list[Badge]:
        """The keyed badges under the position the pointer signal being
        handled was made at, as :meth:`label_under_pointer`."""
        return [] if self._pointer is None else self.badges_at(self._pointer)

    def set_tints(self, tints: Sequence[Tint]) -> None:
        """Wash ``tints`` over the picture, under the grid and the marks, in
        place of the ones before."""
        tints = tuple(tints)
        if tints != self._tints:
            self._tints = tints
            self.update()

    @property
    def tints(self) -> tuple[Tint, ...]:
        return self._tints

    def shown(self, group: Hashable) -> bool:
        return group not in self._hidden

    def set_shown(self, group: Hashable, shown: bool) -> None:
        """Paint every plane of ``group``, and its backdrop, or leave them
        out, for this stack and the next. The base, the grid, the marks and
        every gesture stay."""
        if shown != self.shown(group):
            if shown:
                self._hidden.discard(group)
            else:
                self._hidden.add(group)
            self._framed = None
            self.update()

    def set_grid(self, lattices: Sequence[tuple[int, QColor]]) -> None:
        """Rule the picture with ``lattices``, fine to coarse: each a line
        every ``step`` picture pixels in its color, faded by
        :func:`grid_alpha`. Where two coincide the coarser one's line is
        drawn alone. None, no grid."""
        self._grid = tuple(lattices)
        self.update()

    @property
    def grid(self) -> tuple[tuple[int, QColor], ...]:
        return self._grid

    def grid_drawn(self) -> tuple[tuple[int, QColor], ...]:
        """The lattices drawn at this magnification, fine to coarse: each
        faded, and those too small to see left out."""
        scale = self.magnification
        drawn = []
        for step, color in self._grid:
            alpha = grid_alpha(scale.start(step))
            if alpha:
                faded = QColor(color)
                faded.setAlpha(color.alpha() * alpha // 255)
                drawn.append((step, faded))
        return tuple(drawn)

    # -- the size --------------------------------------------------------------

    @property
    def zoom(self) -> float:
        """The step asked for; :attr:`magnification` is what it lands on."""
        return self._zoom

    def set_zoom(self, zoom: float) -> None:
        """Zoom to the step nearest ``zoom``."""
        zoom = nearest_zoom(zoom)
        if zoom != self._zoom:
            self._zoom = zoom
            self._fit()
            self.update()
            self.rescaled.emit()

    @property
    def device_ratio(self) -> float:
        """Physical pixels a logical one: 1.5 on a display at 150%."""
        if not self._ratio:
            self._ratio = self.devicePixelRatioF()
        return self._ratio

    def set_device_ratio(self, ratio: float) -> None:
        """Draw for a screen of ``ratio``. Qt's own report arrives through
        :meth:`event`; a test calls this for a screen the offscreen platform
        has not got."""
        if ratio != self._ratio:
            self._ratio = ratio
            self._fit()
            self.update()
            self.rescaled.emit()

    @property
    def magnification(self) -> Magnification:
        return Magnification.of(self._zoom, self.device_ratio)

    @property
    def margins(self) -> tuple[int, int]:
        return self._margins

    def set_margins(self, x: int, y: int) -> None:
        """Pad the picture with ``x`` logical pixels on its left and right
        and ``y`` above and below it."""
        if (x, y) != self._margins:
            self._margins = (x, y)
            self._fit()
            self.update()

    def _physical_origin(self) -> tuple[int, int]:
        """The picture's top-left corner in this widget, in physical pixels:
        a whole one, so every picture pixel covers as many as the next."""
        scale = self.magnification
        return scale.physical(self._margins[0]), scale.physical(self._margins[1])

    @property
    def origin(self) -> QPointF:
        """The picture's top-left corner in this widget, in logical pixels."""
        x, y = self._physical_origin()
        ratio = self.device_ratio
        return QPointF(x / ratio, y / ratio)

    def _fit(self) -> None:
        """Be as big as the picture is drawn, and the margins around it."""
        if self.image is None:
            self.setFixedSize(0, 0)
            return
        scale = self.magnification
        across, down = self._margins
        self.setFixedSize(
            scale.extent(self.image.width()) + 2 * across,
            scale.extent(self.image.height()) + 2 * down,
        )

    def event(self, event: QEvent) -> bool:  # noqa: D102 - Qt override
        # Qt sends the ratio's change to the widget and not through
        # changeEvent; a widget measured before it was shown read the
        # primary screen's.
        if event.type() in (QEvent.Type.DevicePixelRatioChange, QEvent.Type.Show):
            self.set_device_ratio(self.devicePixelRatioF())
        return super().event(event)

    # -- the hit-test ----------------------------------------------------------

    def _unclipped(self, pos: QPointF) -> QPoint:
        """The picture pixel, on or off the picture, drawn under ``pos``."""
        scale = self.magnification
        left, top = self._physical_origin()
        return QPoint(scale.pixel(pos.x(), left), scale.pixel(pos.y(), top))

    def picture_pos(self, pos: QPointF) -> QPoint | None:
        """The picture pixel drawn under ``pos``, a position in this widget
        as Qt reports it, fractions included; ``None`` off the picture."""
        if self.image is None:
            return None
        found = self._unclipped(pos)
        return found if self.image.rect().contains(found) else None

    def _held_inside(self, pos: QPointF) -> QPoint:
        """The picture pixel nearest ``pos``: a drag that leaves the picture
        reaches its edge."""
        found = self._unclipped(pos)
        rect = self.image.rect()
        return QPoint(
            max(0, min(rect.width() - 1, found.x())),
            max(0, min(rect.height() - 1, found.y())),
        )

    # -- the pointer -----------------------------------------------------------

    def press_at(
        self,
        pos: QPointF,
        button: Qt.MouseButton,
        modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
    ) -> None:
        """A button went down at ``pos``, a position in this widget. Nothing
        is said yet: whether it is a click or a drag shows as it goes on. A
        press while another button's gesture runs is not a gesture. A left
        press in the padding is a click of the padding if it does not
        travel, and never a drag."""
        pixel = self.picture_pos(pos)
        if (
            self._button is None
            and pixel is None
            and self.image is not None
            and button == Qt.MouseButton.LeftButton
        ):
            self._padding_press = (QPointF(pos), modifiers)
        if (
            self._button is not None
            or pixel is None
            or button not in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton)
        ):
            return
        self._button = button
        self._press = QPointF(pos)
        self._press_pixel = pixel
        self._modifiers = modifiers
        self._dragging = False

    def move_to(self, pos: QPointF) -> None:
        """The pointer is at ``pos``."""
        self._pointer = QPointF(pos)
        self.hovered.emit(self.picture_pos(pos))
        if self._button != Qt.MouseButton.LeftButton:
            return
        if not self._dragging:
            if not past_drag(self._press, pos):
                return
            self._dragging = True
            self._pointer = QPointF(self._press)
            self.drag_begun.emit(self._press_pixel, self._modifiers)
        self._pointer = QPointF(pos)
        self.drag_moved.emit(self._held_inside(pos))

    def release_at(self, pos: QPointF, button: Qt.MouseButton) -> None:
        """A button came up at ``pos``: the end of a drag, or a click where
        it was pressed."""
        pressed, self._padding_press = self._padding_press, None
        if (
            pressed is not None
            and button == Qt.MouseButton.LeftButton
            and not past_drag(pressed[0], pos)
        ):
            self.padding_clicked.emit(pressed[1])
        if button != self._button:
            return
        self._button = None
        if self._dragging:
            self._dragging = False
            self._pointer = QPointF(pos)
            self.drag_ended.emit(self._held_inside(pos))
            return
        self._pointer = QPointF(self._press)
        if button == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._press_pixel, self._modifiers)
        else:
            self.right_clicked.emit(self._press_pixel, self._modifiers)

    def double_click_at(self, pos: QPointF, button: Qt.MouseButton) -> None:
        """A second press of ``button`` at ``pos`` made a double-click. It
        starts no gesture of its own: its release says nothing."""
        pixel = self.picture_pos(pos)
        if button != Qt.MouseButton.LeftButton or pixel is None:
            return
        self._pointer = QPointF(pos)
        self.double_clicked.emit(pixel)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.passive or event.button() == Qt.MouseButton.MiddleButton:
            # The view's, to pan by: it gets the rest of the drag too.
            event.ignore()
            return
        self.press_at(event.position(), event.button(), event.modifiers())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.passive:
            # Qt sends a held button's moves and its release to the widget
            # it went down on, here, whoever took the press.
            event.ignore()
        else:
            self.move_to(event.position())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.passive:
            event.ignore()
        else:
            self.release_at(event.position(), event.button())

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.passive or event.button() == Qt.MouseButton.MiddleButton:
            event.ignore()
            return
        self.double_click_at(event.position(), event.button())

    def leaveEvent(self, event) -> None:  # noqa: N802, ANN001 - Qt override
        self._pointer = None
        self.hovered.emit(None)

    # -- the draw --------------------------------------------------------------

    def exposed_pixels(self, exposed: QRect) -> QRect:
        """The picture pixels a logical rectangle of this widget shows any
        part of: all a repaint of it draws."""
        scale = self.magnification
        x, y = self._physical_origin()
        left = scale.of_physical(scale.physical(exposed.left()) - x)
        top = scale.of_physical(scale.physical(exposed.top()) - y)
        end_x = scale.physical_end(exposed.left() + exposed.width()) - x
        end_y = scale.physical_end(exposed.top() + exposed.height()) - y
        # Rounded up: every picture pixel the last physical one shows.
        right = -(-end_x * scale.per // scale.across)
        bottom = -(-end_y * scale.per // scale.across)
        return QRect(left, top, right - left, bottom - top) & self.image.rect()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        if self.image is None:
            return
        source = self.exposed_pixels(event.rect())
        if source.isEmpty() and self._preview is None:
            return
        scale = self.magnification
        painter = QPainter(self)
        # Stated, not assumed: a smoothed upscale of pixel art is wrong.
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        # Undo the screen's scale, so a whole coordinate is a whole physical
        # pixel, and move to the picture's corner past the margins.
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        painter.translate(*self._physical_origin())
        if not source.isEmpty():
            self._draw_picture(painter, scale, source, event.rect())
        if self._preview is not None:
            self._draw_preview(painter, scale)
        painter.end()

    def _draw_picture(
        self, painter: QPainter, scale: Magnification, source: QRect, exposed: QRect
    ) -> None:
        """Draw ``source``, the exposed picture pixels, and over them what
        the editor draws unless the canvas is bare."""
        if scale.per > 1:
            # Physical pixel for pixel: the source is the shrunk stack.
            drawn = QRect(
                QPoint(scale.start(source.left()), scale.start(source.top())),
                QPoint(scale.last(source.right()), scale.last(source.bottom())),
            )
            painter.drawImage(drawn.topLeft(), self._shrunk_by(scale.per), drawn)
        else:
            painter.save()
            painter.scale(scale.across, scale.across)
            painter.fillRect(source, self._base)
            self._paint_stack(painter, source)
            painter.restore()
        if self._bare:
            return
        for tint in self._tints:
            for x, y, width, height in tint.boxes:
                left, wide = scale.span(x, width)
                top, tall = scale.span(y, height)
                painter.fillRect(left, top, wide, tall, tint.color)
        self._draw_grid(painter, scale, source)
        self._draw_marks(painter, scale, source, self._outlines)
        self._draw_tags(painter, scale, source, exposed)
        self._draw_badges(painter, exposed)
        self._draw_labels(painter, exposed)
        self._draw_marks(painter, scale, source, self._marks)
        self._draw_labels(painter, exposed, self._notes, BEHAVIOUR_NOTE, whole=True)

    def _draw_preview(self, painter: QPainter, scale: Magnification) -> None:
        """Draw the preview's frame over everything, and dim or mask the
        rest of the canvas."""
        if scale.per > 1:
            raise RuntimeError("a preview is shown on a canvas that shrinks it")
        frame = self._preview.frame
        painter.save()
        painter.scale(scale.across, scale.across)
        painter.drawImage(frame.topLeft(), self._frame_image())
        painter.restore()
        left, wide = scale.span(frame.left(), frame.width())
        top, tall = scale.span(frame.top(), frame.height())
        x, y = self._physical_origin()
        whole = QRect(
            -x,
            -y,
            ceil(self.width() * scale.ratio),
            ceil(self.height() * scale.ratio),
        )
        painter.save()
        painter.setClipRegion(
            QRegion(whole).subtracted(QRegion(QRect(left, top, wide, tall)))
        )
        painter.fillRect(
            whole, QColor(Qt.GlobalColor.black) if self._preview.mask else DIM
        )
        painter.restore()

    def _frame_image(self) -> QImage:
        """The preview's frame painted (:meth:`_paint_stack`), a pixel a
        picture pixel."""
        if self._framed is not None:
            return self._framed
        preview = self._preview
        frame = preview.frame
        image = QImage(frame.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(self._base)
        painter = QPainter(image)
        painter.translate(-frame.left(), -frame.top())
        self._paint_stack(painter, frame, preview=preview)
        if preview.bars:
            black = QColor(Qt.GlobalColor.black)
            painter.fillRect(
                QRect(frame.left(), frame.top(), frame.width(), preview.bars), black
            )
            painter.fillRect(
                QRect(
                    frame.left(),
                    frame.bottom() + 1 - preview.bars,
                    frame.width(),
                    preview.bars,
                ),
                black,
            )
        painter.end()
        self._framed = image
        return image

    def _draw_tags(
        self, painter: QPainter, scale: Magnification, source: QRect, exposed: QRect
    ) -> None:
        """Write :attr:`tags` whose corner is near ``source``, the exposed
        picture pixels: none where the picture is shrunk, and a short text
        only where a picture pixel is :data:`TAG_ID_ACROSS` physical ones."""
        if scale.per > 1 or not self._tags:
            return
        # A label hangs right of and below its corner, within its room and a
        # few of its rows: measuring every one costs more than this.
        below = ceil(4 * LABEL_POINT_SIZE * scale.ratio / scale.across)
        near = [
            tag
            for tag in self._tags
            if tag.corner[0] <= source.right()
            and tag.corner[0] + (tag.room or source.width()) >= source.left()
            and tag.corner[1] <= source.bottom()
            and tag.corner[1] + below >= source.top()
        ]
        self._draw_labels(
            painter,
            exposed,
            near,
            OUTLINE_NOTE,
            whole=True,
            short=scale.across >= TAG_ID_ACROSS,
        )

    def _draw_badges(self, painter: QPainter, exposed: QRect) -> None:
        """Paint each badge whose rectangle ``exposed``, logical pixels of
        this widget, touches: a pill as a rounded box of its role's fill
        edged in :data:`BADGE_EDGE` with its content in its ink, an emblem
        the same on a disc, a marker as its symbol in its role's color
        around a halo, antialiased."""
        laid = self.laid_badges()
        if not laid:
            return
        ratio = self.magnification.ratio
        left, top = self._physical_origin()
        shown = QRectF(
            exposed.left() * ratio - left - 1,
            exposed.top() * ratio - top - 1,
            exposed.width() * ratio + 2,
            exposed.height() * ratio + 2,
        )
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = QPen(BADGE_EDGE, 1)
        for each in laid:
            rect = each.rect
            if not rect.intersects(shown):
                continue
            first, second = BADGE_COLORS[each.badge.face.role]
            corner = rect.topLeft() + each.at
            if each.badge.shape is not Shape.MARKER:
                radius = rect.height() / 2
                painter.setPen(edge)
                painter.setBrush(first)
                painter.drawRoundedRect(
                    rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius
                )
                painter.translate(corner)
                painter.fillPath(each.content, second)
            else:
                halo = QPen(second, 2 * HALO_SHARE * rect.height())
                halo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.translate(corner)
                painter.strokePath(each.content, halo)
                painter.fillPath(each.content, first)
            painter.translate(-corner)
        painter.restore()

    def _draw_labels(
        self,
        painter: QPainter,
        exposed: QRect,
        labels: Sequence[Label] | None = None,
        fill: QColor = NOTE,
        whole: bool = False,
        short: bool = True,
    ) -> None:
        """Fill each label's box that ``exposed``, logical pixels of this
        widget, touches, in physical pixels, with ``fill``, and write its text
        in logical ones at :meth:`label_font`: :attr:`labels`, or ``labels``.
        ``whole`` leaves out a label written cut short, and without
        ``short`` one written as its short text."""
        labels = self._labels if labels is None else labels
        if not labels:
            return
        ratio = self.magnification.ratio
        shown = QRect(
            floor(exposed.left() * ratio),
            floor(exposed.top() * ratio),
            ceil(exposed.width() * ratio) + 1,
            ceil(exposed.height() * ratio) + 1,
        )
        painter.save()
        # Logical pixels of the widget, whose ratio Qt applies beneath.
        painter.resetTransform()
        painter.setFont(self.label_font())
        for label in labels:
            box = self.label_rect(label)
            if not box.intersects(shown):
                continue
            text = self.label_shown(label)
            if whole and text not in (label.text, label.short):
                continue
            if not short and text != label.text:
                continue
            logical = QRectF(
                box.x() / ratio,
                box.y() / ratio,
                box.width() / ratio,
                box.height() / ratio,
            )
            painter.fillRect(logical, fill if label.fill is None else label.fill)
            painter.setPen(NOTE_INK)
            painter.drawText(logical, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _paint_stack(
        self,
        painter: QPainter,
        source: QRect,
        shrinking: bool = False,
        preview: Preview | None = None,
        bare: bool = False,
    ) -> None:
        """Paint the shown part of the stack that ``source``, a rectangle of
        picture pixels, covers, in picture pixels; ``shrinking``, for the
        shrunk picture, each plane's :attr:`Plane.shrunk` where it has one;
        with ``preview``, as its frame shows it; ``bare``, as a bare canvas
        does whatever this one is."""
        stack = self._stack
        backdrop = stack.backdrop
        if backdrop is not None and self.shown(backdrop.group):
            if preview is not None and preview.backdrop is not None:
                frame = preview.frame
                painter.drawImage(
                    QRectF(source.left(), frame.top(), source.width(), frame.height()),
                    preview.backdrop,
                )
            elif isinstance(backdrop.fill, QColor):
                painter.fillRect(source, backdrop.fill)
            else:
                painter.fillRect(source, self._column)
        for plane in (*stack.planes, *self._overlay):
            if not self.shown(plane.group) or (
                plane.editor and (bare or self._bare or preview is not None)
            ):
                continue
            if preview is not None and plane.group in preview.scrolls:
                placed = self._wrapped(
                    plane, source, preview.frame, preview.scrolls[plane.group]
                )
            else:
                placed = self._placed(plane, source)
            if plane.subtract:
                # d - s, clamped at 0, is the inverse of the inverse plus s,
                # clamped at the top.
                painter.setCompositionMode(_Mode.RasterOp_NotDestination)
                painter.fillRect(source, Qt.GlobalColor.white)
                painter.setCompositionMode(_Mode.CompositionMode_Plus)
            image = plane.shrunk if shrinking and plane.shrunk else plane.image
            for at, part in placed:
                painter.drawImage(at, image, part)
            if plane.subtract:
                painter.setCompositionMode(_Mode.RasterOp_NotDestination)
                painter.fillRect(source, Qt.GlobalColor.white)
                painter.setCompositionMode(_Mode.CompositionMode_SourceOver)

    def _placed(self, plane: Plane, source: QRect) -> list[tuple[QPoint, QRect]]:
        """Where ``plane`` is in ``source``: each picture pixel to draw at,
        and the part of the plane's image there."""
        image = plane.image
        if not plane.strip:
            corner = QPoint(*plane.at)
            part = source & QRect(corner, image.size())
            return (
                [] if part.isEmpty() else [(part.topLeft(), part.translated(-corner))]
            )
        width = image.width()
        top = self._stack.picture.image.height() - image.height()
        placed = []
        for across in range(source.left() // width, source.right() // width + 1):
            corner = QPoint(across * width, top)
            tile = QRect(corner, image.size()) & source
            if not tile.isEmpty():
                placed.append((tile.topLeft(), tile.translated(-corner)))
        return placed

    def _wrapped(
        self, plane: Plane, source: QRect, frame: QRect, scroll: tuple[int, int]
    ) -> list[tuple[QPoint, QRect]]:
        """Where ``plane`` is in ``source`` scrolled by ``scroll``: its
        image's pixel ``scroll`` at ``frame``'s top-left, repeated on both
        axes."""
        width, height = plane.image.width(), plane.image.height()
        left = source.left() - (source.left() - frame.left() + scroll[0]) % width
        top = source.top() - (source.top() - frame.top() + scroll[1]) % height
        placed = []
        for x in range(left, source.right() + 1, width):
            for y in range(top, source.bottom() + 1, height):
                corner = QPoint(x, y)
                tile = QRect(corner, plane.image.size()) & source
                placed.append((tile.topLeft(), tile.translated(-corner)))
        return placed

    def _shrunk_by(self, per: int) -> QImage:
        """The stack painted whole on the base, then every ``per`` by ``per``
        block of it averaged into one pixel (:func:`block_average`). A part
        block past the picture's edge averages in the base."""
        hidden = (frozenset(self._hidden), self._bare)
        if self._shrunk is None or self._shrunk[:2] != (per, hidden):
            size = self.image.size()
            whole = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
            whole.fill(self._base)
            painter = QPainter(whole)
            self._paint_stack(painter, QRect(QPoint(), size), shrinking=True)
            painter.end()
            self._shrunk = (per, hidden, block_average(whole, per, self._base))
        return self._shrunk[2]

    def _draw_grid(
        self, painter: QPainter, scale: Magnification, source: QRect
    ) -> None:
        """Rule ``source``, picture pixels, a physical pixel a line. A line a
        coarser lattice draws is left to it: two translucent lines on one
        pixel would be darker than either. Line by line, over the exposed
        rectangle: a lattice dense enough for that to cost is not drawn."""
        lattices = self.grid_drawn()
        top, height = scale.span(source.top(), source.height())
        left, width = scale.span(source.left(), source.width())
        for at, (step, color) in enumerate(lattices):
            coarser = [other for other, _ in lattices[at + 1 :]]
            first = -(-source.left() // step) * step
            for x in range(first, source.left() + source.width(), step):
                if not any(x % other == 0 for other in coarser):
                    painter.fillRect(scale.start(x), top, 1, height, color)
            first = -(-source.top() // step) * step
            for y in range(first, source.top() + source.height(), step):
                if not any(y % other == 0 for other in coarser):
                    painter.fillRect(left, scale.start(y), width, 1, color)

    def _draw_marks(
        self,
        painter: QPainter,
        scale: Magnification,
        source: QRect,
        marks: Sequence[Mark],
    ) -> None:
        """Stroke ``marks`` in physical pixels, those parts of them that
        ``source``, the exposed picture pixels, holds. A top or a left edge
        is on the first physical row or column of its shape and a bottom or
        a right one on the last, so a line never lies on the pixels beside
        what it outlines."""
        left, top = source.left(), source.top()
        right, bottom = source.right(), source.bottom()
        # A wedge at its least may reach past its box where the picture is
        # shrunk: one that near is drawn.
        reach = WEDGE_LEAST * scale.per
        for mark in marks:
            if mark.cased:
                casing = QPen(LINE, 1 + 2 * CASING)
                casing.setCapStyle(Qt.PenCapStyle.SquareCap)
                painter.setPen(casing)
                self._draw_lines(painter, scale, source, mark)
            painter.setPen(
                dashed_pen(mark.color, scale) if mark.dashed else QPen(mark.color, 1)
            )
            self._draw_lines(painter, scale, source, mark)
            for wedge in mark.wedges:
                x, y, width, height = wedge.box
                if (
                    x - reach <= right
                    and x + width + reach > left
                    and y - reach <= bottom
                    and y + height + reach > top
                ):
                    self._fill(painter, scale, wedge, mark.color)

    def _draw_lines(
        self, painter: QPainter, scale: Magnification, source: QRect, mark: Mark
    ) -> None:
        """Stroke ``mark``'s edges and segments with the painter's pen,
        those parts of them that ``source`` holds."""
        left, top = source.left(), source.top()
        right, bottom = source.right(), source.bottom()
        for edge in mark.edges:
            # Edges are between picture pixels: the run is the pixels
            # from `along` to `along + length - 1`, on the row or column
            # inside the shape.
            if edge.side in ("top", "bottom"):
                row = edge.y if edge.side == "top" else edge.y - 1
                if (
                    top <= row <= bottom
                    and edge.x <= right
                    and edge.x + edge.length > left
                ):
                    self._stroke(painter, scale, edge, row)
            else:
                column = edge.x if edge.side == "left" else edge.x - 1
                if (
                    left <= column <= right
                    and edge.y <= bottom
                    and edge.y + edge.length > top
                ):
                    self._stroke(painter, scale, edge, column)
        for segment in mark.segments:
            start = self._end(scale, segment.start)
            end = self._end(scale, segment.end)
            # Culled by the box it spans, a pixel around for the pen and its
            # casing.
            pad = 1 + CASING
            if (
                min(start.x(), end.x()) <= scale.last(right) + pad
                and max(start.x(), end.x()) >= scale.start(left) - pad
                and min(start.y(), end.y()) <= scale.last(bottom) + pad
                and max(start.y(), end.y()) >= scale.start(top) - pad
            ):
                painter.drawLine(QLineF(start, end))

    def _end(self, scale: Magnification, end: End) -> QPointF:
        """Where a segment's ``end`` is, in physical pixels from the
        picture's corner: a picture pixel through the ratio, or the middle
        of a label's box as :meth:`label_rect` places it."""
        if isinstance(end, Label):
            box = self.label_rect(end)
            left, top = self._physical_origin()
            return QPointF(
                box.x() - left + box.width() / 2, box.y() - top + box.height() / 2
            )
        x, y = end
        return QPointF(x * scale.across / scale.per, y * scale.across / scale.per)

    def _stroke(
        self, painter: QPainter, scale: Magnification, edge: Edge, line: int
    ) -> None:
        """Stroke ``edge`` on picture row or column ``line``."""
        across = edge.side in ("top", "bottom")
        along = edge.x if across else edge.y
        first, final = scale.start(along), scale.last(along + edge.length - 1)
        at = scale.start(line) if edge.side in ("top", "left") else scale.last(line)
        if across:
            painter.drawLine(first, at, final, at)
        else:
            painter.drawLine(at, first, at, final)

    def _fill(
        self, painter: QPainter, scale: Magnification, wedge: Wedge, color: QColor
    ) -> None:
        """Fill ``wedge`` a physical row at a time, so its slope is a clean
        stair at every size."""
        x, y, width, height = wedge.box
        left, wide = scale.span(x, width)
        top, tall = scale.span(y, height)
        legs = wedge_legs(min(wide, tall), self.device_ratio)
        for row in range(legs):
            length = legs - row
            painter.fillRect(
                left + wide - length if wedge.right else left,
                top + tall - 1 - row if wedge.bottom else top + row,
                length,
                1,
                color,
            )


class CanvasView(PictureArea):
    """A scroll area around a :class:`Canvas`, which it pads so that a corner
    of the picture can be scrolled to the middle of the view. Every zoom is
    anchored: on the pointer for the wheel, else on the middle of the view;
    a drag with the middle button, or with the left one while Space is held,
    pans;
    anything else that resizes the canvas or the view holds the picture pixel
    at the view's top-left corner. So the person stays looking at what they
    were looking at.

    A zoom can be pinned (:meth:`pin_zoom`): the view goes to it about its
    middle and stays there, every other way to zoom changing nothing, until
    it is let go. And the middle can be held (:meth:`hold_middle`): the
    picture pixel in the middle of the view stays inside a rectangle through
    every scroll, pan, zoom and resize, each scroll bar's value clamped to
    the values that keep it there."""

    wheel_follows_setting = True

    #: The zoom step, after it changed.
    zoom_changed = Signal(float)
    #: The part of the picture in the view may have changed.
    viewed = Signal()

    def __init__(self, kept: int, parent: QWidget | None = None) -> None:
        """However far it is scrolled, ``kept`` picture pixels stay in view
        on each axis, or half the view where those are wider than that."""
        super().__init__(parent)
        self._kept = kept
        self.canvas = Canvas()
        self.setWidget(self.canvas)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        # The margins follow the viewport's size: a bar that came and went
        # would resize it, and they would follow that.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        viewport = self.viewport()
        viewport.setAutoFillBackground(True)
        palette = viewport.palette()
        palette.setColor(viewport.backgroundRole(), SURROUND)
        viewport.setPalette(palette)
        #: The middle drag, and the left one while Space is held; the canvas
        #: is passive while the hand is up.
        self.panner = Panner(self, self.canvas)
        self.panner.handed.connect(self._set_passive)
        #: The picture pixel at the view's top-left corner, as of the last
        #: scroll made with the canvas and the view at the sizes they were
        #: fitted for: what a refit puts back.
        self._corner = (0.0, 0.0)
        #: What the margins were fitted for.
        self._fitted = self._state()
        #: The pixel a zoom holds and the viewport point it holds it under.
        self._held: tuple[tuple[float, float], QPointF] | None = None
        #: The zoom pinned (:meth:`pin_zoom`), and the rectangle of picture
        #: pixels the middle is held inside (:meth:`hold_middle`).
        self._pinned: float | None = None
        self._hold: QRectF | None = None
        #: The bars are being clamped to the hold: their moves meanwhile are
        #: the clamp's, which notes the view once it is done.
        self._holding = False
        for bar in (self.horizontalScrollBar(), self.verticalScrollBar()):
            bar.valueChanged.connect(self._scrolled)
            bar.rangeChanged.connect(self._scrolled)
        self.canvas.rescaled.connect(self._rescaled)
        self.canvas.picture_changed.connect(self._picture_changed)

    # -- the margins -----------------------------------------------------------

    def _state(self) -> tuple:
        """Everything the margins and the canvas's size follow."""
        image = self.canvas.image
        return (
            self.canvas.magnification,
            None if image is None else image.size(),
            self.canvas.margins,
            self.viewport().size(),
        )

    def _margin(self, extent: int) -> int:
        """The padding on an axis ``extent`` logical pixels long."""
        return padding(extent, self._kept * self.canvas.magnification.logical)

    def _refit(self, pixel: tuple[float, float], at: QPointF) -> None:
        """Pad the canvas for the view as it is now, and scroll so ``pixel``
        is under viewport point ``at`` again."""
        viewport = self.viewport()
        self.canvas.set_margins(
            self._margin(viewport.width()), self._margin(viewport.height())
        )
        self._settle()
        self._fitted = self._state()
        self.put(pixel, at)
        # A put that left the bars where they were moved no bar to clamp.
        if self._keep_middle():
            self._note_corner()
        self.viewed.emit()

    def _scrolled(self) -> None:
        if self._holding:
            return
        self._keep_middle()
        self._note_corner()
        self.viewed.emit()

    def _note_corner(self) -> None:
        """Note the picture pixel at the view's top-left corner, while the
        canvas and the view are at the sizes they were fitted for."""
        if self._state() == self._fitted:
            self._corner = (
                (0.0, 0.0)
                if self.canvas.image is None
                else self.pixel_under(QPointF(0, 0))
            )

    def _keep_middle(self) -> bool:
        """Clamp each scroll bar to the values that keep the picture pixel
        in the middle of the view inside the hold, and say whether one
        moved. Worked on the bars' values, never from a rounded pixel, so a
        view at the hold's edge stays still."""
        hold = self._hold
        if hold is None or self.canvas.image is None:
            return False
        scale = self.canvas.magnification.logical
        origin = self.canvas.origin
        middle = self._middle()
        moved = False
        self._holding = True
        try:
            for bar, least, most, corner, at in (
                (
                    self.horizontalScrollBar(),
                    hold.left(),
                    hold.right(),
                    origin.x(),
                    middle.x(),
                ),
                (
                    self.verticalScrollBar(),
                    hold.top(),
                    hold.bottom(),
                    origin.y(),
                    middle.y(),
                ),
            ):
                # put's value for each end: the pixel under `at` is
                # (value + at - corner) / scale.
                value = max(
                    ceil(corner + least * scale - at),
                    min(floor(corner + most * scale - at), bar.value()),
                )
                if value != bar.value():
                    bar.setValue(value)
                    moved = True
        finally:
            self._holding = False
        return moved

    def _rescaled(self) -> None:
        held, self._held = self._held, None
        if held is None:
            self._refit(self._corner, QPointF(0, 0))
        else:
            self._refit(*held)

    def _picture_changed(self) -> None:
        if self._state() != self._fitted:
            self._refit(self._corner, QPointF(0, 0))

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        # The viewport's: a QAbstractScrollArea is told of its viewport's.
        super().resizeEvent(event)
        self._refit(self._corner, QPointF(0, 0))

    def _settle(self) -> None:
        """Lay the scroll area out now: a canvas that changed size moves the
        scroll bars' ranges."""
        QApplication.sendEvent(self, QEvent(QEvent.Type.LayoutRequest))

    # -- where the view is -----------------------------------------------------

    def _middle(self) -> QPointF:
        viewport = self.viewport()
        return QPointF(viewport.width() / 2, viewport.height() / 2)

    def pixel_under(self, at: QPointF) -> tuple[float, float]:
        """The picture pixel under viewport point ``at``, as a fraction: an
        anchor rounded to whole pixels creeps a little every step."""
        scale = self.canvas.magnification.logical
        origin = QPointF(self.canvas.pos()) + self.canvas.origin
        return (at.x() - origin.x()) / scale, (at.y() - origin.y()) / scale

    def put(self, pixel: tuple[float, float], at: QPointF) -> None:
        """Scroll so picture ``pixel`` lies under viewport point ``at``, as
        near as the scroll bars allow."""
        scale = self.canvas.magnification.logical
        origin = self.canvas.origin
        self.horizontalScrollBar().setValue(
            round(origin.x() + pixel[0] * scale - at.x())
        )
        self.verticalScrollBar().setValue(round(origin.y() + pixel[1] * scale - at.y()))

    def show_pixel(self, pixel: QPoint) -> None:
        """Scroll so picture ``pixel`` is at the view's top-left corner."""
        self._settle()
        self.put((pixel.x(), pixel.y()), QPointF(0, 0))

    def centre_on(self, pixel: tuple[float, float]) -> None:
        """Scroll so picture ``pixel`` is in the middle of the view, as near
        as the scroll bars allow."""
        self.put(pixel, self._middle())

    @property
    def centre(self) -> tuple[float, float]:
        """The picture pixel in the middle of the view."""
        return self.pixel_under(self._middle())

    def look_at(self, zoom: float, pixel: tuple[float, float]) -> None:
        """Zoom to the step nearest ``zoom`` with picture ``pixel`` in the
        middle of the view, as near as the scroll bars allow; at the pinned
        zoom while one is."""
        zoom = nearest_zoom(zoom) if self._pinned is None else self._pinned
        if zoom == self.canvas.zoom:
            self._settle()
            self.centre_on(pixel)
            return
        self._held = (pixel, self._middle())
        self.canvas.set_zoom(zoom)
        self.zoom_changed.emit(zoom)

    def zoom_showing(self, width: int, height: int) -> float:
        """The largest step at which ``width`` by ``height`` picture pixels
        fit the view; the smallest where none does."""
        viewport = self.viewport()
        return max(
            (
                zoom
                for zoom in ZOOM_STEPS
                if width * zoom <= viewport.width()
                and height * zoom <= viewport.height()
            ),
            default=MIN_ZOOM,
        )

    def visible_pixels(self) -> QRectF:
        """The viewport in picture pixels, fractions included; it reaches
        into the padding where the view does."""
        scale = self.canvas.magnification.logical
        size = self.viewport().size()
        left, top = self.pixel_under(QPointF(0, 0))
        return QRectF(left, top, size.width() / scale, size.height() / scale)

    # -- the zoom --------------------------------------------------------------

    @property
    def pinned_zoom(self) -> float | None:
        return self._pinned

    def pin_zoom(self, zoom: float | None) -> None:
        """Go to the step nearest ``zoom`` about the middle of the view and
        stay there: until it is let go, :meth:`set_zoom` and every way to
        zoom through it change nothing, and :meth:`look_at` keeps it.
        ``None`` lets go, leaving the zoom as it is."""
        self._pinned = None
        if zoom is not None:
            self.set_zoom(zoom)
            self._pinned = nearest_zoom(zoom)

    @property
    def held_middle(self) -> QRectF | None:
        return None if self._hold is None else QRectF(self._hold)

    def hold_middle(self, rect: QRectF | None) -> None:
        """Keep the picture pixel in the middle of the view inside ``rect``,
        picture pixels, through every scroll from now on, starting now;
        ``None`` lets it go where it will."""
        self._hold = None if rect is None else QRectF(rect)
        if self._keep_middle():
            self._note_corner()
            self.viewed.emit()

    def set_zoom(self, zoom: float, anchor: QPointF | None = None) -> None:
        """Zoom to the step nearest ``zoom``, holding the picture pixel under
        viewport point ``anchor`` where it is; without one, the pixel in the
        middle. Nothing while a zoom is pinned."""
        if self._pinned is not None:
            return
        zoom = nearest_zoom(zoom)
        if zoom == self.canvas.zoom:
            return
        at = self._middle() if anchor is None else anchor
        self._held = (self.pixel_under(at), at)
        self.canvas.set_zoom(zoom)
        self.zoom_changed.emit(zoom)

    def _step(self, steps: int, anchor: QPointF | None = None) -> None:
        """Zoom ``steps`` steps in, or out when negative, stopping at the
        ends."""
        at = ZOOM_STEPS.index(self.canvas.zoom) + steps
        self.set_zoom(ZOOM_STEPS[max(0, min(len(ZOOM_STEPS) - 1, at))], anchor)

    def zoom_in(self) -> None:
        self._step(1)

    def zoom_out(self) -> None:
        self._step(-1)

    def actual_size(self) -> None:
        self.set_zoom(1)

    def _set_passive(self, passive: bool) -> None:
        self.canvas.passive = passive

    def _wheel_zoom(self, steps: int, at: QPointF) -> None:
        self._step(steps, at)
