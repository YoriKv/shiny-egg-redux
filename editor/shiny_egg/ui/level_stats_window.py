"""Level > Statistics: the current tab's level counted, and each stage it
is played in, level by level, with a report of what is wrong or worth knowing,
worst first and filtered by severity, each finding a link to its place.

A modeless window the main window keeps while the project is open, as the
Levels window is. It shows the main window's
:class:`~shiny_egg.ui.report_source.ReportSource`, which it watches while it
shows; the findings are shown as the Validation dock shows them
(:mod:`shiny_egg.ui.findings_view`). ``docs/editor/statistics.md`` is the
design.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QHideEvent, QKeyEvent, QKeySequence, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import header
from shiny_egg.findings import Finding, tally
from shiny_egg.level_report import StageReport
from shiny_egg.level_stats import (
    FLOWERS_NEEDED,
    RED_COINS_NEEDED,
    STAR_CAP,
    START_STARS,
    value_name,
)
from shiny_egg.level_stats_rows import (
    COUNTING,
    UNCOUNTED,
    coins_text,
    counts_text,
    grid_rows,
    header_lines,
    stats_rows,
)
from shiny_egg.ui.findings_view import (
    ISSUES,
    SeverityFilters,
    add_findings,
    clear,
    text_label,
)
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import close_box
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.report_source import ReportSource
from shiny_egg.ui.theme import follow_theme
from shiny_egg.workspace import Workspace

TITLE = "Statistics"
STAGE_HINT = (
    "Every level of the stage is counted. Stars are the most you can have at "
    "the goal, including the {start} you start with; the score counts up to "
    "{stars}. Double-click a level to open it, or click a finding to go to it."
)
STAGE_COLUMNS = ("Level", "Red coins", "Flowers", "Stars", "Coins", "Item Memory")
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
#: Where a stage row keeps its level.
LEVEL_ROLE = Qt.ItemDataRole.UserRole


class StatsTable(QTableWidget):
    """A read-only table whose Ctrl+C copies the selected cells as text, a
    tab between cells and a line per row. The first column, the labels, is
    left-aligned and takes the width the others leave; the others, numbers,
    are right-aligned and as wide as what they hold."""

    def __init__(self, columns: Sequence[str], parent: QWidget | None = None):
        super().__init__(0, len(columns), parent)
        self.setHorizontalHeaderLabels(list(columns))
        self.verticalHeader().setVisible(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        top = self.horizontalHeader()
        top.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        top.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def fill(self, rows: Sequence[Sequence[str]], levels: Sequence[int]):
        """Show ``rows``, each row's level, where it has one (``levels``
        lists the leading rows'), kept in its first cell for a double-click."""
        self.setRowCount(len(rows))
        for row, cells in enumerate(rows):
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                if column != 0:
                    cell.setTextAlignment(RIGHT)
                if column == 0 and row < len(levels):
                    cell.setData(LEVEL_ROLE, levels[row])
                self.setItem(row, column, cell)
        # Every row shows: the window scrolls, not the table.
        top = self.horizontalHeader()
        height = 2 * self.frameWidth() + (0 if top.isHidden() else top.height())
        height += sum(self.rowHeight(row) for row in range(self.rowCount()))
        self.setFixedHeight(height)

    def copied(self) -> str:
        """The selected cells as text, in the table's order."""
        picked = sorted(
            (index.row(), index.column()) for index in self.selectedIndexes()
        )
        rows: dict[int, list[str]] = {}
        for row, column in picked:
            rows.setdefault(row, []).append(self.item(row, column).text())
        return "\n".join("\t".join(cells) for cells in rows.values())

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.matches(QKeySequence.StandardKey.Copy):
            QApplication.clipboard().setText(self.copied())
            return
        super().keyPressEvent(event)


class LevelStatsWindow(ProjectWindow):
    """The statistics of ``pane``'s current level, as ``source`` reads them.
    Kept by the main window and given the workspace by :meth:`show_workspace`;
    ``source`` follows it."""

    TITLE = TITLE

    def __init__(
        self, pane: LevelPane, source: ReportSource, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._pane = pane
        self._source = source

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        top.addWidget(self.status, 1)
        layout.addLayout(top)
        self._body = QWidget()
        self._sections = QVBoxLayout(self._body)
        self._sections.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._body)
        layout.addWidget(scroll, 1)
        #: Each severity's filter, over every list of findings, at the
        #: window's bottom left, in view as the report scrolls.
        self.filters = SeverityFilters("statistics")
        self.filters.changed.connect(self._render)
        bottom = QHBoxLayout()
        bottom.addWidget(self.filters)
        bottom.addStretch(1)
        bottom.addWidget(close_box(self))
        layout.addLayout(bottom)

        #: The level's header fields and counts, the stage tables and the
        #: findings shown, for a test to read.
        self.level_header: QLabel | None = None
        self.level_counts: QLabel | None = None
        self.stage_tables: list[StatsTable] = []
        self.findings: list[QLabel] = []

        self._listen(source.changed, self._changed)
        # The marks' inks are picked for the theme's ground.
        follow_theme(self, self._rethemed, scale=True)
        self.filters.remark(self.palette())
        self.resize(640, 720)

    # -- following ---------------------------------------------------------------

    def _subscribe(self, workspace: Workspace) -> None:
        """Nothing: the source follows the workspace."""

    def _reread(self) -> None:
        self._source.refresh()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._source.watch(self)
        self._render()

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        self._source.unwatch(self)
        super().hideEvent(event)

    def _changed(self) -> None:
        if self.isVisible():
            self._render()

    # -- showing -----------------------------------------------------------------

    def _rethemed(self) -> None:
        self.filters.remark(self.palette())
        self._changed()

    def _clear(self) -> None:
        clear(self._sections)
        self.level_header = None
        self.level_counts = None
        self.stage_tables = []
        self.findings = []

    def _render(self) -> None:
        """Show the source's report as it stands."""
        self._clear()
        source = self._source
        self.status.setText(source.status)
        report = source.report
        self.filters.set_tally(report.tally if report is not None else tally(()))
        if report is None:
            return
        reading, failures = report.reading, report.failures
        counted = reading.level
        rows = grid_rows(stats_rows(counted, failures.get(reading.level_id)))
        em = self.fontMetrics().horizontalAdvance("M")
        self.level_header = text_label(
            header_lines(counted, reading.music), self._sections
        )
        self.level_counts = text_label(counts_text(rows, em), self._sections)
        # Nothing wraps: each column is as wide as its longest entry.
        for label in (self.level_header, self.level_counts):
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setWordWrap(False)
        if report.own_list:
            self.findings += self._findings(ISSUES, report.said, report.name)
        for stage in report.stages:
            self._stage(stage, failures)
        self._sections.addStretch(1)

    def _findings(
        self,
        heading: str,
        said: Iterable[Finding],
        name: Callable[[int], str],
        checking: bool = False,
    ) -> list[QLabel]:
        return add_findings(
            self._sections,
            heading,
            said,
            self.filters.severities,
            self._pane,
            name,
            self.palette(),
            checking=checking,
        )

    def _stage(self, stage: StageReport, failures: Mapping[int, str]) -> None:
        """``stage``'s section: its table, and its findings."""
        stats, name = stage.stats, stage.name
        title = text_label(f"<b>Stage {stats.stage.label}</b>", self._sections)
        title.setTextFormat(Qt.TextFormat.RichText)
        text_label(STAGE_HINT.format(start=START_STARS, stars=STAR_CAP), self._sections)
        rows = [
            (
                name(each.level),
                f"{each.red_coins:,}",
                f"{each.flowers:,}",
                f"{each.stars:,}",
                coins_text(each, failures.get(each.level)),
                value_name(header.ITEM_MEMORY, each.item_memory),
            )
            for each in stats.levels
        ]
        found = stats.totals
        coins = (
            f"{found.coins:,}"
            if found.coins is not None
            else (UNCOUNTED if failures else COUNTING)
        )
        rows.append(
            (
                "Total",
                f"{found.red_coins:,} of {RED_COINS_NEEDED}",
                f"{found.flowers:,} of {FLOWERS_NEEDED}",
                f"{found.stars:,} of {STAR_CAP}",
                coins,
                "",
            )
        )
        table = StatsTable(STAGE_COLUMNS)
        table.fill(rows, [each.level for each in stats.levels])
        table.doubleClicked.connect(lambda index: self._open(table, index.row()))
        self._sections.addWidget(table)
        self.stage_tables.append(table)
        self.findings += self._findings(
            ISSUES, stage.findings, name, stats.checking(failures)
        )

    def _open(self, table: StatsTable, row: int) -> None:
        level = table.item(row, 0).data(LEVEL_ROLE)
        if level is not None:
            self._pane.go_to(level)
