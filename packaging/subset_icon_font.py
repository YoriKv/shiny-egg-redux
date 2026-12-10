#!/usr/bin/env python3
"""Cut the bundled icon font from the upstream face, keeping only our marks.

The codepoints come out of :class:`shiny_egg.ui.icons.Icon`, so the font and
the enum cannot disagree; a new member draws nothing until this is re-run.
Every variable axis is kept: only the glyph set is cut.

    # google/material-design-icons -> variablefont/MaterialSymbolsOutlined.ttf
    uv run --with fonttools packaging/subset_icon_font.py <the upstream .ttf>
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TARGET = (
    REPO
    / "editor"
    / "shiny_egg"
    / "resources"
    / "fonts"
    / "material-symbols-subset.ttf"
)


def codepoints() -> list[int]:
    """The codepoints the editor draws, read out of the enum."""
    sys.path.insert(0, str(REPO / "editor"))
    from shiny_egg.ui.icons import Icon  # noqa: PLC0415 - needs the path above

    return [ord(icon.value) for icon in Icon]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="the full upstream variable font (.ttf)"
    )
    parser.add_argument(
        "-o", "--output", type=Path, default=TARGET, help=f"where to write ({TARGET})"
    )
    args = parser.parse_args()
    if not args.source.is_file():
        print(f"no such font: {args.source}", file=sys.stderr)
        return 1

    unicodes = codepoints()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "fontTools.subset",
            str(args.source),
            f"--output-file={args.output}",
            "--unicodes=" + ",".join(f"U+{cp:04X}" for cp in unicodes),
            # Marks are drawn one codepoint at a time, never shaped, so every
            # layout feature (the name ligatures among them) is dead weight.
            "--layout-features=",
            "--no-hinting",
            "--desubroutinize",
            "--recalc-bounds",
        ],
        check=False,
    )
    if result.returncode != 0:
        return result.returncode
    size = args.output.stat().st_size
    print(f"{args.output}: {len(unicodes)} marks, {size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
