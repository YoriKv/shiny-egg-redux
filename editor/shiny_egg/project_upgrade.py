"""Bringing a project opened for use up to this version of the editor.

:func:`upgrade` is the one entry point, run by
:meth:`shiny_egg.ui.main_window.MainWindow.use_project` before anything reads
the project.

Qt-free; ``docs/editor/project-overlay.md`` "Opening brings a project up to
date" is the design.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import overlay_base
from shiny_egg.graphics_png import retext
from shiny_egg.project import (
    ASSETS_NAME,
    OVERLAY_DIR,
    Project,
    ProjectError,
    upgrade_format,
    write_atomic,
)
from yi_tools.custom_songs import CustomSongError, migrate

#: The message box pictures' old and new names, without a suffix.
_MESSAGE_BOX_PICTURES = ("GFX_1BPPMesaageBoxPictures", "GFX_1BPPMsgBoxPictures")


def _rename_message_box_pictures(folder: Path) -> bool:
    """The overlay's message box pictures under their source's new name, as
    the raw file or the picture, whose record is renamed too; whether the
    overlay held the old name."""
    renamed = False
    graphics = folder / OVERLAY_DIR / ASSETS_NAME / "Graphics"
    old, new = _MESSAGE_BOX_PICTURES
    for suffix in (".bin", ".png"):
        was, now = graphics / f"{old}{suffix}", graphics / f"{new}{suffix}"
        if not was.is_file():
            continue
        if now.exists():
            raise ProjectError(
                f"{folder.name}'s overlay folder holds both {was.name} and "
                f"{now.name}, the same file under its old and new name: remove "
                f"the one not wanted"
            )
        renamed = True
        if suffix == ".bin":
            was.replace(now)
            continue
        write_atomic(
            now,
            retext(
                was.read_bytes(),
                lambda text: ";".join(
                    f"name={new}" if part == f"name={old}" else part
                    for part in text.split(";")
                ),
            ),
        )
        was.unlink()
    return renamed


@dataclass(frozen=True)
class DetectedStep:
    """A change to a project's files that finds its own work: ``apply``
    makes it where the files still need it and answers whether they did, so
    it runs on every open and records nothing."""

    description: str
    apply: Callable[[Path], bool]


#: The steps every open runs after :data:`shiny_egg.project.FORMAT_STEPS`, in
#: order (:func:`apply_detected`): renames the files themselves show are
#: owed, which leave the format as it is.
DETECTED_STEPS: tuple[DetectedStep, ...] = (
    DetectedStep(
        " is renamed ".join(_MESSAGE_BOX_PICTURES), _rename_message_box_pictures
    ),
)


def apply_detected(folder: Path) -> tuple[DetectedStep, ...]:
    """Run :data:`DETECTED_STEPS` on the project at ``folder``; those that
    changed something."""
    return tuple(step for step in DETECTED_STEPS if step.apply(folder))


@dataclass(frozen=True)
class Upgraded:
    """What :func:`upgrade` did: what each step that changed the project's
    files did, the numbered steps applied and then the detected steps that
    changed something, and the source merge's result."""

    changes: tuple[str, ...]
    updated: overlay_base.Updated
    #: Why the music folder is still in its earlier form, by the file that
    #: could not be read; ``None`` when it is not.
    music_refused: str | None = None

    def said(self, name: str) -> tuple[str, ...]:
        """The status lines saying what the steps changed in the files of
        the project called ``name``, none when nothing; the window words
        :attr:`updated` itself."""
        if not self.changes:
            return ()
        return (
            f"Brought {name}'s files up to this version: {'; '.join(self.changes)}",
        )


#: What :func:`yi_tools.custom_songs.migrate` changes in a project.
MUSIC_FILES = (
    "each AddmusicK song's music IDs and settings are now a song set's, and whether "
    "the pause menu's items are locked is now each music ID's"
)


def upgrade(project: Project) -> Upgraded:
    """Apply the numbered format steps ``project`` is owed and the detected
    steps, check its ``project.json`` against the current format, bring its
    music folder to the current form,
    then merge the checkout's source changes into its copies. A music folder
    that cannot be brought is left as it is and does not stop the project
    opening (:attr:`Upgraded.music_refused`): its rows in Project > Audio say
    what is wrong. A :class:`~shiny_egg.project.ProjectError` or an
    :class:`OSError` stops it; a step that finished stays recorded."""
    steps = upgrade_format(project.root)
    detected = apply_detected(project.root)
    project.metadata  # noqa: B018 - checked now that it is in this format
    changes = [step.description for step in (*steps, *detected)]
    refused = None
    try:
        if migrate(project.music_dir):
            changes.append(MUSIC_FILES)
    except CustomSongError as error:
        refused = str(error)
    return Upgraded(tuple(changes), overlay_base.update(project), refused)
