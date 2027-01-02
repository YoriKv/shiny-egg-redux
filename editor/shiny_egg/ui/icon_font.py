"""Marks from the bundled icon fonts, fitted and stamped in a palette color.

Two faces, one per enum (:data:`AnyIcon`): Material Symbols for
:class:`Icon`, drawn at :data:`_WEIGHT` on its variable ``wght`` axis, and
PromptFont for :class:`PadIcon`. Each is registered from bytes, so it loads
from inside a frozen bundle, and lazily: registration needs a live
``QApplication``.

A mark is fitted by its **rasterized ink**, not by font metrics: an icon
font's line box is sized for text, and ``tightBoundingRect`` misreports a
variable face off its default weight. :func:`icon_mask` is the mark as ink on
transparency; :func:`stamped` puts a color through its alpha, so one mask
serves every shade. The app's own icon (:func:`app_pixmap`) is read here too.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRect, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPalette,
    QPixmap,
    QTransform,
)

from shiny_egg import resources
from shiny_egg.ui.icons import Icon, PadIcon

#: Any mark the editor draws: two enums, as they are two faces with two build
#: steps.
AnyIcon = Icon | PadIcon

_FONT_FILE = ("fonts", "material-symbols-subset.ttf")
_PAD_FONT_FILE = ("fonts", "promptfont-subset.otf")
_FONT_FILES: dict[type, tuple[str, str]] = {Icon: _FONT_FILE, PadIcon: _PAD_FONT_FILE}

# The ``wght`` axis runs 100-700, upstream default 400: lighter reads as less
# furniture beside the artwork, and a small mark does not fill in.
_WEIGHT = 300.0

# A canvas badge's mark (:func:`icon_path`) is solid and heavier: it is small,
# over busy art, and read by its silhouette.
_SOLID_WEIGHT = 600.0

# The share of its box a mark fills. Ink to the boundary puts an antialiased
# edge on the last pixel, which reads as a mark cut off.
_FILL = 0.86

# Render-and-measure passes a fit may take: two normally land it, and the cap
# ends the loop on a rasterizer that never settles.
_FIT_PASSES = 5

# The alpha an off switch's mark keeps of its on ink: dimmer, without reading
# as disabled.
_OFF_ALPHA = 0.4

# The box :func:`icon_aspect` measures in: large enough that rounding onto the
# pixel grid is noise in the ratio.
_ASPECT_SAMPLE = 400

# Module state rather than a cache, so a load before the QApplication exists
# is retried rather than remembered.
_families: dict[type, str] = {}


def app_pixmap() -> QPixmap:
    """The app's icon, loaded from bytes rather than a path so it loads from
    a frozen build."""
    pixmap = QPixmap()
    pixmap.loadFromData(resources.read_bytes("icons", "app.png"))
    return pixmap


def icon_font_family(of: type = Icon) -> str:
    """The family ``of``'s marks are registered under."""
    if of not in _families:
        font_id = QFontDatabase.addApplicationFontFromData(
            QByteArray(resources.read_bytes(*_FONT_FILES[of]))
        )
        families = QFontDatabase.applicationFontFamilies(font_id)
        if not families:
            raise RuntimeError(f"the bundled {of.__name__} font did not load")
        _families[of] = families[0]
    return _families[of]


def icon_mask(icon: AnyIcon, box: QSize) -> QPixmap:
    """``icon`` as white ink on transparency, fitted and centered in ``box``
    device pixels. Empty when the face does not map the codepoint."""
    mask = QPixmap(box)
    mask.fill(Qt.GlobalColor.transparent)
    drawn = _fitted_ink(
        icon_font_family(type(icon)),
        icon.value,
        round(box.width() * _FILL),
        round(box.height() * _FILL),
    )
    if drawn is None:
        return mask
    painter = QPainter(mask)
    painter.drawImage(
        (box.width() - drawn.width()) // 2,
        (box.height() - drawn.height()) // 2,
        drawn,
    )
    painter.end()
    return mask


def stamped(mask: QPixmap, color: QColor) -> QPixmap:
    """A copy of ``mask`` with ``color`` put through its alpha."""
    pixmap = mask.copy()
    painter = QPainter(pixmap)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pixmap.rect(), color)
    painter.end()
    return pixmap


def icon_aspect(icon: AnyIcon) -> float:
    """``icon``'s ink width over its height: a mark beside text takes a box of
    its own shape, as a shoulder's pill is nearly three times as wide as the
    d-pad's square."""
    ink = _fitted_ink(
        icon_font_family(type(icon)), icon.value, _ASPECT_SAMPLE, _ASPECT_SAMPLE
    )
    if ink is None:
        raise ValueError(f"{icon} is not in its bundled font")
    return ink.width() / ink.height()


def palette_icon(
    icon: AnyIcon,
    palette: QPalette,
    box: QSize,
    ratio: float,
    *,
    checkable: bool = False,
    role: QPalette.ColorRole = QPalette.ColorRole.ButtonText,
) -> QIcon:
    """``icon`` as a face: ``palette``'s active and disabled ``role`` ink,
    ``box`` logical pixels at ``ratio``. The disabled shade is baked here
    because Qt's own fade barely touches a flat silhouette. A ``checkable``
    face's off state wears the active ink at :data:`_OFF_ALPHA`, so a switch
    that is off reads as off and not as disabled."""
    mask = icon_mask(
        icon, QSize(round(box.width() * ratio), round(box.height() * ratio))
    )
    ink = palette.color(QPalette.ColorGroup.Active, role)
    disabled = palette.color(QPalette.ColorGroup.Disabled, role)
    faces = [(ink, QIcon.Mode.Normal), (disabled, QIcon.Mode.Disabled)]
    built = QIcon()
    if not checkable:
        for color, mode in faces:
            built.addPixmap(_at_ratio(stamped(mask, color), ratio), mode)
        return built
    off = QColor(ink)
    off.setAlphaF(ink.alphaF() * _OFF_ALPHA)
    for color, mode, state in (
        *((color, mode, QIcon.State.On) for color, mode in faces),
        (off, QIcon.Mode.Normal, QIcon.State.Off),
        (disabled, QIcon.Mode.Disabled, QIcon.State.Off),
    ):
        built.addPixmap(_at_ratio(stamped(mask, color), ratio), mode, state)
    return built


def swatch_icon(
    fill: QColor,
    palette: QPalette,
    box: QSize,
    ratio: float,
    mark: tuple[Icon, QColor] | None = None,
) -> QIcon:
    """A color button's face, ``box`` logical pixels at ``ratio``: a square
    of ``fill`` framed a physical pixel or so in ``palette``'s button ink, so
    any color shows on either theme, with ``mark``'s icon stamped over it in
    its color."""
    size = QSize(round(box.width() * ratio), round(box.height() * ratio))
    pixmap = QPixmap(size)
    pixmap.fill(Qt.GlobalColor.transparent)
    side = round(min(size.width(), size.height()) * _FILL)
    square = QRect((size.width() - side) // 2, (size.height() - side) // 2, side, side)
    edge = max(1, round(ratio))
    inside = square.adjusted(edge, edge, -edge, -edge)
    painter = QPainter(pixmap)
    painter.fillRect(
        square, palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText)
    )
    painter.fillRect(inside, fill)
    if mark is not None:
        icon, color = mark
        painter.drawPixmap(
            inside.topLeft(), stamped(icon_mask(icon, inside.size()), color)
        )
    painter.end()
    built = QIcon()
    built.addPixmap(_at_ratio(pixmap, ratio))
    return built


@lru_cache(maxsize=256)
def icon_path(icon: Icon, side: float, mirrored: bool) -> QPainterPath:
    """``icon`` solid, as an outline fitted and centered in a ``side`` square
    at the origin, mirrored across where ``mirrored``: a canvas badge's mark,
    painted antialiased at any size. Fitted by the outline's own bounds,
    which are exact where a raster's are not. Empty when the face does not
    map the codepoint. Shared: never changed."""
    font = _icon_font(icon_font_family(), round(side * 2) or 1)
    font.setVariableAxis(QFont.Tag("wght"), _SOLID_WEIGHT)
    font.setVariableAxis(QFont.Tag("FILL"), 1.0)
    path = QPainterPath()
    path.addText(QPointF(), font, icon.value)
    bounds = path.boundingRect()
    if bounds.isEmpty():
        return path
    scale = side / max(bounds.width(), bounds.height())
    fitted = QTransform()
    fitted.translate(side / 2, side / 2)
    fitted.scale(-scale if mirrored else scale, scale)
    fitted.translate(-bounds.center().x(), -bounds.center().y())
    return fitted.map(path)


def _at_ratio(pixmap: QPixmap, ratio: float) -> QPixmap:
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


@lru_cache(maxsize=256)
def _fitted_ink(family: str, text: str, width: int, height: int) -> QImage | None:
    """``text`` rasterized as large as fits ``width`` x ``height``, cropped to
    its ink; ``None`` when it puts none down.

    Each pass renders, measures and rescales by the shortfall, since ink size
    is only nearly linear in pixel size. Cached safely: the ink carries
    neither color nor device ratio.
    """
    size = max(1, height)
    best: QImage | None = None
    for _ in range(_FIT_PASSES):
        drawn = _render(family, text, size)
        if drawn is None:
            return None
        scale = min(width / drawn.width(), height / drawn.height())
        if drawn.width() <= width and drawn.height() <= height:
            best = drawn
            grown = max(1, int(size * scale))
            if grown <= size:  # the fixed point
                break
            size = grown
        else:
            # At least a pixel smaller, so a rounding back cannot loop.
            size = max(1, min(int(size * scale), size - 1))
    return best if best is not None else drawn


def _render(family: str, text: str, size: int) -> QImage | None:
    """``text`` at ``size`` pixels, cropped to the pixels it inked. The scratch
    is twice the size square with the baseline at 1.5 sizes, room for any
    mark drawn to its em box."""
    scratch = QImage(size * 2, size * 2, QImage.Format.Format_ARGB32_Premultiplied)
    scratch.fill(Qt.GlobalColor.transparent)
    painter = QPainter(scratch)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setPen(QColor(Qt.GlobalColor.white))
    painter.setFont(_icon_font(family, size))
    painter.drawText(QPointF(size * 0.5, size * 1.5), text)
    painter.end()
    bounds = _ink_bounds(scratch)
    return None if bounds is None else scratch.copy(bounds)


def _ink_bounds(image: QImage) -> QRect | None:
    """The tightest rectangle around every inked pixel, read a row of alpha at
    a time: ``pixelColor`` per pixel is a visible hitch on a theme switch."""
    alpha = image.convertToFormat(QImage.Format.Format_Alpha8)
    top, bottom, left, right = None, None, alpha.width(), -1
    for y in range(alpha.height()):
        row = bytes(alpha.constScanLine(y))[: alpha.width()]
        if not any(row):
            continue
        top = y if top is None else top
        bottom = y
        left = min(left, next(x for x, a in enumerate(row) if a))
        right = max(
            right, len(row) - 1 - next(x for x, a in enumerate(reversed(row)) if a)
        )
    if top is None:
        return None
    return QRect(left, top, right - left + 1, bottom - top + 1)


def _icon_font(family: str, pixel_size: int) -> QFont:
    """The face at ``pixel_size`` and :data:`_WEIGHT`, with no font merging: a
    codepoint the subset lacks has to draw nothing, not a system font's
    mark."""
    font = QFont(family)
    font.setPixelSize(pixel_size)
    font.setVariableAxis(QFont.Tag("wght"), _WEIGHT)
    font.setStyleStrategy(QFont.StyleStrategy.NoFontMerging)
    return font
