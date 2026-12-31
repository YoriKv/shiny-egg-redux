"""One compressed file: its format, and the stream it compiles to.

This module, :mod:`yi_tools.lz2` and :mod:`yi_tools.lz16` are all the code a
compiled stream depends on, so an edit of one encodes every stream again
(:data:`yi_tools.packed.CODEC_SOURCES`). What else the compile step does is
:mod:`yi_tools.packed`'s, which names these too.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum
from pathlib import PurePosixPath

from yi_tools import lz2, lz16
from yi_tools.assets import SHIPPED

#: What a raw file is called in place of its stream's extension.
RAW_SUFFIX = ".bin"


class Format(Enum):
    LZ2 = "lz2"
    LZ16 = "lz16"

    @property
    def keeps_shipped(self) -> bool:
        """Whether the shipped stream is kept beside the raw file: only where
        the encoder does not reproduce it."""
        return self is Format.LZ16


#: Streams the source names ``.lz2`` that are LZ16: the four orphaned files
#: in the LZ2 pointer table's slots ``$2C``-``$2F`` (``DATA_589AE6`` in
#: ``Banks/Bank57.asm``), which no LZ2 loader reaches and which decode only as
#: LZ16.
LZ16_NAMED_LZ2 = frozenset(
    PurePosixPath(f"Graphics/GFX_{address}.lz2")
    for address in ("589AE6", "589D4F", "589FC4", "58A2CD")
)


@dataclass(frozen=True)
class Packed:
    """One compressed file."""

    #: The path the source ``incbin``\\ s, which the compiled stream takes.
    relative: PurePosixPath
    format: Format

    @classmethod
    def of(cls, relative: PurePosixPath) -> Packed:
        """The compressed file the source names ``relative``: its format is
        the extension, but for :data:`LZ16_NAMED_LZ2`."""
        if relative in LZ16_NAMED_LZ2:
            return cls(relative, Format.LZ16)
        return cls(relative, Format(relative.suffix[1:].lower()))

    @property
    def raw_relative(self) -> PurePosixPath:
        """Where the raw form lives in the assets root."""
        return self.relative.with_suffix(RAW_SUFFIX)

    @property
    def shipped_relative(self) -> PurePosixPath:
        """Where the shipped stream lives in the assets root, for a format
        that keeps one."""
        return PurePosixPath(SHIPPED) / self.relative

    def decode(self, stream: bytes) -> bytes:
        """The raw form of a whole shipped stream; :class:`ValueError` if the
        stream is not exactly one structure of this format."""
        if self.format is Format.LZ2:
            raw, end = lz2.decode(stream)
        else:
            raw, end = lz16.decode(stream, lz16.rows_in(stream))
        if end != len(stream):
            raise ValueError(
                f"{self.relative}: the {self.format.value} structure is "
                f"{end} of its {len(stream)} bytes"
            )
        return raw

    def compile(
        self, raw: bytes, shipped: bytes | None, edited: bool, smallest: bool = False
    ) -> bytes:
        """The stream for ``raw``: the cartridge's if it is not ``edited``,
        else the smallest encoding. With ``smallest`` an unedited file takes
        the smallest too, the cartridge's stream among the candidates."""
        if self.format is Format.LZ2:
            if not (edited or smallest):
                return lz2.encode(raw)
            return min(lz2.encode(raw), lz2.encode_smallest(raw), key=len)
        if edited:
            return lz16.encode(raw)
        assert shipped is not None
        return min(shipped, lz16.encode(raw), key=len) if smallest else shipped

    def stream(
        self, raw: bytes, shipped: bytes | None, sha1: str, smallest: bool
    ) -> bytes:
        """The stream the compile step writes for ``raw``, whose file
        extraction recorded as ``sha1``: :meth:`compile`, edited when the
        bytes are not those extraction read. The one rule for a build and
        for the editor's preview of an edit not yet saved."""
        edited = hashlib.sha1(raw).hexdigest() != sha1
        return self.compile(raw, shipped, edited, smallest)
