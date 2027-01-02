"""The dialog Import Image's two share, :class:`PictureImportDialog`: the picture,
its size and place, the Edge colors, Dither and Detail controls, the test
and its verdict, Cancel and Import. The level's
(:mod:`shiny_egg.ui.image_import_dialog`) and the Tilemap Editor's
(:mod:`shiny_egg.ui.tilemap_import_dialog`) are its subclasses.

One size is in effect at a time, :meth:`PictureImportDialog.picture_size`: the width
and height fields show it, the layer shows the picture at it, and the test
and so the import use it.

``docs/editor/image-import.md`` "The dialog" is the design.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from pathlib import Path

from PySide6.QtCore import QRect, QSignalBlocker, QSize, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.image_import import LayerSpec, Picture, Result, Row, Settings, aligned
from shiny_egg.image_import_converter import Converter
from shiny_egg.ui.image_import_parts import (
    DEBOUNCE_MS,
    DITHER_CHOICES,
    DITHER_TIP,
    EDGE_CHOICES,
    EDGE_TIP,
    FIT_TIP,
    HEIGHT_TIP,
    KEEP_TIP,
    NO_PICTURE,
    SOURCE_TIP,
    TESTING,
    TITLE,
    UNTESTED,
    WIDTH_TIP,
    DetailRow,
    PictureBox,
    UnreadPicture,
    choice_box,
    choose_picture,
    detail_tip,
    image_of,
    largest,
    picture_of,
    read_picture,
    remember_folder,
    shrunk_note,
    status_label,
    verdict_html,
)
from shiny_egg.ui.image_import_preview import AlignGrid, LayerView
from shiny_egg.ui.messages import failure_text, note, warn
from shiny_egg.ui.reader import Reader

#: The size choices both dialogs have; each has others of its own.
ORIGINAL = "Original"
CUSTOM = "Custom"


class PictureImportDialog(QDialog):
    """Import Image titled ``heading``, its size choices ``sizes``, onto a
    layer of ``cell``-pixel tiles.

    A subclass makes its own settings, lays out every widget, calls
    :meth:`_limit_fields`, then :meth:`_start`. It supplies :attr:`spec`, the
    tooltips and :attr:`refusals`, and:

    - :meth:`_opening_choice` and :meth:`_fitted`, its size choices
    - :meth:`_show_empty` and :meth:`_show_placed`, the layer before a test
      draws it
    - :meth:`_ask`, the test
    - :meth:`import_picture`"""

    left_tip: str
    top_tip: str
    size_tip: str
    #: What testing may be refused with, as a message.
    refusals: tuple[type[Exception], ...]
    #: The layer the picture is placed on.
    spec: LayerSpec

    def __init__(
        self, parent: QWidget | None, heading: str, sizes: Sequence[str], cell: int
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE} - {heading}")
        self._reader = Reader(self)
        self._converter = Converter()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE_MS)
        self._timer.timeout.connect(self._test)
        #: The picture read, and the plan of the last test that landed, its
        #: type the subclass's.
        self.picture: Picture | None = None
        self.tested = None
        self._source_image = QImage()
        self._said: list[tuple[str, bool | None]] = []

        self.source = QLineEdit()
        self.source.setReadOnly(True)
        self.source.setPlaceholderText("none")
        self.read_note = note()
        self.read_note.setVisible(False)

        self.align = AlignGrid()
        self.left = self._spin(self.left_tip)
        self.top = self._spin(self.top_tip)
        self.size_choice = QComboBox()
        self.size_choice.addItems(sizes)
        self.size_choice.setToolTip(self.size_tip)
        self.width_spin = self._spin(WIDTH_TIP)
        self.height_spin = self._spin(HEIGHT_TIP)
        self.keep = self._check("Keep aspect", KEEP_TIP)
        self.keep.setChecked(True)
        self.custom = QWidget()
        custom = QHBoxLayout(self.custom)
        custom.setContentsMargins(0, 0, 0, 0)
        custom.addWidget(self.width_spin)
        custom.addWidget(QLabel("x"))
        custom.addWidget(self.height_spin)
        custom.addWidget(self.keep)
        custom.addStretch(1)
        self.edge = choice_box(EDGE_CHOICES, EDGE_TIP)
        self.edge.setEnabled(False)
        self.dither = choice_box(DITHER_CHOICES, DITHER_TIP)
        self._detail_row = DetailRow(detail_tip(cell))
        self.detail = self._detail_row.slider
        self.detail_value = self._detail_row.value
        self.fit = self._check("Reduce detail until it fits", FIT_TIP)
        self.fit.setChecked(True)
        self.form = QFormLayout()

        self.source_box = PictureBox(SOURCE_TIP)
        #: The whole layer, and its canvas.
        self.layer_view = LayerView()
        self.canvas = self.layer_view.canvas
        #: The verdict, a line each, those failed in the error's ink.
        self.verdict = status_label()
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.import_button: QPushButton = self.buttons.addButton(
            "&Import", QDialogButtonBox.ButtonRole.ActionRole
        )

    # -- what a subclass supplies ------------------------------------------------

    def _opening_choice(self, fits: bool) -> str:
        """The size choice a picture opens at, ``fits`` where the layer holds
        it at its own size."""
        raise NotImplementedError

    def _fitted(self, chosen: str) -> tuple[int, int]:
        """The picture's size as the size choice ``chosen`` of the subclass's
        own says."""
        raise NotImplementedError

    def _show_empty(self) -> None:
        """Show the layer with no picture."""
        raise NotImplementedError

    def _show_placed(self, size: tuple[int, int]) -> None:
        """Show the layer with the picture placed by Qt at ``size``."""
        raise NotImplementedError

    def _ask(self) -> None:
        """Ask the reader to test the settings as they are."""
        raise NotImplementedError

    def import_picture(self) -> None:
        """Import the plan tested and close."""
        raise NotImplementedError

    # -- the widgets -------------------------------------------------------------

    @staticmethod
    def _spin(tip: str) -> QSpinBox:
        box = QSpinBox()
        box.setToolTip(tip)
        return box

    @staticmethod
    def _check(text: str, tip: str) -> QCheckBox:
        box = QCheckBox(text)
        box.setToolTip(tip)
        return box

    def _source_row(self, text: str, *buttons: QPushButton) -> QHBoxLayout:
        """The picture's name after ``text``, and the buttons that take one."""
        row = QHBoxLayout()
        row.addWidget(QLabel(text))
        row.addWidget(self.source, 1)
        for button in buttons:
            row.addWidget(button)
        return row

    def _add_place_rows(self) -> None:
        """The form's rows of the picture's place and size."""
        self.form.addRow("Align", self.align)
        self.form.addRow("Left (tiles)", self.left)
        self.form.addRow("Top (tiles)", self.top)
        self.form.addRow("Size", self.size_choice)
        self.form.addRow("Size (pixels)", self.custom)

    def _add_drawing_rows(self) -> None:
        """The form's rows of how the picture is drawn."""
        self.form.addRow("Edge colors", self.edge)
        self.form.addRow("Dither", self.dither)
        self.form.addRow("Detail", self._detail_row)
        self.form.addRow("", self.fit)

    def _pictures(self) -> QHBoxLayout:
        """The picture beside the layer."""
        source = QVBoxLayout()
        # As tall as the layer view's heading, whose zoom box sets it, so
        # the two pictures start level.
        heading = QLabel("Picture")
        heading.setFixedHeight(self.layer_view.zoom.sizeHint().height())
        source.addWidget(heading)
        source.addWidget(self.source_box, 1)
        row = QHBoxLayout()
        row.addLayout(source, 1)
        row.addWidget(self.layer_view, 1)
        return row

    def _start(self) -> None:
        """Follow the shared settings and the buttons, and show the layer
        with no picture."""
        for box in (self.left, self.top):
            box.valueChanged.connect(self._place_typed)
        self.align.aligned.connect(self._changed)
        self.width_spin.valueChanged.connect(self._width_typed)
        self.height_spin.valueChanged.connect(self._height_typed)
        self.keep.toggled.connect(self._keep_toggled)
        self.size_choice.currentIndexChanged.connect(self._size_changed)
        self.edge.currentIndexChanged.connect(self._changed)
        self.dither.currentIndexChanged.connect(self._changed)
        self.detail.valueChanged.connect(self._changed)
        self.fit.toggled.connect(self._changed)
        self.import_button.clicked.connect(self.import_picture)
        self.buttons.rejected.connect(self.reject)
        self._show_size()
        self._settle()
        self._say([(NO_PICTURE, None)])
        self.import_button.setEnabled(False)

    # -- the picture -------------------------------------------------------------

    def _choose(self) -> None:
        chosen = self.choose_file()
        if chosen is not None:
            remember_folder(chosen)
            self.set_picture(chosen)

    def choose_file(self) -> Path | None:
        """The picture file, ``None`` if canceled; a method so tests
        replace it."""
        return choose_picture(self)

    def set_picture(self, path: Path) -> None:
        """Read the picture at ``path`` and test it; one Qt cannot read is
        said by name, and the picture before is kept."""
        try:
            image, shrunk = read_picture(path)
        except UnreadPicture as error:
            self._warn(f"{path.name} cannot be read as a picture.", str(error))
            return
        self._take(image, shrunk, str(path))

    def _take(self, image: QImage, shrunk: QSize | None, source: str) -> None:
        """``image``, shrunk from ``shrunk`` where it was, is the picture,
        sized as :meth:`_opening_choice` says, and tested."""
        self.picture = picture_of(image)
        self.source.setText(source)
        self.read_note.setText(shrunk_note(shrunk))
        self.read_note.setVisible(shrunk is not None)
        self._source_image = image_of(self.picture)
        self.source_box.show_image(self._source_image)
        fits = not self._past((self.picture.width, self.picture.height))
        with QSignalBlocker(self.size_choice):
            self.size_choice.setCurrentText(self._opening_choice(fits))
        self._set_size(self.picture_size())
        self._show_size()
        self.test_now()

    # -- the size ----------------------------------------------------------------

    def picture_size(self) -> tuple[int, int]:
        """The size in effect, as the size choice says: the picture is
        scaled to it. A side may run past the layer, which cuts it."""
        chosen = self.size_choice.currentText()
        if chosen == ORIGINAL:
            return self.picture.width, self.picture.height
        if chosen == CUSTOM:
            return self.width_spin.value(), self.height_spin.value()
        return self._fitted(chosen)

    def _past(self, size: tuple[int, int]) -> bool:
        """A side of ``size`` runs past the layer."""
        return size[0] > self.spec.width or size[1] > self.spec.height

    def _largest(self) -> tuple[int, int]:
        """The largest size the layer holds, the picture's aspect kept."""
        return largest(self.picture, self.spec.width, self.spec.height)

    def _set_size(self, size: tuple[int, int]) -> None:
        """Show ``size`` in the fields. A field takes up to the layer's side,
        or the size in effect where that runs past it."""
        for box, value, side in (
            (self.width_spin, size[0], self.spec.width),
            (self.height_spin, size[1], self.spec.height),
        ):
            with QSignalBlocker(box):
                box.setRange(1, max(side, value))
                box.setValue(value)

    def _limit_fields(self) -> None:
        """Hold the place and a custom size to the layer, and show the size
        in effect on it."""
        spec = self.spec
        with QSignalBlocker(self.left), QSignalBlocker(self.top):
            self.left.setRange(0, spec.cells_wide - 1)
            self.top.setRange(0, spec.cells_high - 1)
        picture = self.picture
        size = self.width_spin.value(), self.height_spin.value()
        if picture is not None and self.size_choice.currentText() != CUSTOM:
            size = self.picture_size()
        elif self._past(size):
            size = (
                self._largest()
                if picture is not None and self.keep.isChecked()
                else (min(size[0], spec.width), min(size[1], spec.height))
            )
        self._set_size(size)

    def _size_changed(self) -> None:
        """The size choice changed: the fields take the size in effect, which
        Custom starts from."""
        if self.picture is not None:
            self._set_size(self.picture_size())
        self._show_size()
        self._changed()

    def _show_size(self) -> None:
        self.form.setRowVisible(self.custom, self.size_choice.currentText() == CUSTOM)

    def _width_typed(self, width: int) -> None:
        picture = self.picture
        if self.keep.isChecked() and picture is not None:
            self._keep_aspect(
                (width, max(1, round(width * picture.height / picture.width)))
            )
        self._changed()

    def _height_typed(self, height: int) -> None:
        picture = self.picture
        if self.keep.isChecked() and picture is not None:
            self._keep_aspect(
                (max(1, round(height * picture.width / picture.height)), height)
            )
        self._changed()

    def _keep_toggled(self, on: bool) -> None:
        """Keep aspect checked again: the height follows the width."""
        if on:
            self._width_typed(self.width_spin.value())
        else:
            self._changed()

    def _keep_aspect(self, size: tuple[int, int]) -> None:
        """Set the size fields to ``size``, the picture's aspect, or where
        a side of it passes the layer, both to the largest size that fits."""
        self._set_size(self._largest() if self._past(size) else size)

    # -- the place ---------------------------------------------------------------

    def _place_typed(self) -> None:
        """Left or Top typed: the place is the person's, no alignment's."""
        self.align.set_alignment(None)
        self._changed()

    def _settle(self) -> None:
        """Left and Top set from the alignment checked, and the layer shown
        with the picture placed by Qt where the settings put it, until the
        test draws it."""
        if self.picture is None:
            self._show_empty()
            return
        size = self.picture_size()
        alignment = self.align.alignment
        if alignment is not None:
            left, top = aligned(alignment, self.spec, *size)
            with QSignalBlocker(self.left), QSignalBlocker(self.top):
                self.left.setValue(left)
                self.top.setValue(top)
        self._show_placed(size)

    def _ring(self, size: tuple[int, int]) -> QRect:
        """The picture's place at ``size``, in the layer's pixels."""
        spec = self.spec
        return QRect(
            self.left.value() * spec.cell, self.top.value() * spec.cell, *size
        ).intersected(QRect(0, 0, spec.width, spec.height))

    # -- testing -----------------------------------------------------------------

    @property
    def testing(self) -> bool:
        """A test is waiting to start or has not landed yet."""
        return self._timer.isActive() or self._reader.reading

    def _changed(self) -> None:
        """A setting changed: the answer on its way is dropped, and the test
        starts again once the settings have stood still. The layer shows
        the picture where the settings now put it immediately."""
        self._settle()
        if self.picture is None:
            return
        self._stop()
        self._say([(TESTING, None)])
        self._timer.start()

    def _stop(self) -> None:
        """Drop the test on its way and what the last one found."""
        self._reader.forget()
        self._converter.stop()
        self.tested = None
        self.import_button.setEnabled(False)

    def test_now(self) -> None:
        """Test the settings as they are, now."""
        self._settle()
        self._timer.stop()
        self._test()

    def _test(self) -> None:
        self._stop()
        self._say([(TESTING, None)])
        self._ask()

    def engine(
        self,
        picture: Picture,
        spec: LayerSpec,
        rows: Sequence[Row],
        settings: Settings,
        reserved: Collection[int],
    ) -> tuple[Result, Picture]:
        """The engine's run, in the converter's interpreter; asked on the
        reader's thread. A method so tests replace it."""
        return self._converter.run(picture, spec, rows, settings, reserved)

    def _untested(self, error: Exception) -> None:
        self._say([(UNTESTED.format(reason=failure_text(error, self.refusals)), False)])

    def _say(self, lines: Sequence[tuple[str, bool | None]]) -> None:
        """Show ``lines`` as the verdict, each failed one in the error's
        ink."""
        self._said = list(lines)
        self.verdict.setText(verdict_html(lines, self.palette()))

    def verdict_lines(self) -> list[str]:
        """The verdict as shown, a line each."""
        return [text for text, _ in self._said]

    # -- closing -----------------------------------------------------------------

    def _warn(self, message: str, detail: str) -> None:
        """Say a refusal; a method so a test can hear it."""
        warn(self, message, detail)

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        self._timer.stop()
        # The converter first, so the reader's job in flight ends at its next
        # request, and the wait for it is short.
        self._converter.close()
        self._reader.wait_and_close()
        super().done(result)
