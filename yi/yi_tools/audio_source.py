"""The stock songs as source: each music block's stream, and the title song
in the engine's, written as labelled assembly from the walk of its songs
(:func:`yi_tools.audio.songs_of`), so a build may place it at any address.

**What a block's file holds.** Its stream's chunks in order, each a
``%SPCDataBlockStart`` at a layout define of ``ARAM_Map_YI.asm``: the
instrument table and note table as rows of bytes, the song data under a
label for each song, loop target, pattern, track and subroutine, and the song
pointers it writes as words naming those labels. Inside the song data a
pointer is a label: a phrase list's patterns and loop targets, a pattern's
tracks, a call's subroutine. Voice commands are the macros of
``SPC700_Macros_YI.asm`` (:data:`MACROS`); durations and notes stay bytes, a
line a duration. Bytes no song reaches are written as they are.

**Labels** are ``DATA_<block>_`` (``DATA_title_`` for the title song), then
the song that first reaches the place: ``song_07`` its phrase list,
``song_07_loop`` a loop's target inside it, ``song_07_pattern_02`` its third
pattern in play order, ``song_07_pattern_02_voice_5`` that pattern's track
for voice 5, ``song_07_sub_00`` its first subroutine by address. A phrase
list's label carries the song's name as a comment
(:mod:`yi_tools.song_names`).

**The bases.** A song data chunk starts at the define its stock address has in
:data:`SONG_BASES`; the credits row's music block has its own,
:data:`ENDING_BASE`.

Run by ``yi audio source`` over a stock build; it writes what the build then
assembles, so a second run writes the same text. Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from yi_tools import audio
from yi_tools.audio import AudioError, Song, Tables
from yi_tools.song_names import song_name

#: Where the files go, under the game folder; a block's is ``Block<XX>.asm``.
FOLDER = "SPC700/Music"
#: The title song's, which ``SPC700_Engine_YI.asm`` includes in its stream.
TITLE_FILE = "TitleSong.asm"

#: The layout define each song data chunk starts at, by its stock address.
SONG_BASES = {
    0x264C: "!ARAM_SPC_KeptSongsLow",
    0xD000: "!ARAM_SPC_KeptSongs",
    0xDC7F: "!ARAM_SPC_LevelSongData",
}
#: The credits row's music block's base, at ``$D000`` in the stock layout.
ENDING_BASE = "!ARAM_SPC_EndingSongData"
#: The table chunks' defines, by kind.
TABLE_BASES = {
    "instrument table": "!ARAM_SPC_TblInstruments",
    "note table": "!ARAM_SPC_TblNoteGateVelocity",
}
SONG_POINTERS = "!ARAM_SPC_SongPointers"

#: Each voice command's macro in ``SPC700_Macros_YI.asm``, and its operands'
#: names; the counts are :data:`yi_tools.audio.HANDLERS`'.
MACROS = {
    0xE0: ("SeqInstrument", ("instrument",)),
    0xE1: ("SeqPan", ("pan",)),
    0xE2: ("SeqPanFade", ("length", "pan")),
    0xE3: ("SeqVibrato", ("delay", "rate", "depth")),
    0xE4: ("SeqVibratoOff", ()),
    0xE5: ("SeqMasterVolume", ("volume",)),
    0xE6: ("SeqMasterVolumeFade", ("length", "volume")),
    0xE7: ("SeqTempo", ("tempo",)),
    0xE8: ("SeqTempoFade", ("length", "tempo")),
    0xE9: ("SeqTranspose", ("semitones",)),
    0xEA: ("SeqVoiceTranspose", ("semitones",)),
    0xEB: ("SeqTremolo", ("delay", "rate", "depth")),
    0xEC: ("SeqTremoloOff", ()),
    0xED: ("SeqVolume", ("volume",)),
    0xEE: ("SeqVolumeFade", ("length", "volume")),
    0xEF: ("SeqCall", ("target", "count")),
    0xF0: ("SeqVibratoFade", ("length",)),
    0xF1: ("SeqPitchEnvelopeTo", ("delay", "length", "semitones")),
    0xF2: ("SeqPitchEnvelopeFrom", ("delay", "length", "semitones")),
    0xF3: ("SeqPitchEnvelopeOff", ()),
    0xF4: ("SeqFineTune", ("tune",)),
    0xF5: ("SeqEchoOn", ("voices", "left", "right")),
    0xF6: ("SeqEchoOff", ()),
    0xF7: ("SeqEchoParams", ("delay", "feedback", "fir")),
    0xF8: ("SeqEchoVolumeFade", ("length", "left", "right")),
    0xF9: ("SeqPitchSlide", ("delay", "length", "note")),
    0xFA: ("SeqDrumBase", ("base",)),
}
#: The phrase list's and a track's structure, as macros too.
PHRASE_LOOP = "PhraseLoop"
PHRASE_END = "PhraseEnd"
PATTERN = "Pattern"
TRACK_END = "SeqEnd"

#: Bytes on one ``db`` line.
_PER_LINE = 16
#: A pattern's eight track pointers.
_PATTERN_SIZE = 16


class SourceError(AudioError):
    """A block whose songs cannot be written as labelled source."""


def block_file(block: int) -> str:
    return f"Block{block:02X}.asm"


def music_blocks(tables: Tables) -> list[int]:
    """The blocks whose streams write song pointers, the engine's left out."""
    return [b for b in tables.song_blocks() if b != tables.engine.block]


@dataclass(frozen=True)
class _Item:
    """Bytes the walk reads as one thing, and how a line writes them: raw
    bytes are joined with their neighbours, a macro is a line of its own."""

    size: int
    raw: bytes | None
    #: Given the label of an address, the line.
    text: Callable[[Callable[[int], str]], str] | None = field(
        default=None, compare=False
    )
    #: A duration starts a new line of raw bytes.
    breaks: bool = False
    #: What the walk read, for telling two readings of one place apart.
    read: tuple = ()


class _Block:
    """The labels and items of one block's songs."""

    def __init__(self, prefix: str, block: int) -> None:
        self.prefix = prefix
        self.block = block
        self.labels: dict[int, list[str]] = {}
        self.items: dict[int, _Item] = {}
        #: The songs' names, by their phrase lists' labels.
        self.titles: dict[str, str] = {}

    def name(self, at: int, label: str, always: bool = False) -> None:
        names = self.labels.setdefault(at, [])
        if label in names:
            return
        if always or not names:
            names.append(label)

    def label(self, at: int) -> str:
        if at not in self.labels:
            raise SourceError(
                f"block ${self.block:02X}: a pointer to ${at:04X}, where none of "
                "its songs starts a phrase list, pattern, track or subroutine"
            )
        return self.labels[at][0]

    def add(self, at: int, item: _Item) -> None:
        held = self.items.get(at)
        if held is not None:
            if held != item:
                raise SourceError(
                    f"block ${self.block:02X}: ${at:04X} is read two ways by its songs"
                )
            return
        self.items[at] = item


def _word(value: int) -> str:
    return f"${value:04X}"


def _byte(value: int) -> str:
    return f"${value:02X}"


def _collect(found: _Block, songs: Iterable[Song]) -> None:
    for song in sorted(songs, key=lambda s: s.id):
        name = f"{found.prefix}song_{song.id:02X}"
        found.name(song.address, name, always=True)
        title = song_name(found.block, song.id)
        if title is not None:
            found.titles[name] = title
        order: list[int] = []
        loops = 0
        for at, kind, value in song.phrases:
            if kind == "pattern":
                (pattern,) = value
                order += [] if pattern in order else [pattern]
                found.add(
                    at,
                    _Item(2, None, lambda L, p=pattern: f"dw {L(p)}", read=value),
                )
            elif kind == "loop":
                count, target = value
                if target not in found.labels:
                    found.name(target, f"{name}_loop{'' if not loops else loops}")
                    loops += 1
                found.add(
                    at,
                    _Item(
                        4,
                        None,
                        lambda L, c=count, t=target: (
                            f"%{PHRASE_LOOP}({_word(c)}, {L(t)})"
                        ),
                        read=value,
                    ),
                )
            else:
                found.add(at, _Item(2, None, lambda L: f"%{PHRASE_END}()", read=(0,)))
        for index, pattern in enumerate(order):
            label = f"{name}_pattern_{index:02X}"
            found.name(pattern, label)
            voices = song.patterns[pattern]
            for voice, track in enumerate(voices):
                if track >> 8:
                    found.name(track, f"{label}_voice_{voice}")
            found.add(
                pattern,
                _Item(
                    _PATTERN_SIZE,
                    None,
                    lambda L, v=voices: (
                        f"%{PATTERN}("
                        + ", ".join(L(t) if t >> 8 else _word(t) for t in v)
                        + ")"
                    ),
                    read=voices,
                ),
            )
        for index, at in enumerate(sorted(song.subroutines)):
            found.name(at, f"{name}_sub_{index:02X}")
        for events in (*song.tracks.values(), *song.subroutines.values()):
            for event in events:
                found.add(event.address, _event(event))


def _event(event: audio.Event) -> _Item:
    data = event.data
    if event.kind in ("duration", "note"):
        return _Item(len(data), data, breaks=event.kind == "duration")
    if event.kind == "end":
        return _Item(1, None, lambda L: f"%{TRACK_END}()", read=(0,))
    command = data[0]
    macro, names = MACROS[command]
    operands = len(data) - (2 if command == audio.CALL_SUBROUTINE else 1)
    if len(names) != operands:
        raise SourceError(
            f"command ${command:02X} at ${event.address:04X} has "
            f"{operands} operands, {macro} takes {len(names)}"
        )
    if command == audio.CALL_SUBROUTINE:
        target = data[1] | data[2] << 8
        return _Item(
            len(data),
            None,
            lambda L: f"%{macro}({L(target)}, {_byte(data[3])})",
            read=tuple(data),
        )
    args = ", ".join(_byte(b) for b in data[1:])
    return _Item(len(data), None, lambda L: f"%{macro}({args})", read=tuple(data))


def _song_data(found: _Block, chunk: audio.Chunk) -> list[str]:
    """The lines of a song data chunk, its labels flush left."""
    lines: list[str] = []
    raw: list[int] = []
    unreached = False

    def flush() -> None:
        for start in range(0, len(raw), _PER_LINE):
            lines.append("\tdb " + ",".join(_byte(b) for b in raw[start:][:_PER_LINE]))
        raw.clear()

    at = chunk.dest
    while at < chunk.end:
        if at in found.labels:
            flush()
            lines += [
                f"{label}:\t; {found.titles[label]}"
                if label in found.titles
                else f"{label}:"
                for label in found.labels[at]
            ]
        item = found.items.get(at)
        if item is None:
            if not unreached:
                flush()
                lines.append("\t; no song reaches these")
                unreached = True
            raw.append(chunk.data[at - chunk.dest])
            at += 1
            continue
        if unreached:
            flush()
            unreached = False
        if at + item.size > chunk.end:
            raise SourceError(
                f"block ${found.block:02X}: what its songs read at ${at:04X} runs "
                f"past its chunk's end at ${chunk.end:04X}"
            )
        inside = [n for n in range(at + 1, at + item.size) if n in found.items]
        if inside:
            raise SourceError(
                f"block ${found.block:02X}: ${inside[0]:04X} starts inside what its "
                f"songs read from ${at:04X}"
            )
        if item.raw is not None:
            if item.breaks:
                flush()
            raw.extend(item.raw)
        else:
            flush()
            assert item.text is not None
            lines.append("\t" + item.text(found.label))
        at += item.size
    flush()
    return lines


def _rows(data: bytes, size: int) -> list[str]:
    return [
        "\tdb " + ",".join(_byte(b) for b in data[at : at + size])
        for at in range(0, len(data), size)
    ]


def _pointers(
    found: _Block, chunk: audio.Chunk, addresses: audio.EngineAddresses
) -> list[str]:
    first = (chunk.dest - addresses.song_pointers) // 2 + audio.SONG_IDS.start
    lines = []
    for n in range(0, len(chunk.data), 2):
        word = chunk.data[n] | chunk.data[n + 1] << 8
        song = first + n // 2
        own = f"{found.prefix}song_{song:02X}"
        if word >> 8 and own in found.labels.get(word, ()):
            lines.append(f"\tdw {own}")
        elif word >> 8:
            raise SourceError(
                f"block ${found.block:02X}: song ${song:02X}'s pointer ${word:04X} "
                "is no song of its own"
            )
        else:
            lines.append(f"\tdw {_word(word)}\t\t\t\t; no song")
    return lines


def _song_base(tables: Tables, block: int, chunk: audio.Chunk) -> str:
    credits = tables.rows[tables.row_of[audio.EVENT_NAMES["credits"]]]
    if block in credits:
        return ENDING_BASE
    if chunk.dest not in SONG_BASES:
        raise SourceError(
            f"block ${block:02X}: song data at ${chunk.dest:04X}, which no layout "
            "define names"
        )
    return SONG_BASES[chunk.dest]


def _walked(tables: Tables, block: int, prefix: str) -> _Block:
    found = _Block(prefix, block)
    _collect(found, audio.songs_of(tables, block))
    return found


def block_source(tables: Tables, block: int) -> str:
    """``block``'s stream as the text of its file."""
    stream = tables.streams[block]
    found = _walked(tables, block, f"DATA_{block:02X}_")
    addresses = tables.addresses
    lines = [
        f"; Music block ${block:02X}, written by `yi audio source` from the walk of "
        "its songs (yi_tools/audio_source.py).",
        "",
    ]
    for chunk in stream.chunks:
        kind = tables.kind(stream, chunk)
        if kind in TABLE_BASES:
            base = TABLE_BASES[kind]
            if chunk.dest != _stock(addresses, kind):
                raise SourceError(
                    f"block ${block:02X}: its {kind} at ${chunk.dest:04X}, not the "
                    "engine's"
                )
            body = _rows(chunk.data, audio.INSTRUMENT_SIZE if "instr" in kind else 8)
        elif kind == "song pointers":
            song = (chunk.dest - addresses.song_pointers) // 2 + audio.SONG_IDS.start
            base = f"{SONG_POINTERS}+2*(${song:02X}-1)"
            body = _pointers(found, chunk, addresses)
        elif kind == audio.SONG_DATA:
            base = _song_base(tables, block, chunk)
            body = _song_data(found, chunk)
        else:
            raise SourceError(f"block ${block:02X} writes the {kind}")
        lines += [f"%SPCDataBlockStart({base})", *body, "%SPCDataBlockEnd()", ""]
    lines.append("%EndSPCUploadAndJumpToEngine(!ARAM_SPC_EngineCode)")
    return "\n".join(lines) + "\n"


def _stock(addresses: audio.EngineAddresses, kind: str) -> int:
    return addresses.instruments if kind == "instrument table" else addresses.note_table


def title_source(tables: Tables) -> str:
    """The title song's chunk of the engine stream as the text
    ``SPC700_Engine_YI.asm`` includes in its block."""
    engine = tables.engine
    found = _walked(tables, engine.block, "DATA_title_")
    chunks = [c for c in engine.chunks if tables.kind(engine, c) == audio.SONG_DATA]
    if len(chunks) != 1:
        raise SourceError(f"the engine stream has {len(chunks)} song data chunks")
    lines = [
        "; The title song, written by `yi audio source` from the walk of its songs "
        "(yi_tools/audio_source.py).",
        "",
        *_song_data(found, chunks[0]),
    ]
    return "\n".join(lines) + "\n"


def sources(tables: Tables) -> Mapping[str, str]:
    """Each file's name under :data:`FOLDER` and its text."""
    found = {block_file(b): block_source(tables, b) for b in music_blocks(tables)}
    found[TITLE_FILE] = title_source(tables)
    return found


def write(tables: Tables, folder: Path) -> list[Path]:
    """Write :func:`sources` into ``folder``, LF; the paths written."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in sources(tables).items():
        path = folder / name
        path.write_bytes(text.encode())
        written.append(path)
    return written
