"""Project > Features: which features the project's cartridge is built with.

A view over :mod:`shiny_egg.features` that writes through as a box is ticked:
``project.json`` is the state, so there is no OK and Cancel. Every declared
feature has a row. One whose switch cannot move keeps its row and loses its
tick, and the pane under the list says why; the pane renders
:attr:`yi_tools.features.Feature.described` and adds only what is true of this
project.

What measures the project over its merged tree (a feature's way off that
:meth:`~shiny_egg.features.FeatureLifecycle.measures`) runs off the UI thread
(:class:`~shiny_egg.ui.reader.Reader`): its row is drawn at once as being
measured, without a tick, and switching it off runs there too, the list
disabled until it lands. Closing waits for a switch in flight. The
workspace's pending files, as the dialog opened, count where a feature's
way off measures what the person has typed (:data:`shiny_egg.features.
Pending`).
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, features
from shiny_egg.project import Project, ProjectError
from shiny_egg.ui.messages import close_box, failure_text, warn
from shiny_egg.ui.reader import Reader

#: The item data slot holding the feature's id.
_ID_ROLE = Qt.ItemDataRole.UserRole

#: A row whose limits are being measured: its title's mark, and its detail.
MEASURING_MARK = "(being measured)"
MEASURING = (
    "Measuring whether the project needs it: it can be switched off once measured."
)
#: The detail while a switch runs off the UI thread.
SWITCHING = "Switching {name} off..."


def _title(row: features.FeatureRow) -> str:
    title = row.feature.name
    if row.stale:
        title += "  (at the next build)"
    if row.measuring:
        title += f"  {MEASURING_MARK}"
    return title


class FeaturesDialog(QDialog):
    def __init__(
        self,
        project: Project,
        parent: QWidget | None,
        pending: features.Pending,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Features of {project.name}")
        self.setMinimumSize(480, 360)
        self._project = project
        self._pending = pending
        self._opened_with = project.feature_state
        self._rows: tuple[features.FeatureRow, ...] = ()
        self._reader = Reader(self)

        self._hint = QLabel(
            "A ticked feature is built into the cartridge at the next build."
        )
        self._hint.setWordWrap(True)
        self._list = QListWidget()
        self._list.itemChanged.connect(self._toggled)
        self._list.currentRowChanged.connect(lambda _row: self._describe())
        self._detail = QLabel()
        self._detail.setTextFormat(Qt.TextFormat.PlainText)
        self._detail.setWordWrap(True)
        self._detail.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        buttons = close_box(self)

        layout = QVBoxLayout(self)
        layout.addWidget(self._hint)
        layout.addWidget(self._list, 1)
        layout.addWidget(self._detail)
        layout.addWidget(buttons)
        self._refill()

    @property
    def changed(self) -> bool:
        """Whether the project asks for other features than when this opened."""
        return self._project.feature_state != self._opened_with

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
        self._rows = rows
        self._list.setEnabled(True)
        self._list.blockSignals(True)
        self._list.clear()
        for row in self._rows:
            item = QListWidgetItem(_title(row))
            item.setData(_ID_ROLE, row.feature.id)
            flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            if not row.movable:
                # The tick goes, not the row: selecting it is how the reason
                # is read.
                flags &= ~Qt.ItemFlag.ItemIsUserCheckable
                item.setToolTip("\n".join(limit.reason for limit in row.limits))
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

    def _current_id(self) -> str | None:
        item = self._list.currentItem()
        return None if item is None else item.data(_ID_ROLE)

    def _describe(self) -> None:
        """Say what the selected feature is, then what is true of it in this
        project: a build it is waiting on, and what holds its switch."""
        row = next(r for r in self._rows if r.feature.id == self._current_id())
        lines = [row.feature.name, *row.feature.described]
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

    def _toggled(self, item: QListWidgetItem) -> None:
        """Switch the feature whose box was ticked. Every way out redraws the
        rows from the project, which puts a refused tick back."""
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
        self._list.setEnabled(False)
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
        # Waits for a switch in flight, so :attr:`changed` reads what it did.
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
        pending files, until closed; whether the set it asks for changed."""
        dialog = cls(project, parent, pending)
        dialog.exec()
        return dialog.changed
