"""Writing an accepted ROM import into a project and saving it at once, so
the project is never left with a kind staged and not written.

:func:`write` runs :func:`~shiny_egg.rom_import.importer.apply_import` on a
workspace of its own over the project as saved, then saves it: the window
opens the project again afterwards rather than mixing the import into the
workspace it holds. Features are written as they are switched on, the kinds'
files by the save, so a failure part-way says by name what was
written and what was not (:class:`WriteFailed`).

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from shiny_egg.features import FeatureError
from shiny_egg.project import Project, ProjectError
from shiny_egg.rom_import.importer import ImportPlan, apply_import
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace
from yi_tools.cartridge_ram import ram_name
from yi_tools.features import feature

#: What writing an import may be refused with.
REFUSALS = (ProjectError, OSError, FeatureError)


@dataclass(frozen=True)
class Written:
    """What an import wrote into the project."""

    #: The features it switched on, by id.
    features: tuple[str, ...] = ()
    #: The overlay files it saved.
    files: int = 0
    #: The cartridge RAM it raised the project to, in KB; ``None`` for a size
    #: left as it was.
    cartridge_ram: int | None = None

    def lines(self) -> tuple[str, ...]:
        """What was written, a line each; none for nothing."""
        found = []
        if self.files:
            found.append(f"{quantity(self.files, 'file')} of the project saved")
        found += [f"{feature(one).name} switched on" for one in self.features]
        if self.cartridge_ram is not None:
            found.append(f"Cartridge RAM set to {ram_name(self.cartridge_ram)}")
        return tuple(found)


class WriteFailed(Exception):
    """An import that stopped part-way, and what it had written."""

    def __init__(self, reason: str, written: Written, files: int, saving: bool):
        self.written = written
        done = written.lines()
        lost = (
            f"some or all of the {quantity(files, 'file')} it was saving"
            if saving
            else "the kinds' files"
        )
        said = "; ".join(done) if done else "nothing"
        super().__init__(f"{reason}\n\nWritten: {said}. Not written: {lost}.")


def write(
    plan: ImportPlan,
    project: Project,
    on_progress: Callable[[str], None] | None = None,
) -> Written:
    """Apply ``plan`` to ``project`` as it is saved and save it; what was
    written, or :class:`WriteFailed` saying what was."""
    workspace = Workspace(project)
    features_before = set(project.feature_state)
    ram_before = project.cartridge_ram

    def written(files: int) -> Written:
        return Written(
            tuple(one for one in project.feature_state if one not in features_before),
            files,
            None if project.cartridge_ram == ram_before else project.cartridge_ram,
        )

    staged = 0
    saving = False
    try:
        apply_import(plan, workspace, on_progress)
        staged = len(workspace.view().changes)
        if on_progress:
            on_progress("Saving the project")
        saving = True
        workspace.save()
    except REFUSALS as error:
        staged = staged or len(workspace.view().changes)
        raise WriteFailed(str(error), written(0), staged, saving) from error
    return written(staged)
