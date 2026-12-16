"""The Validation dock: Level > Statistics' findings alone, the current tab's
level's and each stage's it is played in, filtered by severity, each a link
to its place.

It shows the main window's :class:`~shiny_egg.ui.report_source.ReportSource`,
which it watches while it is in view (:meth:`ValidationPanel.set_in_view`):
a dock whose tab is behind another's reads nothing.
``docs/editor/statistics.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from shiny_egg.findings import tally
from shiny_egg.ui.findings_view import (
    ISSUES,
    SeverityFilters,
    add_findings,
    clear,
)
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.report_source import ReportSource
from shiny_egg.ui.theme import follow_theme


class ValidationPanel(QWidget):
    """The findings of ``pane``'s current level, as ``source`` reads them."""

    def __init__(
        self, pane: LevelPane, source: ReportSource, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._pane = pane
        self._source = source
        self.status = QLabel()
        self.status.setWordWrap(True)
        self._body = QWidget()
        self._sections = QVBoxLayout(self._body)
        self._sections.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._body)
        #: Each severity's filter, over every list, under the scroll.
        self.filters = SeverityFilters("validation")
        self.filters.changed.connect(self._render)
        bottom = QHBoxLayout()
        bottom.addWidget(self.filters)
        bottom.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.status)
        layout.addWidget(scroll, 1)
        layout.addLayout(bottom)
        #: The findings shown, for a test to read.
        self.findings: list[QLabel] = []
        #: The panel can be seen: its dock shows, and is the tab in front.
        self.in_view = False
        source.changed.connect(self._changed)
        # The marks' inks are picked for the theme's ground.
        follow_theme(self, self._rethemed, scale=True)
        self.filters.remark(self.palette())

    def set_in_view(self, on: bool) -> None:
        """The panel's dock came into view, or went out of it: its
        ``visibilityChanged``. A dock whose tab is behind another's is not
        hidden, only out of view, so the panel's own show and hide do not
        tell."""
        if on == self.in_view:
            return
        self.in_view = on
        if on:
            self._source.watch(self)
            self._render()
        else:
            self._source.unwatch(self)

    def _changed(self) -> None:
        if self.in_view:
            self._render()

    def _rethemed(self) -> None:
        self.filters.remark(self.palette())
        self._changed()

    def _render(self) -> None:
        """Show the source's findings as they stand."""
        clear(self._sections)
        self.findings = []
        source = self._source
        self.status.setText(source.status)
        report = source.report
        self.filters.set_tally(report.tally if report is not None else tally(()))
        if report is None:
            return
        shown = self.filters.severities
        palette = self.palette()
        if report.own_list:
            self.findings += add_findings(
                self._sections,
                ISSUES,
                report.said,
                shown,
                self._pane,
                report.name,
                palette,
            )
        failures = report.failures
        for stage in report.stages:
            self.findings += add_findings(
                self._sections,
                f"Stage {stage.stats.stage.label}",
                stage.findings,
                shown,
                self._pane,
                stage.name,
                palette,
                checking=stage.stats.checking(failures),
            )
        self._sections.addStretch(1)
