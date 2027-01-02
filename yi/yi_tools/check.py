"""The gate: assemble the target, then rule on its bytes against the pins.

The verdict comes from :mod:`yi_tools.rom_versions` and nothing else -- not the
build log, which can look clean over a wrong ROM. Every run assembles afresh,
so the verdict describes the source as it is now and never a stale image; the
compressed assets come from the build's cache when their inputs are unchanged.

Symbol files already beside the ROM and older than the source are rewritten by
the same assembly, so a check never leaves them describing the build before.
"""

from __future__ import annotations

import hashlib
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from yi_tools.build import build_rom
from yi_tools.paths import ASSETS_DIR, BUILD_DIR, SRC_DIR
from yi_tools.rom_versions import version as rom_version
from yi_tools.symbol_build import stale_symbols


@dataclass(frozen=True)
class Image:
    """What a built image is, by the measures the pins are written in."""

    size: int
    crc32: str
    sha1: str

    @classmethod
    def of(cls, data: bytes) -> Image:
        return cls(
            size=len(data),
            crc32=f"{zlib.crc32(data):08X}",
            sha1=hashlib.sha1(data).hexdigest(),
        )


@dataclass(frozen=True)
class CheckResult:
    version: str
    path: Path
    image: Image

    @property
    def mismatches(self) -> list[str]:
        """Each pinned measure the image misses, as ``name: got, want``."""
        want = rom_version(self.version)
        return [
            f"{name}: got {got}, want {pinned}"
            for name, got, pinned in (
                ("size", self.image.size, want.size),
                ("crc32", self.image.crc32, want.crc32),
                ("sha1", self.image.sha1, want.sha1),
            )
            if got != pinned
        ]

    @property
    def exact(self) -> bool:
        return not self.mismatches


def check(
    version_id: str,
    src_dir: Path = SRC_DIR,
    assets_dir: Path = ASSETS_DIR,
    output_dir: Path = BUILD_DIR,
    on_progress: Callable[[str], None] | None = None,
) -> CheckResult:
    """Assemble ``version_id`` and measure the image against its pins.

    The source is staged to local disk where that is faster
    (:mod:`yi_tools.staging`); the ROM is left in ``output_dir`` either way.
    """
    stale = bool(stale_symbols(version_id, src_dir, output_dir))
    if stale and on_progress:
        on_progress("the symbol files are older than the source -- rewriting them")
    built = build_rom(
        version_id,
        src_dir,
        assets_dir,
        output_dir,
        on_progress,
        symbols=stale,
    )
    return CheckResult(
        version=version_id,
        path=built.output_path,
        image=Image.of(built.output_path.read_bytes()),
    )
