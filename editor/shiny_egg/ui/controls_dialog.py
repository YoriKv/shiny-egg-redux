"""Test > Edit Test Controls: what drives the test window's pad, and where
it came from.

The bindings are the person's, not a project's, so they live in the
preference store; :func:`bindings` and :func:`deadzone` are how the test
window reads them. The dialog shows the set, restores the shipped one and
imports an installed MesenCE's over it; it does not bind a key at a time. An
import replaces the whole set: half a configuration beside half the defaults
is a set nobody chose. ``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, mesen_config, mesen_keys, pads
from shiny_egg.pad_bindings import BUTTON_ORDER, DEFAULT_BINDINGS, Bindings
from shiny_egg.play_request import Buttons
from shiny_egg.ui.icon_font import icon_aspect, palette_icon
from shiny_egg.ui.icons import PadIcon
from shiny_egg.ui.messages import note, ok_cancel_box, push_button, warn
from shiny_egg.ui.settings import (
    load_int_setting,
    load_str_setting,
    save_int_setting,
    save_str_setting,
)
from shiny_egg.ui.theme import follow_theme

TITLE = "Test Controls"

#: The bindings, as :meth:`Bindings.to_json` writes them.
BINDINGS_KEY = "input/bindings"
#: The stick deadzone, as the slider step MesenCE's file keeps.
DEADZONE_KEY = "input/deadzone"
#: The file the set was last imported from; empty for the shipped set.
SOURCE_KEY = "input/imported-from"

COLUMNS = ("Button", "Keyboard", "Controller")

#: How tall a button's mark is drawn. Its width is its own
#: (:func:`~shiny_egg.ui.icon_font.icon_aspect`): a shoulder's pill is nearly
#: three times the d-pad's square, and a shared box would float the square
#: away from its name.
PAD_MARK_HEIGHT = 20

#: The widest a mark comes out, which the table reserves for its decoration.
PAD_MARK_LIMIT = QSize(PAD_MARK_HEIGHT * 3, PAD_MARK_HEIGHT)

#: The mark each button wears, found by name: the two enums name the same
#: twelve buttons.
PAD_ICONS: dict[Buttons, PadIcon] = {
    button: PadIcon[button.name] for button in BUTTON_ORDER
}

NOTE = (
    "The test window reads these while a run is played. Import takes the "
    "bindings out of a MesenCE settings.json, keyboard and controller both, "
    "for SNES controller port 1."
)


def bindings() -> Bindings:
    """What the test window drives its pad with: the stored set, or the
    shipped one before an import or when what is stored is not readable."""
    stored = load_str_setting(BINDINGS_KEY)
    return (stored and Bindings.from_json(stored)) or DEFAULT_BINDINGS


def deadzone() -> float:
    """The stick deadzone the bindings came with, as Mesen's multiplier."""
    return mesen_config.deadzone_ratio(
        load_int_setting(DEADZONE_KEY, mesen_config.DEFAULT_STEP)
    )


def save(found: Bindings, *, deadzone_step: int, source: str) -> None:
    """Store a set. ``source`` is empty for the shipped one."""
    save_str_setting(BINDINGS_KEY, found.to_json())
    save_int_setting(DEADZONE_KEY, deadzone_step)
    save_str_setting(SOURCE_KEY, source)


class ControlsDialog(QDialog):
    """The twelve buttons and what holds each. It edits a set of its own and
    stores it on OK, so an import looked at and cancelled changes nothing."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")

        self._bindings = bindings()
        self._deadzone_step = load_int_setting(DEADZONE_KEY, mesen_config.DEFAULT_STEP)
        self._source = load_str_setting(SOURCE_KEY)

        layout = QVBoxLayout(self)
        self._table = QTableWidget(len(BUTTON_ORDER), len(COLUMNS))
        self._table.setHorizontalHeaderLabels(list(COLUMNS))
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._table.setIconSize(PAD_MARK_LIMIT)
        self._table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self._table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self._table, 1)

        layout.addWidget(note(NOTE))
        #: Where the set came from, and what this machine reads a pad with.
        self._where = note("")
        layout.addWidget(self._where)

        buttons = ok_cancel_box(self)
        for button in (
            push_button("&Import from MesenCE...", self._choose),
            push_button("Restore &Defaults", self.restore),
        ):
            buttons.addButton(button, QDialogButtonBox.ButtonRole.ActionRole)
        layout.addWidget(buttons)

        self._sync()
        self.resize(520, 440)
        follow_theme(self, self._remark, scale=True)

    @property
    def shown(self) -> Bindings:
        """The set on screen, which OK stores."""
        return self._bindings

    def _sync(self) -> None:
        for row, button in enumerate(BUTTON_ORDER):
            bound = self._bindings.for_button(button)
            cells = (
                button.name.title(),
                _named(code for code in bound if not mesen_keys.is_pad(code)),
                _named(code for code in bound if mesen_keys.is_pad(code)),
            )
            for column, text in enumerate(cells):
                self._table.setItem(row, column, QTableWidgetItem(text))
            self._mark(row, button)
        came = (
            f"Imported from {self._source}."
            if self._source
            else "The editor's own layout: nothing has been imported."
        )
        reader = pads.open_pads()
        try:
            self._where.setText(f"{came} {reader.describe()}")
        finally:
            reader.close()

    def _mark(self, row: int, button: Buttons) -> None:
        """Put ``button``'s mark beside its name, in the theme's text ink at
        the screen's scale: the name alone is a letter beside a Keyboard
        column of letters."""
        mark = PAD_ICONS[button]
        width = round(PAD_MARK_HEIGHT * icon_aspect(mark))
        self._table.item(row, 0).setIcon(
            palette_icon(
                mark,
                self.palette(),
                QSize(width, PAD_MARK_HEIGHT),
                self.devicePixelRatioF(),
                role=QPalette.ColorRole.Text,
            )
        )

    def _remark(self) -> None:
        for row, button in enumerate(BUTTON_ORDER):
            self._mark(row, button)

    def restore(self) -> None:
        """Put the shipped set on screen."""
        self._bindings = DEFAULT_BINDINGS
        self._deadzone_step = mesen_config.DEFAULT_STEP
        self._source = ""
        self._sync()

    def _choose(self) -> None:
        start = self._source or str(mesen_config.find_settings() or Path.home())
        chosen = self._pick(start)
        if chosen is not None:
            self.import_from(chosen)

    def _pick(self, start: str) -> Path | None:
        """The file to import, or ``None`` if the chooser was cancelled. A
        method so the tests can replace it."""
        chosen, _ = QFileDialog.getOpenFileName(
            self, f"{APP_NAME} - Import MesenCE Controls", start, mesen_config.FILTER
        )
        return Path(chosen) if chosen else None

    def import_from(self, path: Path) -> None:
        """Put ``path``'s port 1 set on screen, or say why it cannot be read."""
        try:
            found = mesen_config.read(path)
        except mesen_config.MesenConfigError as error:
            self._alert("That is not a MesenCE configuration.", str(error))
            return
        self._bindings = found.bindings
        self._deadzone_step = mesen_config.deadzone_step(found.deadzone)
        self._source = str(path)
        self._sync()
        if not found.is_pad:
            self._alert(
                "SNES port 1 is not set to a controller in that configuration.",
                f"It is a {found.controller or 'peripheral'}, so what was "
                "imported is what its buttons are bound to. Cancel leaves the "
                "stored bindings as they were.",
            )

    def accept(self) -> None:
        """Store the set on screen, then close."""
        save(self._bindings, deadzone_step=self._deadzone_step, source=self._source)
        super().accept()

    def _alert(self, message: str, detail: str) -> None:
        warn(self, message, detail)


def _named(codes: Iterable[int]) -> str:
    """One cell's key names, or a dash where nothing is bound."""
    return ", ".join(mesen_keys.key_name(code) for code in codes) or "--"
