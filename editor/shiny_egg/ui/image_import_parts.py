"""What Import Image's two dialogs share: the level's
(:mod:`shiny_egg.ui.image_import_dialog`) and the Tilemap Editor's
(:mod:`shiny_egg.ui.tilemap_import_dialog`).

The picture read to RGBA, a side past :data:`READ_LIMIT` shrunk as it is
read (:func:`read_picture`, :func:`within_limit`), its box
(:class:`PictureBox`), the file dialog with its folder remembered
(:func:`choose_picture`); the Dither and Edge colors choices, the Detail
slider and the wording they share; the verdict, a line a limit
(:func:`limit_line`), drawn in a status column (:func:`status_label`,
:func:`verdict_html`).

``docs/editor/image-import.md`` "The dialog" is the design.
"""

from __future__ import annotations

from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.image_import import Dither, EdgeColors, LayerSpec, Picture
from shiny_egg.image_import_detail import LOSSLESS
from shiny_egg.image_import_level import Limit
from shiny_egg.ui.settings import load_folder_setting, save_folder_setting
from shiny_egg.ui.theme import error_color
from shiny_egg.ui.tile_sheet import transparent_brush

TITLE = "Import Image"
#: The windows' button.
IMPORT_IMAGE = "Import &Image..."
#: The file dialog's filter and where it remembers its folder.
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.bmp *.gif);;All files (*)"
IMPORT_KEY = "image-import/folder"
#: A picture past this many pixels on a side is shrunk as it is read: the
#: longest side of a layer (Layer 2 is 512 by 1024), so the engine scales
#: no more pixels than it must.
READ_LIMIT = 1024
#: How long after a setting last changed the test starts again.
DEBOUNCE_MS = 300
#: The verdict's words.
NO_PICTURE = "Choose a picture to import."
TESTING = "Preview loading..."
UNTESTED = "The import could not be tested: {reason}"
#: The marks before a limit's line.
PASSED = "\N{CHECK MARK}"
FAILED = "\N{BALLOT X}"
#: The smallest box a picture is drawn in.
PICTURE_BOX = QSize(256, 224)
SOURCE_TIP = "The picture as read."
WIDTH_TIP = "The picture's width on the layer, in pixels."
HEIGHT_TIP = "The picture's height on the layer, in pixels."
KEEP_TIP = "Change the height with the width, and the width with the height."

DITHER_OFF = "Off"
DITHER_TEXTURED = "Textured"
DITHER_SMOOTH = "Smooth"
DITHER_TIP = (
    "Mix two colors in a fine, regular pattern where the picture's color "
    "falls between two the palette has. It makes more tiles differ, so more "
    "cells are needed."
)
DITHER_OFF_TIP = "Draw each pixel the nearest color of its tile's palette."
DITHER_TEXTURED_TIP = (
    "Move every pixel by a fixed pattern before taking the nearest color, so "
    "even flat areas get a crosshatch."
)
DITHER_SMOOTH_TIP = (
    "Mix only the two colors of the tile's palette a pixel lies between, so "
    "a color the palette holds stays flat."
)


class DitherChoice(NamedTuple):
    """A Dither choice: its text, the engine's :class:`Dither`, and its
    tooltip."""

    text: str
    dither: Dither
    tip: str


#: The Dither choices, in the combo's order.
DITHER_CHOICES = (
    DitherChoice(DITHER_OFF, Dither.OFF, DITHER_OFF_TIP),
    DitherChoice(DITHER_TEXTURED, Dither.ORDERED, DITHER_TEXTURED_TIP),
    DitherChoice(DITHER_SMOOTH, Dither.BLEND, DITHER_SMOOTH_TIP),
)
EDGE_OFF = "Off"
EDGE_GENTLE = "Gentle"
EDGE_STRONG = "Strong"
EDGE_TIP = (
    "After the palette is made, trade up to two colors of each palette for "
    "the colors its worst-drawn pixels need, so a tile where two areas meet "
    "can draw both. It takes longer. Only for a palette made from the picture."
)
EDGE_OFF_TIP = "Keep each palette as it is made."
EDGE_GENTLE_TIP = (
    "Trade colors where that lowers the error of the worst-drawn pixels, "
    "weighing every tile's."
)
EDGE_STRONG_TIP = (
    "Trade colors favoring the worst-drawn tiles more, at some cost to the rest."
)


class EdgeChoice(NamedTuple):
    """An Edge colors choice: its text, the engine's :class:`EdgeColors`,
    and its tooltip."""

    text: str
    edge_colors: EdgeColors
    tip: str


#: The Edge colors choices, in the combo's order.
EDGE_CHOICES = (
    EdgeChoice(EDGE_OFF, EdgeColors.OFF, EDGE_OFF_TIP),
    EdgeChoice(EDGE_GENTLE, EdgeColors.GENTLE, EDGE_GENTLE_TIP),
    EdgeChoice(EDGE_STRONG, EdgeColors.STRONG, EDGE_STRONG_TIP),
)


def detail_tip(side: int) -> str:
    """Detail's tooltip, for tiles ``side`` pixels square."""
    return (
        f"How alike two {side}-pixel squares of the picture must be to be drawn "
        "as one. At 100 only squares that are the same, flipped or not, share "
        "their cells; lower, squares that look alike are drawn by one of them, "
        "so the picture needs fewer cells and loses detail."
    )


DETAIL_TIP = detail_tip(16)
FIT_TIP = (
    "Where the picture needs more cells than the layer has, lower the "
    "detail only as far as it takes to fit. The Cells line says the "
    "detail used."
)


def choice_box(choices: Sequence[NamedTuple], tip: str) -> QComboBox:
    """A combo of ``choices``, each a choice tuple whose first field is its
    text, its second its data and its last its tooltip."""
    box = QComboBox()
    for at, choice in enumerate(choices):
        box.addItem(choice[0], choice[1])
        box.setItemData(at, choice[-1], Qt.ItemDataRole.ToolTipRole)
    box.setToolTip(tip)
    return box


class DetailRow(QWidget):
    """The Detail slider, 0 to :data:`~shiny_egg.image_import_detail.LOSSLESS`
    and at it to begin with, and its value beside it."""

    def __init__(self, tip: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, LOSSLESS)
        self.slider.setValue(LOSSLESS)
        self.slider.setToolTip(tip)
        self.value = QLabel(str(LOSSLESS))
        self.value.setToolTip(tip)
        self.value.setMinimumWidth(
            self.value.fontMetrics().horizontalAdvance(str(LOSSLESS))
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.slider, 1)
        row.addWidget(self.value)
        self.slider.valueChanged.connect(lambda value: self.value.setText(str(value)))


# -- the picture --------------------------------------------------------------------


def picture_of(image: QImage) -> Picture:
    """``image`` as the engine's RGBA picture."""
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = rgba.width(), rgba.height()
    line = rgba.bytesPerLine()
    data = bytes(rgba.constBits())
    if line != width * 4:
        data = b"".join(data[y * line : y * line + width * 4] for y in range(height))
    return Picture(width, height, data[: width * height * 4])


def image_of(picture: Picture) -> QImage:
    """The engine's ``picture`` as an image that owns its bytes."""
    return QImage(
        picture.rgba,
        picture.width,
        picture.height,
        picture.width * 4,
        QImage.Format.Format_RGBA8888,
    ).copy()


def largest(picture: Picture, spec: LayerSpec) -> tuple[int, int]:
    """The largest size ``spec``'s layer holds of ``picture`` with its
    aspect kept."""
    scale = min(spec.width / picture.width, spec.height / picture.height)
    return (
        min(spec.width, max(1, round(picture.width * scale))),
        min(spec.height, max(1, round(picture.height * scale))),
    )


def past_limit(size: QSize) -> bool:
    return size.width() > READ_LIMIT or size.height() > READ_LIMIT


def _shrunk_size(size: QSize) -> QSize:
    """``size`` shrunk to :data:`READ_LIMIT` on its longer side, the aspect
    kept."""
    return size.scaled(READ_LIMIT, READ_LIMIT, Qt.AspectRatioMode.KeepAspectRatio)


def within_limit(image: QImage) -> tuple[QImage, QSize | None]:
    """``image``, shrunk to :data:`READ_LIMIT` on its longer side where it
    passes it, the aspect kept; and its size before, where it was."""
    if not past_limit(image.size()):
        return image, None
    shrunk = image.size()
    return image.scaled(
        _shrunk_size(shrunk),
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    ), shrunk


class UnreadPicture(Exception):
    """A file Qt cannot read as a picture; the text is Qt's reason."""


def read_picture(path: Path) -> tuple[QImage, QSize | None]:
    """The picture at ``path``, turned as its orientation says, and its size
    before it was shrunk, where a side passed :data:`READ_LIMIT`: shrunk as
    Qt reads it, the aspect kept, or for a format whose size Qt cannot tell
    before reading it, read whole and shrunk after. :class:`UnreadPicture`
    for one Qt cannot read."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    # The size as stored: Qt scales before it turns a picture its
    # orientation says is rotated, and the limit is the same both ways.
    stored = reader.size()
    if stored.isValid() and past_limit(stored):
        reader.setScaledSize(_shrunk_size(stored))
    image = reader.read()
    if image.isNull():
        raise UnreadPicture(reader.errorString())
    if stored.isValid() and past_limit(stored):
        # Said as the picture is shown: turned where Qt turned it.
        if image.size() != _shrunk_size(stored):
            stored = stored.transposed()
        return image, stored
    return within_limit(image)


def choose_picture(parent: QWidget) -> Path | None:
    """A picture file from the file dialog, opened in the folder
    :func:`remember_folder` last kept; ``None`` if canceled."""
    chosen, _ = QFileDialog.getOpenFileName(
        parent,
        f"{APP_NAME} - {TITLE}",
        str(load_folder_setting(IMPORT_KEY)),
        PICTURE_FILTER,
    )
    return Path(chosen) if chosen else None


def remember_folder(chosen: Path) -> None:
    """The file dialog opens next where ``chosen`` is."""
    save_folder_setting(IMPORT_KEY, chosen)


def shrunk_note(shrunk: QSize | None) -> str:
    """What the note under the picture says of a picture shrunk from
    ``shrunk`` as it was read; ``""`` for one not shrunk."""
    if shrunk is None:
        return ""
    return f"Shrunk from {shrunk.width()} x {shrunk.height()} pixels as it was read."


class PictureBox(QWidget):
    """A picture scaled to fit, centered at the top, its pixels kept square
    and sharp, over a color or, given none, the checkerboard a transparent
    pixel shows."""

    def __init__(self, tip: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.image = QImage()
        self.ground: QColor | None = None
        self.setToolTip(tip)
        self.setMinimumSize(PICTURE_BOX)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_image(self, image: QImage, ground: QColor | None) -> None:
        self.image, self.ground = image, ground
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return PICTURE_BOX

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        if self.image.isNull():
            return
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(
            (self.width() - size.width()) // 2,
            0,
            size.width(),
            size.height(),
        )
        painter = QPainter(self)
        painter.fillRect(
            target, transparent_brush() if self.ground is None else self.ground
        )
        painter.drawImage(target, self.image)
        painter.end()


# -- the verdict --------------------------------------------------------------------


def limit_line(limit: Limit) -> tuple[str, bool]:
    """A limit's line: its mark, then its name and its text, or its text
    alone, capitalized, where it begins with the name."""
    mark = PASSED if limit.passed else FAILED
    text = limit.text
    if text.lower().startswith(limit.name.lower()):
        return f"{mark} {text[0].upper()}{text[1:]}", limit.passed
    return f"{mark} {limit.name}: {text}", limit.passed


def status_label() -> QLabel:
    """A column of the status under the pictures: rich text, wrapped,
    selectable, from its top, as wide as its layout makes it and keeping
    that width while hidden."""
    label = QLabel()
    policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    policy.setHeightForWidth(True)
    policy.setRetainSizeWhenHidden(True)
    label.setSizePolicy(policy)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    return label


def verdict_html(lines: Sequence[tuple[str, bool | None]], palette: QPalette) -> str:
    """``lines`` as the verdict's rich text, a line each, each failed one
    (``False``) in the error's ink."""
    ink = error_color(palette, QPalette.ColorRole.Window).name()
    return "<br>".join(
        f'<span style="color: {ink}">{escape(text)}</span>'
        if passed is False
        else escape(text)
        for text, passed in lines
    )
