"""The Search dock: every use of an object or sprite in the project's levels.

One field finds the thing by name or ID among the objects, the extended
objects and the sprites, labelled as the lists label them. The results are a
tree: a row per level that uses it, named as its tab is and counting its
uses, the current tab's level first and in bold, and under each a row per
use with its cell. Activating a use opens its level and selects that record;
activating a level opens it and selects every use there
(:meth:`~shiny_egg.ui.level_pane.LevelPane.reveal`).

The uses are :class:`~shiny_egg.uses.UseIndex`'s, of the project as Save
would leave it, read through the pane's
:attr:`~shiny_egg.ui.level_pane.LevelPane.project_levels`, and follow it: an
edit, a save, a level deleted or restored,
another project or another set of features is found again once the events
of the moment are handled; a nickname set or removed renames the rows at
once. ``docs/editor/search.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import groupby

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.nicknames import long_name, short_name
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.searchable_combo import SearchableComboBox
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.uses import Target, Use, UseIndex, UseKind, offered
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace

#: The field is at least as wide as this needs.
SAMPLE = "Ext $00  A name of some length"
PLACEHOLDER = "Find an object or sprite"
FIELD_TIP = (
    "Every use of an object or sprite in the project's levels, by name or ID."
    " Shift+click a row of the object or sprite list to find it."
)
NOT_USED = "Not used"
UNBUILT = "Objects are found once the project is built."

#: A row's level, and for a use the record's index in its stream.
_LEVEL = Qt.ItemDataRole.UserRole
_INDEX = Qt.ItemDataRole.UserRole + 1


def summary(found: Sequence[Use]) -> str:
    """The line over the results: ``12 uses in 3 levels``, or
    :data:`NOT_USED`."""
    if not found:
        return NOT_USED
    levels = len({use.level for use in found})
    return f"{quantity(len(found), 'use')} in {quantity(levels, 'level')}"


class SearchPanel(QWidget):
    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pane = pane
        self._index: UseIndex | None = None
        self._target: Target | None = None
        #: What the tree was last built from: the target, its uses, the
        #: current tab's level, the stage map and the nicknames.
        self._shown: tuple | None = None
        #: The target of each row of the field; ``None`` for a heading.
        self._targets: list[Target | None] = []
        self.field = SearchableComboBox(SAMPLE)
        self.field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.field.setPlaceholderText(PLACEHOLDER)
        self.field.setToolTip(FIELD_TIP)
        for kind, targets in groupby(offered(), key=lambda target: target.kind):
            self._add_heading(kind)
            for target in targets:
                self._add(target)
        self.field.activated.connect(lambda row: self.search(self._targets[row]))
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)
        self.tree.itemActivated.connect(lambda item: self._activated(item, True))
        # A use shows on a click: stepping through them is the point.
        self.tree.itemClicked.connect(
            lambda item: self._activated(item, False) if item.parent() else None
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.field)
        layout.addWidget(self.summary)
        layout.addWidget(self.tree)
        # Stepping through the uses, and which of them the current row is.
        self.previous = QPushButton("Previous")
        self.previous.setToolTip("Go to the use before the current row's")
        self.previous.clicked.connect(lambda: self.step(-1))
        self.next = QPushButton("Next")
        self.next.setToolTip("Go to the use after the current row's")
        self.next.clicked.connect(lambda: self.step(1))
        self.place = QLabel()
        self.place.setAlignment(Qt.AlignmentFlag.AlignCenter)
        steps = QHBoxLayout()
        steps.addWidget(self.previous)
        steps.addWidget(self.place, 1)
        steps.addWidget(self.next)
        layout.addLayout(steps)
        self.tree.currentItemChanged.connect(lambda: self._count())
        #: Follows the workspace's changes, and finds the results again once
        #: a burst of them settles: an edit stages two files.
        self._following = WorkspaceFollower(self, self.refresh)
        pane.level_changed.connect(self._following.later)
        pane.workspace_set.connect(self._follow_pane)
        pane.nicknames_changed.connect(self.refresh)
        self.refresh()

    @property
    def target(self) -> Target | None:
        return self._target

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Follow ``workspace``'s changes, and no longer the one before's.
        What is searched is the pane's workspace, once the pane has it
        (:meth:`_follow_pane`)."""
        later = self._following.later
        self._following.follow(workspace, changed=later, inputs_changed=later)

    def _follow_pane(self) -> None:
        """Search the pane's workspace through its reader of the level files;
        with none, the panel is disabled and empty."""
        files = self._pane.project_levels
        self._index = None if files is None else UseIndex(files)
        self.refresh()

    def search(self, target: Target) -> None:
        """Show every use of ``target``."""
        if target not in self._targets:
            # Not offered: a sprite the catalog lacks, from a file written
            # elsewhere.
            self._add(target)
        self.field.setCurrentIndex(self._targets.index(target))
        self._target = target
        self.refresh()

    def start(self) -> None:
        """Give the field the keyboard and open it, to type a name or ID."""
        self.field.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.field.showPopup()

    # -- the results -----------------------------------------------------------

    def refresh(self) -> None:
        """Find the target's uses again and show them, the tree built again
        only when they, the current level or the levels' names changed."""
        self._following.cancel()
        self.setEnabled(self._index is not None)
        found = (
            None
            if self._index is None or self._target is None
            else self._index.uses(self._target)
        )
        pane = self._pane
        shown = (self._target, found, pane.level, pane.stage_map, pane.nicknames)
        if shown == self._shown:
            return
        fresh = self._shown is None or self._shown[0] != self._target
        self._shown = shown
        if found is None:
            # No project, nothing sought, or objects before the first build.
            self.tree.clear()
            self._count()
            unbuilt = self._index is not None and self._target is not None
            self.summary.setText(UNBUILT if unbuilt else "")
            return
        self.summary.setText(summary(found))
        self._fill(found, fresh)

    def _fill(self, found: Sequence[Use], fresh: bool) -> None:
        """Build the tree from ``found``: kept as it was, the levels expanded,
        the row current and the scroll, unless it is of a new target."""
        tree = self.tree
        expanded: set[int] = set()
        current: tuple[int, int | None] | None = None
        scroll = 0
        if not fresh:
            for row in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(row)
                if item.isExpanded():
                    expanded.add(item.data(0, _LEVEL))
            if tree.currentItem() is not None:
                current = _key(tree.currentItem())
            scroll = tree.verticalScrollBar().value()
        tree.setUpdatesEnabled(False)
        try:
            tree.clear()
            by_level: dict[int, list[Use]] = {}
            for use in found:
                by_level.setdefault(use.level, []).append(use)
            levels = sorted(by_level, key=self._order)
            if fresh and len(levels) == 1:
                expanded = set(levels)
            noun = "sprite" if self._target.sprite else "object"
            stage_map = self._pane.stage_map
            nicknames = self._pane.nicknames
            for level in levels:
                uses = by_level[level]
                name = short_name(stage_map, nicknames, level)
                row = QTreeWidgetItem([f"{name}  ({len(uses)})"])
                row.setData(0, _LEVEL, level)
                tip = long_name(stage_map, nicknames, level)
                if level == self._pane.level:
                    font = row.font(0)
                    font.setBold(True)
                    row.setFont(0, font)
                    tip += "\nThe current tab's level"
                row.setToolTip(0, tip)
                for use in uses:
                    child = QTreeWidgetItem(
                        [f"Cell {use.x}, {use.y}   index {use.index}"]
                    )
                    child.setData(0, _LEVEL, level)
                    child.setData(0, _INDEX, use.index)
                    child.setToolTip(
                        0, f"Record {use.index} of the level's {noun} stream"
                    )
                    row.addChild(child)
                tree.addTopLevelItem(row)
                row.setExpanded(level in expanded)
                if current is not None and current[0] == level:
                    tree.setCurrentItem(_found(row, current[1]) or row)
            tree.doItemsLayout()
            tree.verticalScrollBar().setValue(scroll)
        finally:
            tree.setUpdatesEnabled(True)
        self._count()

    def _order(self, level: int) -> tuple:
        """By stage as the picker lists them, then the levels no stage
        reaches by ID. Going to a use does not move it: the order is the one
        :meth:`step` walks."""
        stage_map = self._pane.stage_map
        held = stage_map.stages_of(level)
        place = stage_map.stages.index(held[0]) if held else len(stage_map.stages)
        return place, level

    @property
    def rows(self) -> list[str]:
        """The tree's rows as shown, a use indented under its level."""
        found = []
        for row in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(row)
            found.append(item.text(0))
            found += [f"  {item.child(at).text(0)}" for at in range(item.childCount())]
        return found

    # -- going to a use --------------------------------------------------------

    def _uses(self) -> list[QTreeWidgetItem]:
        """The use rows, in the tree's order."""
        tree = self.tree
        levels = [tree.topLevelItem(row) for row in range(tree.topLevelItemCount())]
        return [row.child(at) for row in levels for at in range(row.childCount())]

    def _count(self) -> None:
        """Say which use the current row is, of how many, and offer the
        steps while there is a use to go to."""
        uses = self._uses()
        current = self.tree.currentItem()
        at = str(uses.index(current) + 1) if current in uses else "–"
        self.place.setText(f"{at} / {len(uses)}" if uses else "")
        self.previous.setEnabled(bool(uses))
        self.next.setEnabled(bool(uses))

    def step(self, by: int) -> None:
        """Go to the use ``by`` after the current row's, round the ends, as
        a double-click on it does. From a level's row or none, forward is to
        the first use and back to the last."""
        uses = self._uses()
        current = self.tree.currentItem()
        if current in uses:
            at = (uses.index(current) + by) % len(uses)
        else:
            at = 0 if by > 0 else len(uses) - 1
        self.tree.setCurrentItem(uses[at])
        self.tree.scrollToItem(uses[at])
        self._activated(uses[at], True)

    def _activated(self, item: QTreeWidgetItem, actual: bool) -> None:
        """Open the row's level and select its use, or all its uses there;
        with ``actual``, at actual size with the first in the middle."""
        level = item.data(0, _LEVEL)
        if item.parent() is None:
            indexes = [
                item.child(at).data(0, _INDEX) for at in range(item.childCount())
            ]
        else:
            indexes = [item.data(0, _INDEX)]
        sprite = self._target.sprite
        self._pane.reveal(
            level, () if sprite else indexes, indexes if sprite else (), actual
        )

    # -- the field -------------------------------------------------------------

    def _add_heading(self, kind: UseKind) -> None:
        self.field.add_category(kind.value)
        self._targets.append(None)

    def _add(self, target: Target) -> None:
        self.field.addItem(target.named)
        self._targets.append(target)


def _key(item: QTreeWidgetItem) -> tuple[int, int | None]:
    """A row by its level and, for a use, its index."""
    return item.data(0, _LEVEL), item.data(0, _INDEX)


def _found(row: QTreeWidgetItem, index: int | None) -> QTreeWidgetItem | None:
    """The use of ``row`` at ``index``; ``None`` for the level's own row or a
    use no longer there."""
    for at in range(row.childCount()):
        if row.child(at).data(0, _INDEX) == index:
            return row.child(at)
    return None
