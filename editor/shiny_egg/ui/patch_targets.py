"""What Project > Patches asks of a level, game-mode or sprite patch:
New...'s name, kind and targets, and Targets...' new targets for one already
made.

Both are a list of the targets the kind may name
(:func:`shiny_egg.patches.target_choices`), filtered by what is typed, and
for sprite code to the project's custom sprites by a switch, and an OK that
needs a target chosen: checked for level and game-mode code, selected for
sprite code, which is one sprite's (:data:`yi_tools.patches.ONE_TARGET`). A
selected row the filters hide is no longer chosen.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, patches
from shiny_egg.project import Project
from shiny_egg.text_search import holds_words
from shiny_egg.ui.messages import answered, filter_line, note, ok_cancel_box
from yi_tools.patches import GAMEMODE, KINDS, LEVEL, ONE_TARGET, SPRITE

#: The item data slot holding the target.
_TARGET_ROLE = Qt.ItemDataRole.UserRole

#: What the list says it holds, by kind.
_PROMPTS = {
    LEVEL: "Runs in the checked levels:",
    GAMEMODE: "Runs in the checked game modes:",
    SPRITE: "Code for the selected sprite:",
}
#: The switch that keeps the sprite list to the project's custom sprites.
CUSTOM_ONLY = "Custom sprites"
#: The kinds New... offers, in order.
OFFERED = ("", *KINDS)


class TargetList(QWidget):
    """The targets of one kind, checked as a patch names them, filtered by
    the words typed and, for sprite code, to the custom sprites."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.prompt = note()
        self.filter = filter_line("Filter")
        self.filter.textChanged.connect(lambda _text: self._filtered())
        self.custom_only = QCheckBox(CUSTOM_ONLY)
        self.custom_only.setToolTip("Show only this project's custom sprites.")
        self.custom_only.toggled.connect(lambda _on: self._filtered())
        self.list = QListWidget()
        self._single = False
        #: The custom sprites the switch keeps to; none but for sprite code.
        self._custom: frozenset[int] = frozenset()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.prompt)
        filters = QHBoxLayout()
        filters.addWidget(self.filter, 1)
        filters.addWidget(self.custom_only)
        layout.addLayout(filters)
        layout.addWidget(self.list, 1)

    def fill(
        self,
        kind: str,
        choices: Sequence[tuple[int, str]],
        ticked: Iterable[int],
        custom: Collection[int] = (),
    ) -> None:
        """Show ``choices`` for ``kind``, ``ticked`` checked, or for a kind of
        one target the first of them selected; the first is scrolled to,
        where the filters show it.
        For sprite code, ``custom`` is the project's custom sprites, which
        the switch keeps the list to: on to start with while there are any
        and ``ticked`` names none other, off and disabled without."""
        on = set(ticked)
        self._single = kind in ONE_TARGET
        self._custom = frozenset(custom) if kind == SPRITE else frozenset()
        self.custom_only.setVisible(kind == SPRITE)
        self.custom_only.setEnabled(bool(self._custom))
        self.custom_only.blockSignals(True)
        self.custom_only.setChecked(bool(self._custom) and on <= self._custom)
        self.custom_only.blockSignals(False)
        self.prompt.setText(_PROMPTS[kind])
        self.list.clear()
        first = None
        for target, text in choices:
            item = QListWidgetItem(text)
            item.setData(_TARGET_ROLE, target)
            if not self._single:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Checked if target in on else Qt.CheckState.Unchecked
                )
            self.list.addItem(item)
            if first is None and target in on:
                first = item
        self._filtered()
        if first is not None and not first.isHidden():
            self.list.setCurrentItem(first)
            self.list.scrollToItem(first)

    def chosen(self) -> tuple[int, ...]:
        """The targets checked, ascending; for a kind of one target, the one
        selected."""
        if self._single:
            item = self.list.currentItem()
            return () if item is None else (item.data(_TARGET_ROLE),)
        return tuple(
            self.list.item(row).data(_TARGET_ROLE)
            for row in range(self.list.count())
            if self.list.item(row).checkState() == Qt.CheckState.Checked
        )

    def _filtered(self) -> None:
        """Hide the rows the filters leave out; a selected one among them is
        no longer chosen."""
        text = self.filter.text()
        custom_only = self.custom_only.isChecked()
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(
                not holds_words(item.text(), text)
                or (custom_only and item.data(_TARGET_ROLE) not in self._custom)
            )
        current = self.list.currentItem()
        if current is not None and current.isHidden():
            self.list.setCurrentItem(None)


@dataclass(frozen=True)
class NewPatch:
    """What New... was answered."""

    name: str
    #: ``""`` for a plain patch, else a kind of :data:`yi_tools.patches.KINDS`.
    kind: str
    targets: tuple[int, ...]


class NewPatchDialog(QDialog):
    """A new patch's name and kind and, for level or game-mode code, its
    targets; ``level``, the level being edited, is checked to start with."""

    def __init__(
        self, project: Project, level: int | None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - New Patch")
        self.setMinimumSize(420, 480)
        self._project = project
        self._level = level
        #: Each kind's targets, once read; and what was checked of each.
        self._choices: dict[str, tuple[tuple[int, str], ...]] = {}
        self._ticked: dict[str, tuple[int, ...]] = {
            LEVEL: () if level is None else (level,),
            GAMEMODE: (),
            SPRITE: (),
        }
        self._shown = ""
        self.name = QLineEdit()
        self.name.textChanged.connect(lambda _text: self._sync())
        self.kinds = QButtonGroup(self)
        kinds = QHBoxLayout()
        for at, kind in enumerate(OFFERED):
            button = QRadioButton(patches.KIND_NAMES[kind])
            self.kinds.addButton(button, at)
            kinds.addWidget(button)
        kinds.addStretch()
        self.kinds.button(0).setChecked(True)
        self.kinds.idToggled.connect(lambda _at, on: on and self._kind_chosen())
        self.targets = TargetList()
        self.targets.list.itemChanged.connect(lambda _item: self._sync())
        self.targets.list.currentItemChanged.connect(lambda *_: self._sync())
        self.targets.setVisible(False)
        self._buttons = ok_cancel_box(self, "Create")
        form = QFormLayout()
        form.addRow("&Name:", self.name)
        form.addRow("Kind:", kinds)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.targets, 1)
        layout.addStretch()
        layout.addWidget(self._buttons)
        self._sync()

    @property
    def kind(self) -> str:
        return OFFERED[self.kinds.checkedId()]

    def kind_button(self, kind: str) -> QRadioButton:
        return self.kinds.button(OFFERED.index(kind))

    def choose_kind(self, kind: str) -> None:
        self.kind_button(kind).setChecked(True)

    def _kind_chosen(self) -> None:
        if self._shown:
            self._ticked[self._shown] = self.targets.chosen()
        kind = self._shown = self.kind
        if kind:
            if kind not in self._choices:
                self._choices[kind] = patches.target_choices(
                    self._project, kind, self._ticked[kind]
                )
            self.targets.list.blockSignals(True)
            self.targets.fill(
                kind,
                self._choices[kind],
                self._ticked[kind],
                patches.custom_ids(self._project),
            )
            self.targets.list.blockSignals(False)
        self.targets.setVisible(bool(kind))
        self._sync()

    def _sync(self) -> None:
        ready = bool(self.name.text().strip()) and (
            not self.kind or bool(self.targets.chosen())
        )
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(ready)

    @property
    def answer(self) -> NewPatch:
        kind = self.kind
        return NewPatch(
            self.name.text().strip(), kind, self.targets.chosen() if kind else ()
        )

    @classmethod
    def ask(
        cls, project: Project, level: int | None, parent: QWidget | None = None
    ) -> NewPatch | None:
        dialog = cls(project, level, parent)
        return answered(dialog, lambda: dialog.answer)


class TargetsDialog(QDialog):
    """New targets for a level, game-mode or sprite patch."""

    def __init__(
        self, project: Project, patch: patches.ProjectPatch, parent: QWidget | None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Targets of {patch.name}")
        self.setMinimumSize(420, 480)
        kind, held = patch.header.kind, patch.header.targets
        self.targets = TargetList()
        self.targets.fill(
            kind,
            patches.target_choices(project, kind, held),
            held,
            patches.custom_ids(project),
        )
        self.targets.list.itemChanged.connect(lambda _item: self._sync())
        self.targets.list.currentItemChanged.connect(lambda *_: self._sync())
        self._buttons = ok_cancel_box(self)
        layout = QVBoxLayout(self)
        layout.addWidget(self.targets, 1)
        layout.addWidget(self._buttons)
        self._sync()

    def _sync(self) -> None:
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            bool(self.targets.chosen())
        )

    @classmethod
    def ask(
        cls, project: Project, patch: patches.ProjectPatch, parent: QWidget | None
    ) -> tuple[int, ...] | None:
        dialog = cls(project, patch, parent)
        return answered(dialog, dialog.targets.chosen)
