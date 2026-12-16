"""The dialogs a project is chosen or made in.

Each has an ``ask`` classmethod that runs it modally and hands back the
answer; tests build the dialog directly and drive it, or replace ``ask``.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFile, Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.project import NAME_PATTERN, Listed, projects_root, valid_name
from shiny_egg.ui.messages import confirm, ok_cancel_box, show_folder, warn

#: What the name box asks for, in the words the rule is written in.
NAME_RULE = (
    "Lowercase letters, digits, '-' and '_', starting with a letter or digit. "
    "No spaces."
)

#: Where a chooser row keeps the project's folder.
ROOT_ROLE = Qt.ItemDataRole.UserRole
#: Where a chooser row keeps why its project cannot be opened, or ``""``.
PROBLEM_ROLE = Qt.ItemDataRole.UserRole + 1

#: The chooser's heading, with projects listed and without.
WHICH = "Which project do you want to open?"
NONE_YET = "There are no projects yet. Click New Project to make one."


def move_to_trash(folder: Path) -> bool:
    """Move ``folder`` to the system trash. ``False`` if it could not be.
    The one place a project is deleted, so tests replace it."""
    return QFile.moveToTrash(str(folder))


def reveal_projects(parent: QWidget | None) -> None:
    """Show the projects folder in the desktop's file manager, making it first
    (it is otherwise made with the first project), and say so if it could not
    be shown."""
    show_folder(
        projects_root(),
        "projects folder",
        lambda message, detail: warn(parent, message, detail),
    )


class NameDialog(QDialog):
    """Ask what a new project is called.

    The name is the folder's, so it is checked as it is typed: against the
    model's rule and against what is already in ``root``, with the reason
    shown and Create disabled until the name is usable.
    """

    def __init__(self, root: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - New Project")
        self.setModal(True)
        self._root = root

        self._name = QLineEdit()
        self._name.textChanged.connect(self._check)
        self._hint = QLabel(NAME_RULE)
        self._hint.setWordWrap(True)

        self._buttons = ok_cancel_box(self, "Create")

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Name your project:"))
        layout.addWidget(self._name)
        layout.addWidget(self._hint)
        layout.addWidget(self._buttons)
        self._check("")

    @property
    def name(self) -> str:
        return self._name.text().strip()

    def set_name(self, name: str) -> None:
        self._name.setText(name)

    @property
    def problem(self) -> str:
        """Why the name typed cannot be used, or ``""``."""
        name = self.name
        if not name:
            return NAME_RULE
        if NAME_PATTERN.match(name) is None:
            return f"{name!r} cannot be used as a project name. {NAME_RULE}"
        if not valid_name(name):
            return f"{name!r} is reserved by Windows and cannot be used."
        if (self._root / name).exists():
            return f"There is already a project or folder called {name!r}."
        return ""

    def _check(self, _text: str) -> None:
        problem = self.problem
        self._hint.setText(problem or NAME_RULE)
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not problem)

    def accept(self) -> None:  # noqa: D102 - Qt override
        # Return reaches here without passing the disabled button.
        if not self.problem:
            super().accept()

    @classmethod
    def ask(cls, root: Path, parent: QWidget | None = None) -> str | None:
        """The name typed, or ``None`` if cancelled."""
        dialog = cls(root, parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.name


class ChooseProjectDialog(QDialog):
    """Pick the project to work in, or ask for a new one.

    Shown whenever no project is open, so its dismiss button is **Quit**:
    there is no answer that leaves the editor running without a project. A
    project that cannot be opened is listed greyed, with the reason as its
    tooltip; it can be selected and deleted, never opened. Delete moves the
    selected project's folder to the system trash, once confirmed.
    """

    def __init__(
        self,
        found: list[Listed],
        current: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Choose a Project")
        self.setModal(True)
        #: The folder chosen, once one has been.
        self.chosen: Path | None = None
        #: Whether New Project was the answer instead.
        self.wants_new = False

        self._list = QListWidget()
        for listed in found:
            item = QListWidgetItem(listed.name)
            item.setData(ROOT_ROLE, listed.root)
            item.setData(PROBLEM_ROLE, listed.problem)
            if listed.problem:
                item.setText(f"{listed.name} (cannot be opened)")
                item.setForeground(
                    self.palette().brush(
                        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text
                    )
                )
                item.setToolTip(listed.problem)
            self._list.addItem(item)
        self._list.setCurrentRow(self._start_on(found, current))
        self._list.itemDoubleClicked.connect(self.accept)

        new = QPushButton("New Project...")
        new.clicked.connect(self._new)
        self._delete_button = QPushButton("Delete...")
        self._delete_button.setAutoDefault(False)
        self._delete_button.clicked.connect(self._delete)
        folder = QPushButton("Open Projects Folder")
        folder.setToolTip(str(projects_root()))
        folder.setAutoDefault(False)
        folder.clicked.connect(lambda: reveal_projects(self))

        self._buttons = ok_cancel_box(self, "Open")
        self._buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Quit")
        self._buttons.addButton(new, QDialogButtonBox.ButtonRole.ActionRole)
        self._buttons.addButton(
            self._delete_button, QDialogButtonBox.ButtonRole.ActionRole
        )
        self._buttons.addButton(folder, QDialogButtonBox.ButtonRole.HelpRole)
        self._list.currentRowChanged.connect(lambda _row: self._sync())
        self._heading = QLabel()
        self._sync()

        layout = QVBoxLayout(self)
        layout.addWidget(self._heading)
        layout.addWidget(self._list)
        layout.addWidget(self._buttons)

    @staticmethod
    def _openable(item: QListWidgetItem | None) -> bool:
        return item is not None and not item.data(PROBLEM_ROLE)

    def _start_on(self, found: list[Listed], current: str | None) -> int:
        """The row last worked in if it can be opened, else the first that
        can, else none."""
        rows = [
            row
            for row in range(self._list.count())
            if self._openable(self._list.item(row))
        ]
        remembered = [row for row in rows if found[row].name == current]
        return (remembered or rows or [-1])[0]

    def _sync(self) -> None:
        """Open and Delete, and the heading, after the list or its selection
        changed."""
        item = self._list.currentItem()
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            self._openable(item)
        )
        self._delete_button.setEnabled(item is not None)
        self._heading.setText(WHICH if self._list.count() else NONE_YET)

    def _delete(self) -> None:
        """Move the selected project's folder to the trash, once confirmed,
        and take its row out; the next row down is selected, or the last."""
        row = self._list.currentRow()
        folder: Path = self._list.item(row).data(ROOT_ROLE)
        if not self._confirm(
            f"Delete the project {folder.name}?",
            f"Its folder, {folder}, and everything in it are moved to the "
            "system trash.",
        ):
            return
        if not move_to_trash(folder):
            self._alert(
                f"The project {folder.name} could not be moved to the trash.",
                str(folder),
            )
            return
        self._list.takeItem(row)
        self._list.setCurrentRow(min(row, self._list.count() - 1))
        self._sync()

    def _new(self) -> None:
        self.wants_new = True
        super().accept()

    def accept(self) -> None:  # noqa: D102 - Qt override
        # Return and a double click arrive without passing the Open button.
        item = self._list.currentItem()
        if not self._openable(item):
            return
        self.chosen = item.data(ROOT_ROLE)
        super().accept()

    # -- modals, one method each so tests can replace them -------------------

    def _confirm(self, message: str, detail: str) -> bool:
        return confirm(self, message, detail, "Delete")

    def _alert(self, message: str, detail: str) -> None:
        warn(self, message, detail)

    @classmethod
    def ask(
        cls,
        found: list[Listed],
        current: str | None = None,
        parent: QWidget | None = None,
    ) -> Path | bool | None:
        """The folder to open, ``True`` for a new project, ``None`` to quit."""
        dialog = cls(found, current, parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return True if dialog.wants_new else dialog.chosen
