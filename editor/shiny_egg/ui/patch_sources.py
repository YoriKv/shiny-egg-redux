"""What Project > Patches adds from elsewhere: the catalog's chooser, and
the import job that converts files against the stock cartridge, which is
built the first time (:mod:`shiny_egg.stock_build`).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, patches
from shiny_egg.build import BuildError
from shiny_egg.project import Project, ProjectError
from shiny_egg.stock_build import stock, stock_seconds
from shiny_egg.ui.editor_settings_dialog import preferences as editor_preferences
from shiny_egg.ui.job_dialog import JobDialog
from shiny_egg.ui.messages import answered
from shiny_egg.wording import quantity
from yi_tools.patches import PatchError
from yi_tools.progress import Meter

#: The item data slot holding the patch's id.
_ID_ROLE = Qt.ItemDataRole.UserRole

#: What converting a file may be refused with.
REFUSALS = (PatchError, ProjectError, OSError)


@dataclass(frozen=True)
class ImportOutcome:
    path: Path
    #: The patch it became, or why it did not.
    result: patches.Arrived | str


class ImportDialog(JobDialog):
    """Importing files on a thread: the stock cartridge built where it must
    be, then each file converted, an ``.ips`` in ``headers`` with that
    answer. A file that will not convert is an outcome; only the stock build
    failing fails the job."""

    refusal = BuildError

    def __init__(
        self,
        project: Project,
        paths: Sequence[Path],
        headers: dict[Path, bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            QDialogButtonBox.StandardButton.Close,
            "Importing Patches",
            f"Converting {quantity(len(paths), 'file')} against the original "
            f"game. The first time, it is built first, which takes longer.",
            parent,
        )
        self._project = project
        self._paths = tuple(paths)
        self._headers = dict(headers)
        #: How many assembler passes run at once, as Editor Settings says.
        self._workers = editor_preferences().build_processes

    def work(self, on_progress: Callable[[str], None]) -> list[ImportOutcome]:
        # About a second a file.
        stages = {"stock": stock_seconds(), "files": len(self._paths)}
        meter = Meter(on_progress, stages)
        found = stock(self._project, meter.within("stock"), self._workers)
        outcome = []
        for at, path in enumerate(self._paths):
            meter.at("files", f"Converting {path.name}", at / len(self._paths))
            try:
                result: patches.Arrived | str = patches.import_file(
                    self._project, path, found, self._headers.get(path)
                )
            except REFUSALS as error:
                result = str(error)
            outcome.append(ImportOutcome(path, result))
        return outcome

    def show_failure(self, message: str, error: Exception) -> None:
        self._say(f"The original game could not be built.\n\n{message}")

    @classmethod
    def run(
        cls,
        project: Project,
        paths: Sequence[Path],
        headers: dict[Path, bool],
        parent: QWidget | None = None,
    ) -> list[ImportOutcome] | None:
        """Import ``paths``, an ``.ips`` in ``headers`` with that answer: each
        one's outcome, or ``None`` if the stock build failed and the failure
        has been read."""
        return cls(project, paths, headers, parent).outcome_of_run()


#: A catalog row already in the project: its title's mark.
ADDED_MARK = "(added)"


class CatalogDialog(QDialog):
    """The patches that come with Shiny Egg, by category, each described;
    one the project already holds is shown added and cannot be chosen."""

    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Add from Catalog")
        self.setMinimumSize(480, 400)
        self._by_id: dict[str, patches.CatalogPatch] = {}
        self._tree = QTreeWidget()
        self._tree.setHeaderHidden(True)
        for category, found in patches.catalog(project).items():
            group = QTreeWidgetItem([category])
            group.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self._tree.addTopLevelItem(group)
            for patch in found:
                added = patches.has(project, patch.id)
                item = QTreeWidgetItem(
                    [f"{patch.name}  {ADDED_MARK}" if added else patch.name]
                )
                item.setData(0, _ID_ROLE, patch.id)
                item.setToolTip(0, patch.header.description)
                if added:
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                group.addChild(item)
                self._by_id[patch.id] = patch
            group.setExpanded(True)
        self._tree.currentItemChanged.connect(lambda *_: self._describe())
        self._tree.itemDoubleClicked.connect(lambda *_: self._accept_chosen())
        self._detail = QLabel()
        self._detail.setTextFormat(Qt.TextFormat.PlainText)
        self._detail.setWordWrap(True)
        self._detail.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        self._buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self._add = self._buttons.addButton(
            "Add", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self._buttons.accepted.connect(self._accept_chosen)
        self._buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self._tree, 1)
        layout.addWidget(self._detail)
        layout.addWidget(self._buttons)
        self._describe()

    @property
    def chosen(self) -> patches.CatalogPatch | None:
        """The selected patch, when it can be added."""
        item = self._tree.currentItem()
        if item is None or not item.flags() & Qt.ItemFlag.ItemIsSelectable:
            return None
        return self._by_id.get(item.data(0, _ID_ROLE))

    def select(self, patch_id: str) -> None:
        for item in self._tree.findItems(
            "*", Qt.MatchFlag.MatchWildcard | Qt.MatchFlag.MatchRecursive
        ):
            if item.data(0, _ID_ROLE) == patch_id:
                self._tree.setCurrentItem(item)

    def _describe(self) -> None:
        item = self._tree.currentItem()
        patch = None if item is None else self._by_id.get(item.data(0, _ID_ROLE))
        self._add.setEnabled(self.chosen is not None)
        if patch is None:
            self._detail.setText("")
            return
        lines = [patch.name]
        if patch.header.author:
            lines.append(f"By: {patch.header.author}")
        if patch.header.description:
            lines.append(patch.header.description)
        if self.chosen is None:
            lines.append("Already in this project.")
        self._detail.setText("\n\n".join(lines))

    def _accept_chosen(self) -> None:
        if self.chosen is not None:
            self.accept()

    @classmethod
    def choose(
        cls, project: Project, parent: QWidget | None = None
    ) -> patches.CatalogPatch | None:
        dialog = cls(project, parent)
        return answered(dialog, lambda: dialog.chosen)
