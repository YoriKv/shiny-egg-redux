"""Project > Features: which features the project's cartridge is built with.

A view over :mod:`shiny_egg.features` that writes through as a box is checked:
``project.json`` is the state, so there is no OK and Cancel. Every declared
feature has a row. One whose switch cannot move keeps its row and loses its
check box, and the pane beside the list says why; the pane renders
:attr:`yi_tools.features.Feature.described` and adds only what is true of this
project, with :attr:`~yi_tools.features.Feature.technical` under a toggle,
closed at first. The pane scrolls and the list keeps one width, so no
feature's text resizes the dialog.

Under the list is the cartridge RAM (:func:`shiny_egg.features.ram_choices`):
a dropdown that writes through the same way, showing the size in effect. A
size a feature that is on needs more than cannot be chosen, and the line
under it says which feature.

What measures the project over its merged tree (a feature's way off that
:meth:`~shiny_egg.features.FeatureLifecycle.measures`) runs off the UI thread
(:class:`~shiny_egg.ui.reader.Reader`): its row is drawn immediately as being
measured, without a check box, and switching it off runs there too, the list
disabled until it lands. Closing waits for a switch in flight. The
workspace's pending files, as the dialog opened, count where a feature's
way off measures what the person has typed (:data:`shiny_egg.features.
Pending`).
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, features
from shiny_egg.build import built_ram
from shiny_egg.project import Project, ProjectError
from shiny_egg.ui.messages import (
    close_box,
    disclosure,
    failure_text,
    heading,
    note,
    scrolled,
    warn,
)
from shiny_egg.ui.reader import Reader
from yi_tools.cartridge_ram import STOCK_RAM, ram_addresses, ram_name
from yi_tools.features import FEATURES, FeatureError

#: The item data slot holding the feature's id.
_ID_ROLE = Qt.ItemDataRole.UserRole

#: A row the next build changes: its title's mark.
STALE_MARK = "(at the next build)"
#: A row whose limits are being measured: its title's mark, and its detail.
MEASURING_MARK = "(being measured)"
MEASURING = (
    "Measuring whether the project needs it: it can be switched off once measured."
)
#: The detail while a switch runs off the UI thread.
SWITCHING = "Switching {name} off..."
#: Over a feature's technical paragraph, which is shown when asked for.
TECHNICAL = "Technical details"

#: The cartridge RAM's label, and what choosing a size means.
RAM_LABEL = "Cartridge &RAM:"
RAM_TIP = (
    "How much RAM the cartridge has for the SuperFX chip and the save files. "
    "Only features and patches made for it use more than the original's."
)
RAM_NOTE = (
    f"The original cartridge has {ram_name(STOCK_RAM)}. A game built with more will "
    f"not run on an original {ram_name(STOCK_RAM)} cartridge board."
)

#: The dialog's size as it opens, in average characters across and lines
#: down: room for the longest shipped description with its technical
#: details closed. The pane scrolls past it.
START_CHARACTERS, START_LINES = 125, 28
#: The least the dialog shrinks to, in the same units.
LEAST_CHARACTERS, LEAST_LINES = 90, 18


def _title(row: features.FeatureRow) -> str:
    title = row.feature.name
    if row.stale:
        title += f"  {STALE_MARK}"
    if row.measuring:
        title += f"  {MEASURING_MARK}"
    return title


def _wrapped() -> QLabel:
    """Plain text wrapped to the pane's width, to be selected and copied."""
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class FeaturesDialog(QDialog):
    def __init__(
        self,
        project: Project,
        parent: QWidget | None,
        pending: features.Pending,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Features of {project.name}")
        self._project = project
        self._pending = pending
        self._opened_with = self._asked
        self._rows: tuple[features.FeatureRow, ...] = ()
        self._reader = Reader(self)
        #: What the reader runs switches a feature off, not only measures.
        self._switching = False

        self._hint = QLabel(
            "A checked feature is added to the cartridge at the next build."
        )
        self._hint.setWordWrap(True)
        self._list = QListWidget()
        self._list.itemChanged.connect(self._toggled)
        self._list.currentRowChanged.connect(lambda _row: self._describe())
        self._list.setFixedWidth(self._list_width())
        self._name = heading("")
        self._name.setWordWrap(True)
        self._detail = _wrapped()
        self._technical = _wrapped()
        self._technical_toggle = disclosure(
            TECHNICAL,
            "Show how the feature works and what it uses in the cartridge.",
            self._technical,
        )
        pane = QWidget()
        column = QVBoxLayout(pane)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self._name)
        column.addWidget(self._detail)
        column.addWidget(self._technical_toggle, 0, Qt.AlignmentFlag.AlignLeft)
        column.addWidget(self._technical)
        column.addStretch(1)
        self._pane = scrolled(pane)
        self._pane.setFrameShape(QFrame.Shape.NoFrame)
        self._pane.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._ram = QComboBox()
        self._ram.setToolTip(RAM_TIP)
        self._ram.activated.connect(self._ram_chosen)
        ram_label = QLabel(RAM_LABEL)
        ram_label.setBuddy(self._ram)
        ram_label.setToolTip(RAM_TIP)
        #: A size waiting on a build.
        self._ram_stale = QLabel(STALE_MARK)
        self._ram_note = note()
        ram = QHBoxLayout()
        ram.addWidget(ram_label)
        ram.addWidget(self._ram)
        ram.addWidget(self._ram_stale)
        ram.addStretch(1)

        row = QHBoxLayout()
        row.addWidget(self._list)
        row.addWidget(self._pane, 1)
        layout = QVBoxLayout(self)
        layout.addWidget(self._hint)
        layout.addLayout(row, 1)
        layout.addLayout(ram)
        layout.addWidget(self._ram_note)
        layout.addWidget(close_box(self))
        metrics = self.fontMetrics()
        across, down = metrics.averageCharWidth(), metrics.lineSpacing()
        self.setMinimumSize(LEAST_CHARACTERS * across, LEAST_LINES * down)
        self.resize(START_CHARACTERS * across, START_LINES * down)
        self._refill()

    def _list_width(self) -> int:
        """Room for the widest title a declared feature can have, beside its
        check box, with a scroll bar: the list keeps it whatever is shown."""
        style = self._list.style()
        metrics = self._list.fontMetrics()
        widest = max(
            metrics.horizontalAdvance(f"{found.name}  {STALE_MARK}")
            for found in FEATURES.values()
        )
        return (
            widest
            + style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth)
            + style.pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
            + 2 * self._list.frameWidth()
            + 4 * metrics.averageCharWidth()
        )

    @property
    def _asked(self) -> tuple[tuple[str, ...], int]:
        """The features and the cartridge RAM the project asks for."""
        return self._project.feature_state, self._project.cartridge_ram

    @property
    def changed(self) -> bool:
        """Whether the project asks for other features or cartridge RAM than
        when this opened."""
        return self._asked != self._opened_with

    @property
    def reading(self) -> bool:
        """A measuring or a switch is on its way."""
        return self._reader.reading

    def _refill(self, select: str | None = None) -> None:
        """Draw every row from the project, keeping ``select`` (or the row
        that was selected) selected; a row that measures is drawn as being
        measured, and measured off the UI thread."""
        self._draw(
            features.rows(self._project, measure=False, pending=self._pending), select
        )
        if any(row.measuring for row in self._rows):
            project, pending = self._project, self._pending
            self._reader.ask(
                lambda: features.rows(project, pending=pending),
                self._draw,
                self._failed,
            )

    def _draw(
        self, rows: tuple[features.FeatureRow, ...], select: str | None = None
    ) -> None:
        """Draw ``rows``, keeping ``select`` (or the row that was selected)
        selected."""
        chosen = select or self._current_id()
        self._switching = False
        self._rows = rows
        self._list.setEnabled(True)
        self._list.blockSignals(True)
        self._list.clear()
        for row in self._rows:
            item = QListWidgetItem(_title(row))
            item.setData(_ID_ROLE, row.feature.id)
            flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            if not row.movable:
                # The check box goes, not the row: selecting it is how the reason
                # is read.
                flags &= ~Qt.ItemFlag.ItemIsUserCheckable
            item.setToolTip(row.feature.opening)
            item.setFlags(flags)
            item.setCheckState(
                Qt.CheckState.Checked if row.on else Qt.CheckState.Unchecked
            )
            self._list.addItem(item)
            if row.feature.id == chosen:
                self._list.setCurrentItem(item)
        self._list.blockSignals(False)
        if self._list.currentRow() < 0:
            self._list.setCurrentRow(0)
        self._describe()
        self._draw_ram()

    def _draw_ram(self) -> None:
        """Draw the cartridge RAM from the project: the size in effect, the
        sizes a feature that is on needs more than grayed, and why."""
        choices = features.ram_choices(self._project)
        size = self._project.cartridge_ram
        self._ram.setEnabled(True)
        self._ram.clear()
        for at, choice in enumerate(choices):
            gives = ram_addresses(choice.size)
            what = f"original, {gives}" if choice.size == STOCK_RAM else f"adds {gives}"
            self._ram.addItem(f"{ram_name(choice.size)} ({what})", choice.size)
            if choice.limits:
                item = self._ram.model().item(at)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                item.setToolTip(" ".join(limit.reason for limit in choice.limits))
        self._ram.setCurrentIndex(self._ram.findData(size))
        self._ram_stale.setVisible(size != built_ram(self._project))
        # What holds the smallest size holds every other that is held.
        held = [limit.reason for limit in choices[0].limits]
        self._ram_note.setText(" ".join((RAM_NOTE, *held)))

    def _ram_chosen(self, at: int) -> None:
        """Write the size chosen through, and draw it from the project, which
        puts a refused one back."""
        try:
            self._project.set_cartridge_ram(self._ram.itemData(at))
        except (FeatureError, ProjectError, OSError) as error:
            self._alert(
                f"The cartridge RAM of {self._project.name} could not be changed.",
                str(error),
            )
        self._draw_ram()

    def _current_id(self) -> str | None:
        item = self._list.currentItem()
        return None if item is None else item.data(_ID_ROLE)

    def _describe(self) -> None:
        """Say what the selected feature is, then what is true of it in this
        project: a build it is waiting on, and what holds its switch."""
        row = next(r for r in self._rows if r.feature.id == self._current_id())
        self._name.setText(row.feature.name)
        lines = list(row.feature.described)
        if row.stale:
            lines.append(
                "In the cartridge at the next build."
                if row.on
                else "Out of the cartridge at the next build."
            )
        if row.measuring:
            lines.append(MEASURING)
        lines += [limit.reason for limit in row.limits]
        self._detail.setText("\n\n".join(lines))
        technical = row.feature.technical
        self._technical.setText(technical)
        self._technical_toggle.setVisible(bool(technical))
        self._technical.setVisible(
            bool(technical) and self._technical_toggle.isChecked()
        )

    def _toggled(self, item: QListWidgetItem) -> None:
        """Switch the feature whose box was checked. Every way out redraws
        the rows from the project, which puts a refused check back."""
        feature_id = item.data(_ID_ROLE)
        on = item.checkState() == Qt.CheckState.Checked
        if not on and features.lifecycle(feature_id).measures(self._project):
            self._switch_off_measured(feature_id)
            return
        try:
            if on:
                features.enable(self._project, feature_id, self._pending)
            else:
                features.disable(self._project, feature_id, self._pending)
        except features.FeatureBlocked:
            pass  # the redrawn row carries the reason
        except (ProjectError, OSError) as error:
            self._alert(
                f"The features of {self._project.name} could not be changed.",
                str(error),
            )
        self._refill(select=feature_id)

    def _switch_off_measured(self, feature_id: str) -> None:
        """Switch off a feature whose way off measures the project, off the
        UI thread, then draw the rows measured; the list takes nothing
        meanwhile."""
        project, pending = self._project, self._pending
        self._switching = True
        self._list.setEnabled(False)
        self._ram.setEnabled(False)
        self._detail.setText(
            SWITCHING.format(name=features.lifecycle(feature_id).feature.name)
        )

        def switch() -> tuple[features.FeatureRow, ...]:
            try:
                features.disable(project, feature_id, pending)
            except features.FeatureBlocked:
                pass  # the redrawn row carries the reason
            return features.rows(project, pending=pending)

        self._reader.ask(
            switch, lambda rows: self._draw(rows, feature_id), self._failed
        )

    def _failed(self, error: Exception) -> None:
        """A measuring or a switch off the UI thread failed: said, and the
        rows drawn again from the project, a row left unmeasured held with
        the reason."""
        reason = failure_text(error, (ProjectError, OSError))
        self._alert(
            f"The features of {self._project.name} could not be measured or changed.",
            reason,
        )
        unmeasured = features.Limit(f"It could not be measured: {reason}")
        self._draw(
            tuple(
                replace(row, measuring=False, limits=(unmeasured,))
                if row.measuring
                else row
                for row in features.rows(
                    self._project, measure=False, pending=self._pending
                )
            )
        )

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        if self._switching:
            # So :attr:`changed` reads what the switch did.
            self._reader.wait_and_close()
        else:
            self._reader.close()
        super().done(result)

    def _alert(self, message: str, detail: str) -> None:
        warn(self, message, detail)

    @classmethod
    def run(
        cls,
        project: Project,
        parent: QWidget | None,
        pending: features.Pending,
    ) -> bool:
        """Show ``project``'s features, with ``pending`` the workspace's
        pending files, until closed; whether the set or the cartridge RAM it
        asks for changed."""
        dialog = cls(project, parent, pending)
        dialog.exec()
        return dialog.changed
