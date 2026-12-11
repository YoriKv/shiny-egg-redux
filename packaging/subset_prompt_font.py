#!/usr/bin/env python3
"""Compile the bundled controller font from PromptFont's own source.

The codepoints come out of :class:`shiny_egg.ui.icons.PadIcon`, so the font and
the enum cannot disagree; a new member draws nothing until this is re-run.

    # Shinmera/promptfont -> promptfont.sfd
    uv run --with fonttools packaging/subset_prompt_font.py <promptfont.sfd>

**It compiles outlines rather than subsetting a built face.** PromptFont ships
as a FontForge ``.sfd``, built with FontForge and SBCL. The ``.sfd`` is text,
and every glyph the editor draws is a plain cubic outline with no references,
so it maps straight onto a CFF charstring, the format upstream releases. The
parser reads the ``Fore`` layer's ``SplineSet`` and its ``m``/``l``/``c``
operators and refuses anything else: a reference, a quadratic outline or an
empty glyph is an error, not a blank mark.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TARGET = REPO / "editor" / "shiny_egg" / "resources" / "fonts" / "promptfont-subset.otf"

#: The family the subset is registered under: the OFL's reserved name is
#: upstream's, so a derivative carries its own.
FAMILY = "PromptFont Subset"

#: The ``head`` table's timestamps, pinned so the same source always compiles
#: to the same bytes: the file is checked in.
_EPOCH = 0

#: One SplineSet line: numbers, the operator, then FontForge's point flags.
_NUMBER = r"-?\d+(?:\.\d+)?"
_POINT_LINE = re.compile(rf"^\s*((?:{_NUMBER}\s+)+)([mlc])\s+\S+\s*$")


def codepoints() -> list[int]:
    """The controller marks the editor draws, read out of the enum."""
    sys.path.insert(0, str(REPO / "editor"))
    from shiny_egg.ui.icons import PadIcon  # noqa: PLC0415 - needs the path above

    return [ord(icon.value) for icon in PadIcon]


def glyphs(sfd: str) -> dict[int, str]:
    """Every encoded glyph in ``sfd``, by codepoint, as its raw block."""
    found: dict[int, str] = {}
    for block in sfd.split("StartChar: ")[1:]:
        body = block.split("EndChar")[0]
        encoding = re.search(r"^Encoding:\s+(-?\d+)\s+(-?\d+)", body, re.M)
        if encoding and int(encoding.group(2)) >= 0:
            found[int(encoding.group(2))] = body
    return found


def draw(body: str, pen) -> int:  # noqa: ANN001 - a fontTools pen
    """Trace one glyph's ``Fore`` outline onto ``pen``; answer its advance."""
    if "Refer:" in body:
        raise ValueError("glyph uses a reference, which this parser does not resolve")
    width = re.search(r"^Width:\s+(-?\d+)", body, re.M)
    if width is None:
        raise ValueError("glyph has no Width")
    _, _, fore = body.partition("\nFore\n")
    outline = fore.partition("SplineSet\n")[2].partition("EndSplineSet")[0]
    if not outline.strip():
        raise ValueError("glyph has no Fore SplineSet")

    open_contour = False
    for line in outline.splitlines():
        if not line.strip():
            continue
        match = _POINT_LINE.match(line)
        if match is None:
            raise ValueError(f"unhandled SplineSet line: {line.strip()!r}")
        numbers = [float(n) for n in match.group(1).split()]
        op = match.group(2)
        if op == "m":
            if open_contour:
                pen.closePath()
            pen.moveTo((numbers[0], numbers[1]))
            open_contour = True
        elif op == "l":
            pen.lineTo((numbers[0], numbers[1]))
        else:
            pen.curveTo(
                (numbers[0], numbers[1]),
                (numbers[2], numbers[3]),
                (numbers[4], numbers[5]),
            )
    if open_contour:
        pen.closePath()
    return int(width.group(1))


def build(source: Path, wanted: list[int], output: Path) -> int:
    from fontTools.fontBuilder import FontBuilder  # noqa: PLC0415 - build-only
    from fontTools.pens.t2CharStringPen import T2CharStringPen  # noqa: PLC0415

    sfd = source.read_text(encoding="utf-8", errors="replace")
    header = sfd.split("StartChar:")[0]
    ascent = int(re.search(r"^Ascent:\s+(\d+)", header, re.M).group(1))
    descent = int(re.search(r"^Descent:\s+(\d+)", header, re.M).group(1))
    upem = ascent + descent
    found_copyright = re.search(r"^Copyright:\s+(.*)$", header, re.M)
    notice = found_copyright.group(1) if found_copyright else ""

    found = glyphs(sfd)
    missing = [f"U+{cp:04X}" for cp in wanted if cp not in found]
    if missing:
        print(f"not in {source}: {', '.join(missing)}", file=sys.stderr)
        return 1

    names = [".notdef"] + [f"uni{cp:04X}" for cp in wanted]
    charstrings = {}
    metrics = {}
    for name, cp in zip(names[1:], wanted, strict=True):
        pen = T2CharStringPen(None, None)
        try:
            advance = draw(found[cp], pen)
        except ValueError as problem:
            print(f"U+{cp:04X}: {problem}", file=sys.stderr)
            return 1
        charstrings[name] = pen.getCharString()
        metrics[name] = (advance, 0)
    charstrings[".notdef"] = T2CharStringPen(None, None).getCharString()
    metrics[".notdef"] = (upem, 0)

    builder = FontBuilder(upem, isTTF=False)
    builder.setupGlyphOrder(names)
    builder.setupCharacterMap({cp: f"uni{cp:04X}" for cp in wanted})
    builder.setupCFF(
        FAMILY.replace(" ", ""),
        {
            "FullName": FAMILY,
            "FamilyName": FAMILY,
            "Weight": "Regular",
            "Notice": notice,
        },
        charstrings,
        {},
    )
    builder.setupHorizontalMetrics(metrics)
    builder.setupHorizontalHeader(ascent=ascent, descent=-descent)
    builder.setupNameTable(
        {
            "familyName": FAMILY,
            "styleName": "Regular",
            "psName": FAMILY.replace(" ", ""),
            "copyright": notice,
        }
    )
    builder.setupOS2(sTypoAscender=ascent, sTypoDescender=-descent, usWinAscent=ascent)
    builder.setupPost()
    builder.font["head"].created = builder.font["head"].modified = _EPOCH
    output.parent.mkdir(parents=True, exist_ok=True)
    builder.save(str(output))
    print(f"{output}: {len(wanted)} marks, {output.stat().st_size:,} bytes")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="PromptFont's promptfont.sfd")
    parser.add_argument(
        "-o", "--output", type=Path, default=TARGET, help=f"where to write ({TARGET})"
    )
    args = parser.parse_args()
    if not args.source.is_file():
        print(f"no such font source: {args.source}", file=sys.stderr)
        return 1
    return build(args.source, codepoints(), args.output)


if __name__ == "__main__":
    raise SystemExit(main())
