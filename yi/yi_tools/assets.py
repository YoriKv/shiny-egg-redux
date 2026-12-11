"""The assets root: what ``yi extract`` writes and ``yi build`` reads.

The layout mirrors the paths the source ``incbin``\\ s, with two differences
for the files the cartridge holds compressed (:mod:`yi_tools.packed`): each is
kept decompressed, under the source's path with a ``.bin`` suffix, and the
LZ16 ones also keep the stream the cartridge ships under :data:`SHIPPED`. The
build compiles them back (:func:`yi_tools.packed.compile_assets`).

:data:`STATE_FILE` records what the root was extracted from and the sizes the
compile step holds each compressed file to. It is read by every build, so an
assets root that was not extracted is refused by name rather than failing as a
missing ``incbin``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path, PurePosixPath

from yi_tools.asar import AsarError
from yi_tools.paths import FROZEN, replace_file

#: The extraction record, at the top of the assets root.
STATE_FILE = ".extraction-state.json"

#: Where the shipped stream of each LZ16 file is kept, within the assets root.
SHIPPED = "Shipped"

#: Bumped when the layout changes, so a root extracted by an older layout is
#: refused rather than half-read.
LAYOUT = 3


def extract_hint(frozen: bool) -> str:
    """How an assets root is made again, as an error message that names the
    root suggests it: the command in a checkout, and in the frozen editor the
    way to be asked for the cartridge image again."""
    if frozen:
        return "delete that folder, and Shiny Egg asks for your cartridge image again"
    return "uv run yi extract <cart>"


EXTRACT = extract_hint(FROZEN)


class AssetError(AsarError):
    """An assets root, or a file in one, that a build cannot use. A build
    failure, so callers that report :class:`~yi_tools.asar.AsarError` report
    this too."""


@dataclass(frozen=True)
class Sizes:
    """What a compressed file decompresses to as extracted, and the stream the
    cartridge ships for it."""

    raw: int
    shipped: int
    #: SHA-1 of the raw file as extracted: a raw file that still has it is
    #: unedited.
    sha1: str


@dataclass(frozen=True)
class State:
    """What an assets root was extracted from."""

    #: The release's id and the cart's SHA-1.
    release: str
    sha1: str
    #: Every file written, by path within the root.
    files: int
    #: Each compressed file, by the path the source ``incbin``\\ s.
    compressed: dict[PurePosixPath, Sizes] = field(default_factory=dict)

    def write(self, root: Path) -> None:
        record = {
            "layout": LAYOUT,
            "release": self.release,
            "sha1": self.sha1,
            "files": self.files,
            "compressed": {
                str(path): {
                    "raw": sizes.raw,
                    "shipped": sizes.shipped,
                    "sha1": sizes.sha1,
                }
                for path, sizes in sorted(self.compressed.items())
            },
        }
        text = json.dumps(record, indent=1) + "\n"
        replace_file(
            root / STATE_FILE,
            partial(Path.write_text, data=text, encoding="utf-8", newline="\n"),
        )


def read_state(root: Path) -> State:
    """The record of ``root``'s extraction, or :class:`AssetError` saying why
    there is none."""
    path = root / STATE_FILE
    if not root.is_dir():
        raise AssetError(f"no assets at {root} -- extract them: {EXTRACT}")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise AssetError(
            f"{root} was not extracted by `yi extract` (no {STATE_FILE}) -- "
            f"extract them: {EXTRACT}"
        ) from None
    except ValueError as error:
        raise AssetError(f"{path} is not an extraction record: {error}") from None
    if record.get("layout") != LAYOUT:
        raise AssetError(
            f"{root} was extracted in another layout -- extract again: {EXTRACT}"
        )
    return State(
        release=record["release"],
        sha1=record["sha1"],
        files=record["files"],
        compressed={
            PurePosixPath(path): Sizes(sizes["raw"], sizes["shipped"], sizes["sha1"])
            for path, sizes in record["compressed"].items()
        },
    )


def missing_text(assets_dir: Path, relative: PurePosixPath) -> str:
    """The refusal for an asset file ``relative`` that ``assets_dir`` lacks."""
    return (
        f"{relative} is missing from {assets_dir} -- extract the assets again: "
        f"{EXTRACT}"
    )


def declared_number(
    text: str, define: str, where: Path, error: type[AssetError] = AssetError
) -> int:
    """The decimal number asm source ``text``, read from ``where``, sets
    ``!define`` to, on a line of its own; ``error`` unless it sets it exactly
    once."""
    found = re.findall(
        rf"^[ \t]*!{re.escape(define)}[ \t]*=[ \t]*(\d+)[ \t]*(?:;.*)?$",
        text,
        re.MULTILINE,
    )
    if not found:
        raise error(f"{where} does not declare !{define}")
    if len(found) > 1:
        raise error(f"{where} declares !{define} {len(found)} times, not once")
    return int(found[0])


def free_bytes_span(
    text: str, define: str, where: Path, error: type[AssetError] = AssetError
) -> tuple[int, int]:
    """The bus addresses asm source ``text``, read from ``where``, places
    ``!define`` free bytes at with ``%FREE_BYTES``: the start, and the start
    plus :func:`declared_number`. ``error`` unless it places them exactly
    once."""
    found = re.findall(
        rf"%FREE_BYTES\(\$([0-9A-Fa-f]+),\s*!{re.escape(define)}\b", text
    )
    if len(found) != 1:
        raise error(
            f"{where} places !{define}'s free bytes {len(found)} times, not once"
        )
    start = int(found[0], 16)
    return start, start + declared_number(text, define, where, error)
