"""Project > Patches: the project's own asar patches, ticked, ordered, added.

A view over :mod:`shiny_egg.patches` that writes through as it is used: the
manifest and the files of ``patches/`` are the state, so there is no OK and
Cancel. Patches are edited outside it, so the list is read again from disk
whenever the dialog is activated.

**A level, game-mode or sprite patch** is made by New..., which asks its
kind and targets (:mod:`shiny_egg.ui.patch_targets`), and retargeted by
Targets...;
its row names its targets and the pane its entry points. What a build would
refuse of a patch on its own (:attr:`shiny_egg.patches.ProjectPatch.problem`)
marks its row before any build.

What the main window reads afterwards is :attr:`PatchesDialog.applied_changed`:
whether what the built cartridge holds would change -- a toggle, a move that
changes the enabled order, removing an enabled patch, adding from the catalog
-- which makes closing the dialog a build.

**Conflicts are the last build's** (:func:`shiny_egg.patches.last_build`),
read off the UI thread (:class:`~shiny_egg.ui.reader.Reader`) since the symbol
file is megabytes; the rows they involve are marked and the pane says where.
While the project applies other than that build did, the pane says they are
checked at the next build instead.

**An import converts against the stock cartridge**, which is built the first
time (:mod:`shiny_egg.stock_build`): it runs in an :class:`ImportDialog`, a
:class:`~shiny_egg.ui.job_dialog.JobDialog`. An ``.ips`` that does not tell
whether it was made for a headered ROM is asked about before it starts.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, layer1_changers, patches, sprite_catalog
from shiny_egg.levels import level_ids
from shiny_egg.nicknames import id_label
from shiny_egg.project import Project, ProjectError
from shiny_egg.ui.messages import (
    choose,
    close_box,
    failure_text,
    note,
    push_button,
    show_folder,
)
from shiny_egg.ui.patch_sources import CatalogDialog, ImportDialog, ImportOutcome
from shiny_egg.ui.patch_targets import NewPatch, NewPatchDialog, TargetsDialog
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.settings import load_folder_setting, save_folder_setting
from shiny_egg.ui.write_through import PROBLEM_MARK, WriteThroughDialog
from shiny_egg.wording import quantity
from yi_tools.patch_conflicts import PatchConflict
from yi_tools.patches import LEVEL, NEW_SPECIAL_SPRITE_IDS, SPRITE, PatchError

#: The item data slot holding the patch's id.
_ID_ROLE = Qt.ItemDataRole.UserRole

#: The folder the last import was chosen from.
IMPORT_KEY = "patches/import-folder"
IMPORT_FILTER = "Patches (*.asm *.ips *.bps)"

#: What a change to the folder or the manifest may be refused with.
REFUSALS = (PatchError, ProjectError, OSError)

#: A row in a conflict: its title's mark.
CONFLICT_MARK = "(conflicts)"
#: The pane, while the last build no longer describes what applies.
UNCHECKED = "Which patches write the same bytes is checked at the next build."
#: Why an ``.ips`` whose header question was cancelled is not imported.
UNANSWERED = "not imported: no answer to whether it was made for a headered ROM"
#: The header question's buttons, in :meth:`PatchesDialog._ask_header`'s order.
HEADER_ACTIONS = ("Headered", "No header")

#: The pane with no patch in the folder.
EMPTY = (
    "This project has no patches. New makes one, Import converts an .asm, .ips "
    "or .bps, and Add from Catalog copies one that comes with Shiny Egg."
)


def conflict_line(conflict: PatchConflict, chosen: str, names: dict[str, str]) -> str:
    """One conflict of ``chosen``'s, as the pane says it."""
    others = " and ".join(names.get(i, i) for i in conflict.patches if i != chosen)
    winner = conflict.patches[-1]
    built = "this patch's" if winner == chosen else f"{names.get(winner, winner)}'s"
    return (
        f"Writes the same bytes as {others} at {conflict.place}, "
        f"{quantity(conflict.length, 'byte')}: {built} are used."
    )


class PatchesDialog(WriteThroughDialog):
    """One project's patches. Construct, ``exec``, then read
    :attr:`applied_changed`; :meth:`run` does all three. ``level``, the level
    being edited, is the one New... offers ticked for level code."""

    def __init__(
        self,
        project: Project,
        parent: QWidget | None = None,
        level: int | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Patches of {project.name}")
        self.setMinimumSize(700, 480)
        self._project = project
        self._level = level
        #: The game modes' descriptions, read when a pane first names one.
        self._modes: dict[int, str] | None = None
        #: The project's levels, read with the rows where a level patch is.
        self._levels: tuple[int, ...] = ()
        #: Whether what the built cartridge holds would change.
        self.applied_changed = False
        self._rows: tuple[patches.ProjectPatch, ...] = ()
        #: The last build's conflicts, once read; ``None`` before or without
        #: a build.
        self._report: patches.ConflictReport | None = None
        #: Whether the project applies what that build did.
        self._current = False
        self._reader = Reader(self)

        hint = QLabel(
            "Checked patches are added to the cartridge at the next build, top "
            "to bottom: where two change the same bytes, the lower one wins."
        )
        hint.setWordWrap(True)
        self._list = QListWidget()
        self._list.itemChanged.connect(self._toggled)
        self._list.currentRowChanged.connect(lambda _row: self._describe())
        self._detail = QLabel()
        self._detail.setTextFormat(Qt.TextFormat.PlainText)
        self._detail.setWordWrap(True)
        self._detail.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        self._strays = note()

        row = QHBoxLayout()
        row.addWidget(push_button("&New...", self.new_patch))
        row.addWidget(push_button("&Import...", self.import_patches))
        row.addWidget(push_button("Add from &Catalog...", self.add_from_catalog))
        self.edit_button = push_button("&Edit", self.edit_patch)
        row.addWidget(self.edit_button)
        self.targets_button = push_button(
            "&Targets...",
            self.retarget_patch,
            "Change the levels, game modes or sprite this code is for",
        )
        row.addWidget(self.targets_button)
        row.addStretch()
        self.up_button = push_button("&Up", lambda: self.move(-1))
        self.down_button = push_button("&Down", lambda: self.move(1))
        self.remove_button = push_button("&Remove", self.remove_patch)
        for button in (self.up_button, self.down_button, self.remove_button):
            row.addWidget(button)

        buttons = close_box(self)
        folder = buttons.addButton(
            "Open &Folder", QDialogButtonBox.ButtonRole.ActionRole
        )
        folder.setAutoDefault(False)
        folder.clicked.connect(self.open_folder)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self._list, 2)
        # An import of a big binary patch notes a line a bank.
        pane = QScrollArea()
        pane.setWidgetResizable(True)
        pane.setFrameShape(QScrollArea.Shape.NoFrame)
        pane.setWidget(self._detail)
        layout.addWidget(pane, 1)
        layout.addWidget(self._strays)
        layout.addLayout(row)
        layout.addWidget(buttons)
        self.refill()
        self._read_report()

    # -- reading -------------------------------------------------------------

    def _read_report(self) -> None:
        project = self._project
        self._reader.ask(
            lambda: patches.last_build(project), self._report_read, self._report_failed
        )

    def _report_read(self, report: patches.ConflictReport | None) -> None:
        # The one reading: its thread is not kept.
        self._reader.close()
        self._report = report
        self.refill()

    def _report_failed(self, error: Exception) -> None:
        self._reader.close()
        self._alert(
            "The last build's patch conflicts could not be read.",
            failure_text(error, REFUSALS),
        )

    def refill(self, select: str | None = None) -> None:
        """Read the patches from disk and draw them, keeping ``select`` (or
        the row that was selected) selected."""
        chosen = select or self.current_id()
        try:
            self._rows = patches.listed(self._project)
            # Read for the rows' notes: a level may be added since.
            self._levels = (
                level_ids(self._project)
                if any(row.header.kind == LEVEL for row in self._rows)
                else ()
            )
            # Asked again at every reading: a patch is edited outside.
            self._current = self._report is not None and patches.as_built(
                self._project, self._rows
            )
        except OSError as error:
            self._rows = ()
            self._alert(
                f"The patches of {self._project.name} could not be read.",
                str(error),
            )
        marked = self._marked()
        nicknames = self._project.nicknames
        self._list.blockSignals(True)
        self._list.clear()
        for row in self._rows:
            title = row.name
            if targets := patches.targets_text(row.header, nicknames):
                title += f"  ({targets})"
            if row.problem:
                title += f"  {PROBLEM_MARK}"
            if row.id in marked:
                title += f"  {CONFLICT_MARK}"
            item = QListWidgetItem(title)
            item.setData(_ID_ROLE, row.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if row.enabled else Qt.CheckState.Unchecked
            )
            self._list.addItem(item)
            if row.id == chosen:
                self._list.setCurrentItem(item)
        self._list.blockSignals(False)
        if self._list.currentRow() < 0 and self._rows:
            self._list.setCurrentRow(0)
        strays = patches.strays(self._project)
        self._strays.setText(
            f"Not used as patches, as a patch's file name may only hold "
            f"lowercase letters, digits, '-' and '_': {', '.join(strays)}"
            if strays
            else ""
        )
        self._strays.setVisible(bool(strays))
        self._describe()

    def _marked(self) -> frozenset[str]:
        if not self._current:
            return frozenset()
        return self._report.in_conflict

    def current_id(self) -> str | None:
        item = self._list.currentItem()
        return None if item is None else item.data(_ID_ROLE)

    def _current_row(self) -> patches.ProjectPatch | None:
        chosen = self.current_id()
        return next((row for row in self._rows if row.id == chosen), None)

    def _describe(self) -> None:
        """Say what the selected patch is, what its import noted, and where it
        writes the same bytes as another."""
        row = self._current_row()
        at = self._list.currentRow()
        self.edit_button.setEnabled(row is not None)
        self.targets_button.setEnabled(row is not None and bool(row.header.kind))
        self.remove_button.setEnabled(row is not None)
        self.up_button.setEnabled(at > 0)
        self.down_button.setEnabled(0 <= at < self._list.count() - 1)
        if row is None:
            self._detail.setText(EMPTY if not self._rows else "")
            return
        header = row.header
        lines = [row.name if row.name == row.id else f"{row.name} ({row.id}.asm)"]
        facts = [
            f"{label}: {value}"
            for label, value in (("By", header.author), ("Category", header.category))
            if value
        ]
        if facts:
            lines.append("\n".join(facts))
        if header.kind:
            lines += self._typed(row)
        elif row.problem:
            lines.append(f"A build fails with it: {row.problem}")
        if header.description:
            lines.append(header.description)
        if header.imports:
            lines.append("\n".join(f"Import: {line}" for line in header.imports))
        lines += self._conflicts(row)
        self._detail.setText("\n\n".join(lines))

    def _typed(self, row: patches.ProjectPatch) -> list[str]:
        """What the pane says of a level, game-mode or sprite patch: its
        targets one a line, its entry points, what a build would refuse,
        the levels it names that the project lacks, and whether the sprite it
        names is a stock sprite's or a stub with no custom sprite."""
        kind, targets = row.header.kind, row.header.targets
        if kind == SPRITE:
            named = [patches.sprite_named(targets[0])]
        elif kind == LEVEL:
            nicknames = self._project.nicknames
            named = [id_label(nicknames, level) for level in targets]
        else:
            if self._modes is None:
                self._modes = patches.game_modes(self._project)
            named = [f"${mode:02X}  {self._modes[mode]}" for mode in targets]
        lines = [
            "\n".join(
                [
                    f"{patches.KIND_NAMES[kind]}, "
                    f"{'of' if kind == SPRITE else 'run in'}:",
                    *named,
                ]
            ),
            patches.entries_text(row),
        ]
        if row.problem:
            lines.append(f"A build fails with it: {row.problem}")
        customs = sprite_catalog.customs()
        if patches.foreign_sprite(row, customs):
            lines.append(
                "No custom sprite in this project has this ID, so a build with "
                "this patch checked fails. Make the sprite in Project > Sprites, "
                "or change Targets."
            )
        elif patches.changer_sprite(row) and targets[0] in layer1_changers.IDS:
            lines.append(
                "This Graphic/Palette Changer has files or a palette of your own in "
                "this project, so a build with this patch checked fails. Change "
                "Targets, or put the original game's back with Reset Sprite in "
                "Project > Sprites."
            )
        elif patches.changer_sprite(row):
            lines.append(
                "This ID is a Sprite Graphics Changer in this project, so a "
                "build with this patch checked fails. Change Targets, or make a "
                "clone Empty in Project > Sprites."
            )
        elif kind == SPRITE and targets[0] in NEW_SPECIAL_SPRITE_IDS:
            lines.append(
                "A new command sprite: this is all its code, and an entry point "
                "left out does nothing."
            )
        elif kind == SPRITE and targets[0] not in customs:
            lines.append(
                "Code for a stock sprite: each entry point replaces that part of "
                "its code, and the rest stays as in the game."
            )
        if foreign := patches.foreign_levels(row, self._levels):
            lines.append(
                f"Not levels of this project, so it never runs there: "
                f"{', '.join(f'${level:02X}' for level in foreign)}"
            )
        return lines

    def _conflicts(self, row: patches.ProjectPatch) -> list[str]:
        if not any(r.enabled for r in self._rows):
            return []
        if not self._current:
            return [UNCHECKED]
        names = {r.id: r.name for r in self._rows}
        found = self._report.involving(row.id)
        return (
            ["\n".join(conflict_line(c, row.id, names) for c in found)] if found else []
        )

    # -- what the rows and buttons do ------------------------------------------

    def _enabled_ids(self) -> list[str]:
        return [row.id for row in self._rows if row.enabled]

    def _toggled(self, item: QListWidgetItem) -> None:
        patch_id = item.data(_ID_ROLE)
        on = item.checkState() == Qt.CheckState.Checked
        try:
            patches.set_enabled(self._project, patch_id, on)
        except REFUSALS as error:
            self._alert(f"{patch_id} could not be turned on or off.", str(error))
        else:
            self.applied_changed = True
        self.refill(select=patch_id)

    def move(self, delta: int) -> None:
        """Move the selected patch ``delta`` rows."""
        at = self._list.currentRow()
        landing = at + delta
        order = [row.id for row in self._rows]
        moved = order[at]
        order[at], order[landing] = order[landing], order[at]
        before = self._enabled_ids()
        try:
            patches.reorder(self._project, order)
        except REFUSALS as error:
            self._alert(f"{moved} could not be moved.", str(error))
        self.refill(select=moved)
        if self._enabled_ids() != before:
            self.applied_changed = True

    def remove_patch(self) -> None:
        row = self._current_row()
        if not self._confirm(
            f"Delete the patch {row.name}?",
            f"{row.id}.asm is deleted from the project's patches folder.",
            "Delete",
        ):
            return
        try:
            patches.remove(self._project, row.id)
        except REFUSALS as error:
            self._alert(f"{row.name} could not be deleted.", str(error))
        else:
            if row.enabled:
                self.applied_changed = True
        self.refill()

    def new_patch(self) -> None:
        """Ask a new patch's name, kind and targets, and make it, off."""
        asked = self._ask_new()
        if asked is None:
            return
        try:
            made = patches.new(self._project, asked.name, asked.kind, asked.targets)
        except REFUSALS as error:
            self._alert("The patch could not be made.", str(error))
            return
        self.refill(select=made.id)

    def retarget_patch(self) -> None:
        """Ask the selected level, game-mode or sprite patch's targets anew and
        write them into its header; an enabled one's change is built."""
        row = self._current_row()
        targets = self._ask_targets(row)
        if targets is None or targets == row.header.targets:
            return
        try:
            patches.retarget(self._project, row.id, targets)
        except REFUSALS as error:
            self._alert(f"The targets of {row.name} could not be changed.", str(error))
        else:
            if row.enabled:
                self.applied_changed = True
        self.refill(select=row.id)

    def add_from_catalog(self) -> None:
        chosen = self._choose_catalog()
        if chosen is None:
            return
        try:
            added = patches.add_from_catalog(self._project, chosen)
        except REFUSALS as error:
            self._alert(f"{chosen.name} could not be added.", str(error))
            return
        self.applied_changed = True
        self.refill(select=added.id)

    def import_patches(self) -> None:
        """Convert the files chosen into patches, off; those that would not
        convert are said by name, and the last that did is selected. An
        ``.ips`` that does not tell whether it was made for a headered ROM
        is asked about first, on this thread; Cancel skips it."""
        chosen = self._choose_imports()
        if not chosen:
            return
        save_folder_setting(IMPORT_KEY, chosen[0])
        headers: dict[Path, bool] = {}
        skipped: list[ImportOutcome] = []
        for path in chosen:
            if patches.asks_header(path):
                answer = self._ask_header(path)
                if answer is None:
                    skipped.append(ImportOutcome(path, UNANSWERED))
                else:
                    headers[path] = answer
        going = [path for path in chosen if path not in {o.path for o in skipped}]
        outcome = self._run_import(going, headers) if going else []
        if outcome is None:
            self.refill()
            return
        outcome = [*outcome, *skipped]
        arrived = [one for one in outcome if isinstance(one.result, patches.Arrived)]
        failed = [one for one in outcome if isinstance(one.result, str)]
        self.refill(select=arrived[-1].result.patch.id if arrived else None)
        if failed:
            self._alert(
                f"{quantity(len(failed), 'file')} could not be imported.",
                "\n".join(f"{one.path.name}: {one.result}" for one in failed),
            )

    def edit_patch(self) -> None:
        """Open the selected patch's file in the system's editor for it."""
        row = self._current_row()
        if not self._open(row.path):
            self._alert(f"{row.path.name} could not be opened.", str(row.path))

    def open_folder(self) -> None:
        """Show the patches folder in the desktop's file browser, made first
        if missing."""
        show_folder(self._project.patches_dir, "patches folder", self._alert)

    # -- the modals, replaced by the tests -------------------------------------

    def _ask_new(self) -> NewPatch | None:
        return NewPatchDialog.ask(self._project, self._level, self)

    def _ask_targets(self, row: patches.ProjectPatch) -> tuple[int, ...] | None:
        return TargetsDialog.ask(self._project, row, self)

    def _choose_imports(self) -> list[Path]:
        chosen, _ = QFileDialog.getOpenFileNames(
            self,
            f"{APP_NAME} - Import Patches",
            str(load_folder_setting(IMPORT_KEY)),
            IMPORT_FILTER,
        )
        return [Path(path) for path in chosen]

    def _choose_catalog(self) -> patches.CatalogPatch | None:
        return CatalogDialog.choose(self._project, self)

    def _run_import(
        self, paths: Sequence[Path], headers: dict[Path, bool]
    ) -> list[ImportOutcome] | None:
        return ImportDialog.run(self._project, paths, headers, self)

    def _ask_header(self, path: Path) -> bool | None:
        """Whether ``path`` was made for a ROM with a copier header; ``None``
        for Cancel."""
        answer = choose(
            self,
            f"{path.name} does not say whether it was made for a ROM with a "
            f"copier header. Was it?",
            "A headered ROM is usually a .smc file.",
            HEADER_ACTIONS,
        )
        return None if answer is None else answer == 0

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        self._reader.close()
        super().done(result)

    @classmethod
    def run(
        cls, project: Project, parent: QWidget | None = None, level: int | None = None
    ) -> bool:
        """Show ``project``'s patches until closed, ``level`` the one being
        edited; whether what the built cartridge holds would change."""
        dialog = cls(project, parent, level)
        dialog.exec()
        changed = dialog.applied_changed
        # Parented to the window, it would otherwise live until that closed.
        dialog.deleteLater()
        return changed
