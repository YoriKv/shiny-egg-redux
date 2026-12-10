"""The releases the disassembly assembles, and the exact bytes each must produce.

These hashes are the gate for every change under ``yi/``: ``yi check`` compares
a build against them and nothing else. Never adjust one to match a build.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RomVersion:
    #: Short id, as typed on the command line and stored in a project.
    id: str
    #: Human-readable release name.
    label: str
    #: The framework's ``ROMID`` define, which picks ``RomMap/ROM_Map_<romid>.asm``.
    romid: str
    #: CRC32 of the headerless image, uppercase hex.
    crc32: str
    #: SHA-1 of the headerless image, lowercase hex.
    sha1: str
    #: Size in bytes.
    size: int

    @property
    def output_name(self) -> str:
        """The built image's file name. ``.sfc``, because asar prepends a copier
        header to ``.smc`` and the hashes describe the headerless image."""
        return f"{self.romid}.sfc"


ROM_VERSIONS: dict[str, RomVersion] = {
    "U1": RomVersion(
        id="U1",
        label="USA V1.0",
        romid="YI_U1",
        crc32="D138F224",
        sha1="c807f2856f44fb84326fac5b462340dcdd0471f8",
        size=0x200000,
    ),
}

#: What ``yi build`` and ``yi check`` assemble when no target is named, and what
#: a new project builds.
DEFAULT_VERSION = "U1"


def version(version_id: str) -> RomVersion:
    """The release called ``version_id``, or :class:`ValueError` naming the ones
    there are."""
    try:
        return ROM_VERSIONS[version_id]
    except KeyError:
        raise ValueError(
            f"no target {version_id!r}; expected one of {', '.join(ROM_VERSIONS)}"
        ) from None


#: Releases the disassembly's source still describes and nothing here builds,
#: by SHA-1, so a cart of one is refused by its name.
UNSUPPORTED = {"34612a93741f156d6e497462ab7f253cb8a959a0": "USA V1.1"}


def identify(sha1: str) -> str | None:
    """Which release an image is, by SHA-1, or ``None`` for none of them."""
    for info in ROM_VERSIONS.values():
        if info.sha1 == sha1:
            return info.id
    return None
