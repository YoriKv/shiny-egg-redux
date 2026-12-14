"""A song in this driver's sequence form, as data: the events of its tracks,
the shape that plays them, its instruments and samples, and the encoder that
turns a track into the bytes :func:`yi_tools.audio.walk_song` reads.

A track is :class:`Length`, :class:`Note`, :class:`Tie`, :class:`Rest`,
:class:`Drum`, :class:`Command` and :class:`Call` events; the command numbers
and operand counts are :data:`yi_tools.audio.HANDLERS`, or
:data:`~yi_tools.audio.CUSTOM_HANDLERS` for the custom-audio engine. A
:class:`Compiled` is what a compiler or an importer hands to the layout:
tracks and subroutines by index, patterns of eight track indexes, an order of
patterns and the entry it loops back to, the instrument rows it plays and the
samples they name. No address is decided here: a :class:`Call` in a song
names a subroutine by index, and :func:`encode_track` is given the address
each index gets.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from yi_tools import audio


class SequenceError(ValueError):
    """An event the driver's sequence form cannot carry."""


# --- Events -------------------------------------------------------------------


@dataclass(frozen=True)
class Length:
    """The ticks of the notes that follow, 1-127, and, when it changes them,
    the byte below ``$80`` that sets their gate (high nibble, 0-7) and
    velocity (low nibble)."""

    ticks: int
    quantize: int | None = None


@dataclass(frozen=True)
class Note:
    """A note byte, ``$80`` (octave 1's C) to ``$C7``."""

    value: int


@dataclass(frozen=True)
class Tie:
    pass


@dataclass(frozen=True)
class Rest:
    pass


@dataclass(frozen=True)
class Drum:
    """A drum note, ``index`` 0-21 from :data:`yi_tools.audio.DRUMS`."""

    index: int


@dataclass(frozen=True)
class Command:
    """A voice command other than the subroutine call, with its operands."""

    op: int
    args: tuple[int, ...] = ()


@dataclass(frozen=True)
class Call:
    """``$EF``: play a subroutine ``count`` times (0 plays it once and ends the
    pattern).
    ``target`` is a subroutine's index in a :class:`Compiled`, or its address in
    a track read from ARAM."""

    target: int
    count: int


Event = Length | Note | Tie | Rest | Drum | Command | Call


# --- The song -----------------------------------------------------------------


@dataclass(frozen=True)
class Meta:
    """What a song says about itself, each field empty when it says nothing."""

    title: str = ""
    game: str = ""
    author: str = ""
    comment: str = ""
    #: As written, ``m:ss`` by convention.
    length: str = ""


@dataclass(frozen=True)
class Sample:
    """A BRR sample: its data, from the first block, and the byte offset of
    the block its loop starts at. ``name`` says where it came from: for a
    compiled package, the package-relative file."""

    name: str
    data: bytes
    loop: int


#: What an :class:`Instrument`'s first byte names.
LOCAL = "local"
STOCK = "stock"
NOISE = "noise"


@dataclass(frozen=True)
class Instrument:
    """One 6-byte instrument record. ``source`` is :data:`LOCAL` (``value``
    indexes :attr:`Compiled.directory`), :data:`STOCK` (``value`` is a directory
    entry the stock layout keeps resident) or :data:`NOISE` (``value`` is the
    record's low seven bits, the noise clock in the low five)."""

    source: str
    value: int
    adsr1: int
    adsr2: int
    gain: int
    #: The pitch multiplier, high byte the whole part.
    tuning: int
    #: Where the row came from, for a report.
    origin: str = ""
    #: For a :data:`STOCK` row read from an image, the upload stream whose
    #: sample ``value`` is, since a level pack's entries mean another sample
    #: in each set; ``None`` for the entry wherever the song plays.
    block: int | None = None

    @classmethod
    def of_record(
        cls,
        record: bytes,
        source: str,
        value: int,
        origin: str = "",
        block: int | None = None,
    ) -> Instrument:
        """The row a 6-byte ``record`` holds, its first byte read by the
        caller as ``source`` and ``value``: :meth:`record`'s inverse."""
        _, adsr1, adsr2, gain, whole, part = record
        return cls(source, value, adsr1, adsr2, gain, whole << 8 | part, origin, block)

    def record(self, local_base: int) -> bytes:
        """The record, with local entry 0 at directory entry ``local_base``."""
        if self.source == LOCAL:
            first = local_base + self.value
        elif self.source == STOCK:
            first = self.value
        else:
            first = audio.NOISE | self.value
        return bytes(
            (
                first,
                self.adsr1,
                self.adsr2,
                self.gain,
                self.tuning >> 8,
                self.tuning & 0xFF,
            )
        )


@dataclass(frozen=True)
class Compiled:
    """A song ready for a layout to place. Tracks and subroutines are event
    lists; a :class:`Call` names a subroutine by its index here."""

    #: What produced it: ``amk`` or ``amy`` for a compiled MML package,
    #: ``spc`` for a song read from a ``.spc``.
    origin: str
    meta: Meta
    tracks: tuple[tuple[Event, ...], ...]
    subroutines: tuple[tuple[Event, ...], ...]
    #: Eight track indexes each, ``None`` for a voice left silent.
    patterns: tuple[tuple[int | None, ...], ...]
    #: The patterns in play order, by index.
    order: tuple[int, ...]
    #: The entry of :attr:`order` the song jumps back to once it ends;
    #: ``None`` plays it once.
    loop: int | None
    #: ``(track, previous)``: ``track`` is laid out straight after
    #: ``previous``, which then has no terminator, so ``previous`` plays on
    #: into it.
    continuations: tuple[tuple[int, int], ...]
    #: The instrument table the song's ``$E0`` commands index, from row 0.
    instruments: tuple[Instrument, ...]
    #: The song's own directory entries, each a :attr:`samples` index; two
    #: entries may share a sample.
    directory: tuple[int, ...]
    samples: tuple[Sample, ...]
    #: The largest echo delay (EDL) the song sets, ``None`` when it never
    #: sets one: what the layout keeps free for the echo buffer.
    echo: int | None
    #: What the compile approximated, dropped or mapped, for the person.
    report: tuple[str, ...] = ()

    def events(self) -> Iterable[Event]:
        for stream in (*self.tracks, *self.subroutines):
            yield from stream


#: The commands that turn echo on or shape it; ``$F6``, echo off, is not one.
ECHO_COMMANDS = frozenset({audio.ECHO_ON, audio.ECHO_PARAMS, audio.ECHO_VOLUME_FADE})


def strip_echo(song: Compiled) -> Compiled:
    """``song`` without the commands that turn echo on or shape it, so it
    needs no echo buffer; ``song`` itself when it has none. Commands take no
    ticks, so the timing is the same."""
    removed = sum(
        isinstance(e, Command) and e.op in ECHO_COMMANDS for e in song.events()
    )
    if not removed:
        return song

    def strip(stream: tuple[Event, ...]) -> tuple[Event, ...]:
        return tuple(
            e for e in stream if not (isinstance(e, Command) and e.op in ECHO_COMMANDS)
        )

    return replace(
        song,
        tracks=tuple(strip(t) for t in song.tracks),
        subroutines=tuple(strip(s) for s in song.subroutines),
        echo=None,
        report=(
            *song.report,
            f"no echo: {removed} echo command(s) removed; the song plays dry",
        ),
    )


# --- Bytes --------------------------------------------------------------------


def encode_track(
    events: Sequence[Event],
    address_of: Callable[[int], int] | None = None,
    commands: Mapping[int, tuple[str, int]] = audio.HANDLERS,
) -> bytes:
    """``events`` as the driver reads them, with the ``$00`` that ends the
    track. A :class:`Call`'s target is passed through ``address_of`` (a
    subroutine index to its address), or is the address itself when that is
    ``None``. A :class:`Command` is one of ``commands``: the stock engine's,
    or :data:`yi_tools.audio.CUSTOM_HANDLERS` for the custom-audio one."""
    out = bytearray()
    for at, event in enumerate(events):
        out += _encode(event, at, address_of, commands)
    out.append(0)
    return bytes(out)


def _encode(event: Event, at: int, address_of, commands) -> bytes:
    def fail(message: str) -> SequenceError:
        return SequenceError(f"event {at}: {message}")

    match event:
        case Length(ticks, quantize):
            if not 1 <= ticks <= 0x7F:
                raise fail(f"{ticks} ticks is outside 1-127")
            if quantize is None:
                return bytes((ticks,))
            if not 0 <= quantize <= 0x7F:
                raise fail(f"gate and velocity byte ${quantize:02X} is not below $80")
            return bytes((ticks, quantize))
        case Note(value):
            if value not in audio.NOTES:
                raise fail(f"note ${value:02X} is outside $80-$C7")
            return bytes((value,))
        case Tie():
            return bytes((audio.TIE,))
        case Rest():
            return bytes((audio.REST,))
        case Drum(index):
            if not 0 <= index < audio.FIRST_COMMAND - audio.DRUMS:
                raise fail(f"drum {index} is outside 0-21")
            return bytes((audio.DRUMS + index,))
        case Command(op, args):
            if op not in commands or op == audio.CALL_SUBROUTINE:
                raise fail(f"${op:02X} is no voice command a Command carries")
            name, count = commands[op]
            if len(args) != count:
                raise fail(
                    f"${op:02X} ({name}) takes {count} operands, not {len(args)}"
                )
            if any(not 0 <= a <= 0xFF for a in args):
                raise fail(f"${op:02X} has an operand outside a byte: {list(args)}")
            return bytes((op, *args))
        case Call(target, count):
            address = target if address_of is None else address_of(target)
            if not 0 <= address <= 0xFFFF or not 0 <= count <= 0xFF:
                raise fail(
                    f"call to ${address:X} x{count} is outside a word and a byte"
                )
            return bytes((audio.CALL_SUBROUTINE, address & 0xFF, address >> 8, count))
    raise fail(f"{event!r} is no event")


def events_of(walked: Iterable[audio.Event]) -> list[Event]:
    """The events of a track :func:`yi_tools.audio.walk_song` read, its end
    left out; a :class:`Call`'s target is the subroutine's address."""
    found: list[Event] = []
    for event in walked:
        data = event.data
        if event.kind == "end":
            break
        if event.kind == "duration":
            found.append(Length(data[0], data[1] if len(data) == 2 else None))
        elif event.kind == "note":
            found.append(_note(data[0]))
        elif data[0] == audio.CALL_SUBROUTINE:
            found.append(Call(data[1] | data[2] << 8, data[3]))
        else:
            found.append(Command(data[0], tuple(data[1:])))
    return found


def _note(byte: int) -> Event:
    if byte == audio.TIE:
        return Tie()
    if byte == audio.REST:
        return Rest()
    if byte >= audio.DRUMS:
        return Drum(byte - audio.DRUMS)
    return Note(byte)
