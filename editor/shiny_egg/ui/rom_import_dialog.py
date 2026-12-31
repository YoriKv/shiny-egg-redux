"""File > Import ROM's dialogs: the jobs that read, write and check an
import off the UI thread, the plan a person reads before anything is written,
and what the check of the build found.

**The plan** (:class:`PlanDialog`) lists the kinds in registry order, each a
checkable row with its counts, its lines on demand; then the changes no kind
imports, inside the stock size and past it. A kind that cannot be imported
is unticked and cannot be ticked, its reason in its row; one the person
unticks is left out entirely, the project keeping its own content of that
kind, and the plan is made again for the kinds left on, off the UI thread,
Import waiting for it. The lines are
:mod:`shiny_egg.rom_import.report`'s sections, filled into the tree only as a
row is expanded: a hack's plan runs to thousands of lines. A kind that
replaces the project's own files has its row in the error's ink and that
list open, and the total is said under the tree.

**The jobs** (:class:`ImportJob`) are :class:`~shiny_egg.ui.job_dialog.
JobDialog` s: reading the image and planning, which may build the stock
cartridge first; writing and saving; checking the build. A refusal stays up
with its reason, as a build's does.

``docs/editor/rom-import.md`` "The window" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.build import BuildError
from shiny_egg.project import Project
from shiny_egg.rom_import import report
from shiny_egg.rom_import.importer import (
    ImportPlan,
    KindResult,
    Planner,
    Verified,
    built_rom,
    open_rom,
    read_import,
    verify,
)
from shiny_egg.rom_import.writing import WriteFailed, Written, write
from shiny_egg.stock_build import Stock, stock, stock_seconds
from shiny_egg.ui.editor_settings_dialog import preferences as editor_preferences
from shiny_egg.ui.job_dialog import JobDialog
from shiny_egg.ui.messages import close_box, failure_text, note
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.theme import error_color, paint_error
from shiny_egg.workspace import saved
from yi_tools.foreign import ForeignError
from yi_tools.progress import Meter

#: What the jobs refuse with: an image that is no hack of the stock
#: cartridge, a stock build that failed, a write that stopped part-way, a
#: file that could not be read.
REFUSALS = (ForeignError, BuildError, WriteFailed, OSError)

#: About the seconds each stage of reading an image takes once the stock
#: cartridge is there, for its progress.
READ_SECONDS = {"open": 0.5, "kinds": 10.0, "plan": 8.0}

#: Under the plan: the import is one step that Undo does not take back.
NOT_UNDONE = (
    "Import writes these changes into the project, saves and builds it, then "
    "checks the result against the ROM. An import cannot be undone: the "
    "project reopens with an empty undo history."
)
#: Under the tree: what importing a kind does, and what unticking it does.
KIND_OFF = (
    "A checked kind replaces the project's content of that kind with the "
    "ROM's, or with the original game's where something is not imported. An "
    "unchecked kind is left out, and the project keeps its own. Changes no "
    "kind covers, such as a hack's own code, are listed but not imported."
)
#: While the plan is made again for the kinds ticked.
REPLANNING = "Updating the plan for the checked kinds..."
#: When that failed: the reason follows.
UNPLANNED = "The plan could not be updated for the checked kinds: {reason}"

#: The data role that holds a top-level row's key, by which its expansion is
#: kept when the plan is made again.
_KEY = Qt.ItemDataRole.UserRole


class _Lazy(QTreeWidgetItem):
    """A row whose children are made the first time it is expanded."""

    def __init__(self, text: str, entries: Sequence[report.Entry] = ()) -> None:
        super().__init__([text])
        self.entries: Sequence[report.Entry] | None = entries or None
        if entries:
            self.setChildIndicatorPolicy(
                QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator
            )


class SectionTree(QTreeWidget):
    """Rows over :class:`~shiny_egg.rom_import.report.Section` lists, each
    filled as it is first expanded."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setUniformRowHeights(True)
        self.itemExpanded.connect(self._fill)

    def alarm(self, item: QTreeWidgetItem) -> None:
        """Put ``item`` in the error's ink."""
        item.setForeground(0, error_color(self.palette(), QPalette.ColorRole.Base))

    def add_sections(
        self, parent: QTreeWidgetItem, sections: Iterable[report.Section]
    ) -> None:
        """A row under ``parent`` per section, an alarm open."""
        for section in sections:
            row = _Lazy(section.title, section.entries)
            parent.addChild(row)
            if section.alarm:
                self.alarm(row)
                row.setExpanded(True)

    def _fill(self, item: QTreeWidgetItem) -> None:
        if not isinstance(item, _Lazy) or item.entries is None:
            return
        entries, item.entries = item.entries, None
        item.addChildren(
            [
                _Lazy(entry.text, [report.Entry(line) for line in entry.lines])
                for entry in entries
            ]
        )


class PlanDialog(QDialog):
    """What importing an image would do, read before anything is written:
    Import answers the plan with the kinds as chosen.
    ``replan`` makes the plan again with the kinds by id it is given off; it
    runs off the UI thread."""

    def __init__(
        self,
        plan: ImportPlan,
        project: str,
        replan: Callable[[frozenset[str]], ImportPlan],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Import {plan.name}")
        self.setMinimumSize(640, 480)
        self._plan = plan
        self._replan = replan
        self._reader = Reader(self)
        #: The kinds, by id, the person unticked.
        self._off: frozenset[str] = plan.off
        #: The tree is being filled: its rows' ticks are not the person's.
        self._filling = False
        #: Each kind's row, in registry order.
        self._kinds: list[tuple[QTreeWidgetItem, KindResult]] = []

        lead = QLabel(
            f"{plan.name} has nothing that {project} does not have already."
            if plan.empty
            else f"What importing {plan.name} changes in {project}. Nothing "
            f"changes until you click Import."
        )
        lead.setWordWrap(True)
        #: The features of this editor the image was built with.
        self.built_with = QLabel(report.built_with(plan))
        self.built_with.setWordWrap(True)
        self.built_with.setVisible(bool(self.built_with.text()))
        self.tree = SectionTree()
        self.tree.itemChanged.connect(self._ticked)

        #: The total of the project's own files replaced, impossible to miss.
        self.replaced = QLabel()
        self.replaced.setWordWrap(True)
        paint_error(self.replaced, True)
        #: Said while the plan is made again, or why it could not be.
        self.status = QLabel()
        self.status.setWordWrap(True)

        self._buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.import_button: QPushButton = self._buttons.addButton(
            "&Import", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(lead)
        layout.addWidget(self.built_with)
        layout.addWidget(self.tree, 1)
        layout.addWidget(note(KIND_OFF))
        layout.addWidget(self.status)
        layout.addWidget(self.replaced)
        layout.addWidget(note(NOT_UNDONE))
        layout.addWidget(self._buttons)
        self._show(plan)

    @property
    def replanning(self) -> bool:
        """The plan for the kinds ticked has not arrived yet."""
        return self._reader.reading

    def _show(self, plan: ImportPlan) -> None:
        """Fill the tree from ``plan``, keeping the rows that were open open
        and the scroll where it was."""
        tree = self.tree
        opened = self._opened()
        scrolled = tree.verticalScrollBar().value()
        self._plan = plan
        self._filling = True
        tree.clear()
        self._kinds = []
        for result in plan.kinds:
            self._add_kind(result)
        unclaimed = plan.unclaimed
        if unclaimed.spans:
            self._add_row(
                "unclaimed",
                f"Not imported, as no kind covers them: "
                f"{report.unclaimed_summary(unclaimed)}",
                report.places(unclaimed),
            )
        if unclaimed.beyond:
            self._add_row(
                "beyond",
                f"Not imported: {report.beyond_summary(unclaimed)}",
                report.beyond(unclaimed),
            )
        if tracks := report.tracks_left(plan):
            self._add_row("tracks", tracks, ())
        if opened is not None:
            self._reopen(opened)
        self._filling = False
        tree.verticalScrollBar().setValue(scrolled)
        self._sync()

    def _add_row(self, key: str, text: str, entries: Sequence[report.Entry]) -> None:
        row = _Lazy(text, entries)
        row.setData(0, _KEY, key)
        self.tree.addTopLevelItem(row)

    def _add_kind(self, result: KindResult) -> None:
        tree = self.tree
        row = QTreeWidgetItem([f"{result.kind.title}: {report.summary(result)}"])
        row.setData(0, _KEY, result.kind.id)
        tree.addTopLevelItem(row)
        reason = report.blocked(result)
        if reason:
            row.setFlags(Qt.ItemFlag.ItemIsEnabled)
            row.setCheckState(0, Qt.CheckState.Unchecked)
            row.setToolTip(0, reason)
            tree.alarm(row)
        else:
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(
                0,
                Qt.CheckState.Unchecked
                if result.kind.id in self._off
                else Qt.CheckState.Checked,
            )
        tree.add_sections(row, report.sections(result))
        if result.plan is not None and result.plan.replaces:
            tree.alarm(row)
            row.setExpanded(True)
        self._kinds.append((row, result))

    def _opened(self) -> dict[str, set[str]] | None:
        """The top-level rows by key, each with the titles of its sections
        that are open, their counts left off; a row closed is not listed.
        ``None`` before the tree is first filled."""
        tree = self.tree
        if not tree.topLevelItemCount():
            return None
        found: dict[str, set[str]] = {}
        for at in range(tree.topLevelItemCount()):
            row = tree.topLevelItem(at)
            if row.isExpanded():
                found[row.data(0, _KEY)] = {
                    _stem(row.child(one).text(0))
                    for one in range(row.childCount())
                    if row.child(one).isExpanded()
                }
        return found

    def _reopen(self, opened: dict[str, set[str]]) -> None:
        tree = self.tree
        for at in range(tree.topLevelItemCount()):
            row = tree.topLevelItem(at)
            sections = opened.get(row.data(0, _KEY))
            row.setExpanded(sections is not None)
            for one in range(row.childCount()):
                child = row.child(one)
                child.setExpanded(
                    sections is not None and _stem(child.text(0)) in sections
                )

    def chosen(self) -> ImportPlan:
        """The plan with the kinds as ticked."""
        return replace(self._plan, off=self._off)

    def _ticked(self, item: QTreeWidgetItem) -> None:
        """A kind ticked or unticked: the plan made again for the kinds
        ticked, off the UI thread."""
        if self._filling or item.parent() is not None:
            return
        off = frozenset(
            result.kind.id
            for row, result in self._kinds
            if row.flags() & Qt.ItemFlag.ItemIsUserCheckable
            and row.checkState(0) != Qt.CheckState.Checked
        )
        if off == self._off:
            return
        self._off = off
        replan = self._replan
        self.status.setText(REPLANNING)
        self._reader.ask(lambda: replan(off), self._replanned, self._unplanned)
        self._sync()

    def _replanned(self, plan: ImportPlan) -> None:
        self.status.setText("")
        paint_error(self.status, False)
        self._show(plan)

    def _unplanned(self, error: Exception) -> None:
        self.status.setText(UNPLANNED.format(reason=failure_text(error, REFUSALS)))
        paint_error(self.status, True)
        self._sync()

    def _sync(self) -> None:
        self.status.setVisible(bool(self.status.text()))
        current = self._plan.off == self._off
        plan = self.chosen()
        count = report.replaced(plan) if current else 0
        self.replaced.setText(
            f"Replaces {count} of the project's own files" if count else ""
        )
        self.replaced.setVisible(bool(count))
        self.import_button.setEnabled(
            current and any(not result.plan.empty for result in plan.applied)  # type: ignore[union-attr]
        )

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        if result == QDialog.DialogCode.Accepted:
            # The import writes next the files a planning reads.
            self._reader.wait_and_close()
        else:
            self._reader.close()
        super().done(result)

    @classmethod
    def ask(
        cls,
        plan: ImportPlan,
        project: str,
        replan: Callable[[frozenset[str]], ImportPlan],
        parent: QWidget | None = None,
    ) -> ImportPlan | None:
        """``plan`` as the person chose to import it, or ``None`` if not."""
        dialog = cls(plan, project, replan, parent)
        return dialog.chosen() if dialog.exec() == QDialog.DialogCode.Accepted else None


def _stem(title: str) -> str:
    """A row's title less its count: what names it across plans."""
    return title.split(":", 1)[0]


class ImportJob(JobDialog):
    """One step of an import on a thread: ``work`` given the progress
    callback, ``heading`` wording what refused it."""

    refusal = REFUSALS  # type: ignore[assignment]

    def __init__(
        self,
        title: str,
        lead: str,
        work: Callable[[Callable[[str], None]], object],
        heading: Callable[[Exception], str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(QDialogButtonBox.StandardButton.Close, title, lead, parent)
        self._work = work
        self._heading = heading

    def work(self, on_progress: Callable[[str], None]) -> object:
        return self._work(on_progress)

    def show_failure(self, message: str, error: Exception) -> None:
        self._say(f"{self._heading(error)}\n\n{message}")


def read_plan(
    project: Project, path: Path, parent: QWidget | None = None
) -> tuple[Stock, Planner, ImportPlan] | None:
    """The stock cartridge, ``path`` read for importing into ``project`` as
    it is saved, and the plan with every kind on; or ``None`` once a refusal
    has been read."""
    workers = editor_preferences().build_processes

    def work(on_progress: Callable[[str], None]) -> tuple[Stock, Planner, ImportPlan]:
        meter = Meter(on_progress, {"stock": stock_seconds(), **READ_SECONDS})
        found = stock(project, meter.within("stock"), workers)
        meter.at("open", f"Reading {path.name}")
        rom = open_rom(path, found)
        planner = read_import(
            rom, found, saved(project), path.name, on_progress=meter.within("kinds")
        )
        meter.at("plan", f"Working out what {path.name} changes")
        return found, planner, planner.plan()

    def heading(error: Exception) -> str:
        if isinstance(error, BuildError):
            return "The original game could not be built."
        return f"{path.name} cannot be imported."

    return ImportJob(  # type: ignore[return-value]
        f"Reading {path.name}",
        f"Comparing {path.name} with the original game. The first time, the "
        f"original game is built first, which takes longer.",
        work,
        heading,
        parent,
    ).outcome_of_run()


def write_plan(
    plan: ImportPlan, project: Project, parent: QWidget | None = None
) -> Written | None:
    """``plan`` written into ``project`` and saved, or ``None`` once a
    failure, which says what was written, has been read."""
    return ImportJob(  # type: ignore[return-value]
        f"Importing {plan.name}",
        f"Writing {plan.name} into {project.name} and saving it.",
        lambda on_progress: write(plan, project, on_progress),
        lambda _error: "The import stopped part-way.",
        parent,
    ).outcome_of_run()


def check_build(
    plan: ImportPlan, project: Project, found: Stock, parent: QWidget | None = None
) -> tuple[Verified, ...] | None:
    """Each kind ``plan`` applied read out of ``project``'s built cartridge
    and compared with what the import made the project hold, or ``None``
    once a failure has been read."""

    def work(on_progress: Callable[[str], None]) -> tuple[Verified, ...]:
        on_progress("Reading the built cartridge")
        return verify(plan, built_rom(project.rom, found))

    return ImportJob(  # type: ignore[return-value]
        f"Checking {project.name}",
        f"Reading {project.name}'s built cartridge and comparing it with {plan.name}.",
        work,
        lambda _error: "The built cartridge could not be read.",
        parent,
    ).outcome_of_run()


class ResultDialog(QDialog):
    """What an import wrote and what the check of the build found, per
    kind: verified, or the differences by name; and under each, what its
    plan did not import."""

    def __init__(
        self,
        name: str,
        project: str,
        written: Written,
        found: Sequence[Verified] | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Imported {name}")
        self.setMinimumSize(560, 360)
        lines = written.lines() or ("nothing written",)
        lead = QLabel(f"Imported {name} into {project}: " + "; ".join(lines) + ".")
        lead.setWordWrap(True)
        self.tree = SectionTree()
        if found is None:
            verdict = QLabel(
                f"{project} was not built, so the import was not checked against "
                f"{name}. Build it with File > Build."
            )
        else:
            failed = sum(not one.ok for one in found)
            verdict = QLabel(
                f"The built cartridge matches {name} for every kind imported, and "
                f"the original game wherever something was not imported."
                if not failed
                else f"The built cartridge differs from what the import of {name} "
                f"wrote in {failed} {'kind' if failed == 1 else 'kinds'}."
            )
            paint_error(verdict, bool(failed))
            for one in found:
                section = report.verdict(one)
                row = _Lazy(section.title, section.entries)
                self.tree.addTopLevelItem(row)
                if section.alarm:
                    self.tree.alarm(row)
        verdict.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(lead)
        layout.addWidget(verdict)
        layout.addWidget(self.tree, 1)
        self.tree.setVisible(bool(found))
        layout.addWidget(close_box(self))

    @classmethod
    def show_result(
        cls,
        name: str,
        project: str,
        written: Written,
        found: Sequence[Verified] | None,
        parent: QWidget | None,
    ) -> None:
        cls(name, project, written, found, parent).exec()
