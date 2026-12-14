"""Songs read out of a ``.spc``: the driver that made it recognised, the songs
in it found, and one song extracted as a :class:`~yi_tools.sequence.Compiled`,
the form the MML front ends hand the layout.

A driver is read by a :class:`Reader`, and :func:`recognise` asks each in turn;
a snapshot none of them knows is refused with what each found. This game's
driver is :class:`YiReader`, which compares the snapshot with the engine
stream of the built ROM. What it requires and tolerates, and what an extracted
song carries and leaves behind, is ``docs/yi/audio-spc.md``.

Ported from shiny-egg's ``spc-import.ts`` (GPL-3.0). Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from yi_tools import audio, brr
from yi_tools.audio import Aram, AudioError, Tables
from yi_tools.sequence import (
    LOCAL,
    NOISE,
    STOCK,
    Call,
    Command,
    Compiled,
    Event,
    Instrument,
    Meta,
    Sample,
    events_of,
)
from yi_tools.spc import BOOT_PORT_CLEARS, Spc

#: The engine stream's regions a snapshot of this driver must hold unchanged,
#: and those it may hold edited.
REQUIRED = ("engine code", "note table")
TOLERATED = ("SFX data and code", "SFX chain table")
#: What the snapshot's ARAM bytes count as written by.
SNAPSHOT = 0


class SpcImportError(ValueError):
    """A snapshot, or a song in it, this importer cannot read."""


class NotThisDriver(Exception):
    """What a :class:`Reader` found that is not its driver."""


@dataclass(frozen=True)
class Verdict:
    driver: str
    #: What the snapshot holds edited where the driver allows it.
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Found:
    """A song ID whose pointer names a song: walked, or why it cannot be."""

    id: int
    address: int
    song: audio.Song | None
    error: str | None = None
    #: The earlier ID with the same pointer.
    alias: int | None = None


class Reader(Protocol):
    driver: str

    def recognise(self, snapshot: Spc) -> Verdict:
        """The verdict on ``snapshot``, or :class:`NotThisDriver` saying what
        differs."""

    def songs(self, snapshot: Spc) -> list[Found]: ...

    def extract(self, snapshot: Spc, song: int) -> Compiled: ...


def readers(tables: Tables) -> tuple[Reader, ...]:
    """Every driver this importer reads, in the order they are asked."""
    return (YiReader(tables),)


def recognise(
    snapshot: Spc, known: Sequence[Reader], name: str
) -> tuple[Reader, Verdict]:
    """The reader that knows ``snapshot``'s driver and its verdict, or
    :class:`SpcImportError` with what each reader found."""
    found = []
    for reader in known:
        try:
            return reader, reader.recognise(snapshot)
        except NotThisDriver as why:
            found.append(f"not {reader.driver}'s: {why}")
    game = f" (tagged as {snapshot.tags.game!r})" if snapshot.tags.game else ""
    raise SpcImportError(
        f"{name}{game} runs a driver this importer does not read; " + "; ".join(found)
    )


# --- This game's driver ---------------------------------------------------------


@dataclass(frozen=True)
class StockSample:
    block: int
    entry: int


#: Stock samples by what tells them apart (:func:`_key`), each listed once per
#: stream that holds it.
StockIndex = dict[tuple[bytes, int | None], tuple[StockSample, ...]]


class YiReader:
    """This game's driver, against the built ROM's ``tables``."""

    driver = "Yoshi's Island"

    def __init__(self, tables: Tables) -> None:
        self.tables = tables
        self._stock: StockIndex | None = None

    # --- Recognition ----------------------------------------------------------

    def recognise(self, snapshot: Spc) -> Verdict:
        engine = self.tables.engine
        boot = self._boot_port_byte()
        notes = []
        for chunk in engine.chunks:
            kind = self.tables.kind(engine, chunk)
            if kind not in REQUIRED and kind not in TOLERATED:
                continue
            held = snapshot.memory[chunk.dest : chunk.end]
            differ = [
                chunk.dest + at
                for at, (ours, theirs) in enumerate(zip(chunk.data, held, strict=True))
                if ours != theirs
                and not (chunk.dest + at == boot and theirs in (0x00, 0xF0))
            ]
            if not differ:
                continue
            what = (
                f"{audio.hex_span(chunk.dest, chunk.end)} ({kind}) differs at "
                f"{len(differ):,} of {len(chunk.data):,} bytes, first at "
                f"${differ[0]:04X}"
            )
            if kind in REQUIRED:
                raise NotThisDriver(what)
            notes.append(f"{what}; no song reads it")
        if snapshot.memory[boot] == 0x00:
            notes.append(
                f"the boot's port clear at ${boot - 1:04X} is patched out, as "
                "a cold-boot image's and shiny-egg's exports are"
            )
        return Verdict(self.driver, tuple(notes))

    def _boot_port_byte(self) -> int:
        """The address of the immediate the boot writes the control register
        with, in the engine code chunk that holds the boot."""
        start = self.tables.addresses.boot
        code = next(c for c in self.tables.engine.chunks if c.dest <= start < c.end)
        sites = [
            at
            for clear in BOOT_PORT_CLEARS
            for at in range(len(code.data) - len(clear) + 1)
            if code.data[at : at + len(clear)] == clear
        ]
        if len(sites) != 1:
            raise AudioError(
                f"the engine code at ${code.dest:04X} holds {len(sites)} copies of "
                "the boot's port clear, not one"
            )
        return code.dest + sites[0] + 1

    # --- Songs ----------------------------------------------------------------

    def aram(self, snapshot: Spc) -> Aram:
        """``snapshot``'s audio RAM, every byte written, read by this
        driver's addresses."""
        return Aram(
            self.tables.addresses,
            bytearray(snapshot.memory),
            [SNAPSHOT] * audio.ARAM_SIZE,
        )

    def songs(self, snapshot: Spc) -> list[Found]:
        """Each song ID whose pointer names a song. A snapshot keeps no record
        of what wrote a byte, so a pointer left from an earlier upload over
        another block's data reads as whatever that data walks as."""
        aram = self.aram(snapshot)
        found = []
        first: dict[int, int] = {}
        for song in audio.SONG_IDS:
            address = audio.song_pointer(aram, song)
            if address is None:
                continue
            alias = first.setdefault(address, song)
            try:
                walked, error = audio.walk_song(aram, song), None
            except AudioError as why:
                walked, error = None, str(why)
            found.append(
                Found(song, address, walked, error, None if alias == song else alias)
            )
        return found

    def extract(self, snapshot: Spc, song: int) -> Compiled:
        """Song ``song`` of ``snapshot``: the patterns it plays, the tracks
        and subroutines they reach, the instrument rows it selects renumbered
        from 0, and the samples they name, each stock one named by its stock
        entry and the rest carried."""
        aram = self.aram(snapshot)
        address = audio.song_pointer(aram, song)
        if address is None:
            raise SpcImportError(f"song ${song:02X}: its pointer names no song")
        try:
            walked = audio.walk_song(aram, song)
            order, loop = audio.play_order(aram, walked)
        except AudioError as why:
            raise SpcImportError(
                f"song ${song:02X} at ${address:04X} cannot be read: {why}"
            ) from None
        if walked.drums:
            raise SpcImportError(
                f"song ${song:02X} selects instruments by the drum base (drum notes "
                f"or $E0 from $80: {audio.hex_ids(walked.drums)}), which an imported "
                "song's rows, renumbered from 0, cannot keep"
            )
        report = []

        patterns = list(dict.fromkeys(order))
        voices = [walked.patterns[p] for p in patterns]
        tracks = sorted({t for words in voices for t in words if t >> 8})
        streams = {t: events_of(walked.tracks[t]) for t in tracks}
        # Every subroutine a track calls, and those they call in turn.
        subroutines: dict[int, list[Event]] = {}
        pending = [e.target for s in streams.values() for e in s if isinstance(e, Call)]
        while pending:
            target = pending.pop()
            if target not in subroutines:
                subroutines[target] = events_of(walked.subroutines[target])
                pending += [
                    e.target for e in subroutines[target] if isinstance(e, Call)
                ]
        calls = sorted(subroutines)

        rows = sorted(walked.instruments_used())
        row_of = {row: at for at, row in enumerate(rows)}
        if rows != list(range(len(rows))):
            report.append(
                f"instrument rows {audio.hex_ids(rows)} renumbered from 0 in that order"
            )
        instruments, directory, samples = self._instruments(aram, song, rows)
        stock = dict.fromkeys(
            (i.block, i.value) for i in instruments if i.source == STOCK
        )
        if stock:
            named = " ".join(f"${block:02X}/{entry:02X}" for block, entry in stock)
            report.append(f"stock samples named, not carried: {named}")
        sub_of = {address: at for at, address in enumerate(calls)}

        def renumber(events: list[Event]) -> tuple[Event, ...]:
            out: list[Event] = []
            for event in events:
                if isinstance(event, Command) and event.op == audio.SET_INSTRUMENT:
                    event = Command(event.op, (row_of[event.args[0]],))
                elif isinstance(event, Call):
                    event = Call(sub_of[event.target], event.count)
                out.append(event)
            return tuple(out)

        return Compiled(
            origin="spc",
            meta=Meta(
                title=snapshot.tags.title,
                game=snapshot.tags.game,
                comment=snapshot.tags.comment,
            ),
            tracks=tuple(renumber(streams[t]) for t in tracks),
            subroutines=tuple(renumber(subroutines[s]) for s in calls),
            patterns=tuple(
                tuple(tracks.index(t) if t >> 8 else None for t in words)
                for words in voices
            ),
            order=tuple(patterns.index(p) for p in order),
            loop=loop,
            continuations=(),
            instruments=tuple(instruments),
            directory=tuple(directory),
            samples=tuple(samples),
            echo=max(walked.echo_delays, default=None),
            report=tuple(report),
        )

    def _instruments(
        self, aram: Aram, song: int, rows: list[int]
    ) -> tuple[list[Instrument], list[int], list[Sample]]:
        """The rows ``rows`` of the instrument table, with the directory
        entries and samples the carried ones name."""
        at = aram.addresses
        table_rows = (
            _region_end(at, "instrument table") - at.instruments
        ) // audio.INSTRUMENT_SIZE
        instruments: list[Instrument] = []
        directory: list[int] = []
        entry_of: dict[int, int] = {}
        samples: list[Sample] = []
        sample_of: dict[tuple[bytes, int], int] = {}
        for row in rows:
            if row >= table_rows:
                raise SpcImportError(
                    f"song ${song:02X} selects instrument row {row}, past the "
                    f"{table_rows} rows of the table at ${at.instruments:04X}"
                )
            start = at.instruments + audio.INSTRUMENT_SIZE * row
            record = bytes(aram.memory[start : start + audio.INSTRUMENT_SIZE])
            first = record[0]
            origin = f"row {row}"
            if first & audio.NOISE:
                instruments.append(
                    Instrument.of_record(record, NOISE, first & 0x7F, origin)
                )
                continue
            data, loop, where = self._sample(aram, song, row, first)
            stock = self._stock_sample(data, loop, first)
            if stock is not None:
                instruments.append(
                    Instrument.of_record(
                        record, STOCK, stock.entry, origin, stock.block
                    )
                )
                continue
            if first not in entry_of:
                key = (data, loop)
                if key not in sample_of:
                    sample_of[key] = len(samples)
                    samples.append(Sample(where, data, loop))
                entry_of[first] = len(directory)
                directory.append(sample_of[key])
            instruments.append(
                Instrument.of_record(record, LOCAL, entry_of[first], origin)
            )
        return instruments, directory, samples

    def _sample(
        self, aram: Aram, song: int, row: int, entry: int
    ) -> tuple[bytes, int, str]:
        """The sample directory entry ``entry`` names: its bytes, its loop
        offset, and where it is, for its name. A sample that does not loop
        keeps the offset its entry has, as the stock entries do."""
        at = aram.addresses
        named = f"song ${song:02X}'s row {row}: directory entry ${entry:02X}"
        if entry not in at.entries:
            raise SpcImportError(
                f"{named} is past the directory's {len(at.entries)} entries"
            )
        start = aram.word(at.entry_at(entry))
        loop = aram.word(at.entry_at(entry) + 2)
        try:
            size = brr.sample_end(bytes(aram.memory[start:]))
        except brr.BrrError as why:
            raise SpcImportError(
                f"{named}: its sample at ${start:04X} runs to the end of audio RAM: "
                f"{why}"
            ) from None
        data = bytes(aram.memory[start : start + size])
        offset = loop - start
        if brr.Sample(data).loops and not (
            0 <= offset < size and offset % audio.BRR_BLOCK == 0
        ):
            raise SpcImportError(
                f"{named}: its sample at ${start:04X} loops at ${loop:04X}, not on a "
                f"block of its own {size:,} bytes"
            )
        return data, offset, f"entry ${entry:02X} at ${start:04X}"

    def _stock_sample(self, data: bytes, loop: int, entry: int) -> StockSample | None:
        """The stock sample with these bytes, the one at ``entry`` first."""
        if self._stock is None:
            self._stock = stock_samples(self.tables)
        found = self._stock.get(_key(data, loop), ())
        return next((s for s in found if s.entry == entry), found[0] if found else None)


def stock_samples(tables: Tables) -> StockIndex:
    """Every sample of :func:`yi_tools.audio.own_samples`, by its bytes and,
    when it loops, its loop offset (:func:`_key`);
    a sample stored more than once is listed from the stream in the most
    block-set rows."""
    found: dict[tuple[bytes, int | None], list[StockSample]] = {}
    for block, entry, data, loop in audio.own_samples(tables):
        found.setdefault(_key(data, loop), []).append(StockSample(block, entry))
    rows = {block: sum(block in row for row in tables.rows) for block in tables.streams}
    return {
        key: tuple(sorted(where, key=lambda s: (-rows[s.block], s.block, s.entry)))
        for key, where in found.items()
    }


def _key(data: bytes, loop: int) -> tuple[bytes, int | None]:
    """What tells one sample from another: its bytes, and its loop when it
    loops; the DSP never reads the loop of a sample that does not."""
    return data, loop if brr.Sample(data).loops else None


def _region_end(addresses: audio.EngineAddresses, name: str) -> int:
    return next(end for _, end, kind in addresses.regions if kind == name)
