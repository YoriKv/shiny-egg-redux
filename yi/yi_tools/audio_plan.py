"""Where a build with custom-audio puts each movable piece of audio RAM, and
the check that every route of uploads still leaves what plays intact.

**The pieces.** Each define of the layout (``AudioLayout/Layout.asm``; the
stand-in in ``Features/Defaults`` holds the cartridge's addresses) is where
some streams' chunks start: an engine table, the sample directory or the
instrument table, a sample pack, a music block's song data. A plan reads the
stand-in build's streams, finds each chunk's define (:func:`homes`), and
gives every define an address; a chunk moves with its define, whole.

**The policy** (:func:`plan`). The engine's code stays where the boot jumps.
Its tables, the songs every level keeps, the sample directory and instrument
table (on a page) follow it, in the order that wastes least, then the global
pack and the kept songs' second chunk. A level's song data follows that chunk
at the stand-in's distance, so the world map's own songs still run on into
it. A level's sample pack, and the Bowser pack, end at the IPL ROM's page,
and the stock songs' echo buffer ends where they start
(``!ARAM_SPC_StockEchoEnd``). A custom song takes a level's song data and
pack: from the song data to the IPL ROM's page is one run, less a pack the
level keeps because the world map sent it already. The title's and the
credits' samples start with the global pack, their songs with a level's. Song
data keeps the stand-in's offset in its page: a track pointer crossing a page
costs the engine an instruction, and moving which bytes do may move a dropped
tick of the stock songs.

**The check** (:func:`check`). For every route of :func:`routes`, after each
upload, ARAM is simulated twice, by chunk: as the stand-in build leaves it
and as the plan does. What must be intact is every chunk of the row's own
blocks, the engine's code, the songs a level keeps from earlier uploads (the
ones the stand-in leaves whole) with their pointers, and the directory
entries and samples a kept song or a sound selects that an earlier upload
wrote. Each must still hold its chunk's bytes under the plan, and no echo
buffer a playable song sets may lie over one. A plan that fails is refused
by name, as is a chunk past the top or over the engine's code, which the
upload receiver runs from at game over and reset.

**A built ROM's tables** are read by :func:`read_rom`, the one reader of a
ROM on disk: its symbol files and the MSU-1 data file beside it.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import permutations
from pathlib import Path

from yi_tools import audio
from yi_tools.audio import Tables
from yi_tools.build import engine_symbol_file, symbol_files
from yi_tools.msu import msu_path
from yi_tools.symbols import SymbolTable, load_symbol_file

#: Where the build writes the plan, under an include root of its own, and
#: where the stand-in sits under ``Features/Defaults``.
FRAGMENT = Path("AudioLayout") / "Layout.asm"
PREFIX = "!ARAM_SPC_"
#: The first byte of the page the IPL ROM shadows when it is mapped in.
TOP = 0xFFC0
PAGE = 0x100

#: The defines whose chunks sit anywhere in their span: an engine table, or
#: one indexed by entry, row or song.
TABLES = (
    "SfxCode",
    "TblSfxChain",
    "TblNoteGateVelocity",
    "SongPointers",
    "TblSampleDir",
    "TblInstruments",
)
#: The defines a chunk starts at.
DATA = (
    "GlobalSamples",
    "TitleSamples",
    "EndingSamples",
    "BowserSamples",
    "LevelSamples",
    "TitleSongData",
    "KeptSongsLow",
    "KeptSongs",
    "LevelSongData",
    "EndingSongData",
)
SONG_DATA = ("TitleSongData", "KeptSongsLow", "KeptSongs", "LevelSongData")
SONG_DATA += ("EndingSongData",)
#: The data defines only the title's stream, or the credits' blocks, start at.
_ROLES = {
    "TitleSamples": "title",
    "TitleSongData": "title",
    "EndingSamples": "credits",
    "EndingSongData": "credits",
}
#: The defines a plan writes besides those, in the fragment's order.
DERIVED = ("TblInstrumentsEnd", "StockEchoEnd")
_DEFINE = re.compile(r"^!ARAM_SPC_(\w+)\s*=\s*\$([0-9A-Fa-f]{2,4})\b", re.MULTILINE)


class PlanError(ValueError):
    """A layout that cannot hold what plays, by what does not fit."""


def read_stand_in(path: Path) -> dict[str, int]:
    """The addresses of the layout file at ``path``, by define name without
    the prefix; a define set by an expression is left out."""
    return {name: int(value, 16) for name, value in _DEFINE.findall(path.read_text())}


def read_build(
    image: bytes,
    symbols: Path,
    superfx_symbols: Path,
    engine_symbols: Path,
    data: bytes | None = None,
) -> Tables:
    """The audio tables of a built ``image``, by its three symbol files; a
    stream in the MSU-1 data file from its bytes ``data``
    (:func:`yi_tools.audio.read_tables`)."""
    table = SymbolTable(load_symbol_file(symbols), load_symbol_file(superfx_symbols))
    names = audio.table_addresses(table.address_of)
    return audio.read_tables(
        image, names, dict(load_symbol_file(engine_symbols).labels), data
    )


def read_rom(rom: Path) -> Tables:
    """The audio tables of the built ROM at ``rom``, by its three symbol files
    beside it, its songs' streams in the MSU-1 data file from the one beside
    it (:func:`yi_tools.msu.msu_path`) when there is one. A stream in a file
    that is not there raises :class:`~yi_tools.audio.AudioError` naming its
    block; ``OSError`` when a file cannot be read."""
    main, superfx = symbol_files(rom)
    beside = msu_path(rom)
    data = beside.read_bytes() if beside.is_file() else None
    return read_build(rom.read_bytes(), main, superfx, engine_symbol_file(rom), data)


@dataclass(frozen=True)
class Need:
    """What a custom song takes in the tables: its instrument rows and its
    directory entries."""

    rows: int
    entries: int


@dataclass(frozen=True)
class Home:
    """Where a chunk sits: ``define`` and its offset from it, or ``None`` for
    the engine's code, which stays."""

    define: str | None
    offset: int


def homes(tables: Tables, stand_in: Mapping[str, int]) -> dict[tuple[int, int], Home]:
    """Each chunk's home, by ``(block, chunk index)``, in the build of
    ``tables``, whose layout is ``stand_in``."""
    spans = _spans(tables, stand_in)
    engine = tables.engine.block
    credits = set(tables.row_blocks(tables.row_of[audio.EVENT_NAMES["credits"]]))
    found = {}
    for block, stream in tables.streams.items():
        role = "title" if block == engine else "credits" if block in credits else None
        for index, chunk in enumerate(stream.chunks):
            tabled = [n for n, (s, e) in spans.items() if s <= chunk.dest < e]
            if tabled:
                (name,) = tabled
                if chunk.end > spans[name][1]:
                    span = audio.hex_span(chunk.dest, chunk.end)
                    raise PlanError(
                        f"block ${block:02X}'s chunk {span} runs past "
                        f"!ARAM_SPC_{name}'s span"
                    )
                found[block, index] = Home(name, chunk.dest - stand_in[name])
                continue
            named = [
                n for n in DATA if stand_in[n] == chunk.dest and _ROLES.get(n) == role
            ]
            if len(named) == 1:
                found[block, index] = Home(named[0], 0)
            elif block == engine and tables.kind(stream, chunk) in _CODE:
                found[block, index] = Home(None, 0)
            else:
                raise PlanError(
                    f"block ${block:02X}'s chunk at ${chunk.dest:04X} starts at no "
                    "address the audio layout names"
                )
    return found


#: The kinds of the engine's chunks that stay.
_CODE = ("engine code", "SFX data and code")


def _spans(tables: Tables, stand_in: Mapping[str, int]) -> dict[str, tuple[int, int]]:
    at = tables.addresses
    engine = {c.dest: c.end for c in tables.engine.chunks}
    spans = {
        name: (stand_in[name], engine[stand_in[name]])
        for name in ("SfxCode", "TblSfxChain", "TblNoteGateVelocity")
    }
    spans["SongPointers"] = (at.song_pointers, at.song_pointer_at(audio.SONG_IDS.stop))
    spans["TblSampleDir"] = (at.directory, at.instruments)
    spans["TblInstruments"] = (at.instruments, at.instruments_end)
    return spans


@dataclass(frozen=True)
class Plan:
    """Every define's address, and the run a custom song takes."""

    defines: Mapping[str, int]
    #: ``(start, end)``, ``end`` exclusive.
    custom: tuple[int, int]
    #: The custom song's first directory entry and instrument row.
    first_entry: int
    first_row: int

    @property
    def room(self) -> int:
        return self.custom[1] - self.custom[0]


def plan(tables: Tables, stand_in: Mapping[str, int], need: Need | None = None) -> Plan:
    """The layout for the build of ``tables`` (its layout ``stand_in``),
    with the tables sized for ``need`` when given, else as large as the
    stand-in's; refused by name when a route would lose what plays
    (:func:`check`)."""
    found = homes(tables, stand_in)
    extent = _extents(tables, found)
    spans = _spans(tables, stand_in)
    pinned = max(
        tables.streams[b].chunks[i].end
        for (b, i), h in found.items()
        if h.define is None
    )
    first_entry, first_row = _firsts(tables, found, extent)
    if need is None:
        entries = (spans["TblSampleDir"][1] - spans["TblSampleDir"][0]) // 4
        rows = (
            spans["TblInstruments"][1] - spans["TblInstruments"][0]
        ) // audio.INSTRUMENT_SIZE
    else:
        entries = max(extent["TblSampleDir"] // 4, first_entry + need.entries)
        rows = max(
            extent["TblInstruments"] // audio.INSTRUMENT_SIZE, first_row + need.rows
        )
    tables_size = 4 * entries + audio.INSTRUMENT_SIZE * rows
    low = [(name, spans[name][1] - spans[name][0], None) for name in TABLES[:4]]
    low += [
        ("KeptSongsLow", extent["KeptSongsLow"], stand_in["KeptSongsLow"]),
        ("TblSampleDir", tables_size, 0),
    ]
    last = ("GlobalSamples", extent["GlobalSamples"], None)
    at = _low(low, last, pinned, stand_in["KeptSongs"])
    at["TblInstruments"] = at["TblSampleDir"] + 4 * entries
    at["TblInstrumentsEnd"] = at["TblInstruments"] + audio.INSTRUMENT_SIZE * rows
    at["TitleSamples"] = at["EndingSamples"] = at["GlobalSamples"]
    head = stand_in["LevelSongData"] - stand_in["KeptSongs"]
    at["LevelSongData"] = at["KeptSongs"] + head
    for name in ("TitleSongData", "EndingSongData"):
        at[name] = _phase(at["LevelSongData"], stand_in[name])
    for name in ("LevelSamples", "BowserSamples"):
        at[name] = TOP - extent[name]
    at["StockEchoEnd"] = min(at["LevelSamples"], at["BowserSamples"]) >> 8
    defines = {name: at[name] for name in (*TABLES, *DATA, *DERIVED)}
    problems = check(tables, stand_in, defines)
    if problems:
        shown = "\n  ".join(problems[:8])
        more = f"\n  ({len(problems) - 8} more)" if len(problems) > 8 else ""
        raise PlanError(f"the audio layout loses what plays:\n  {shown}{more}")
    return Plan(defines, (at["LevelSongData"], TOP), first_entry, first_row)


def _low(
    pieces: Sequence[tuple[str, int, int | None]],
    last: tuple[str, int, int | None],
    start: int,
    kept: int,
) -> dict[str, int]:
    """The pieces below the kept songs' second chunk, from ``start``, in the
    order that starts that chunk lowest, ``last`` last: each ``(define,
    size, like)`` keeps ``like``'s offset in its page when ``like`` is given,
    and so does the chunk, ``kept``'s. The global pack goes last, so the
    title's and the credits' larger packs from its start run on only into
    the kept songs, which neither plays."""
    best: tuple[int, dict[str, int]] | None = None
    for order in ((*permuted, last) for permuted in permutations(pieces)):
        at, here = {}, start
        for name, size, like in order:
            at[name] = here if like is None else _phase(here, like)
            here = at[name] + size
        at["KeptSongs"] = _phase(here, kept)
        if best is None or at["KeptSongs"] < best[0]:
            best = at["KeptSongs"], at
    assert best is not None
    return best[1]


def _phase(at: int, like: int) -> int:
    """The first address from ``at`` with ``like``'s offset in its page."""
    return at + ((like - at) & (PAGE - 1))


def _extents(tables: Tables, found: Mapping[tuple[int, int], Home]) -> dict[str, int]:
    """Each define's bytes: the furthest any of its chunks reaches."""
    extent: dict[str, int] = {}
    for (block, index), home in found.items():
        if home.define is not None:
            size = home.offset + len(tables.streams[block].chunks[index].data)
            extent[home.define] = max(extent.get(home.define, 0), size)
    return extent


def _firsts(
    tables: Tables, found: Mapping[tuple[int, int], Home], extent: Mapping[str, int]
) -> tuple[int, int]:
    """The directory entry and instrument row a custom song's own start at:
    past the global pack's entries (the world map's first block's), and past
    the rows a music block writes."""
    (block, *_) = tables.row_blocks(tables.row_of[audio.EVENT_NAMES["map"]])
    entry = max(
        found[block, index].offset + len(chunk.data)
        for index, chunk in enumerate(tables.streams[block].chunks)
        if found[block, index].define == "TblSampleDir"
    )
    return entry // 4, extent["TblInstruments"] // audio.INSTRUMENT_SIZE


def write(plan_: Plan, root: Path) -> Path:
    """``plan_`` as the layout fragment under ``root``, the include root the
    build puts ahead of ``Features/Defaults``."""
    path = root / FRAGMENT
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "; The audio layout of a build with custom-audio on, written by the build "
        "(yi_tools/audio_plan.py).",
        "",
    ]
    for name, value in plan_.defines.items():
        width = 2 if name == "StockEchoEnd" else 4
        lines.append(f"{PREFIX}{name} = ${value:0{width}X}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


# --- The check ------------------------------------------------------------------


def routes(tables: Tables) -> list[tuple[int, ...]]:
    """The routes the check simulates: from a reset, every row's first setting
    then every row's, from the world map or not, and the intro then the world
    map then each row."""
    first = [tables.settings_of(row)[0] for row in range(len(tables.rows))]
    reset, map_, intro = (
        audio.RESET,
        audio.EVENT_NAMES["map"],
        audio.EVENT_NAMES["intro"],
    )
    found = [(reset, intro, map_, a) for a in first]
    for a in first:
        for b in first:
            found += [(reset, a, b), (reset, map_, a, b)]
    return found


@dataclass
class _Layout:
    """Where each chunk goes under one layout."""

    tables: Tables
    dest: dict[tuple[int, int], int]
    echo_end: int
    ids: dict[tuple[int, int], int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.ids = {key: n + 1 for n, key in enumerate(self.dest)}
        self.keys = {n: key for key, n in self.ids.items()}

    def owners(self, uploads: Iterable[int]) -> list[int]:
        owner = [0] * audio.ARAM_SIZE
        for block in uploads:
            for index, chunk in enumerate(self.tables.streams[block].chunks):
                at = self.dest[block, index]
                owner[at : at + len(chunk.data)] = [self.ids[block, index]] * len(
                    chunk.data
                )
        return owner


def check(
    tables: Tables, stand_in: Mapping[str, int], defines: Mapping[str, int]
) -> list[str]:
    """What the layout ``defines`` would lose, as a line each; none when it
    keeps everything the build of ``tables`` (its layout ``stand_in``) plays
    on every route of :func:`routes`."""
    found = homes(tables, stand_in)
    problems = _bounds(tables, found, defines)
    if problems:
        return problems
    stock = _Layout(
        tables,
        {key: tables.streams[key[0]].chunks[key[1]].dest for key in found},
        tables.addresses.echo_end_page,
    )
    planned = _Layout(
        tables,
        {
            key: (
                tables.streams[key[0]].chunks[key[1]].dest
                if home.define is None
                else defines[home.define] + home.offset
            )
            for key, home in found.items()
        },
        defines["StockEchoEnd"],
    )
    songs = _songs(tables)
    sounds = _sound_entries(tables)
    pinned = _pinned(tables)
    kept = _kept(tables, stock, songs)
    seen: set[tuple[int, ...]] = set()
    reported: set[str] = set()
    for route in routes(tables):
        for cut in range(2, len(route) + 1):
            prefix = route[:cut]
            if prefix in seen:
                continue
            seen.add(prefix)
            state = _check_state(
                tables, stock, planned, songs, kept, sounds, pinned, prefix
            )
            for line in state:
                if line not in reported:
                    reported.add(line)
                    problems.append(line)
    return problems


def _bounds(
    tables: Tables, found: Mapping[tuple[int, int], Home], defines: Mapping[str, int]
) -> list[str]:
    """Chunks the layout puts past the top, or over the engine's state or
    code."""
    code = [
        (tables.streams[b].chunks[i].dest, tables.streams[b].chunks[i].end)
        for (b, i), h in found.items()
        if h.define is None
    ]
    low = min(start for start, _ in code)
    problems = []
    for (block, index), home in found.items():
        if home.define is None:
            continue
        size = len(tables.streams[block].chunks[index].data)
        start = defines[home.define] + home.offset
        what = f"block ${block:02X}'s chunk at !ARAM_SPC_{home.define}"
        if start + size > TOP:
            problems.append(
                f"{what} would end at ${start + size:04X}, past ${TOP:04X} by "
                f"{start + size - TOP:,} bytes"
            )
        elif start < low or any(s < start + size and start < e for s, e in code):
            problems.append(
                f"{what} would write {audio.hex_span(start, start + size)} over the "
                "engine's state or code, which the upload receiver runs from"
            )
    return problems


@dataclass(frozen=True)
class _Song:
    reached: frozenset[int]
    echo: frozenset[int]
    instruments: frozenset[int]


def _songs(tables: Tables) -> dict[tuple[int, int], _Song]:
    """Each song a block points at, by ``(block, song ID)``, read over the
    engine at the build's addresses."""
    found = {}
    for block in tables.song_blocks():
        for song in audio.songs_of(tables, block):
            found[block, song.id] = _Song(
                frozenset(song.reached),
                frozenset(song.echo_delays),
                frozenset(song.instruments_used()),
            )
    return found


def _kept(
    tables: Tables, stock: _Layout, songs: Mapping[tuple[int, int], _Song]
) -> set[tuple[int, int]]:
    """The songs every level keeps from the world map's uploads, by ``(block,
    song ID)``: those whose pointer and bytes the stand-in leaves whole after
    each level setting. A song only some levels leave whole (a world map song
    a short level's songs miss) is no level's to play."""
    reset, map_ = audio.RESET, audio.EVENT_NAMES["map"]
    found: set[tuple[int, int]] | None = None
    for setting in audio.SETTINGS:
        if setting >= reset or tables.row_of[setting] == tables.row_of[reset]:
            continue
        _, uploads = audio.residency(tables, (reset, map_, setting))
        owner = stock.owners(b for upload in uploads for b in upload.blocks)
        blocks = set(tables.row_blocks(tables.row_of[setting]))
        here = set()
        for (block, song), walked in songs.items():
            pointer = tables.addresses.song_pointer_at(song)
            if (
                block not in blocks
                and {
                    stock.keys.get(owner[a], (None,))[0] for a in (pointer, pointer + 1)
                }
                == {block}
                and _whole(stock, owner, block, walked)
            ):
                here.add((block, song))
        found = here if found is None else found & here
    return found or set()


def _whole(layout: _Layout, owner: Sequence[int], block: int, song: _Song) -> bool:
    return all(layout.keys.get(owner[a], (None,))[0] == block for a in song.reached)


def _sound_entries(tables: Tables) -> set[int]:
    """The directory entries the sound effects and voice-7 presets select."""
    aram = audio.alone(tables, tables.engine.block)
    at = aram.addresses
    rows = {(at.voice7_presets, preset) for preset in range(audio.VOICE7_PRESET_COUNT)}
    for sfx in audio.SFX_IDS:
        script = audio.walk_sfx(aram, sfx)
        rows |= {
            (at.sfx_instruments, n) for n in (script.instruments if script else ())
        }
    sources = {aram.byte(table + audio.INSTRUMENT_SIZE * n) for table, n in rows}
    return {source for source in sources if not source & audio.NOISE}


def _check_state(
    tables: Tables,
    stock: _Layout,
    planned: _Layout,
    songs: Mapping[tuple[int, int], _Song],
    kept: set[tuple[int, int]],
    sounds: set[int],
    pinned: set[tuple[int, int]],
    route: tuple[int, ...],
) -> Iterator[str]:
    aram, uploads = audio.residency(tables, route)
    sent = [block for upload in uploads for block in upload.blocks]
    before = stock.owners(sent)
    after = planned.owners(sent)
    row = tables.row_of[route[-1]]
    blocks = set(tables.row_blocks(row))
    at = tables.addresses
    # (chunk id, offset, end, what) the plan must keep, in the stand-in's ids.
    keep: list[tuple[int, int, int, str]] = []
    for key, n in stock.ids.items():
        block, index = key
        chunk = tables.streams[block].chunks[index]
        if block in blocks or key in pinned:
            keep.append((n, 0, len(chunk.data), f"block ${block:02X}'s chunk"))
    echo: dict[int, set[int]] = {}
    rows: set[int] = set()
    for song in audio.SONG_IDS:
        pointer = at.song_pointer_at(song)
        owner = before[pointer]
        if not owner or before[pointer + 1] != owner:
            continue
        block = stock.keys[owner][0]
        walked = songs.get((block, song))
        if walked is None:
            continue
        if block not in blocks:
            if (block, song) not in kept or not _whole(stock, before, block, walked):
                continue
            what = f"song ${song:02X} kept from block ${block:02X}"
            keep += _ranges(
                stock, before, [pointer, pointer + 1, *walked.reached], what
            )
        for delay in walked.echo:
            echo.setdefault(delay, set()).add(song)
        rows |= walked.instruments
    entries = set(sounds)
    for instrument in rows:
        source = aram.byte(at.instruments + audio.INSTRUMENT_SIZE * instrument)
        if not source & audio.NOISE:
            entries.add(source)
    for entry in sorted(entries):
        address = at.entry_at(entry)
        owner = before[address]
        if not owner or stock.keys[owner][0] in blocks:
            continue
        block = stock.keys[owner][0]
        start = aram.word(address)
        if stock.keys.get(before[start], (None,))[0] != block:
            continue
        size = audio.sample_size(aram, start)
        what = f"entry ${entry:02X} and its sample, kept from block ${block:02X}"
        keep += _ranges(
            stock,
            before,
            [*range(address, address + 4), *range(start, start + size)],
            what,
        )
    name = f"setting ${route[-1]:02X} after " + " ".join(
        f"${s:02X}" for s in route[:-1]
    )
    kept_at: list[tuple[int, int, str]] = []
    for n, lo, hi, what in keep:
        key = stock.keys[n]
        base_stock, base_plan = stock.dest[key], planned.dest[key]
        held = before[base_stock + lo : base_stock + hi]
        if held.count(n) != len(held):
            yield f"{name}: the stand-in itself loses {what}"
            continue
        start = base_plan + lo
        span = after[start : base_plan + hi]
        if span.count(n) != len(span):
            other = next(o for o in span if o != n)
            by = f"block ${planned.keys[other][0]:02X}" if other else "nothing"
            yield (
                f"{name}: {what} at {audio.hex_span(start, base_plan + hi)} is "
                f"overwritten by {by}"
            )
        kept_at.append((start, base_plan + hi, what))
    for delay, by in sorted(echo.items()):
        low, high = audio.echo_buffer(delay, planned.echo_end)
        for start, end, what in kept_at:
            if start < high and low < end:
                yield (
                    f"{name}: the echo buffer of song {audio.hex_ids(by)} at EDL "
                    f"{delay}, {audio.hex_span(low, high)}, lies over {what}"
                )
                break


def _pinned(tables: Tables) -> set[tuple[int, int]]:
    """The engine's chunks every state keeps: its code and its tables."""
    engine = tables.engine
    return {
        (engine.block, index)
        for index, chunk in enumerate(engine.chunks)
        if tables.kind(engine, chunk) in (*_CODE, "SFX chain table")
    }


def _ranges(
    layout: _Layout, owner: Sequence[int], addresses: Iterable[int], what: str
) -> list[tuple[int, int, int, str]]:
    """``addresses`` as ``(chunk id, offset, end, what)`` runs of one chunk."""
    found = []
    for start, end in audio.runs_of(addresses):
        at = start
        while at < end:
            n = owner[at]
            if not n:
                raise PlanError(f"{what}: ${at:04X} was never written")
            stop = at
            while stop < end and owner[stop] == n:
                stop += 1
            base = layout.dest[layout.keys[n]]
            found.append((n, at - base, stop - base, what))
            at = stop
    return found
