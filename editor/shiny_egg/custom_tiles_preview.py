"""The project's custom tiles shown before a build puts them in the ROM: the
preview layer's fourth source, beside the level settings'
(:mod:`shiny_egg.settings_preview`).

A build with Custom tiles lays the tiles and the page offsets in a region of
fixed size and the pages' collision entries in a table of fixed length
(``docs/yi/custom-tiles.md``), so any declaration is a patch of those bytes
over a built ROM. :func:`tiles_patches` is what the next build would write
there, the declaration as the workspace reads it laid by
:func:`yi_tools.custom_tiles.region` and
:func:`~yi_tools.custom_tiles.bg_type_entries`, compared with the built ROM's
bytes (:func:`shiny_egg.preview.differing`); after a build it is empty by
construction. Only a built ROM whose symbol files have the region's labels
holds the feature; without them the set is empty, and the declaration needs
a build to be shown (:func:`shiny_egg.build.needs_build_to_show`).
:class:`TilesGather` keeps one project's set between gathers.

``docs/editor/custom-tiles.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

from shiny_egg.custom_tiles import RECORDS
from shiny_egg.preview import differing
from yi_tools.custom_tiles import (
    BG_TYPE_BYTES,
    BG_TYPES_LABEL,
    BLOCK_DATA_LABEL,
    REGION_LABEL,
    STOCK_BG_TYPES,
    STOCK_PAGES,
    CustomTilesError,
    bg_type_entries,
    parse,
    region,
)
from yi_tools.rom_map import labels_beside, rom_offset

#: ``DATA_4C32A4``, the stock pages' offsets, which the region's offset
#: table copies.
STOCK_OFFSETS = "DATA_4C32A4"
#: The labels a gather reads, by pass: the main pass's region, the SuperFX
#: pass's block data, stock offsets and collision table.
MAIN_LABELS = (REGION_LABEL,)
SUPERFX_LABELS = (BLOCK_DATA_LABEL, STOCK_OFFSETS, BG_TYPES_LABEL)


class TilesPreviewError(ValueError):
    """A declaration the next build would refuse, by the file's line or in
    the build's words."""


def built_labels(rom: Path) -> dict[str, int] | None:
    """The addresses of :data:`MAIN_LABELS` and :data:`SUPERFX_LABELS` from
    the symbol files beside ``rom``; ``None`` for a ROM built without the
    feature, whose main pass has no region."""
    try:
        names = labels_beside(rom, MAIN_LABELS)
    except KeyError:
        return None
    return names | labels_beside(rom, SUPERFX_LABELS, superfx=True)


def tiles_patches(
    read: Callable[[Path], bytes], rom: bytes, names: Mapping[str, int]
) -> dict[int, bytes]:
    """The region and the custom pages' collision entries as the next build
    would write them, the declaration as ``read`` gives it, where they
    differ from ``rom``, whose labels are ``names``: one patch per run of
    differing bytes. A declaration :func:`~yi_tools.custom_tiles.parse`
    refuses, past the room included, is refused as the build refuses it."""
    try:
        declared = parse(read(RECORDS).decode("utf-8"))
    except (CustomTilesError, UnicodeDecodeError) as error:
        raise TilesPreviewError(f"{RECORDS.as_posix()}: {error}") from None
    offsets = rom_offset(names[STOCK_OFFSETS])
    stock = rom[offsets : offsets + STOCK_PAGES * 2]
    at = rom_offset(names[REGION_LABEL])
    laid = region(declared, stock, at - rom_offset(names[BLOCK_DATA_LABEL]))
    entries = rom_offset(names[BG_TYPES_LABEL]) + STOCK_BG_TYPES * BG_TYPE_BYTES
    return differing(rom, at, laid) | differing(rom, entries, bg_type_entries(declared))


class TilesGather:
    """One project's set, :attr:`patches`, kept between gathers: the built
    ROM's bytes and labels are read once per build (:meth:`forget`), and the
    declaration laid again only when it reads otherwise than at the last
    gather."""

    def __init__(self) -> None:
        #: The built ROM's bytes and labels, ``None`` for a ROM without the
        #: feature; unset until the first gather after a build.
        self._built: tuple[bytes, dict[str, int] | None] | None = None
        #: The declaration as the last gather read it, and its set or why it
        #: could not be gathered.
        self._last: tuple[bytes, dict[int, bytes] | TilesPreviewError] | None = None
        self.patches: dict[int, bytes] = {}

    def forget(self) -> None:
        """The built ROM was replaced, or is another project's: the next
        gather reads it and the declaration again."""
        self._built = None
        self._last = None

    def gather(self, read: Callable[[Path], bytes], rom: Path | None) -> None:
        """Make :attr:`patches` the declaration as ``read`` gives it against
        the ROM at ``rom`` and its symbol files, or empty for no built ROM
        (``None``) or one without the feature. A declaration the build would
        refuse leaves the set empty and raises :class:`TilesPreviewError`,
        once for each reading of the file."""
        if rom is None:
            self.forget()
            self.patches = {}
            return
        if self._built is None:
            names = built_labels(rom)
            self._built = (b"" if names is None else rom.read_bytes()), names
            self._last = None
        image, names = self._built
        if names is None:
            self.patches = {}
            return
        source = read(RECORDS)
        last = self._last
        if last is not None and last[0] == source:
            found = last[1]
            self.patches = {} if isinstance(found, TilesPreviewError) else found
            return
        try:
            found = tiles_patches(lambda _path: source, image, names)
        except TilesPreviewError as error:
            self._last = source, error
            self.patches = {}
            raise
        self._last = source, found
        self.patches = found
