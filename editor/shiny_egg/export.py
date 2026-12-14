"""Writing a project's built cartridge somewhere else.

An export is a copy of :attr:`shiny_egg.project.Project.rom`'s bytes, after the
ordinary build: there is no second build path. The headered spelling puts a
512-byte zero copier header in front, which some emulators, patchers and flash
carts still expect; a header is recognized by the image's length alone, so its
contents do not matter.

A patch export is the BPS patch (:func:`yi_tools.patch_formats.encode_bps`)
that turns the stock cartridge (:mod:`shiny_egg.stock_build`) into the built
one: how a hack is shared without the game's bytes.

Either export copies the build's files that run beside the ROM
(:func:`beside`) next to what it wrote, renamed to its stem: a patch's are
named for the ROM the patch makes under the same stem: the MSU-1 data file
and the MSU-1 track files, copied, not linked. Export never removes a file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from shiny_egg.build import built_data_file
from shiny_egg.project import Project
from shiny_egg.project_audio import built_tracks
from yi_tools.msu import msu_path
from yi_tools.msu_music import pcm_path
from yi_tools.patch_formats import encode_bps

COPIER_HEADER_SIZE = 512

PATCH_SUFFIX = ".bps"


class ExportError(Exception):
    """A file of an export that could not be written, and why."""

    def __init__(self, path: Path, reason: OSError) -> None:
        super().__init__(f"{path.name} could not be written.")
        self.path = path
        self.reason = reason


@dataclass(frozen=True)
class Exported:
    """What an export wrote: the file asked for, then the build's files that
    go beside it: its data file, then its track files."""

    path: Path
    beside: tuple[Path, ...] = ()
    tracks: tuple[Path, ...] = ()


def headered(image: bytes) -> bytes:
    """``image`` behind a zero copier header."""
    return bytes(COPIER_HEADER_SIZE) + image


def suffix(with_header: bool) -> str:
    """``.smc`` for a headered image, ``.sfc`` for a plain one: what the two
    extensions meant as copier formats, and what emulators still expect."""
    return ".smc" if with_header else ".sfc"


def put(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path``; :class:`ExportError` naming it when the
    system refuses."""
    try:
        path.write_bytes(data)
    except OSError as error:
        raise ExportError(path, error) from error


def beside(project: Project) -> list[Path]:
    """The files of ``project``'s build that run beside its ROM, under its
    stem: the MSU-1 data file when the build has one, then its MSU-1 track
    files (:func:`tracks_beside`)."""
    found = []
    if built_data_file(project) is not None:
        found.append(msu_path(project.rom))
    return found + tracks_beside(project)


def tracks_beside(project: Project) -> list[Path]:
    """The MSU-1 track files of ``project``'s build, as its state records
    them, in their order; not the record of what they were made from, which
    is the build's cache."""
    return [
        pcm_path(project.rom, one["number"]) for one in built_tracks(project).values()
    ]


def _with_beside(project: Project, written: Path) -> Exported:
    """``written``, with :func:`beside`'s files copied next to it under its
    stem."""
    stem = project.rom.stem
    tracks = tracks_beside(project)
    copies, track_copies = [], []
    for source in beside(project):
        copy = written.with_name(written.stem + source.name[len(stem) :])
        put(copy, source.read_bytes())
        (track_copies if source in tracks else copies).append(copy)
    return Exported(written, tuple(copies), tuple(track_copies))


def export(project: Project, destination: Path, with_header: bool) -> Exported:
    """Write ``project``'s built cartridge to ``destination``, and the files
    that go beside it; a name given without an extension gets
    :func:`suffix`'s."""
    image = project.rom.read_bytes()
    if not destination.suffix:
        destination = destination.with_suffix(suffix(with_header))
    put(destination, headered(image) if with_header else image)
    return _with_beside(project, destination)


def export_patch(project: Project, destination: Path, stock: bytes) -> Exported:
    """Write the BPS patch from the ``stock`` image to ``project``'s built
    cartridge to ``destination``, and the files that go beside the patched
    ROM; a name given without an extension gets :data:`PATCH_SUFFIX`."""
    patch = encode_bps(stock, project.rom.read_bytes())
    if not destination.suffix:
        destination = destination.with_suffix(PATCH_SUFFIX)
    put(destination, patch)
    return _with_beside(project, destination)
