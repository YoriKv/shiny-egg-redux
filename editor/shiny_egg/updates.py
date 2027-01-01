"""The update check's model: where releases are published, what the newest
one's record says, and whether it is newer than this version and ready for
this platform.

The request and what the person is shown are
:mod:`shiny_egg.ui.update_check`'s; ``docs/editor/help.md`` "Updates" is the
design.

Qt-free.
"""

from __future__ import annotations

import json
import platform
import re
import sys
from dataclasses import dataclass
from enum import Enum, auto

from shiny_egg import __version__

#: Where releases are published: ``packaging/build.py``'s
#: ``PUBLIC_REPOSITORY``.
REPOSITORY = "YoriKv/shiny-egg-redux"
#: The newest release's record. Drafts and prereleases are not in it.
API_ADDRESS = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
#: The page a person downloads from: always this address, never one read from
#: a record.
DOWNLOAD_PAGE = f"https://github.com/{REPOSITORY}/releases/latest"

#: Each platform's release archive, by ``sys.platform`` and the machine:
#: ``packaging/build.py``'s ``TARGETS``.
ARCHIVES = {
    ("win32", "x64"): "shiny-egg-win.zip",
    ("linux", "x64"): "shiny-egg-linux.tar.gz",
    ("darwin", "arm64"): "shiny-egg-mac-arm64.zip",
    ("darwin", "x64"): "shiny-egg-mac-intel.zip",
}
_MACHINES = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64"}

#: Major, minor, patch: compared as numbers, so 0.10.0 is after 0.9.0.
Version = tuple[int, int, int]


class UpdateError(Exception):
    """A release record that does not read, in words for the person."""


class Standing(Enum):
    """How the newest release stands to this version."""

    #: Not newer.
    CURRENT = auto()
    #: Newer, without this platform's archive: macOS builds are attached
    #: after the others.
    NOT_READY = auto()
    #: Newer, and ready to download.
    NEWER = auto()


def version_text(version: Version) -> str:
    """``version`` as its tag spells it: ``v1.2.3``."""
    return "v{}.{}.{}".format(*version)


def _version(tag: object) -> Version | None:
    """The version the tag ``v1.2.3`` names, ``None`` for anything else."""
    if not isinstance(tag, str):
        return None
    found = re.fullmatch(r"v([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})", tag)
    if found is None:
        return None
    major, minor, patch = map(int, found.groups())
    return major, minor, patch


def this_version() -> Version:
    """The version running."""
    found = _version(f"v{__version__}")
    if found is None:
        raise ValueError(f"__version__ {__version__!r} is not three numbers")
    return found


def archive_name(system: str | None = None, machine: str | None = None) -> str | None:
    """The release archive for ``system`` (``sys.platform``) and ``machine``,
    this computer's by default; ``None`` where none is published."""
    system = sys.platform if system is None else system
    machine = (platform.machine() if machine is None else machine).lower()
    return ARCHIVES.get((system, _MACHINES.get(machine, machine)))


@dataclass(frozen=True)
class Release:
    """A published release."""

    version: Version
    #: The names of the files attached to it.
    assets: frozenset[str]

    @classmethod
    def read(cls, record: bytes) -> Release:
        """The release GitHub's JSON ``record`` describes."""
        try:
            found = json.loads(record)
        except ValueError as error:
            raise UpdateError("The answer was not a release record.") from error
        if not isinstance(found, dict):
            raise UpdateError("The answer was not a release record.")
        version = _version(found.get("tag_name"))
        if version is None:
            raise UpdateError("The newest release's version could not be read.")
        assets = found.get("assets")
        if not isinstance(assets, list) or not all(
            isinstance(asset, dict) and isinstance(asset.get("name"), str)
            for asset in assets
        ):
            raise UpdateError("The newest release's list of files could not be read.")
        return cls(version, frozenset(asset["name"] for asset in assets))

    def standing(self, current: Version, archive: str | None) -> Standing:
        """How this release stands to the version ``current`` on a platform
        whose archive is ``archive``, ``None`` requiring none."""
        if self.version <= current:
            return Standing.CURRENT
        if archive is not None and archive not in self.assets:
            return Standing.NOT_READY
        return Standing.NEWER
