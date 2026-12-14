"""Level > Statistics: the current tab's level counted, and each stage it
is played in, room by room, with a report of what is wrong or worth knowing,
worst first, each finding a link to its place.

A modeless window the main window keeps while the project is open, given the
workspace by :meth:`LevelStatsWindow.show_workspace` as the Levels window
is. It follows the current tab, the workspace's pending changes once they
settle, the stage map and the nicknames, while it shows. The records are
read off the UI thread (:func:`shiny_egg.stage_stats.read`, through a
:class:`~shiny_egg.ui.reader.Reader`); the coin counts need each room loaded,
which the pane's loader does with no tab
(:meth:`~shiny_egg.ui.level_pane.LevelPane.ask_count`), and those counts say
so until their room's count lands. A count is kept for the stream, patch set,
seed and build it was taken of, so a reading that changes one room counts
that room again and no other, and a rebuild counts every room again.
``docs/editor/statistics.md`` is the design.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHeaderView,
    QLabel,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import header
from shiny_egg.emu.protocol import patch_items
from shiny_egg.findings import (
    Finding,
    Place,
    Severity,
    budget_findings,
    ordered,
    room_findings,
)
from shiny_egg.level_stats import (
    FLOWERS_NEEDED,
    RED_COINS_NEEDED,
    STAR_CAP,
    START_STARS,
    Measure,
    measure,
    value_name,
)
from shiny_egg.level_stats_rows import (
    COUNTING,
    UNCOUNTED,
    coins_text,
    counts_text,
    grid_rows,
    header_lines,
    room_rows,
)
from shiny_egg.nicknames import long_name, room_name, short_name
from shiny_egg.stage_stats import Reading, StageStats, read
from shiny_egg.ui.level_loader import CountAsk
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import close_box, failure_text
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.theme import error_color, follow_theme, warning_color
from shiny_egg.workspace import Workspace

TITLE = "Statistics"
READING = "Reading the level..."
NO_LEVEL = "No level is open."
UNREAD = "The level could not be read: {reason}"
#: What a stage with no findings says once every room is counted.
NO_PROBLEMS = "No problems found."
STAGE_HINT = (
    "Each room a play of the stage is counted in. Stars are the most a play "
    "can hold at the goal, the {start} it starts with included; the score "
    "counts {stars}. Double-click a room to open it, or click a finding to go"
    " to it."
)
STAGE_COLUMNS = ("Room", "Red coins", "Flowers", "Stars", "Coins", "Item Memory")
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
#: Where a stage row keeps its level.
LEVEL_ROLE = Qt.ItemDataRole.UserRole

#: Each severity's mark before a finding: an error's and a warning's in their
#: inks (:func:`mark_color`), a note's in the text's.
MARKS = {
    Severity.ERROR: "\u25cf",
    Severity.WARNING: "\u25b2",
    Severity.NOTE: "\u25cb",
}

#: What a count is of: a level, its object stream, its sprite records and
#: spriteset, the patch set, seed, header mode and graphics, and how many
#: builds had replaced the ROM (``LevelPane.builds``).
type CountKey = tuple[int, bytes, tuple, int, tuple, int, int, object, int]


def mark_color(severity: Severity, palette: QPalette) -> str | None:
    """The ink of ``severity``'s mark on ``palette``'s window, as a CSS
    colour; ``None`` for a note's, the text's own."""
    ground = QPalette.ColorRole.Window
    if severity is Severity.ERROR:
        return error_color(palette, ground).name()
    if severity is Severity.WARNING:
        return warning_color(palette, ground).name()
    return None


def finding_text(
    found: Finding,
    palette: QPalette,
    links: Sequence[str],
    names: Sequence[str],
) -> str:
    """``found`` as one rich-text bullet: its severity's mark, its subject
    bold, linked to ``links[0]`` when it has a place, and each further place
    linked after the detail by its level's name in ``names``."""
    mark = MARKS[found.severity]
    color = mark_color(found.severity, palette)
    if color is not None:
        mark = f'<span style="color:{color}">{mark}</span>'
    subject = f"<b>{html.escape(found.subject)}</b>"
    if links:
        subject = f'<a href="{links[0]}">{subject}</a>'
    more = "".join(
        f' (<a href="{link}">{html.escape(name)}</a>)'
        for link, name in zip(links[1:], names[1:], strict=True)
    )
    return f"{mark} {subject}: {html.escape(found.detail)}{more}"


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
    """The statistics of ``pane``'s current level. Kept by the main window
    and given the workspace by :meth:`show_workspace`."""

    TITLE = TITLE

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pane = pane
        self._reader = self._reader_for()
        #: The newest reading landed, and the count each of its rooms wants.
        self.reading: Reading | None = None
        self._wanted: dict[int, CountKey] = {}
        #: Each count landed, by level: what it is of, and the measure or why
        #: it failed.
        self._counts: dict[int, tuple[CountKey, Measure | str]] = {}
        #: The count asked for each level and not landed yet.
        self._asked: dict[int, CountKey] = {}

        layout = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self._body = QWidget()
        self._sections = QVBoxLayout(self._body)
        self._sections.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._body)
        layout.addWidget(scroll, 1)
        buttons = close_box(self)
        layout.addWidget(buttons)

        #: The level's header fields and counts, the stage tables and the
        #: findings shown, for a test to read.
        self.room_header: QLabel | None = None
        self.room_counts: QLabel | None = None
        self.stage_tables: list[StatsTable] = []
        self.findings: list[QLabel] = []
        #: The place each finding's link goes to, by the link's number.
        self._places: list[Place] = []

        self._listen(pane.level_changed, self.stale)
        self._listen(pane.stages_changed, self.stale)
        self._listen(pane.nicknames_changed, self._render)
        loader = pane.loader
        self._listen(loader.counted, self._counted)
        self._listen(loader.count_failed, self._count_failed)
        self._listen(loader.count_dropped, self._count_dropped)
        # The marks' inks are picked for the theme's ground.
        follow_theme(self, self._render)
        self.resize(640, 720)

    # -- following -------------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self.reading = None
        self._counts.clear()

    def _leaving(self) -> None:
        # Cleared first, so the counts the loader drops as it forgets them,
        # still heard here, ask nothing again; and the next workspace is
        # asked afresh.
        self._asked.clear()
        self._pane.loader.forget_counts()

    def _built(self) -> None:
        """A budget that waited on the build is read again with the rest."""
        self.stale()

    @property
    def busy(self) -> bool:
        """A reading or a count asked for has not landed yet."""
        return self._reader.reading or bool(self._asked)

    def _reread(self) -> None:
        level = self._pane.level
        if level is None:
            self._reader.forget()
            self.reading = None
            self._render()
            return
        if self.reading is None or self.reading.level != level:
            self.status.setText(READING)
        view, stages = self._workspace.view(), self._pane.stage_map
        patches = self._pane.patches
        self._reader.ask(
            lambda: read(view, stages, patches, level), self._landed, self._failed
        )

    def _landed(self, reading: Reading) -> None:
        self.reading = reading
        patches = patch_items(self._pane.patches)
        self._wanted = {
            level: (
                level,
                stream,
                reading.rooms[level].placed,
                reading.rooms[level].spriteset,
                patches,
                self._pane.seed(level),
                reading.rooms[level].mode,
                reading.rooms[level].graphics,
                self._pane.builds,
            )
            for level, stream in reading.streams.items()
        }
        for level, key in self._wanted.items():
            counted = self._counts.get(level)
            if (counted is None or counted[0] != key) and self._asked.get(level) != key:
                self._asked[level] = key
                measured = partial(
                    measure,
                    placed=key[2],
                    spriteset=key[3],
                    mode=key[6],
                    graphics=key[7],
                )
                self._pane.ask_count(level, key[1], measured, key)
        self._render()

    def _failed(self, error: Exception) -> None:
        self.reading = None
        self._clear()
        self.status.setText(UNREAD.format(reason=failure_text(error, OSError)))

    def _counted(self, ask: CountAsk, result: object) -> None:
        self._land_count(ask, result)

    def _count_failed(self, ask: CountAsk, reason: str) -> None:
        self._land_count(ask, reason)

    def _land_count(self, ask: CountAsk, result: Measure | str) -> None:
        if self._asked.get(ask.level) != ask.key:
            return
        del self._asked[ask.level]
        self._counts[ask.level] = (ask.key, result)
        self._render()

    def _count_dropped(self, ask: CountAsk) -> None:
        """A count was dropped unanswered, as a build does: it is asked again
        with the next reading."""
        if self._asked.get(ask.level) == ask.key:
            del self._asked[ask.level]
            self.stale()

    # -- showing ---------------------------------------------------------------

    def _measures(self) -> tuple[dict[int, Measure], dict[int, str]]:
        """The counts landed for the reading's rooms as they stand: measures,
        and why the others failed."""
        measures: dict[int, Measure] = {}
        failures: dict[int, str] = {}
        for level, key in self._wanted.items():
            counted = self._counts.get(level)
            if counted is None or counted[0] != key:
                continue
            if isinstance(counted[1], Measure):
                measures[level] = counted[1]
            else:
                failures[level] = counted[1]
        return measures, failures

    def _clear(self) -> None:
        while self._sections.count():
            item = self._sections.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.room_header = None
        self.room_counts = None
        self.stage_tables = []
        self.findings = []
        self._places = []

    def _label(self, text: str) -> QLabel:
        shown = QLabel(text)
        shown.setWordWrap(True)
        shown.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._sections.addWidget(shown)
        return shown

    def _finding(self, found: Finding, name: Callable[[int], str]) -> None:
        links = []
        for place in found.places:
            links.append(str(len(self._places)))
            self._places.append(place)
        names = [name(place.level) for place in found.places]
        shown = self._label(finding_text(found, self.palette(), links, names))
        shown.setTextFormat(Qt.TextFormat.RichText)
        shown.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
        )
        shown.linkActivated.connect(lambda link: self.go(self._places[int(link)]))
        self.findings.append(shown)

    def go(self, place: Place) -> None:
        """Open ``place``'s level and select what it names there, else
        centre on nothing more than the level."""
        if place.exit is not None:
            self._pane.reveal(place.level, (), (), exits=(place.exit,))
        elif place.objects or place.sprites:
            self._pane.reveal(place.level, place.objects, place.sprites)
        else:
            self._pane.go_to(place.level)

    def _render(self) -> None:
        """Show the reading with the counts landed."""
        self._clear()
        if self._pane.level is None:
            self.status.setText(NO_LEVEL)
            return
        if self.reading is None:
            return
        measures, failures = self._measures()
        reading = self.reading.joined(measures)
        stage_map, nicknames = self._pane.stage_map, self._pane.nicknames

        def name(level: int) -> str:
            return short_name(stage_map, nicknames, level)

        room = reading.room
        level = reading.level
        self.status.setText(long_name(stage_map, nicknames, level))
        rows = grid_rows(room_rows(room, failures.get(room.level)))
        em = self.fontMetrics().horizontalAdvance("M")
        self.room_header = self._label(header_lines(room, reading.music))
        self.room_counts = self._label(counts_text(rows, em))
        # Nothing wraps: each column is as wide as its longest entry.
        for shown in (self.room_header, self.room_counts):
            shown.setTextFormat(Qt.TextFormat.RichText)
            shown.setWordWrap(False)
        said = budget_findings(level, reading.budget, name)
        if level in failures:
            said.append(
                Finding(
                    Severity.NOTE,
                    "Coins",
                    f"not counted: {failures[level]}",
                    (Place(level),),
                )
            )
        if not reading.stages:
            # A level in no stage: what is found of it alone.
            said += room_findings(room, name)
        for found in ordered(said):
            self._finding(found, name)
        for stats in reading.stage_stats():
            self._stage(stats, failures)
        self._sections.addStretch(1)

    def _stage(self, stats: StageStats, failures: dict[int, str]) -> None:
        stage = stats.stage
        nicknames = self._pane.nicknames

        def name(level: int) -> str:
            return room_name(stage, nicknames, level)

        title = self._label(f"<b>Stage {stage.label}</b>")
        title.setTextFormat(Qt.TextFormat.RichText)
        self._label(STAGE_HINT.format(start=START_STARS, stars=STAR_CAP))
        rows = [
            (
                name(room.level),
                f"{room.red_coins:,}",
                f"{room.flowers:,}",
                f"{room.stars:,}",
                coins_text(room, failures.get(room.level)),
                value_name(header.ITEM_MEMORY, room.item_memory),
            )
            for room in stats.rooms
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
        table.fill(rows, [room.level for room in stats.rooms])
        table.doubleClicked.connect(lambda index: self._open(table, index.row()))
        self._sections.addWidget(table)
        self.stage_tables.append(table)
        said = stats.findings(name, failures)
        if not said:
            self._label(NO_PROBLEMS)
        for found in said:
            self._finding(found, name)

    def _open(self, table: StatsTable, row: int) -> None:
        level = table.item(row, 0).data(LEVEL_ROLE)
        if level is not None:
            self._pane.go_to(level)
