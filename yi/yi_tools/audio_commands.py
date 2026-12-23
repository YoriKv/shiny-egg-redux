"""``yi audio``: the SPC700 upload streams, the block sets, ARAM after a route
of uploads, the layout's tables and a custom song's room in each level
(:mod:`yi_tools.audio_layout`), a song's or sound effect's structure, and
what nothing reaches;
``source``, the music blocks written as source (:mod:`yi_tools.audio_source`);
``compile``, an MML song compiled (:mod:`yi_tools.mml`) and, for the
custom-audio driver, laid out (:mod:`yi_tools.audio_layout`); ``render``,
one played in 1-1 to a WAV (:mod:`yi_tools.emu.sound`); ``spc``, the songs
a ``.spc`` holds (:mod:`yi_tools.spc_import`); and ``migrate``, a music folder
of an earlier form rewritten (:func:`yi_tools.custom_songs.migrate`).

Each but ``migrate``, and ``compile`` for the stock driver, reads the built ROM
and its symbols in the output directory, the sound engine's among them, built
first when one is missing or stale
(:func:`~yi_tools.symbol_build.ensure_symbols`), and the MSU-1 data file
beside the ROM where it has one, which holds the streams of the song sets a
build with custom-audio and MSU-1 data carries; the reading is
:mod:`yi_tools.audio`. Progress goes to stderr.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from pathlib import Path

from yi_tools import (
    audio,
    audio_give_up,
    audio_layout,
    audio_source,
    mml,
    spc,
    spc_import,
)
from yi_tools.audio import Aram, AudioError, Tables
from yi_tools.audio_plan import read_rom
from yi_tools.build import engine_symbols_path, output_path
from yi_tools.custom_songs import ADDED_SETTINGS, TO_MAP, migrate
from yi_tools.msu import FILE_ROW, msu_path
from yi_tools.paths import GAME_FOLDER, add_tree_arguments, hex_id, relative_or_absolute
from yi_tools.rom_versions import DEFAULT_VERSION
from yi_tools.sequence import STOCK, encode_track
from yi_tools.song_names import song_name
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
    rom = output_path(DEFAULT_VERSION, args.output_dir)
    beside = msu_path(rom)
    tables = read_rom(rom)
    labels = {
        block: (
            f"{beside.name}+${stream.address & (FILE_ROW - 1):06X}"
            if stream.in_file
            else str(symbols.label_at(stream.address, names_a_place))
        )
        for block, stream in tables.streams.items()
    }
    return tables, rom.stat().st_size, labels


def _setting(text: str) -> int:
    name = text.lower()
    if name in audio.EVENT_NAMES:
        return audio.EVENT_NAMES[name]
    try:
        value = int(name.removeprefix("$").removeprefix("0x"), 16)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"{text!r} is no setting: give $00-$13, an added music ID, "
            f"{_spans(ADDED_SETTINGS)}, or one of "
            f"{', '.join(audio.EVENT_NAMES)}"
        ) from None
    if value not in audio.SETTINGS and value not in ADDED_SETTINGS:
        raise argparse.ArgumentTypeError(f"no music setting {text}")
    return value


def _event(setting: int) -> str:
    if setting in ADDED_SETTINGS:
        return "level setting"
    return audio.EVENTS.get(setting, "level header")


def _spans(settings: Iterable[int]) -> str:
    """``settings``, ascending, each run of four or more as its ends:
    ``$0E $0F $14-$3F``."""
    runs: list[list[int]] = []
    for setting in settings:
        if runs and setting == runs[-1][-1] + 1:
            runs[-1].append(setting)
        else:
            runs.append([setting])
    return " ".join(
        f"${run[0]:02X}-${run[-1]:02X}"
        if len(run) > 3
        else " ".join(f"${setting:02X}" for setting in run)
        for run in runs
    )


def _song_name(block: int, song: int) -> str:
    """Song ``song`` of ``block``'s name, or that it has none."""
    return song_name(block, song) or "(no stock name)"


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
    in_file = sum(s.size for s in tables.streams.values() if s.in_file)
    print(
        f"{len(tables.streams)} streams, {total:,} bytes "
        f"({100 * (total - in_file) / size:.1f} % of the image"
        + (f"; {in_file:,} in the MSU-1 data file)" if in_file else ")")
    )
    for block, stream in tables.streams.items():
        print(
            f"${block:02X}  {labels[block]}  ${stream.address:06X}  "
            f"{stream.size:,} bytes, starts the engine at ${stream.jump:04X}"
        )
        for chunk in stream.chunks:
            print(
                f"      {audio.hex_span(chunk.dest, chunk.end)}  {len(chunk.data):6,}  "
                f"{tables.kind(stream, chunk)}"
            )
    return 0


def run_sets(args: argparse.Namespace) -> int:
    tables, _, labels = _tables(args)
    for row in range(len(tables.rows)):
        settings = tables.settings_of(row)
        named = _spans(settings) or "no setting"
        print(f"row {row:2}  settings {named}")
        for block in tables.row_blocks(row):
            print(f"        ${block:02X}  {labels[block]}")
            for song in audio.songs_of(tables, block):
                print(
                    f"              song ${song.id:02X}  {_song_name(block, song.id)}"
                )
        for setting in settings:
            if setting in audio.EVENTS:
                print(f"        ${setting:02X}: {audio.EVENTS[setting]}")
    print("settings $00-$0F not named above come from a level header")
    if any(setting in ADDED_SETTINGS for setting in tables.row_of):
        print(
            f"settings {_spans(ADDED_SETTINGS)} come from a level's music in "
            "Advanced level settings"
        )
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


def _echo_split(start: int, end: int, echo: dict[int, list[int]], end_page: int):
    """``(start, end, note)`` pieces of ``start``-``end`` split at the echo
    buffers of ``echo``, the note naming the buffer a piece is in, else empty."""
    cuts = {start, end}
    notes = []
    for delay, songs in echo.items():
        low, high = audio.echo_buffer(delay, end_page)
        cuts |= {at for at in (low, high) if start < at < end}
        notes.append(
            (low, high, f"echo buffer, EDL {delay} (songs {audio.hex_ids(songs)})")
        )
    points = sorted(cuts)
    for low, high in zip(points, points[1:], strict=False):
        note = ", ".join(n for s, e, n in notes if s <= low < e)
        yield low, high, note


def run_aram(args: argparse.Namespace) -> int:
    tables, _, labels = _tables(args)
    aram = _route(tables, args.route)
    echo = audio.resident_echo(aram)
    print("ARAM from $0400")
    for run_start, run_end, writer in aram.runs():
        if run_end <= 0x0400:
            continue
        for start, end, note in _echo_split(
            max(run_start, 0x0400), run_end, echo, tables.addresses.echo_end_page
        ):
            if writer is None:
                print(f"  {audio.hex_span(start, end)}  {note or 'not written'}")
                continue
            kind = _kind_at(tables, writer, start)
            under = f", under the {note}" if note else ""
            span = audio.hex_span(start, end)
            print(f"  {span}  ${writer:02X} {labels[writer]}  {kind}{under}")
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
        state = (
            f"stale: {stale}"
            if stale
            else f"by ${pointer:02X}  {_song_name(pointer, song)}"
        )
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
        print(f"  (stale songs left out: {audio.hex_ids(use.stale)})")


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
    block = aram.writer[aram.addresses.song_pointer_at(args.id)]
    print(
        f"song ${args.id:02X} of ${block:02X}, {_song_name(block, args.id)}: "
        f"phrase list ${walked.address:04X}, "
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
    used = audio.hex_ids(walked.instruments_used())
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
    print(f"SFX instruments {audio.hex_ids(script.instruments) or 'none'}")
    return 0


# --- source -------------------------------------------------------------------


def run_source(args: argparse.Namespace) -> int:
    tables, _, _ = _tables(args)
    folder = args.src / GAME_FOLDER / audio_source.FOLDER
    for path in audio_source.write(tables, folder):
        print(path)
    return 0


# --- layout -------------------------------------------------------------------


def run_layout(args: argparse.Namespace) -> int:
    tables, _, _ = _tables(args)
    at = tables.addresses
    print("tables")
    for start, end, name in at.regions:
        print(f"  {audio.hex_span(start, end)}  {name}")
    print(f"  stock songs' echo buffer ends at page ${at.echo_end_page:02X}")
    print("a custom song's room in each level's block set, after the world map")
    shown = set()
    for setting in range(audio.RESET):
        row = tables.row_of[setting]
        if row in shown:
            continue
        shown.add(row)
        try:
            runs = audio_layout.free_runs(tables, setting)
            entry = audio_layout.first_entry(tables, setting)
            first = audio_layout.first_row(tables, setting)
        except audio_layout.LayoutError as why:
            print(f"  ${setting:02X}  {why}")
            continue
        largest = max(end - start for start, end in runs)
        echo = audio_layout.longest_echo(runs)
        print(
            f"  ${setting:02X}  row {row}: {_runs(runs)}; largest {largest:,}, "
            f"echo delay up to {echo} with nothing else; entries from "
            f"${entry:02X}, rows from {first}"
        )
        if tables.global_pack not in tables.rows[row]:
            print("       no project song plays here: the set keeps no global pack")
            continue
        pool = audio_give_up.candidates(tables, setting)
        for one in pool:
            sounds = ", ".join(audio_give_up.sound_list(one.sounds, one.voice7))
            print(
                f"       stock sample {audio.hex_ids(one.entries)} "
                f"{audio.hex_span(*one.sample)}, {one.size:,} bytes: {sounds}"
            )
        given = audio_give_up.given_up(
            tables, setting, [e for one in pool for e in one.entries]
        )
        more = audio_layout.free_runs(tables, setting, given.samples)
        largest = max(end - start for start, end in more)
        print(
            f"       giving them all up: {_runs(more)}; {given.gained:,} gained, "
            f"largest {largest:,}"
        )
    return 0


# --- unreached ----------------------------------------------------------------


def run_unreached(args: argparse.Namespace) -> int:
    tables, _, labels = _tables(args)
    print("song data no song reaches (each block's songs read over the engine)")
    for block in tables.song_blocks():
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
        "sound IDs neither port 3 nor the chain table starts: "
        f"{audio.hex_ids(unreachable)} (`yi audio sfx` has each ID's bytes)"
    )
    no_script = [s for s in audio.SFX_IDS if audio.sfx_pointer(engine, s) == 0]
    print(f"sound IDs without a script: {audio.hex_ids(no_script)}")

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
            f"entries {audio.hex_ids(entries)}"
        )
    return 0


# --- compile ------------------------------------------------------------------


def run_compile(args: argparse.Namespace) -> int:
    target = mml.TARGETS[args.target]
    song = mml.compile_file(args.file, target, library=args.samples)
    if target is mml.CUSTOM:
        sequence, _ = audio_layout.song_bytes(song)
    else:
        streams = (*song.tracks, *song.subroutines)
        events = sum(
            len(encode_track(s, lambda _: 0, target.commands)) for s in streams
        )
        phrases = 2 * len(song.order) + (4 if song.loop is not None else 0) + 2
        sequence = events - len(song.continuations) + 16 * len(song.patterns) + phrases
    loop = "once" if song.loop is None else f"loops to entry {song.loop}"
    print(
        f"{args.file.name}: {song.origin}, {len(song.patterns)} patterns played "
        f"{len(song.order)} times, {loop}"
    )
    print(
        f"  {len(song.tracks)} tracks, {len(song.subroutines)} subroutines: "
        f"{sequence:,} bytes of sequence"
    )
    print(
        f"  {len(song.instruments)} instrument rows, {len(song.directory)} directory "
        f"entries, {len(song.samples)} samples of "
        f"{sum(len(s.data) for s in song.samples):,} bytes"
    )
    echo = "none" if song.echo is None else f"delay {song.echo}"
    print(f"  echo: {echo}")
    for line in song.report:
        print(f"  - {line}")
    if target is not mml.CUSTOM:
        return 0
    tables, _, _ = _tables(args)
    if tables.addresses.commands is not audio.CUSTOM_HANDLERS:
        print(
            f"{args.output_dir}'s sound engine is the stock one: lay the song out "
            "over a build with `yi build --feature custom-audio --symbols "
            "--output-dir <dir>`, passing that --output-dir here",
            file=sys.stderr,
        )
        return 1
    try:
        layout = audio_layout.place(tables, args.level, song)
    except audio_layout.LayoutError as why:
        print(f"  layout in setting ${args.level:02X}: does not fit: {why}")
        return 1
    print(
        f"  layout in setting ${args.level:02X}: {layout.used:,} of "
        f"{layout.room:,} free bytes"
    )
    if layout.echo_buffer is not None:
        print(
            f"  echo buffer: delay {layout.echo_delay} of {layout.echo_asked} "
            f"asked, {audio.hex_span(*layout.echo_buffer)}"
        )
    for line in layout.report:
        print(f"  - {line}")
    return 0


# --- render -------------------------------------------------------------------


def run_render(args: argparse.Namespace) -> int:
    from yi_tools.emu import sound
    from yi_tools.emu.core import MesenCore

    song = mml.compile_file(args.file, mml.CUSTOM, library=args.samples)
    tables, _, _ = _tables(args)
    if tables.addresses.commands is not audio.CUSTOM_HANDLERS:
        print(
            f"{args.output_dir}'s sound engine is the stock one: build it with "
            "`yi build --feature custom-audio --symbols --output-dir <dir>`",
            file=sys.stderr,
        )
        return 1
    try:
        layout = audio_layout.place(tables, sound.LEVEL_SETTING, song)
    except audio_layout.LayoutError as why:
        print(f"{args.file.name} does not fit 1-1: {why}", file=sys.stderr)
        return 1
    engine = load_symbol_file(engine_symbols_path(DEFAULT_VERSION, args.output_dir))
    frames = round(args.seconds * 60)
    with MesenCore() as core:
        played = sound.play_laid_out(
            core,
            output_path(DEFAULT_VERSION, args.output_dir),
            tables,
            dict(engine.labels),
            [(p.address, p.data) for p in layout.pieces],
            layout.song_id,
            frames,
            args.wav,
        )
    keyed = sum(played.key_ons().values())
    print(
        f"{args.wav}: {args.seconds:g} s of {args.file.name} in 1-1, "
        f"{keyed:,} notes keyed on"
    )
    return 0


# --- spc ----------------------------------------------------------------------


def run_spc(args: argparse.Namespace) -> int:
    tables, _, _ = _tables(args)
    name = args.file.name
    snapshot = spc.parse(args.file.read_bytes(), name)
    known = spc_import.readers(tables)
    reader, verdict = spc_import.recognise(snapshot, known, name)
    tags = snapshot.tags
    named = ", ".join(repr(t) for t in (tags.title, tags.game) if t)
    print(f"{name}: {verdict.driver}'s driver" + (f" ({named})" if named else ""))
    for note in verdict.notes:
        print(f"  - {note}")
    print("songs")
    for found in reader.songs(snapshot):
        head = f"  ${found.id:02X}  ${found.address:04X}"
        if found.alias is not None:
            head += f"  as song ${found.alias:02X}"
        if found.song is None:
            print(f"{head}  unreadable: {found.error}")
            continue
        try:
            song = reader.extract(snapshot, found.id)
        except spc_import.SpcImportError as error:
            print(f"{head}  not imported: {error}")
            continue
        loop = "once" if song.loop is None else f"loops to entry {song.loop}"
        echo = "" if song.echo is None else f", echo delay {song.echo}"
        print(
            f"{head}  {len(song.order)} patterns in play order, "
            f"{len(song.patterns)} distinct, {loop}{echo}"
        )
        print(
            f"        {len(song.tracks)} tracks, {len(song.subroutines)} "
            f"subroutines, {len(found.song.reached):,} bytes; "
            f"{len(song.instruments)} instrument rows"
        )
        stock = sorted(
            {(i.block, i.value) for i in song.instruments if i.source == STOCK}
        )
        if stock:
            print(
                "        stock samples: "
                + " ".join(f"${b:02X}/{e:02X}" for b, e in stock)
            )
        for sample in song.samples:
            print(f"        carried: {sample.name}, {len(sample.data):,} bytes")
    return 0


# --- migrate ------------------------------------------------------------------


def run_migrate(args: argparse.Namespace) -> int:
    if not args.folder.is_dir():
        raise FileNotFoundError(f"no music folder at {args.folder}")
    written = migrate(args.folder)
    for path in written:
        print(relative_or_absolute(path))
    if not written:
        print("nothing to convert: every file is in the current form")
    return 0


def _runs(runs) -> str:
    total = sum(end - start for start, end in runs)
    return f"{total:,} bytes in " + ", ".join(audio.hex_span(s, e) for s, e in runs)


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
    song.add_argument("id", type=hex_id, help="song ID, $01-$13")
    where = song.add_mutually_exclusive_group()
    where.add_argument(
        "--after",
        nargs="+",
        type=_setting,
        default=list(TO_MAP),
        metavar="SETTING",
        help="read it in ARAM after this route (default: reset map)",
    )
    where.add_argument(
        "--block",
        type=hex_id,
        help="read the songs this block points at, over the engine",
    )
    sfx = add("sfx", "a sound effect's script, or every ID's in a table", run_sfx)
    sfx.add_argument("id", nargs="?", type=hex_id, help="sound ID, $01-$CF")
    add(
        "layout",
        "the audio RAM layout's tables and a custom song's room in each level's set",
        run_layout,
    )
    add("unreached", "audio data nothing reaches", run_unreached)
    add(
        "source",
        "write the music blocks and the title song as labeled source, from the "
        "stock build of --output-dir, into --src's YI/SPC700/Music",
        run_source,
    )
    compile_ = sub.add_parser(
        "compile", help="compile an MML song and report what it became and its size"
    )
    compile_.add_argument(
        "file", type=Path, help="the song's .txt, its samples beside it"
    )
    compile_.add_argument(
        "--samples",
        type=Path,
        metavar="DIR",
        help="where a sample the song's folder lacks is looked for, by file name "
        "(SMW's samples for @0-@29)",
    )
    compile_.add_argument(
        "--target",
        choices=tuple(mml.TARGETS),
        default="stock",
        help="the driver: the stock one, or the custom-audio one, which also lays "
        "the song out over a level's ARAM in the build of --output-dir "
        "(default: stock)",
    )
    compile_.add_argument(
        "--level",
        type=_setting,
        default=0x00,
        metavar="SETTING",
        help="for --target custom, the music setting whose ARAM the song takes "
        "(default: $00, 1-1's)",
    )
    add_tree_arguments(compile_, _ASSETS, _OUTPUT)
    compile_.set_defaults(run=run_compile)
    render = add(
        "render",
        "an MML song for the custom-audio driver played in 1-1, to a WAV",
        run_render,
    )
    render.add_argument("file", type=Path, help="the song's .txt")
    render.add_argument("wav", type=Path, help="the WAV to write")
    render.add_argument(
        "--samples", type=Path, metavar="DIR", help="as for `yi audio compile`"
    )
    render.add_argument(
        "--seconds", type=float, default=30.0, help="how long (default 30)"
    )
    spc_ = add(
        "spc",
        "the driver of a .spc, the songs in it, and what each would carry",
        run_spc,
    )
    spc_.add_argument("file", type=Path, help="the .spc")
    migrate_ = sub.add_parser(
        "migrate",
        help="rewrite a music folder whose songs hold their own settings, the "
        "earlier form, as songs and song sets, and list the files written",
    )
    migrate_.add_argument("folder", type=Path, help="the music folder")
    migrate_.set_defaults(run=run_migrate)
