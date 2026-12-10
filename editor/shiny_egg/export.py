"""Writing a project's built cartridge somewhere else.

An export is a copy of :attr:`shiny_egg.project.Project.rom`'s bytes, after the
ordinary build: there is no second build path. The headered spelling puts a
512-byte zero copier header in front, which some emulators, patchers and flash
carts still expect; a header is recognised by the image's length alone, so its
contents do not matter.

A patch export is the BPS patch (:func:`yi_tools.patch_formats.encode_bps`)
that turns the stock cartridge (:mod:`shiny_egg.stock_build`) into the built
one: how a hack is shared without the game's bytes.
"""

from __future__ import annotations

from pathlib import Path

from shiny_egg.project import Project
from yi_tools.patch_formats import encode_bps

COPIER_HEADER_SIZE = 512

PATCH_SUFFIX = ".bps"


def headered(image: bytes) -> bytes:
    """``image`` behind a zero copier header."""
    return bytes(COPIER_HEADER_SIZE) + image


def suffix(with_header: bool) -> str:
    """``.smc`` for a headered image, ``.sfc`` for a plain one: what the two
    extensions meant as copier formats, and what emulators still expect."""
    return ".smc" if with_header else ".sfc"


def export(project: Project, destination: Path, with_header: bool) -> Path:
    """Write ``project``'s built cartridge to ``destination`` and hand back the
    file written: a name given without an extension gets :func:`suffix`'s."""
    image = project.rom.read_bytes()
    if not destination.suffix:
        destination = destination.with_suffix(suffix(with_header))
    destination.write_bytes(headered(image) if with_header else image)
    return destination


def export_patch(project: Project, destination: Path, stock: bytes) -> Path:
    """Write the BPS patch from the ``stock`` image to ``project``'s built
    cartridge to ``destination`` and hand back the file written: a name given
    without an extension gets :data:`PATCH_SUFFIX`."""
    patch = encode_bps(stock, project.rom.read_bytes())
    if not destination.suffix:
        destination = destination.with_suffix(PATCH_SUFFIX)
    destination.write_bytes(patch)
    return destination
