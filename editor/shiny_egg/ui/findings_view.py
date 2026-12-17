"""How Level > Statistics and the Validation dock show findings: a list of
them under a heading, each a bullet whose links go to its place, and the
severity filters over every list. ``docs/editor/statistics.md`` is the
design.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Iterable

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from shiny_egg.findings import Entry, Finding, Place, Severity, shown, tally
from shiny_egg.level import cell_box
from shiny_egg.marks import middle
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.settings import load_bool_setting, save_bool_setting
from shiny_egg.ui.theme import error_color, warning_color

#: What a list with no findings shown says once every level is counted.
NO_ISSUES = "No issues found."
#: What heads the level's own list of findings.
ISSUES = "Issues Found"
#: What a stage's list says while its levels are still being counted.
CHECKING = "Checking..."

#: Each severity's mark before a finding: an error's and a warning's in their
#: inks (:func:`mark_color`), a note's in the text's.
MARKS = {
    Severity.ERROR: "●",
    Severity.WARNING: "▲",
    Severity.NOTE: "○",
}
#: Each severity's filter button: its name, and whether it is on until first
#: toggled.
FILTERS = {
    Severity.ERROR: ("Errors", True),
    Severity.WARNING: ("Warnings", True),
    Severity.NOTE: ("Notes", False),
}


def mark_color(severity: Severity, palette: QPalette) -> str | None:
    """The ink of ``severity``'s mark on ``palette``'s window, as a CSS
    color; ``None`` for a note's, the text's own."""
    ground = QPalette.ColorRole.Window
    if severity is Severity.ERROR:
        return error_color(palette, ground).name()
    if severity is Severity.WARNING:
        return warning_color(palette, ground).name()
    return None


def mark_icon(severity: Severity, button: QToolButton, palette: QPalette) -> QIcon:
    """``severity``'s mark in ``button``'s font, as large as its icon, in
    the ink :func:`mark_color` picks on ``palette``, or a note's in its text
    color. The view's palette, not the button's: a theme change reaches
    the button after the view."""
    side = button.iconSize()
    ratio = button.devicePixelRatioF()
    pixmap = QPixmap(side * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    color = mark_color(severity, palette)
    painter = QPainter(pixmap)
    painter.setFont(button.font())
    painter.setPen(
        QColor(color)
        if color is not None
        else palette.color(QPalette.ColorRole.ButtonText)
    )
    # The painter draws in the pixmap's logical pixels.
    painter.drawText(
        QRect(QPoint(0, 0), side), Qt.AlignmentFlag.AlignCenter, MARKS[severity]
    )
    painter.end()
    return QIcon(pixmap)


def finding_text(
    found: Finding,
    palette: QPalette,
    link: Callable[[Place], str],
    name: Callable[[int], str],
) -> str:
    """``found`` as one rich-text bullet: its severity's mark, its subject
    bold, linked to its first place when it has one, each further place
    linked after the detail by its level's ``name``, and its items listed
    under it, a line each, each linked to its place. ``link`` gives a
    place's href."""
    mark = MARKS[found.severity]
    color = mark_color(found.severity, palette)
    if color is not None:
        mark = f'<span style="color:{color}">{mark}</span>'
    subject = f"<b>{html.escape(found.subject)}</b>"
    if found.places:
        subject = f'<a href="{link(found.places[0])}">{subject}</a>'
    more = "".join(
        f' (<a href="{link(place)}">{html.escape(name(place.level))}</a>)'
        for place in found.places[1:]
    )
    detail = html.escape(found.detail)
    if not found.items:
        return f"{mark} {subject}: {detail}{more}"
    # Two sentences over the list: the subject's, then the detail's.
    listing = ITEMS.format("".join(_item(entry, link) for entry in found.items))
    return f"{mark} {subject}. {detail}.{more}{listing}"


#: A finding's items, a line each, indented under its sentence.
ITEMS = '<ul style="margin-top:0px; margin-bottom:0px">{}</ul>'


def _item(entry: Entry, link: Callable[[Place], str]) -> str:
    return f'<li><a href="{link(entry.place)}">{html.escape(entry.text)}</a></li>'


def go(pane: LevelPane, place: Place) -> None:
    """Open ``place``'s level and select what it names there, at actual size
    with it in the middle as a search's jump is, or so the cell it names,
    else go to nothing more than the level."""
    if place.exit is not None:
        pane.reveal(place.level, (), (), actual=True, exits=(place.exit,))
    elif place.objects or place.sprites:
        pane.reveal(place.level, place.objects, place.sprites, actual=True)
    elif place.cell is not None:
        pane.go_to(place.level, middle(cell_box(place.cell)), zoom=1)
    else:
        pane.go_to(place.level)


def text_label(text: str, layout: QVBoxLayout) -> QLabel:
    """``text`` in a word-wrapped, selectable label added to ``layout``."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(label)
    return label


def clear(layout: QVBoxLayout) -> None:
    """Take every item out of ``layout``, its widgets deleted."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().deleteLater()


def add_findings(
    layout: QVBoxLayout,
    heading: str,
    said: Iterable[Finding],
    severities: set[Severity],
    pane: LevelPane,
    name: Callable[[int], str],
    palette: QPalette,
    *,
    checking: bool = False,
) -> list[QLabel]:
    """Those of ``said`` that ``severities`` show, added to ``layout`` under
    ``heading`` in bold, each level named by ``name``, each mark in its ink on
    the view's ``palette`` and each link going to its place in ``pane``: under
    ``checking`` what is found so far, and with none shown, that. The
    findings' labels."""
    title = text_label(f"<b>{html.escape(heading)}</b>", layout)
    title.setTextFormat(Qt.TextFormat.RichText)
    showing = shown(said, severities)
    if checking:
        text_label(CHECKING, layout)
    elif not showing:
        text_label(NO_ISSUES, layout)
    return [add_finding(found, palette, pane, name, layout) for found in showing]


def add_finding(
    found: Finding,
    palette: QPalette,
    pane: LevelPane,
    name: Callable[[int], str],
    layout: QVBoxLayout,
) -> QLabel:
    """``found`` as a bullet added to ``layout`` (:func:`finding_text`), each
    link going to its place in ``pane``. Its label."""
    #: The place each link goes to, by the link's number.
    places: list[Place] = []

    def link(place: Place) -> str:
        places.append(place)
        return str(len(places) - 1)

    label = text_label(finding_text(found, palette, link, name), layout)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
    )
    label.linkActivated.connect(lambda at: go(pane, places[int(at)]))
    return label


class SeverityFilters(QWidget):
    """A checkable button per severity, side by side: each shows its mark,
    its name and how many findings of it its view holds, and is remembered
    under ``prefix`` (``statistics/show-errors``)."""

    #: A button was toggled.
    changed = Signal()

    def __init__(self, prefix: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._prefix = prefix
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.buttons: dict[Severity, QToolButton] = {}
        side = self.fontMetrics().height()
        for severity, (name, default) in FILTERS.items():
            button = QToolButton()
            button.setCheckable(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setIconSize(QSize(side, side))
            button.setToolTip(f"Show {name.lower()}")
            key = self.key(severity)
            button.setChecked(load_bool_setting(key, default))
            button.toggled.connect(lambda on, key=key: self._toggled(key, on))
            self.buttons[severity] = button
            layout.addWidget(button)
        self.set_tally(tally(()))

    def key(self, severity: Severity) -> str:
        """Where ``severity``'s button is remembered."""
        return f"{self._prefix}/show-{FILTERS[severity][0].lower()}"

    @property
    def severities(self) -> set[Severity]:
        """The severities whose findings show, as their buttons have it."""
        return {
            severity for severity, button in self.buttons.items() if button.isChecked()
        }

    def set_tally(self, counts: dict[Severity, int]) -> None:
        """Each button names how many findings of its severity there are."""
        for severity, button in self.buttons.items():
            button.setText(f"{FILTERS[severity][0]} {counts[severity]}")

    def remark(self, palette: QPalette) -> None:
        """Each button's mark drawn again in ``palette``'s inks."""
        for severity, button in self.buttons.items():
            button.setIcon(mark_icon(severity, button, palette))

    def _toggled(self, key: str, on: bool) -> None:
        save_bool_setting(key, on)
        self.changed.emit()
