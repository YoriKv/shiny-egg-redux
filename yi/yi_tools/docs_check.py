"""``yi docs``: the labels and ROM addresses the documentation cites, checked
against the disassembly.

**What resolves a name** is :class:`Names`: the stock build's symbol files
(:mod:`yi_tools.symbols`), and every name the code of the source tree holds,
which adds the defines and the labels only a feature, the sound engine or
another version's arm assembles.

**An unknown label** is a name in inline code or a fenced block that has the
shape of a label or define and is neither. The shape comes from the symbol
files (:meth:`Names.shaped`), so an ordinary code word is not one:

- ``!Name``, and a bare ``RAM_``, ``EXRAM_`` or ``REGISTER_`` name;
- a name whose first word starts :data:`COMMON` labels or more (``CODE_``,
  ``YI_``, ``init_``), in capitals only where such labels are;
- a name that is a label once ``CODE_`` or ``DATA_`` is put before it.

A name of the tooling's Python, a file name and a placeholder
(``CODE_xxxxxx``, ``!NAME``) are none. A name cut short
(``CODE_bg_``, ``!RAM_YI_Level_*``) stands for the names that start with it,
and is unknown when none does.

**A raw address** is ``$BB:AAAA``, ``BB:AAAA`` or ``$BBAAAA`` in ROM that a
label names, exactly or with an offset, in code or in prose; it is
**redundant** where a label on its line already names that byte. An address
the hardware or the mapping fixes keeps its number: whatever is not ROM, the
cartridge header and vectors, a bank's last byte, and a range of whole banks.
A file offset (:func:`_file_offset`), an address said to be V1.1's and a
macro's argument are no addresses to name either.
"""

from __future__ import annotations

import argparse
import re
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from yi_tools import asm_lex
from yi_tools.cli_progress import Printed
from yi_tools.paths import (
    REPOSITORY,
    WORK_ROOT,
    add_tree_arguments,
    relative_or_absolute,
)
from yi_tools.rom_map import LOROM_BANK, bus_address, rom_offset
from yi_tools.rom_versions import DEFAULT_VERSION
from yi_tools.symbol_build import load_symbol_table
from yi_tools.symbols import (
    AUTO_NAME,
    SymbolTable,
    names_a_place,
    parse_address,
)
from yi_tools.symbols_memory import MEMORY_PREFIXES

UNKNOWN = "unknown label"
RAW = "raw address"
REDUNDANT = "redundant address"
KINDS = (UNKNOWN, RAW, REDUNDANT)

DOCS_DIR = REPOSITORY / "docs" / "yi"

#: How many labels start with a word before a name starting with it has a
#: label's shape.
COMMON = 10
#: What a descriptive label is written with and a document may leave out.
LEFT_OUT = ("CODE_", "DATA_", "ADDR_", "FXCODE_", "FXDATA_")
#: The start of a sprite routine's name, and how its ``YI_NorSpr`` label ends.
SPRITE_ROUTINES = {
    "init_": "_Init",
    "main_": "_Main",
    "head_bop_": "_StompRt",
    "riding_": "_RideYoshiRt",
}
#: How many names a suggestion lists, and past how many it lists none.
SUGGESTED = 3
TOO_MANY = 12

#: The image's bytes, and so the end of its file offsets.
IMAGE_SIZE = 0x200000
#: The cartridge header and the vectors after it, at bank ``$00``'s end.
HEADER = range(0x00FFB0, 0x010000)

#: What follows the dot of a file's name.
_EXTENSIONS = frozenset(
    "asm bin bps brr cgx chr ips json md mml msu pal pcm png py sfc smc spc sym "
    "tpl tsv txt".split()
)

_WORD = re.compile(r"[A-Za-z_]\w*")
_CODE_NAME = re.compile(r"!?\b[A-Za-z_]\w*")
#: The fixed start, and the end where there is one, of a name the tooling
#: writes into a build: ``f"DATA_added_{number}"``, ``f"LevelTail_{bank}_Room"``.
_WRITTEN = re.compile(r"""\b([A-Za-z]\w*_)(?:\{[^{}"']*\}(\w*)|["'{])""")

#: A name in code, and what follows it up to the next blank where that says
#: what the name is. ``%Macro`` and ``.Sublabel`` are no names here.
_NAME = re.compile(r"(?<![\w!$%.])(!?[A-Za-z_]\w*)(\.\w+)?")
_CUT_SHORT = re.compile(r"[*<{…]|\.\.\.")
#: The part of a placeholder that stands for something: ``xxxxxx``, ``n``,
#: ``5xxxxx``, ``NorSprXXX``.
_STANDS_FOR = re.compile(r"[0-9A-F]*[xXnN]+|\w*(?:xx+|XX+|nnn+|NNN+)")
#: A label with its offset, as a target writes it.
_TARGET = re.compile(r"(?<![\w!$%.])([A-Za-z_]\w*)(?:\+\$([0-9A-Fa-f]+))?")

_FENCE = re.compile(r"\s*(?:>\s*)*(`{3,}|~{3,})")
_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.S)
_COMMAND = re.compile(r"\s*(?:\$ )?(?:uv run )?yi [a-z]")

#: ``BB:AAAA`` itself, the form's name, is no address.
_FULL = r"(?!\$?BB:?AAAA)(?:\$?[0-9A-Fa-f]{2}:[0-9A-Fa-f]{4}|\$[0-9A-Fa-f]{6})"
_SHORT = r"\$?[0-9A-Fa-f]{4}"
_END = r"(?!\w|:\w)"
_DASH = r"(?:-|–|—|\.\.|…)"
#: An address, alone, as a range's start (``$00:813F-$00:814F``,
#: ``$00:813F-814F``) or before others of its bank (``$00:D59D/D5DD``).
_ADDRESS = re.compile(
    rf"(?<![\w$#!])(?:(?<!:)|(?=\$))(?P<first>{_FULL}){_END}"
    rf"(?:\s?{_DASH}\s?(?P<last>{_FULL}){_END}"
    rf"|{_DASH}(?P<short>{_SHORT}){_END}"
    rf"|(?P<others>(?:/{_SHORT}{_END})+))?"
)
#: What puts an address in the other release: ``$0F94D6 (V1.1)``.
_OTHER_RELEASE = re.compile(r"[`)*\s(]{1,8}(?:on )?V1\.1")
#: What an argument of a macro call follows: ``%FREE_BYTES(``.
_MACRO_CALL = re.compile(r"%[\w*]+\([^)\n]*$")


class Names:
    """What the documents' names and addresses resolve against."""

    def __init__(self, table: SymbolTable, source: set[str], tooling: str = "") -> None:
        """``source`` is every name the source tree's code holds, a define
        with its ``!``; ``tooling`` the text of the Python that builds it."""
        self.table = table
        self.known = set(table.names) | source
        self._sorted = sorted(self.known)
        self._python = set(_WORD.findall(tooling))
        # A start the stock names share, with no end, tells nothing: DATA_.
        bare = [*table.names, *(n[1:] for n in source if n.startswith("!"))]
        self._written = {
            (start, end)
            for start, end in _WRITTEN.findall(tooling)
            if end or not any(name.startswith(start) for name in bare)
        }
        words = Counter(n.partition("_")[0] for n in table.names if "_" in n)
        self._common = {word for word, count in words.items() if count >= COMMON}
        self._capital = {
            word
            for word, _, rest in (n.partition("_") for n in table.names)
            if rest and not _lowercase(rest)
        }

    def has(self, name: str) -> bool:
        """Whether ``name`` is a label or a define, a memory define with or
        without its ``!`` as ``yi symbol`` reads one, or a label the tooling
        writes into a build."""
        return (
            name in self.known
            or (name.startswith(MEMORY_PREFIXES) and f"!{name}" in self.known)
            or any(
                name.removeprefix("!").startswith(start) and name.endswith(end)
                for start, end in self._written
            )
        )

    def starts(self, start: str) -> bool:
        """Whether some name starts with ``start``."""
        if start.startswith(MEMORY_PREFIXES):
            start = f"!{start}"
        at = bisect_right(self._sorted, start)
        return at < len(self._sorted) and self._sorted[at].startswith(start)

    def shaped(self, name: str) -> bool:
        """Whether ``name`` is written as this disassembly writes a label or a
        define (the module's docstring has the rule)."""
        if name.startswith("!"):
            return not re.fullmatch("![a-z]+|![A-Z]+", name)
        if name.startswith(MEMORY_PREFIXES):
            return True
        word, _, rest = name.partition("_")
        if not word or not rest or (name.islower() and name in self._python):
            return False
        if word in self._common and (_lowercase(rest) or word in self._capital):
            return True
        return any(start + name in self.table.names for start in LEFT_OUT)

    def suggestion(self, name: str) -> str:
        """What ``name`` may stand for: the label it is without its start, the
        one at the address it spells, or those that hold its words in
        order."""
        for start in LEFT_OUT:
            if start + name in self.table.names:
                return start + name
        if AUTO_NAME.match(name):
            address = int(name[-6:], 16)
            return self.named(address) or "no label there"
        for start, end in SPRITE_ROUTINES.items():
            if name.startswith(start):
                found = self._holding(name.removeprefix(start), end)
                if found:
                    return _listed(found)
        return _listed(self._holding(name.lstrip("!").partition("_")[2] or name[1:]))

    def _holding(self, text: str, end: str = "") -> list[str]:
        """The names that hold the words of ``text`` in order and end with
        ``end``, the shortest first."""
        words = [word for word in text.split("_") if word]
        pattern = re.compile(
            ".*?".join(re.escape(w) + r"(?!\d)" * w[-1].isdigit() for w in words), re.I
        )
        longest = max(words, key=len).lower()
        return sorted(
            (
                name
                for name, lowered in self._lowered
                if longest in lowered and name.endswith(end) and pattern.search(name)
            ),
            key=lambda name: (len(name), name),
        )

    @cached_property
    def _lowered(self) -> list[tuple[str, str]]:
        return [(n, n.lower()) for n in self._sorted if "_" in n]

    def named(self, address: int) -> str | None:
        """The label, or label and offset, of a ROM ``address`` in either of
        the spellings the mapping gives its byte; ``None`` where there is
        none."""
        offset = rom_offset(address)
        if offset is None:
            return None
        for spelled in (address, bus_address(offset), 0x400000 + offset):
            if located := self.table.label_at(spelled, names_a_place):
                return str(located)
        return None


def _listed(found: list[str]) -> str:
    if not found or len(found) > TOO_MANY:
        return "no such name"
    more = f" (+{len(found) - SUGGESTED})" if len(found) > SUGGESTED else ""
    return " or ".join(found[:SUGGESTED]) + more


def _lowercase(text: str) -> bool:
    return any(character.islower() for character in text)


def source_names(src_dir: Path) -> set[str]:
    """Every name the code of the ``.asm`` files under ``src_dir`` holds,
    comments left out, a define with its ``!``."""
    files = sorted(src_dir.rglob("*.asm"))
    if not files:
        raise FileNotFoundError(f"no .asm file under {src_dir}")
    found: set[str] = set()
    for text in _texts(files, "latin-1"):
        for line in text.splitlines():
            found.update(_CODE_NAME.findall(asm_lex.code(line)))
    return found


def _texts(files: Iterable[Path], encoding: str = "utf-8") -> Iterator[str]:
    """Each file's text, read on threads: the checkout is usually across the
    WSL boundary."""
    with ThreadPoolExecutor() as pool:
        yield from pool.map(lambda path: path.read_text(encoding=encoding), files)


@dataclass(frozen=True)
class Finding:
    line: int
    kind: str
    #: As the document writes it.
    token: str
    suggestion: str


@dataclass(frozen=True)
class _Code:
    """A stretch of code in a document: a code span, or a fenced line."""

    start: int
    text: str


def _code(text: str) -> list[_Code]:
    """The code of Markdown ``text``. A span does not reach past its
    paragraph or its table row."""
    found: list[_Code] = []
    blocks: list[_Code] = []
    fence = ""
    at = 0
    together = False
    for line in text.splitlines(keepends=True):
        start, at = at, at + len(line)
        mark = _FENCE.match(line)
        if fence:
            if mark and mark[1].startswith(fence):
                fence = ""
            else:
                found.append(_Code(start, line))
            together = False
        elif mark:
            fence = mark[1]
            together = False
        elif not line.strip() or line.lstrip().startswith("|"):
            blocks.append(_Code(start, line))
            together = False
        elif together:
            blocks[-1] = _Code(blocks[-1].start, blocks[-1].text + line)
        else:
            blocks.append(_Code(start, line))
            together = True
    for block in blocks:
        for span in _SPAN.finditer(block.text):
            found.append(_Code(block.start + span.start(2), span[2]))
    return found


def check_text(text: str, names: Names) -> list[Finding]:
    """The findings of one document, in its order, a token once a line."""
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    code = _code(text)
    found = [
        *_unknown(code, names),
        *_addresses(text, code, starts, names),
    ]
    placed = sorted(found, key=lambda one: one[0])
    return list(
        dict.fromkeys(
            Finding(bisect_right(starts, at), kind, " ".join(token.split()), suggestion)
            for at, kind, token, suggestion in placed
        )
    )


type _Placed = tuple[int, str, str, str]


def _unknown(code: list[_Code], names: Names) -> Iterator[_Placed]:
    for part in code:
        for m in _NAME.finditer(part.text):
            name = m[1]
            if (m[2] or "")[1:] in _EXTENSIONS:
                continue
            if names.has(name) or not names.shaped(name):
                continue
            if name.endswith("_") or _CUT_SHORT.match(part.text, m.end()):
                if not names.starts(name):
                    full = next(
                        (s + name for s in LEFT_OUT if names.starts(s + name)), ""
                    )
                    yield (
                        part.start + m.start(),
                        UNKNOWN,
                        name,
                        full or "no name starts so",
                    )
                continue
            if any(map(_STANDS_FOR.fullmatch, name.split("_")[1:])):
                continue
            yield part.start + m.start(), UNKNOWN, name, names.suggestion(name)


def _addresses(
    text: str, code: list[_Code], starts: list[int], names: Names
) -> Iterator[_Placed]:
    commands = [
        range(part.start, part.start + len(part.text))
        for part in code
        if _COMMAND.match(part.text)
    ]
    for m in _ADDRESS.finditer(text):
        if any(m.start() in command for command in commands):
            continue
        line = bisect_right(starts, m.start())
        end = starts[line] if line < len(starts) else len(text)
        said = _said(text[starts[line - 1] : end], names)
        if _OTHER_RELEASE.match(text, m.end()) or _MACRO_CALL.search(
            text, starts[line - 1], m.start()
        ):
            continue
        for written, span in _cited(m):
            if _fixed(span) or (":" not in written and _file_offset(span, names)):
                continue
            shown = [names.named(address) for address in span]
            if None in shown:
                continue
            on_line = [said.get(rom_offset(address)) for address in span]
            if None in on_line:
                yield m.start(), RAW, written, " to ".join(shown)
            else:
                yield m.start(), REDUNDANT, written, " to ".join(on_line)


def _cited(m: re.Match[str]) -> Iterator[tuple[str, tuple[int, ...]]]:
    """What an address citation names, each as written: an address, or a
    range's two ends."""
    first = parse_address(m["first"])
    bank = first & 0xFF0000
    last = None
    if m["last"]:
        last = parse_address(m["last"])
    elif m["short"]:
        last = bank | int(m["short"].removeprefix("$"), 16)
    if last is not None:
        if rom_offset(first) is not None and rom_offset(last) is not None:
            yield m[0], (first, last)
            return
        yield m["first"], (first,)
        if m["last"]:
            yield m["last"], (last,)
        return
    yield m["first"], (first,)
    for other in (m["others"] or "").split("/")[1:]:
        yield f"/{other}", (bank | int(other.removeprefix("$"), 16),)


def _fixed(span: tuple[int, ...]) -> bool:
    """Whether the hardware or the mapping fixes what ``span`` cites: not ROM,
    the header and vectors, a bank's last byte, or whole banks."""
    if any(rom_offset(a) is None for a in span):
        return True
    if all(a & 0x7FFFFF in HEADER for a in span):
        return True
    if len(span) == 1:
        return span[0] & 0xFFFF == 0xFFFF
    first, last = span
    return first % LOROM_BANK == 0 and last % LOROM_BANK in (0, LOROM_BANK - 1)


def _file_offset(span: tuple[int, ...], names: Names) -> bool:
    """Whether ``span``, written ``$1FA000``, is an offset in the image: a
    number inside it in a bank no label is in, the source naming those bytes
    in ``$40-$5F``."""
    return any(
        a < IMAGE_SIZE and names.table.label_at(a, names_a_place) is None for a in span
    )


def _said(line: str, names: Names) -> dict[int | None, str]:
    """The image offsets the labels on ``line`` name, each with the label as
    the line writes it."""
    return {
        rom_offset(names.table.names[m[1]] + int(m[2] or "0", 16)): m[0]
        for m in _TARGET.finditer(line)
        if m[1] in names.table.names
    }


def documents(paths: Iterable[Path]) -> list[Path]:
    """The files ``paths`` name: a file itself, a folder's ``.md`` files. One
    that does not exist, or a folder without any, is refused by name."""
    found: dict[Path, None] = {}
    for path in paths:
        if path.is_dir():
            inside = sorted(path.rglob("*.md"))
            if not inside:
                raise FileNotFoundError(f"no .md file under {path}")
            found.update(dict.fromkeys(inside))
        elif path.is_file():
            found[path] = None
        else:
            raise FileNotFoundError(f"no file or folder at {path}")
    return list(found)


def report(found: dict[str, list[Finding]], summary: bool) -> int:
    """Print the findings of each document, or with ``summary`` their counts,
    then the count of each kind; the exit status."""
    total: Counter[str] = Counter()
    for path, findings in found.items():
        counts = Counter(one.kind for one in findings)
        total += counts
        if summary:
            if findings:
                print(f"{path}: {_counted(counts)}")
            continue
        for one in findings:
            print(f"{path}:{one.line}: {one.kind}: {one.token} -> {one.suggestion}")
    print(f"{len(found)} document(s): {_counted(total)}")
    return 1 if total else 0


def _counted(counts: Counter[str]) -> str:
    return ", ".join(f"{counts[kind]} {kind}" for kind in KINDS)


def run_docs(args: argparse.Namespace) -> int:
    files = documents(args.paths or [DOCS_DIR])
    table = load_symbol_table(
        DEFAULT_VERSION, args.src, args.assets, args.output_dir, Printed(stderr=True)
    )
    tooling = "\n".join(_texts(sorted((WORK_ROOT / "yi_tools").rglob("*.py"))))
    names = Names(table, source_names(args.src), tooling)
    return report(
        {
            relative_or_absolute(path): check_text(text, names)
            for path, text in zip(files, _texts(files), strict=True)
        },
        args.summary,
    )


def add_docs_command(commands) -> None:
    """Register ``docs`` on the ``yi`` parser."""
    docs = commands.add_parser(
        "docs",
        help="the unknown labels and raw ROM addresses the documentation cites",
    )
    docs.add_argument(
        "paths",
        nargs="*",
        type=Path,
        metavar="path",
        help="a document, or a folder of .md files (default docs/yi)",
    )
    docs.add_argument(
        "--summary", action="store_true", help="print each document's counts only"
    )
    add_tree_arguments(
        docs, "assets root, for building the symbols", "where the symbols live"
    )
    docs.set_defaults(run=run_docs)
