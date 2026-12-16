"""Project > Memory Map: the project's last build, one bar per bank.

A report and nothing else: it paints :mod:`shiny_egg.memory_map` and no
gesture here changes anything. Each bank's bar is to scale, a 32 KB bank half
as wide as a 64 KB one, and filled flat in the ``other`` tone with the level
data, graphics and free runs laid over it (:class:`~shiny_egg.ui.scale_bar.
ScaleBar`). Hovering names what is under the cursor and a click keeps it
named, both off the offset the point stands for.

A build with MSU-1 data has its data file drawn under the banks as a bar
of its own (:class:`DataFileBar`), across the window's width: the file has
no capacity, so its bar is its size, its parts colored by kind.

The map is read off the UI thread through a :class:`~shiny_egg.ui.reader.
Reader`: the symbol files and the check that the build is current
(:func:`shiny_egg.build.needs_build`) take long enough to be felt. The newest
reading asked for is the one shown.

The kinds' hues are literals, chosen to read on the light theme and the dark
one; everything else is derived from the palette when it is painted.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.memory_map import (
    FREE,
    GRAPHICS,
    LEVEL_DATA,
    OTHER,
    TEXT,
    Bank,
    DataFile,
    MemoryMap,
    Reading,
    Segment,
    read,
)
from shiny_egg.project import Project
from shiny_egg.ui.messages import close_box, failure_text
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.scale_bar import ScaleBar, ground
from shiny_egg.ui.theme import follow_theme
from shiny_egg.wording import DATA_FILE
from yi_tools.rom_map import WIDE_BANK
from yi_tools.symbols import format_address

TITLE = "Memory Map"

HINT = (
    "Every bank of the project's last build, drawn to scale. Hover over a "
    "bank to see what is there, and click to keep it shown."
)
READING = "Reading the last build..."
NO_BUILD = (
    "This project has not been built yet: build it (File > Build) to see its map."
)
STALE = (
    "The project has changed since this build: build it (File > Build) to "
    "bring the map up to date."
)
UNREAD = "The map could not be read: {reason}"
UNPICKED = "Hover over a bank to see what is there."

#: How tall the foot under the banks starts out: the legend and a readout of
#: a few wrapped lines. Kept rather than fitted to the readout, so the banks
#: do not move as the cursor crosses them.
FOOT_HEIGHT = 96

#: The hue of each kind of run; ``other`` is the bar's ground.
KIND_COLORS = {
    LEVEL_DATA: QColor(0x3D, 0x7F, 0xC8),
    GRAPHICS: QColor(0x8E, 0x5B, 0xC4),
    FREE: QColor(0x46, 0x9E, 0x5E),
    TEXT: QColor(0xC8, 0x8A, 0x3D),
}

#: The hues of the data file's kinds, given in the order the file first
#: holds each: the stamp's, then each part kind's.
DATA_HUES = (
    QColor(0x7A, 0x86, 0x96),
    QColor(0x8E, 0x5B, 0xC4),
    QColor(0xC8, 0x5A, 0x7A),
    QColor(0x3D, 0xA0, 0xA8),
)

KIND_NAMES = {
    LEVEL_DATA: "level data",
    GRAPHICS: "graphics",
    FREE: "free",
    TEXT: "text",
    OTHER: "other",
}


def kind_color(kind: str, palette: QPalette) -> QColor:
    return KIND_COLORS[kind] if kind in KIND_COLORS else ground(palette)


def describe(laid_out: MemoryMap, offset: int) -> str:
    """The byte at an image offset: the label it is under and that label's
    address, then the run it is in."""
    bank = laid_out.bank_at(offset)
    parts = []
    named = laid_out.named(offset)
    if named is not None:
        parts.append(f"{named.name}  {format_address(named.address)}")
    run = bank.segment_at(offset)
    parts.append(KIND_NAMES[OTHER] if run is None else _run_text(run))
    return "   ·   ".join(parts)


def _run_text(run: Segment) -> str:
    if run.kind == FREE:
        return f"{KIND_NAMES[FREE]} · {run.size:,} bytes"
    if run.kind == GRAPHICS:
        return f"{KIND_NAMES[GRAPHICS]} · compressed, starting at {run.name}"
    return f"{KIND_NAMES[run.kind]} · {run.detail}"


def summary(laid_out: MemoryMap) -> str:
    """The cartridge in one line, and its data file's size."""
    found = [
        f"{laid_out.size // 0x100000} MB cartridge",
        f"{laid_out.free:,} bytes free",
        f"{laid_out.level_data:,} bytes of level data",
        f"{laid_out.graphics:,} bytes of graphics",
    ]
    if laid_out.data_file is not None:
        found.append(f"{laid_out.data_file.size:,}-byte {DATA_FILE}")
    return "   ·   ".join(found)


def data_colors(data: DataFile) -> dict[str, QColor]:
    """Each kind of ``data``'s parts and its hue, in the order the file
    first holds it."""
    return {
        kind: DATA_HUES[index % len(DATA_HUES)] for index, kind in enumerate(data.kinds)
    }


def describe_data(data: DataFile, offset: int) -> str:
    """The byte at ``offset`` in the data file: the part it is in, its kind
    and its bytes."""
    part = data.segment_at(offset)
    return "   ·   ".join(
        (f"{DATA_FILE}  {offset:,}", f"{part.kind} · {part.name}, {part.size:,} bytes")
    )


def data_heading(data: DataFile) -> str:
    """The data file's size, and each kind's bytes."""
    kinds = ", ".join(f"{kind} {size:,}" for kind, size in data.kinds.items())
    return f"<b>{DATA_FILE}</b>   {data.size:,} bytes: {kinds}"


class BankBar(ScaleBar):
    """One bank, to its own scale, with a run outlined when picked."""

    def __init__(
        self, laid_out: MemoryMap, bank: Bank, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.laid_out = laid_out
        self.bank = bank
        self._selected: Segment | None = None

    def select(self, run: Segment | None) -> None:
        """Outline ``run`` if it is this bank's, and nothing otherwise."""
        wanted = run if run in self.bank.segments else None
        if wanted is not self._selected:
            self._selected = wanted
            self.update()

    def _extent(self) -> int:
        return self.bank.size

    def _spans(self) -> list[tuple[Segment, int, int]]:
        start = self.bank.offset
        return [
            (one, one.offset - start, one.end - start) for one in self.bank.segments
        ]

    def _describe(self, at: int) -> str:
        return describe(self.laid_out, self.bank.offset + at)

    def _paint_run(
        self, painter: QPainter, run: Segment, box: QRect, palette: QPalette
    ) -> None:
        painter.fillRect(box, kind_color(run.kind, palette))

    def _paint_over(self, painter: QPainter, palette: QPalette) -> None:
        for one, box in self._boxes(self.rect()):
            if one is self._selected:
                painter.setPen(palette.color(QPalette.ColorRole.WindowText))
                painter.drawRect(box.adjusted(0, 0, -1, -1))


class DataFileBar(ScaleBar):
    """The MSU-1 data file, to its own size, each part in its kind's hue."""

    def __init__(self, data: DataFile, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.data = data
        self._colors = data_colors(data)

    def _extent(self) -> int:
        return self.data.size

    def _spans(self) -> list[tuple[Segment, int, int]]:
        return [(one, one.offset, one.end) for one in self.data.segments]

    def _describe(self, at: int) -> str:
        return describe_data(self.data, at)

    def _paint_run(
        self, painter: QPainter, run: Segment, box: QRect, palette: QPalette
    ) -> None:
        painter.fillRect(box, self._colors[run.kind])


class MemoryMapDialog(QDialog):
    """The open project's last build, bank by bank. Kept by the window and
    re-read by :meth:`show_project`; closing it ends its thread."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        self.setModal(False)
        self._reader = Reader(self)
        self._map: MemoryMap | None = None
        self._bars: list[BankBar] = []
        self._data_bar: DataFileBar | None = None
        self._pinned: int | None = None

        layout = QVBoxLayout(self)
        hint = QLabel(HINT)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self._status = QLabel()
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        self._summary = QLabel()
        self._summary.setWordWrap(True)
        layout.addWidget(self._summary)

        self._banks = QWidget()
        self._bank_layout = QVBoxLayout(self._banks)
        self._bank_layout.setContentsMargins(0, 0, 0, 0)
        self._bank_layout.setSpacing(8)
        scroll = QScrollArea()
        scroll.setWidget(self._banks)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        split = QSplitter(Qt.Orientation.Vertical, self)
        split.setChildrenCollapsible(False)
        split.addWidget(scroll)
        foot = QWidget(split)
        foot_layout = QVBoxLayout(foot)
        foot_layout.setContentsMargins(0, 6, 0, 0)
        foot_layout.addWidget(_legend())
        self._readout = QLabel()
        self._readout.setWordWrap(True)
        self._readout.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self._readout.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        held = QScrollArea(foot)
        held.setWidget(self._readout)
        held.setWidgetResizable(True)
        held.setFrameShape(QFrame.Shape.NoFrame)
        foot_layout.addWidget(held, 1)
        split.addWidget(foot)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        split.setSizes([560, FOOT_HEIGHT])
        layout.addWidget(split, 1)
        layout.addWidget(close_box(self))
        self.resize(880, 720)

    def show_project(self, project: Project) -> None:
        """Read ``project``'s last build and show it, replacing what was
        shown once the reading arrives."""
        self._status.setText(READING)
        self._status.setVisible(True)
        self._reader.ask(lambda: read(project), self.show_reading, self._failed)

    @property
    def reading(self) -> bool:
        """A reading asked for has not been answered yet."""
        return self._reader.reading

    def _failed(self, error: Exception) -> None:
        self.show_reading(Reading(None, stale=True))
        self._status.setText(UNREAD.format(reason=failure_text(error, OSError)))

    def show_reading(self, reading: Reading) -> None:
        """Draw ``reading``, replacing whatever was shown."""
        self._map = reading.map
        self._pinned = None
        while self._bank_layout.count():
            taken = self._bank_layout.takeAt(0)
            if (widget := taken.widget()) is not None:
                widget.deleteLater()
        self._bars = []
        self._data_bar = None
        if reading.map is None:
            self._status.setText(NO_BUILD)
            self._summary.clear()
        else:
            self._status.setText(STALE if reading.stale else "")
            self._summary.setText(summary(reading.map))
            for bank in reading.map.banks:
                self._bank_layout.addWidget(self._bank_row(reading.map, bank))
            if reading.map.data_file is not None:
                self._bank_layout.addWidget(self._data_row(reading.map.data_file))
        self._status.setVisible(bool(self._status.text()))
        self._summary.setVisible(reading.map is not None)
        self._bank_layout.addStretch(1)
        self._show(None)

    def _bank_row(self, laid_out: MemoryMap, bank: Bank) -> QWidget:
        """One bank: its name and free bytes over its bar."""
        row = QWidget()
        stacked = QVBoxLayout(row)
        stacked.setContentsMargins(0, 0, 0, 0)
        stacked.setSpacing(3)
        header = QHBoxLayout()
        header.addWidget(QLabel(f"<b>Bank {bank.label}</b>   {bank.free:,} bytes free"))
        header.addStretch(1)
        span = QLabel(
            f"{format_address(bank.address(bank.offset))}"
            f"–{format_address(bank.address(bank.offset + bank.size - 1))}"
        )
        span.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        header.addWidget(span)
        stacked.addLayout(header)
        bar = BankBar(laid_out, bank, row)
        bar.hovered.connect(
            lambda at, start=bank.offset: self._show(None if at is None else start + at)
        )
        bar.clicked.connect(lambda at, start=bank.offset: self._pin(start + at))
        self._bars.append(bar)
        # To scale: the bar takes its bank's share of the widest bank's width.
        scaled = QHBoxLayout()
        scaled.addWidget(bar, bank.size)
        scaled.addStretch(WIDE_BANK - bank.size)
        stacked.addLayout(scaled)
        return row

    def _data_row(self, data: DataFile) -> QWidget:
        """The data file: its size and kinds, a legend and its bar."""
        row = QWidget()
        stacked = QVBoxLayout(row)
        stacked.setContentsMargins(0, 8, 0, 0)
        stacked.setSpacing(3)
        stacked.addWidget(QLabel(data_heading(data)))
        legend = QHBoxLayout()
        for kind, color in data_colors(data).items():
            legend.addWidget(_Swatch(lambda _palette, color=color: color, row))
            legend.addWidget(QLabel(kind))
            legend.addSpacing(12)
        legend.addStretch(1)
        stacked.addLayout(legend)
        bar = DataFileBar(data, row)
        bar.hovered.connect(
            lambda at: self._readout.setText(
                self._said(None) if at is None else describe_data(data, at)
            )
        )
        self._data_bar = bar
        stacked.addWidget(bar)
        return row

    def _said(self, offset: int | None) -> str:
        """What the readout says of ``offset``, or of the pinned one."""
        if offset is None:
            offset = self._pinned
        return UNPICKED if offset is None else describe(self._map, offset)

    def _pin(self, offset: int) -> None:
        self._pinned = offset
        run = self._map.bank_at(offset).segment_at(offset)
        for bar in self._bars:
            bar.select(run)
        self._show(offset)

    def _show(self, offset: int | None) -> None:
        """Name ``offset``, or the pinned one when the cursor has left."""
        self._readout.setText(self._said(offset))

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        self._reader.close()
        super().done(result)


class _Swatch(QWidget):
    """A block of one kind's color, for a legend."""

    SIDE = 12

    def __init__(
        self, color: Callable[[QPalette], QColor], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._color = color
        self.setFixedSize(self.SIDE, self.SIDE)
        # The color is derived, so nothing Qt could notice goes stale.
        follow_theme(self, self.update)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        QPainter(self).fillRect(self.rect(), self._color(self.palette()))


def _legend() -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    for kind in (LEVEL_DATA, GRAPHICS, FREE, TEXT, OTHER):
        layout.addWidget(
            _Swatch(lambda palette, kind=kind: kind_color(kind, palette), row)
        )
        layout.addWidget(QLabel(KIND_NAMES[kind]))
        layout.addSpacing(12)
    layout.addStretch(1)
    return row
