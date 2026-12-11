"""``yi audio``: the SPC700 upload streams, the block sets, ARAM after a route
of uploads, a song's or sound effect's structure, and what nothing reaches.

Each reads the built ROM and its symbols in the output directory, the sound
engine's among them, built first when one is missing or stale
(:func:`~yi_tools.symbol_build.ensure_symbols`); the reading is
:mod:`yi_tools.audio`. Progress goes to stderr.
"""

from __future__ import annotations

import argparse
import sys

from yi_tools import audio
from yi_tools.audio import Aram, AudioError, Tables
from yi_tools.build import engine_symbols_path, output_path
from yi_tools.paths import add_tree_arguments
from yi_tools.rom_versions import DEFAULT_VERSION
from yi_tools.symbol_build import ensure_symbols
from yi_tools.symbols import SymbolTable, load_symbol_file, names_a_place

_ASSETS = "extracted assets root, for building the ROM when it is stale"
_OUTPUT = "where the ROM and its symbols are built and read"
#: Events of a track a line.
_PER_LINE = 12


def _say(message: str) -> None:
    print(f"> {message}", file=sys.stderr)


def _tables(args: argparse.Namespace) -> tuple[Tables, int, dict[int, str]]:
    """The tables, the image's size, and the label at each block's stream."""
    main, superfx = ensure_symbols(
        DEFAULT_VERSION, args.src, args.assets, args.output_dir, _say, engine=True
    )
    symbols = SymbolTable(load_symbol_file(main), load_symbol_file(superfx))
    image = output_path(DEFAULT_VERSION, args.output_dir).read_bytes()
    names = {name: symbols.address_of(name) for name in audio.TABLE_LABELS}
    engine = load_symbol_file(engine_symbols_path(DEFAULT_VERSION, args.output_dir))
    tables = audio.read_tables(image, names, dict(engine.labels))
    labels = {
        block: str(symbols.label_at(stream.address, names_a_place))
        for block, stream in tables.streams.items()
    }
    return tables, len(image), labels


def _setting(text: str) -> int:
    name = text.lower()
    if name in audio.EVENT_NAMES:
        return audio.EVENT_NAMES[name]
    try:
        value = int(name.removeprefix("$").removeprefix("0x"), 16)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"{text!r} is no setting: give $00-$13 or one of "
            f"{', '.join(audio.EVENT_NAMES)}"
        ) from None
    if value not in audio.SETTINGS:
        raise argparse.ArgumentTypeError(f"no music setting {text}")
    return value


def _id(text: str) -> int:
    try:
        return int(text.removeprefix("$").removeprefix("0x"), 16)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is no hex ID") from None


def _event(setting: int) -> str:
    return audio.EVENTS.get(setting, "level header")


def _span(start: int, end: int) -> str:
    """``$start-$last`` of a run whose ``end`` is exclusive."""
    return f"${start:04X}-${end - 1:04X}"


def _kind_at(tables: Tables, block: int, at: int) -> str:
    stream = tables.streams[block]
    for chunk in stream.chunks:
        if chunk.dest <= at < chunk.end:
            return tables.kind(stream, chunk)
    raise AudioError(f"block ${block:02X} writes nothing at ${at:04X}")


# --- streams, sets ------------------------------------------------------------


def run_streams(args: argparse.Namespace) -> int:
    tables, size, labels = _tables(args)
    total = sum(stream.size for stream in tables.streams.values())
    print(
        f"{len(tables.streams)} streams, {total:,} bytes "
        f"({100 * total / size:.1f} % of the image)"
    )
    for block, stream in tables.streams.items():
        print(
            f"${block:02X}  {labels[block]}  ${stream.address:06X}  "
            f"{stream.size:,} bytes, starts the engine at ${stream.jump:04X}"
        )
        for chunk in stream.chunks:
            print(
                f"      {_span(chunk.dest, chunk.end)}  {len(chunk.data):6,}  "
                f"{tables.kind(stream, chunk)}"
            )
    return 0


def run_sets(args: argparse.Namespace) -> int:
    tables, _, labels = _tables(args)
    for row in range(len(tables.rows)):
        settings = tables.settings_of(row)
        named = " ".join(f"${s:02X}" for s in settings) or "no setting"
        print(f"row {row:2}  settings {named}")
        for block in tables.row_blocks(row):
            print(f"        ${block:02X}  {labels[block]}")
        for setting in settings:
            if setting in audio.EVENTS:
                print(f"        ${setting:02X}: {audio.EVENTS[setting]}")
    print("settings $00-$0F not named above come from a level header")
    return 0


# --- aram ---------------------------------------------------------------------


def _route(tables: Tables, route: list[int]) -> Aram:
    aram, uploads = audio.residency(tables, route)
    print("route")
    for upload in uploads:
        sent = " ".join(f"${b:02X}" for b in upload.blocks) or "nothing new"
        print(
            f"  ${upload.setting:02X}  {_event(upload.setting)}: "
            f"row {upload.row}, uploads {sent}"
        )
    return aram


def run_aram(args: argparse.Namespace) -> int:
    tables, _, labels = _tables(args)
    aram = _route(tables, args.route)
    print("ARAM from $0400")
    for start, end, writer in aram.runs():
        if end <= 0x0400:
            continue
        start = max(start, 0x0400)
        if writer is None:
            print(f"  {_span(start, end)}  not written")
        else:
            kind = _kind_at(tables, writer, start)
            print(f"  {_span(start, end)}  ${writer:02X} {labels[writer]}  {kind}")
    _resident_songs(aram)
    _resident_samples(aram)
    return 0


def _resident_songs(aram: Aram) -> None:
    print("songs")
    for song in audio.SONG_IDS:
        address = audio.song_pointer(aram, song)
        if address is None:
            continue
        pointer = aram.writer[aram.addresses.song_pointer_at(song)]
        _, stale = audio.resident_song(aram, song)
        state = f"stale: {stale}" if stale else f"by ${pointer:02X}"
        print(f"  ${song:02X}  ${address:04X}  {state}")


def _resident_samples(aram: Aram) -> None:
    use = audio.sample_use(aram)
    print("sample directory entries nothing resident selects")
    for entry, start in audio.directory_entries(aram).items():
        if entry in use.selected:
            continue
        writer = aram.writer[aram.addresses.entry_at(entry)]
        if start == 0xFFFF:
            print(f"  ${entry:02X}  $FFFF, by ${writer:02X}")
            continue
        if aram.writer[start] != writer:
            print(f"  ${entry:02X}  ${start:04X}, stale: entry by ${writer:02X}")
            continue
        size = audio.sample_size(aram, start)
        print(f"  ${entry:02X}  ${start:04X}, {size:,} bytes, by ${writer:02X}")
    if use.stale:
        print(f"  (stale songs left out: {_ids(use.stale)})")


def _ids(ids) -> str:
    return " ".join(f"${i:02X}" for i in sorted(ids))


# --- song, sfx ----------------------------------------------------------------


def run_song(args: argparse.Namespace) -> int:
    tables, _, _ = _tables(args)
    if args.block is not None:
        if args.block not in tables.streams:
            raise AudioError(f"no block ${args.block:02X}")
        aram = audio.alone(tables, args.block)
        print(f"over the engine stream: ${args.block:02X}")
    else:
        aram = _route(tables, args.after)
    walked = audio.walk_song(aram, args.id)
    if walked is None:
        raise AudioError(f"no song ${args.id:02X} is resident")
    print(
        f"song ${args.id:02X}: phrase list ${walked.address:04X}, "
        f"{len(walked.patterns)} patterns, {len(walked.tracks)} tracks, "
        f"{len(walked.subroutines)} subroutines, {len(walked.reached):,} bytes"
    )
    for at, kind, value in walked.phrases:
        print(f"  ${at:04X}  {_phrase(kind, value)}")
    for address, voices in sorted(walked.patterns.items()):
        named = " ".join(f"${v:04X}" if v >> 8 else "-" for v in voices)
        print(f"pattern ${address:04X}: {named}")
    for title, tracks in (("track", walked.tracks), ("subroutine", walked.subroutines)):
        for address, events in sorted(tracks.items()):
            print(f"{title} ${address:04X}, {_size(events)} bytes")
            _events(events)
    used = _ids(walked.instruments_used())
    print(f"instruments {used or 'none'}")
    return 0


def _phrase(kind: str, value: tuple[int, ...]) -> str:
    if kind == "pattern":
        return f"pattern ${value[0]:04X}"
    if kind == "loop":
        return f"loop ${value[0] & 0xFF:02X} to ${value[1]:04X}"
    return kind


def _size(events) -> int:
    return sum(len(e.data) for e in events)


def _events(events) -> None:
    for at in range(0, len(events), _PER_LINE):
        line = events[at : at + _PER_LINE]
        print(f"  ${line[0].address:04X}  " + "  ".join(e.data.hex(" ") for e in line))


def run_sfx(args: argparse.Namespace) -> int:
    tables, _, _ = _tables(args)
    aram = audio.alone(tables, tables.engine.block)
    if args.id is None:
        reach = audio.sfx_reach(aram)
        reachable = audio.reachable_sfx(aram)
        print("ID   script  bytes  only it  chain  port 3 or chain")
        for sfx in audio.SFX_IDS:
            others = set().union(*(r for other, r in reach.items() if other != sfx))
            chain = audio.chained(aram, sfx)
            pointer = audio.sfx_pointer(aram, sfx)
            print(
                f"${sfx:02X}  ${pointer:04X}  {len(reach[sfx]):5}  "
                f"{len(reach[sfx] - others):7}  "
                f"{f'${chain:02X}' if chain else '-':5}  "
                f"{'yes' if sfx in reachable else 'no'}"
            )
        return 0
    script = audio.walk_sfx(aram, args.id)
    if script is None:
        print(f"sound ${args.id:02X}: no script (pointer $0000)")
        return 0
    chain = audio.chained(aram, args.id)
    print(
        f"sound ${args.id:02X}: script ${script.address:04X}, "
        f"{len(script.reached)} bytes"
        + (f", starts ${chain:02X} with it" if chain else "")
    )
    _events(script.events)
    print(f"SFX instruments {_ids(script.instruments) or 'none'}")
    return 0


# --- unreached ----------------------------------------------------------------


def run_unreached(args: argparse.Namespace) -> int:
    tables, _, labels = _tables(args)
    print("song data no song reaches (each block's songs read over the engine)")
    for block, stream in tables.streams.items():
        if not any(tables.kind(stream, c) == "song pointers" for c in stream.chunks):
            continue
        runs = audio.unreached_song_data(tables, block)
        if runs:
            print(f"  ${block:02X} {labels[block]}: {_runs(runs)}")

    engine = audio.alone(tables, tables.engine.block)
    reach = audio.sfx_reach(engine)
    at = tables.addresses
    scripts = set(range(at.sfx_scripts, at.sfx_instruments))
    left = audio.runs_of(scripts - set().union(*reach.values()))
    print(f"SFX script bytes no sound ID reaches: {_runs(left) if left else 'none'}")
    reachable = audio.reachable_sfx(engine)
    unreachable = [s for s in audio.SFX_IDS if s not in reachable]
    print(
        f"sound IDs neither port 3 nor the chain table starts: {_ids(unreachable)}"
        " (`yi audio sfx` has each ID's bytes)"
    )
    no_script = [s for s in audio.SFX_IDS if audio.sfx_pointer(engine, s) == 0]
    print(f"sound IDs without a script: {_ids(no_script)}")

    print("sample bytes past the end of every sample of their own stream")
    for block in tables.streams:
        runs = audio.unreached_sample_bytes(tables, block)
        if runs:
            print(f"  ${block:02X} {labels[block]}: {_runs(runs)}")

    print("chunks that start with what an earlier stream writes at the same address")
    for block, dest, size, same in audio.repeated_chunks(tables):
        whole = len(
            next(c for c in tables.streams[block].chunks if c.dest == dest).data
        )
        part = "all" if size == whole else f"{size:,} of {whole:,}"
        print(f"  ${block:02X} ${dest:04X}: {part} bytes, as ${same:02X}")
    print("byte-identical samples, by block and directory entry")
    samples = audio.stream_samples(tables)
    for group in audio.duplicate_samples(tables):
        named = " = ".join(f"${b:02X}/{e:02X}" for b, e in group)
        print(f"  {named}  {len(samples[group[0]]):,} bytes")

    print(
        f"ARAM from ${tables.addresses.boot:04X} no stream writes: "
        f"{_runs(audio.never_written(tables))}"
    )

    print(
        "samples no resident song, sound or voice-7 preset selects, on the route "
        "to each block-set row: reset, the world map, the row's setting"
    )
    for (block, start), (size, entries) in audio.unselected_samples(
        tables, audio.row_routes(tables)
    ).items():
        print(
            f"  ${block:02X} {labels[block]}: ${start:04X}, {size:,} bytes, "
            f"entries {_ids(entries)}"
        )
    return 0


def _runs(runs) -> str:
    total = sum(end - start for start, end in runs)
    return f"{total:,} bytes in " + ", ".join(_span(s, e) for s, e in runs)


def add_audio_commands(commands) -> None:
    """Register ``audio`` and its subcommands on the ``yi`` parser."""
    parser = commands.add_parser(
        "audio",
        help="the SPC700 streams, ARAM after a route, songs, sounds, unreached data",
    )
    sub = parser.add_subparsers(dest="audio_command", metavar="<what>", required=True)

    def add(name: str, help: str, run) -> argparse.ArgumentParser:
        found = sub.add_parser(name, help=help)
        add_tree_arguments(found, _ASSETS, _OUTPUT)
        found.set_defaults(run=run)
        return found

    add("streams", "every upload stream and the chunks it writes", run_streams)
    add(
        "sets",
        "the block-set rows and the settings and events that pick them",
        run_sets,
    )
    aram = add("aram", "what ARAM holds after a route of music settings", run_aram)
    aram.add_argument(
        "route",
        nargs="+",
        type=_setting,
        help="settings in order: $00-$13, or reset, map, intro, bonus, bowser, credits",
    )
    song = add("song", "a song's phrases, patterns and tracks", run_song)
    song.add_argument("id", type=_id, help="song ID, $01-$13")
    where = song.add_mutually_exclusive_group()
    where.add_argument(
        "--after",
        nargs="+",
        type=_setting,
        default=[audio.RESET, audio.EVENT_NAMES["map"]],
        metavar="SETTING",
        help="read it in ARAM after this route (default: reset map)",
    )
    where.add_argument(
        "--block", type=_id, help="read the songs this block points at, over the engine"
    )
    sfx = add("sfx", "a sound effect's script, or every ID's in a table", run_sfx)
    sfx.add_argument("id", nargs="?", type=_id, help="sound ID, $01-$CF")
    add("unreached", "audio data nothing reaches", run_unreached)
