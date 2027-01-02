"""Where the level canvas paints each badge (:mod:`shiny_egg.badges`), how
big, and its content as a vector outline.

A badge is sized on screen, not in the picture: its side is
``growth`` logical pixels for each logical pixel a picture pixel covers, held
between a ``floor`` and a ``cap`` (:data:`SIZES`), so it stays readable zoomed
out and does not swamp the art zoomed in. Every coordinate is a physical pixel
from the picture's corner, as the canvas draws, so the paint and the hit are
one piece of arithmetic. ``docs/editor/canvas.md`` "Badges" is the design.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QFontMetricsF, QPainterPath, QPainterPathStroker

from shiny_egg.badges import Badge, Corner, Part, Shape, Symbol
from shiny_egg.marks import Box
from shiny_egg.ui.device_pixels import Magnification
from shiny_egg.ui.icon_font import icon_path
from shiny_egg.ui.icons import Icon


@dataclass(frozen=True)
class Size:
    """A shape's side in logical pixels: ``growth`` for each logical pixel a
    picture pixel covers, held between ``floor`` and ``cap``."""

    growth: float
    floor: float
    cap: float

    def at(self, logical: float) -> float:
        """The side where a picture pixel covers ``logical`` logical
        pixels."""
        return max(self.floor, min(self.cap, self.growth * logical))


#: A pill grows from a readable floor at 1x to its cap at 3x; a marker is a
#: cell at 1x and 2x, larger than its cell zoomed out, and capped zoomed in.
SIZES = {
    Shape.PILL: Size(growth=6, floor=11, cap=16),
    Shape.MARKER: Size(growth=16, floor=16, cap=32),
}

#: An emblem's side in picture pixels, half a cell: it is part of the level
#: and scales with it, as the sprite it sits on does.
EMBLEM_SIDE = 8

#: A pill's text, in the share of its height its pixel size is; a symbol's
#: side, in the share of the height it fills; the room either side of the
#: content, in the share of the height.
TEXT_SHARE = 0.72
SYMBOL_SHARE = 0.86
PILL_PADDING = 0.22
#: A marker's symbol fills this share of its side, leaving room for its
#: halo; an emblem's, of its disc, leaving the disc's rim clear.
MARKER_SHARE = 0.84
EMBLEM_SHARE = 0.8

#: Each symbol's mark in the icon font, and whether it is drawn mirrored.
SYMBOL_ICONS: dict[Symbol, tuple[Icon, bool]] = {
    Symbol.FAULT: (Icon.FAULT, False),
    Symbol.FLAG: (Icon.FLAG, False),
    Symbol.ARRIVAL: (Icon.ARRIVAL, False),
    Symbol.UP: (Icon.UP, False),
    Symbol.DOWN: (Icon.DOWN, False),
    Symbol.LEFT: (Icon.LEFT, False),
    Symbol.RIGHT: (Icon.RIGHT, False),
    Symbol.UP_LEFT: (Icon.UP_LEFT, False),
    Symbol.UP_RIGHT: (Icon.UP_RIGHT, False),
    Symbol.DOWN_LEFT: (Icon.DOWN_LEFT, False),
    Symbol.DOWN_RIGHT: (Icon.DOWN_RIGHT, False),
    Symbol.CLOCKWISE: (Icon.CLOCKWISE, False),
    Symbol.ANTICLOCKWISE: (Icon.CLOCKWISE, True),
}


@dataclass(frozen=True)
class Laid:
    """A badge as it is painted: its rectangle, and its content's outline
    with its top-left at ``at`` inside that rectangle."""

    badge: Badge
    rect: QRectF
    content: QPainterPath
    at: QPointF


def shown(shape: Shape, scale: Magnification) -> bool:
    """Whether a badge of ``shape`` is drawn at ``scale``: a pill is left out
    where the canvas shrinks the level, a marker or an emblem never."""
    return shape is not Shape.PILL or scale.per == 1


def side(shape: Shape, scale: Magnification) -> int:
    """A badge of ``shape``'s height at ``scale``, in whole physical
    pixels."""
    return round(SIZES[shape].at(scale.logical) * scale.ratio)


def laid_out(
    badges: tuple[Badge, ...], scale: Magnification, family: str
) -> tuple[Laid, ...]:
    """``badges`` placed at ``scale``, their text in ``family``, in the order
    given, those drawn there alone. A pill clears an emblem placed before it
    in its box and a pill placed before it on the same box (:func:`_clear`),
    so none covers another."""
    laid: list[Laid] = []
    placed: dict[Box, list[QRectF]] = {}
    emblems: list[tuple[Box, QRectF]] = []
    for badge in badges:
        if not shown(badge.shape, scale):
            continue
        if badge.shape is Shape.EMBLEM:
            rect = _emblem(badge.corner, badge.box, scale)
            emblems.append((badge.box, rect))
            height = round(rect.height())
            content, wide = _content(badge.face.content, height, family, EMBLEM_SHARE)
            laid.append(Laid(badge, rect, content, QPointF((height - wide) / 2, 0)))
            continue
        height = side(badge.shape, scale)
        x, y, width, tall = badge.box
        left, top = scale.start(x), scale.start(y)
        right, bottom = scale.last(x + width - 1) + 1, scale.last(y + tall - 1) + 1
        if badge.shape is Shape.MARKER:
            content, wide = _content(badge.face.content, height, family, MARKER_SHARE)
            rect = QRectF(
                (left + right - height) / 2, (top + bottom - height) / 2, height, height
            )
        else:
            content, wide = _content(badge.face.content, height, family, SYMBOL_SHARE)
            outer = max(height, round(wide + 2 * PILL_PADDING * height))
            rect = QRectF(
                left if badge.corner is Corner.BOTTOM_LEFT else right - outer,
                top if badge.corner is Corner.TOP_RIGHT else bottom - height,
                outer,
                height,
            )
            worn = [each for box, each in emblems if _inside(box, badge.box)]
            rect = _clear(rect, placed.setdefault(badge.box, []), worn)
        laid.append(Laid(badge, rect, content, QPointF((rect.width() - wide) / 2, 0)))
    return tuple(laid)


def _emblem(corner: Corner, box: Box, scale: Magnification) -> QRectF:
    """The :data:`EMBLEM_SIDE` square of picture pixels inside ``corner`` of
    ``box``, in physical pixels at ``scale``, on the same whole pixels as the
    picture under it."""
    x, y, width, tall = box
    if corner in (Corner.TOP_RIGHT, Corner.BOTTOM_RIGHT):
        x += width - EMBLEM_SIDE
    if corner in (Corner.BOTTOM_LEFT, Corner.BOTTOM_RIGHT):
        y += tall - EMBLEM_SIDE
    left, top = scale.start(x), scale.start(y)
    right = scale.last(x + EMBLEM_SIDE - 1) + 1
    bottom = scale.last(y + EMBLEM_SIDE - 1) + 1
    return QRectF(left, top, right - left, bottom - top)


def _inside(inner: Box, outer: Box) -> bool:
    """Whether ``inner`` lies wholly within ``outer``: a record's cell, an
    emblem's box, within its outline, a pill's."""
    x, y, width, tall = inner
    left, top, wide, high = outer
    return (
        left <= x and top <= y and x + width <= left + wide and y + tall <= top + high
    )


def _clear(rect: QRectF, others: list[QRectF], emblems: list[QRectF]) -> QRectF:
    """``rect`` clear of ``emblems`` and ``others``, a physical pixel from
    the one it would meet: moved down past an emblem it meets, which holds
    the top of its cell, the short way off it, then lifted until it meets
    none of either. Noted among ``others``."""
    met = [emblem for emblem in emblems if emblem.intersects(rect)]
    if met:
        rect.moveTop(max(emblem.bottom() for emblem in met) + 1)
    walls = others + emblems
    met = [other for other in walls if other.intersects(rect)]
    while met:
        rect.moveBottom(min(other.top() for other in met) - 1)
        met = [other for other in walls if other.intersects(rect)]
    others.append(rect)
    return rect


@lru_cache(maxsize=512)
def _content(
    content: tuple[Part, ...], height: int, family: str, share: float
) -> tuple[QPainterPath, float]:
    """``content`` as one outline ``height`` physical pixels tall with its
    top-left at the origin, its text in ``family`` bold and centered on the
    capitals, each symbol ``share`` of the height; and how wide it is.
    Shared: never changed."""
    font = QFont(family)
    font.setBold(True)
    font.setPixelSize(max(1, round(height * TEXT_SHARE)))
    metrics = QFontMetricsF(font)
    baseline = (height + metrics.capHeight()) / 2
    mark = height * share
    path = QPainterPath()
    x = 0.0
    for part in content:
        if isinstance(part, str):
            path.addText(QPointF(x, baseline), font, part)
            x += metrics.horizontalAdvance(part)
            continue
        painted = SYMBOL_PATHS.get(part)
        if painted is not None:
            outline = painted(mark)
        else:
            icon, mirrored = SYMBOL_ICONS[part]
            outline = icon_path(icon, mark, mirrored)
        path.addPath(outline.translated(x, (height - mark) / 2))
        x += mark
    return path, x


#: The side, in physical pixels, from which :func:`emits_path` draws two
#: waves either side rather than one: below it two blur into one.
TWO_WAVES = 14.0
#: Each wave count's radii, its dot's radius, its stroke and each wave's
#: span in degrees, the lengths in shares of the side.
_WAVES = {
    1: ((0.36,), 0.16, 0.15, 90.0),
    2: ((0.27, 0.43), 0.12, 0.1, 80.0),
}


def emits_path(side: float) -> QPainterPath:
    """:attr:`Symbol.EMITS` filling a ``side`` square at the origin: a dot,
    and waves going out either side of it, two from :data:`TWO_WAVES`, else
    one. Strokes are made outlines, so it fills as a font's mark does."""
    reaches, dot, stroke, span = _WAVES[2 if side >= TWO_WAVES else 1]
    middle = QPointF(side / 2, side / 2)
    path = QPainterPath()
    path.addEllipse(middle, side * dot, side * dot)
    waves = QPainterPath()
    for reach in reaches:
        radius = side * reach
        box = QRectF(middle.x() - radius, middle.y() - radius, 2 * radius, 2 * radius)
        # Qt's angles are degrees counterclockwise from three o'clock.
        for start in (-span / 2, 180 - span / 2):
            waves.arcMoveTo(box, start)
            waves.arcTo(box, start, span)
    stroker = QPainterPathStroker()
    stroker.setWidth(side * stroke)
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    path.addPath(stroker.createStroke(waves))
    return path.simplified()


#: Each symbol the canvas paints rather than takes from the icon font, as
#: the outline filling a square of the side it is handed.
SYMBOL_PATHS: dict[Symbol, Callable[[float], QPainterPath]] = {
    Symbol.EMITS: emits_path,
}
