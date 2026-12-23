"""The layer both dialects share: notes and lengths, loops as subroutines,
channels and the song's shape, instrument rows and samples, and the
``Compiled`` it ends in. :mod:`~yi_tools.mml.amk` and
:mod:`~yi_tools.mml.amy` subclass :class:`Compiler` for what each dialect
reads differently.

- **Lengths are sticky.** A :class:`~yi_tools.sequence.Length` is written
  only when the ticks or the gate and velocity byte change, as the driver
  keeps both per voice; a change of ``q`` forces one, since that byte rides
  a length. After a subroutine call the voice holds what the body left.
- **Loops are subroutines.** ``[...]N`` becomes a body called ``N`` times
  with ``$EF``, labels ``(name)[...]`` name one to call again, and ``*N``
  calls the last ``[...]`` written again, whatever was called since. A loop
  inside a loop raises. A superloop ``[[...]]N``
  with no call in it becomes a body too; one with a call is written out
  ``N`` times for the stock driver, which keeps one return address per
  voice, and is a body calling the loops in it for a target whose driver
  keeps two (:attr:`~yi_tools.mml.target.Target.call_depth`).
- **The shape.** Without AddMusicY's ``#patterns``, a song is one pattern of
  the eight channels that loops to itself, or, when a channel has a ``/``,
  an intro pattern then a loop pattern the song returns to. Commands before
  the first channel go to the first channel defined, or are the intro of
  voice 0 when a ``/`` follows them there.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import NamedTuple

from yi_tools import audio, brr
from yi_tools.mml import report
from yi_tools.mml.report import Report
from yi_tools.mml.scanner import DIGITS, Excerpt, MmlError, Scanner, to_byte
from yi_tools.mml.target import Target
from yi_tools.mml.text import round_half_up
from yi_tools.sequence import (
    LOCAL,
    Call,
    Command,
    Compiled,
    Drum,
    Event,
    Instrument,
    Length,
    Meta,
    Note,
    Rest,
    Sample,
    Tie,
    encode_track,
)

#: Reads a file of the package by its package-relative path; ``None`` when
#: there is none.
Reader = Callable[[str], bytes | None]

NOTE_SEMITONES = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
WHOLE_NOTE = 192
#: The longest note one length carries; a longer one is written as notes of
#: :data:`SPLIT` ticks tied, then the rest.
LONGEST = 0x7F
SPLIT = 96
#: The gate and velocity a channel starts with: full gate, loudest.
FULL = 0x7F
#: AddmusicK's gate fractions, by gate, out of 256: where its light staccato
#: lets a note ring (:meth:`Compiler.emit_timed`).
AMK_GATES = (0x33, 0x66, 0x80, 0x99, 0xB3, 0xCC, 0xE6, 0xFF)
#: The track that commands before any channel go to.
PRELUDE = -1


class BankSlot(NamedTuple):
    """A slot of the AddmusicK sample bank named ``bank``."""

    bank: str
    slot: int

    def __str__(self) -> str:
        return f"{self.bank}:{self.slot:02X}"


@dataclass(frozen=True)
class Arpeggio:
    """Notes from here on are played as notes of ``step`` ticks, each
    ``offsets`` semitones from the written note in turn; ``once`` steps by
    ``offsets[0]`` further each time, and stops after one note."""

    step: int
    offsets: tuple[int, ...]
    once: bool


@dataclass
class Channel:
    """What a channel's commands have set so far."""

    track: int
    #: ``l``, in ticks.
    default_length: int
    octave: int = 4
    #: ``h``: semitones added to every note written, ``None`` for no ``h``.
    transpose: int | None = None
    #: ``q``: the gate and velocity byte.
    q: int = FULL
    #: AddmusicK's ``$FA $03``, 0 for none, and the volume it scales: it
    #: belongs to the channel, so it outlives the ``/`` to the loop track.
    amplify: int = 0
    volume: int = 0xFF
    volume_set: bool = False
    #: The length and gate the driver holds at this point, -1 when unknown.
    prev_ticks: int = -1
    prev_q: int = -1
    #: The instrument row selected, -1 for none yet, and whether the driver
    #: is sure to hold it here: a loop body is entered from its own end too.
    row: int = -1
    row_known: bool = False
    #: AddmusicK's voice, and the instrument its notes are written for.
    voice: int = 0
    instrument: int = 0
    #: Events played before every note, an AddmusicK key-on remote code.
    key_on: tuple[Event, ...] | None = None
    arpeggio: Arpeggio | None = None
    triplet: bool = False
    #: The ADSR1, ADSR2 and GAIN the custom-audio driver's envelope command
    #: last set, ``None`` since an instrument command.
    envelope: tuple[int, int, int] | None = None


class Compiler(Scanner):
    """One compile of one file. Subclasses set :attr:`dialect`, and the
    values under it where theirs differ, and answer the hooks below."""

    dialect = ""
    #: The length a note without one has, in ticks.
    default_length = WHOLE_NOTE // 8
    #: The octaves ``o`` sets, and those ``<`` and ``>`` reach.
    octaves = shifted_octaves = range(1, 7)
    #: The digits ``q`` takes.
    q_digits = (2,)
    #: The pan bits of ``y``'s first and second surround flags.
    surround = (0x40, 0x80)

    def __init__(self, file: str, read: Reader, target: Target) -> None:
        super().__init__(file)
        self.read = read
        self.target = target
        self.report = Report()
        self.meta: dict[str, str] = {}
        self.tracks: list[list[Event]] = []
        self.subs: list[list[Event]] = []
        #: The subroutine :meth:`padding` calls for a long rest, made once.
        self.rest_body: int | None = None
        self.prelude: list[Event] = []
        self.instruments: list[Instrument] = []
        #: The rows ``#instruments`` defines, in order: AddmusicK's custom
        #: instruments. The table also holds the rows the compiler adds.
        self.custom_rows: list[int] = []
        self.directory: list[int] = []
        self.samples: list[Sample] = []
        self.sample_by_name: dict[str, int] = {}
        self.rows_by_key: dict[tuple, int] = {}
        # The song's shape.
        self.patterns: list[list[int]] | None = None
        self.order: list[int] | None = None
        self.order_loop: int | None = None
        self.order_at = 0
        self.defined_tracks: set[int] = set()
        self.chain: list[tuple[int, int]] = []
        self.last_track = -1
        self.no_loop = False
        self.voice_tracks: list[list[int | None]] = [[None, None] for _ in range(8)]
        self.voice_section = [0] * 8
        self.has_intro = False
        # Where the reading is.
        self.ch: Channel | None = None
        self.fragment: list[Event] | None = None
        self.prelude_split = False
        self.saw_channel = False
        self.section = 0
        self.loop_sub: int | None = None
        self.last_sub = -1
        self.label_subs: dict[str, int] = {}
        self.pending_label: str | None = None
        self.superloops: list[int] = []
        self.path = ""
        #: What ``#samples`` lists: a file, a slot of a sample bank, or a SMW
        #: sample by its number.
        self.listed_samples: list[str | BankSlot | int] = []
        #: The path and bytes of each sample bank read, by its listed name.
        self.banks: dict[str, tuple[str, bytes]] = {}
        #: ``#halvetempo`` and ``dividetempo``: ticks divide by it, LFO
        #: rates multiply.
        self.tempo_ratio = 1
        self.light_staccato = False
        self.emitted_notes = False

    # --- Hooks ----------------------------------------------------------------

    def directive(self, word: str) -> bool:
        """Read ``#word``, already consumed; ``False`` when it is none of
        this dialect's."""
        return False

    def instrument_entry(self, c: str) -> bool:
        """Read a ``#instruments`` entry starting at ``c``, not consumed."""
        return False

    def paren(self) -> bool:
        """Read a ``(`` form other than a label, ``(`` consumed."""
        return False

    def char(self, c: str) -> bool:
        """Read a command character this dialect has, ``c`` not consumed."""
        return False

    def unexpected(self, c: str) -> None:
        raise self.fail(f"unexpected character '{c}'")

    def letter(self, letter: str, ch: Channel) -> None:
        raise self.fail(f"unknown command '{letter}'")

    def hex(self, op: int) -> None:
        raise NotImplementedError

    def set_instrument(self, number: int) -> None:
        raise NotImplementedError

    def instrument_command(self, number: int, doubled: bool) -> None:
        """``@number``, or ``@@number`` when ``doubled``."""
        self.set_instrument(number)

    def no_instrument_number(self) -> MmlError:
        return self.fail("expected a number after '@'")

    def after_note(self, head: Event, ticks: int) -> bool:
        """Emit ``head`` itself when what follows it changes how; ``False``
        when it does not."""
        return False

    def channel_state_for(self, track: int) -> Channel:
        return Channel(track, self.default_length)

    def loop_sticky_reset(self, ch: Channel) -> None:
        ch.prev_ticks = ch.prev_q = -1

    def sample_group(self, name: str) -> None:
        """A ``#name`` group inside ``#samples``."""

    def sample_file(self, name: str) -> None:
        """A quoted ``name`` inside ``#samples``."""
        self.listed_samples.append(name)

    def note_head(self, note: int) -> Note:
        """The event that plays the written ``note``."""
        return Note(note)

    def default_transpose(self, ch: Channel) -> int:
        """The semitones added to a note no ``h`` transposes."""
        return 0

    def modified(self, ticks: int, triplet: bool) -> int:
        """``ticks`` with the triplet and the dots that follow applied."""
        return self.dotted(ticks * 2 // 3 if triplet else ticks)

    def counted(self, ticks: int) -> int:
        """``=ticks``, with what follows it read: dots change nothing."""
        self.dotted(0)
        return ticks

    def read_default_length(self) -> int:
        """``l``'s operand, in ticks."""
        length = self.read_int("default length")
        if not 1 <= length <= WHOLE_NOTE:
            raise self.fail(f"default length {length} out of range")
        return WHOLE_NOTE // length

    def read_fade(self, what: str) -> tuple[int | None, int]:
        """The operand of ``v``, ``w`` or ``t``, after the ticks it fades
        over, ``None`` for a change right away."""
        return None, self.read_int(what)

    # --- Emission -------------------------------------------------------------

    def gap(self, name: str, *args) -> None:
        """A construct the target's driver may lack, by its policy there."""
        self.target.gaps[name](self, *args)

    def channel(self) -> Channel:
        if self.ch is None:
            self.ch = Channel(PRELUDE, self.default_length)
        return self.ch

    @property
    def events(self) -> list[Event]:
        if self.fragment is not None:
            return self.fragment
        if self.loop_sub is not None:
            return self.subs[self.loop_sub]
        ch = self.channel()
        return self.prelude if ch.track == PRELUDE else self.tracks[ch.track]

    def push(self, event: Event) -> None:
        self.events.append(event)

    def command(self, op: int, *args: int) -> None:
        self.push(Command(op, args))

    def note(self, category: str, message: str) -> None:
        self.report.add(category, message)

    def warn_once(self, key: str, message: str, category: str = report.OTHER) -> None:
        self.report.once(key, category, message)

    def emit_length(self, ticks: int) -> None:
        ch = self.channel()
        changed = ch.q != ch.prev_q
        if ticks == ch.prev_ticks and not changed:
            return
        self.push(Length(ticks, ch.q if changed else None))
        ch.prev_ticks, ch.prev_q = ticks, ch.q

    def adopt_sub_sticky(self, sub: int) -> None:
        """Take the length and gate a subroutine's body leaves the voice
        with, as a call returns with them."""
        ch = self.channel()
        for event in self.subs[sub]:
            if isinstance(event, Length):
                ch.prev_ticks = event.ticks
                if event.quantize is not None:
                    ch.prev_q = ch.q = event.quantize

    def div_t(self, value: int, what: str) -> int:
        """``value`` ticks under the tempo ratio."""
        if self.tempo_ratio == 1:
            return value
        exact = value / self.tempo_ratio
        if not exact.is_integer():
            self.warn_once(
                f"fraction-{what}",
                f"#halvetempo or dividetempo leaves fractional {what} values; "
                "rounded (AddmusicK refuses them)",
                report.TIMING,
            )
        rounded = round_half_up(exact)
        return 1 if rounded == 0 and value > 0 else rounded

    def mult_t(self, rate: int) -> int:
        """An LFO rate under the tempo ratio."""
        return min(0xFF, rate * self.tempo_ratio)

    def clamp_echo_delay(self, delay: int) -> int:
        limit = self.target.echo_delay_limit
        if delay <= limit:
            return delay
        self.warn_once(
            f"echo-delay-{delay}",
            f"echo delay {delay} clamped to {limit}: the echo buffer ends where "
            "the sample directory starts and grows down 2 KB a step, and past "
            f"{limit} it covers what {self.target.name} keeps resident there",
            report.ECHO,
        )
        return limit

    def fold_volume(self, volume: int) -> int:
        """``volume`` under the channel's amplify. Both drivers square the
        volume product and AddmusicK's then scales it by ``1 + n/256``, so
        the byte scales by the root of that."""
        ch = self.channel()
        if ch.amplify == 0:
            return volume
        scaled = round_half_up(volume * math.sqrt(1 + ch.amplify / 256))
        if scaled > 0xFF:
            self.warn_once(
                "amplify-clip",
                "$FA $03 amplify on a volume already high clips at the driver's "
                "most: that channel plays up to a few dB quieter than under "
                "AddmusicK (1 dB at amplify $40 on v255)",
                report.VOLUME,
            )
            return 0xFF
        return scaled

    def set_volume(self, volume: int, ticks: int | None = None) -> None:
        """The channel's volume set, or faded to over ``ticks``."""
        ch = self.channel()
        ch.volume, ch.volume_set = volume, True
        folded = self.fold_volume(volume)
        if ticks is None:
            self.command(audio.VOLUME, folded)
        else:
            self.command(audio.VOLUME_FADE, ticks, folded)

    def emit_timed(self, head: Event, ticks: int, continued: bool = False) -> None:
        """A note, rest or tie of ``ticks``. ``continued`` when a tie the
        caller writes next carries the note on."""
        ch = self.channel()
        if ticks < 1:
            raise self.fail("zero-length note")
        if isinstance(head, Note) and ch.arpeggio is not None:
            self.emit_arpeggio(head.value, ticks)
            return
        if isinstance(head, Note) and ch.key_on is not None:
            self.events.extend(ch.key_on)
        if not isinstance(head, Rest):
            self.emitted_notes = True
        parts = []
        left = ticks
        while left > 0:
            step = SPLIT if left > LONGEST else left
            parts.append(step)
            left -= step
        # AddmusicK's light staccato: both drivers key a ringing note off 2
        # ticks before its slot ends, AddmusicK's toggle 1. A trailing 2-tick
        # tie crosses this driver's cut and keys off after one tick, so the
        # note rings one tick short of its slot as there. Only a note whose
        # gate would ring past the cut under AddmusicK's table is split.
        if self.light_staccato and not continued and not isinstance(head, Rest):
            last = parts[-1]
            gate = max(1, last * AMK_GATES[ch.q >> 4 & 7] >> 8)
            if last >= 3 and gate >= last - 1:
                parts[-1:] = [last - 2, 2]
        self.emit_length(parts[0])
        self.push(head)
        for part in parts[1:]:
            self.emit_length(part)
            self.push(Tie())

    def emit_arpeggio(self, note: int, ticks: int) -> None:
        """``note`` as the channel's arpeggio plays it, a note a step."""
        ch = self.channel()
        arpeggio = ch.arpeggio
        if arpeggio.once:
            ch.arpeggio = None
        step = max(1, min(LONGEST, arpeggio.step))
        played = count = 0
        while played < ticks:
            length = min(step, ticks - played)
            if arpeggio.once:
                pitch = note + _signed(arpeggio.offsets[0]) * count
            else:
                pitch = note + _signed(arpeggio.offsets[count % len(arpeggio.offsets)])
            self.emit_length(length)
            self.push(Note(max(audio.NOTES.start, min(audio.NOTES.stop - 1, pitch))))
            played += length
            count += 1
        self.emitted_notes = True

    # --- Notes ----------------------------------------------------------------

    def set_octave(self, octave: int, allowed: range) -> None:
        if octave not in allowed:
            raise self.fail(
                f"octave {octave} out of range {allowed[0]} to {allowed[-1]}"
            )
        self.channel().octave = octave

    def dotted(self, ticks: int) -> int:
        """``ticks`` with the dots that follow read and added."""
        half = ticks
        while self.peek() == ".":
            self.next()
            half //= 2
            ticks += half
        return ticks

    def read_duration(self) -> int:
        """``=ticks``, or a note value and dots (the default length when
        none is written), in ticks."""
        ch = self.channel()
        value = self.try_int()
        if value is None and self.peek() == "=":
            self.next()
            ticks = self.read_int("tick count")
            if ticks < 1:
                raise self.fail("tick count must be 1 or more")
            return self.div_t(self.counted(ticks), "duration")
        if value is None:
            ticks = ch.default_length
        elif 1 <= value <= WHOLE_NOTE:
            ticks = WHOLE_NOTE // value
        else:
            raise self.fail(f"bad note length {value}")
        return self.div_t(self.modified(ticks, ch.triplet), "duration")

    def read_note_byte(self, letter: str) -> int:
        ch = self.channel()
        semitone = NOTE_SEMITONES[letter]
        if self.peek() == "+":
            self.next()
            semitone += 1
        elif self.peek() == "-":
            self.next()
            semitone -= 1
        semitone += self.default_transpose(ch) if ch.transpose is None else ch.transpose
        note = audio.NOTES.start + (ch.octave - 1) * 12 + semitone
        if note not in audio.NOTES:
            raise self.fail(
                f"note out of the driver's range (o1c-o6b): octave {ch.octave}, "
                f"offset {semitone}"
            )
        return note

    def parse_note(self, letter: str) -> None:
        if letter == "r":
            head: Event = Rest()
        elif letter == "^":
            head = Tie()
        else:
            head = self.note_head(self.read_note_byte(letter))
        ticks = self.read_duration()
        # c4^8 is one note of 72 ticks, so the gate applies to all of it.
        if not isinstance(head, Tie):
            while True:
                mark = self.pos
                self.skip_space()
                if self.peek() != "^":
                    self.pos = mark
                    break
                self.next()
                ticks += self.read_duration()
        if not self.after_note(head, ticks):
            self.emit_timed(head, ticks)

    # --- Samples and instruments ----------------------------------------------

    def add_sample(self, name: str, needed_by: str = "") -> int:
        """The sample in AddmusicK's ``.brr`` form named ``name``, read
        once."""
        if name in self.sample_by_name:
            return self.sample_by_name[name]
        path, raw = self.read_sample_file(name, needed_by)
        header, block = brr.ADDMUSICK_HEADER, audio.BRR_BLOCK
        if len(raw) < header + block or (len(raw) - header) % block:
            raise self.fail(
                f'sample "{path}" is not an AddmusicK .brr (a 2-byte loop offset, '
                "then 9-byte blocks)"
            )
        loop = raw[0] | raw[1] << 8
        return self.keep_sample(name, path, bytes(raw[header:]), loop)

    def add_bank_sample(self, listed: BankSlot) -> int:
        """The sample in the bank slot ``listed``, its bank read once."""
        name = str(listed)
        if name in self.sample_by_name:
            return self.sample_by_name[name]
        if listed.bank not in self.banks:
            self.banks[listed.bank] = self.read_sample_file(listed.bank)
        path, raw = self.banks[listed.bank]
        try:
            sample = brr.bank_sample(raw, listed.slot)
        except brr.BrrError as e:
            raise self.fail(
                f'sample bank "{path}", slot ${listed.slot:02X}: {e}'
            ) from None
        if sample is None:
            raise self.fail(f'sample bank "{path}": slot ${listed.slot:02X} is empty')
        where = str(BankSlot(path, listed.slot))
        return self.keep_sample(name, where, sample.data, sample.loop or 0)

    def read_sample_file(self, name: str, needed_by: str = "") -> tuple[str, bytes]:
        """The path and bytes of the package file ``name``, looked for under
        ``#path``, as named, then under ``samples/``."""
        tried = [p for p in (f"{self.path}/{name}" if self.path else "", name) if p]
        tried.append(f"samples/{name}")
        found = next(((p, d) for p in tried if (d := self.read(p)) is not None), None)
        if found is None:
            why = f" ({needed_by})" if needed_by else ""
            raise self.fail(
                f'sample file not found: "{name}"{why}; tried {", ".join(tried)}'
            )
        return found

    def keep_sample(self, name: str, path: str, data: bytes, loop: int) -> int:
        """Add the sample found at ``path`` under ``name``, once checked. One
        that does not loop has loop 0, whatever its file says: the DSP never
        reads it."""
        try:
            if brr.Sample(data[: brr.sample_end(data)]).loops:
                brr.check_loop(loop, len(data))
            else:
                loop = 0
        except brr.LoopPastEnd:
            self.note(
                report.SAMPLE,
                f'sample "{path}": loop offset ${loop:X} is past its end; the loop '
                "plays whatever follows it",
            )
        except brr.BrrError as e:
            raise self.fail(f'sample "{path}": {e}') from None
        self.samples.append(Sample(path, data, loop))
        self.sample_by_name[name] = len(self.samples) - 1
        return len(self.samples) - 1

    def local_entry(self, sample: int) -> int:
        """The song's directory entry for ``sample``, added on first use."""
        if sample in self.directory:
            return self.directory.index(sample)
        self.add_entry(sample)
        return len(self.directory) - 1

    def add_entry(self, sample: int) -> None:
        if len(self.directory) >= self.target.local_entries:
            raise self.fail(
                f"too many sample directory entries ({self.target.local_entries} "
                f"fit on {self.target.name})"
            )
        self.directory.append(sample)

    def add_instrument(self, row: Instrument) -> int:
        if len(self.instruments) >= self.target.instrument_rows:
            raise self.fail(
                f"instrument table overflow: more than {self.target.instrument_rows} "
                f"rows ({row.origin})"
            )
        self.instruments.append(row)
        return len(self.instruments) - 1

    def shared_row(self, row: Instrument) -> int:
        """``row``'s index, added unless an equal row was made this way."""
        key = (row.source, row.value, row.adsr1, row.adsr2, row.gain, row.tuning)
        if key not in self.rows_by_key:
            self.rows_by_key[key] = self.add_instrument(row)
        return self.rows_by_key[key]

    def select_row(self, row: int) -> None:
        self.command(audio.SET_INSTRUMENT, row)
        ch = self.channel()
        ch.row, ch.row_known, ch.envelope = row, True, None

    def synthetic_row(
        self, change: Callable[[Instrument], Instrument], what: str
    ) -> None:
        """Select a copy of the channel's row with ``change`` made: how a
        sample, envelope or noise change is played without its own command."""
        ch = self.channel()
        if ch.row < 0:
            self.warn_once(
                f"no-instrument:{what}",
                f"{what} before any instrument was set: dropped",
                report.INSTRUMENT,
            )
            return
        row = replace(
            change(self.instruments[ch.row]), origin=f"{what} of row {ch.row}"
        )
        self.select_row(self.shared_row(row))

    def read_row_tail(self, source: str, value: int, origin: str) -> int:
        """The five bytes after a row's sample, as a row of the table."""
        a1, a2, gain, whole, part = (
            self.read_hex_byte(f"{origin} byte {n}") for n in range(2, 7)
        )
        return self.add_instrument(
            Instrument(source, value, a1, a2, gain, whole << 8 | part, origin)
        )

    # --- Loops ----------------------------------------------------------------

    def begin_loop(self) -> None:
        if self.loop_sub is not None:
            raise self.fail("a loop inside a loop: the driver has one return per voice")
        ch = self.channel()
        sub = len(self.subs)
        self.subs.append([])
        if self.pending_label is not None:
            self.label_subs[self.pending_label] = sub
            self.pending_label = None
        self.loop_sub = sub
        # The body plays after whatever a call site leaves.
        self.loop_sticky_reset(ch)
        ch.row_known = False

    def read_count(self, what: str, low: int) -> int:
        count = self.try_int()
        if count is None:
            count = 1
        if count == 0 and low == 0:
            self.note(
                report.OTHER,
                "loop count 0: written as it is, the driver plays the body once and "
                "ends the pattern there",
            )
        if not low <= count <= 0xFF:
            raise self.fail(f"{what} {count} out of range {low}-255")
        return count

    def end_loop(self) -> None:
        if self.loop_sub is None:
            raise self.fail("']' with no open loop")
        sub, self.loop_sub = self.loop_sub, None
        count = self.read_count("loop count", 0)
        self.last_sub = sub
        # The channel's state is the body's tail already: it was compiled
        # in place.
        self.push(Call(sub, count))

    def call_sub(self, sub: int, count: int) -> None:
        if self.loop_sub is not None:
            raise self.fail("a loop called inside a loop body")
        if count == 0:
            self.note(
                report.OTHER,
                "loop count 0: written as it is, the driver plays the body once and "
                "ends the pattern there",
            )
        if count > 0xFF:
            raise self.fail(f"loop count {count} out of range 0-255")
        self.push(Call(sub, count))
        self.adopt_sub_sticky(sub)
        self.channel().row_known = False

    def begin_superloop(self) -> None:
        if self.superloops:
            raise self.fail("a superloop inside a superloop")
        self.superloops.append(len(self.events))
        # Every pass after the first starts where the body ends.
        ch = self.channel()
        self.loop_sticky_reset(ch)
        ch.row_known = False

    def end_superloop(self, count: int) -> None:
        if not self.superloops:
            raise self.fail("a superloop's end with no open superloop")
        start = self.superloops.pop()
        events = self.events
        body = events[start:]
        # Called from a loop body, and holding calls itself, the body nests
        # its calls that much deeper, which the driver may not keep.
        depth = (self.loop_sub is not None) + 1 + any(isinstance(e, Call) for e in body)
        if depth <= self.target.call_depth and count >= 2 and body:
            sub = len(self.subs)
            self.subs.append(body)
            del events[start:]
            self.push(Call(sub, min(count, 0xFF)))
            if count > 0xFF:
                self.push(Call(sub, count - 0xFF))
            return
        events.extend(body * (count - 1))
        if count >= 2:
            self.warn_once(
                "superloop",
                "superloops holding a loop call are written out (the driver has "
                "one loop level): their bytes grow with the count",
            )

    # --- Reading --------------------------------------------------------------

    def run(self) -> None:
        while True:
            self.skip_to_command()
            if self.at_end():
                return
            c = self.peek()
            if c == "#":
                self.next()
                self.parse_hash()
            elif c == "(":
                self.next()
                self.parse_paren()
            elif c == "[":
                self.next()
                self.channel()
                if self.peek() == "[":
                    self.next()
                    self.begin_superloop()
                else:
                    self.begin_loop()
            elif c == "]":
                self.next()
                if self.peek() == "]" and (self.superloops or self.loop_sub is None):
                    self.next()
                    self.end_superloop(self.read_count("superloop count", 1))
                else:
                    self.end_loop()
            elif c == "*":
                self.next()
                self.channel()
                if self.last_sub < 0:
                    raise self.fail("'*' with no loop before it")
                count = self.try_int()
                self.call_sub(self.last_sub, 1 if count is None else count)
            elif c in "{}":
                self.next()
                self.channel().triplet = c == "{"
            elif c in "<>":
                self.next()
                octave = self.channel().octave + (1 if c == ">" else -1)
                self.set_octave(octave, self.shifted_octaves)
            elif c == "/":
                self.next()
                self.parse_intro_marker()
            elif c == "$":
                self.channel()
                self.hex(self.read_hex_byte("hex command"))
            elif c == "!":
                self.next()
                self.parse_bang()
            elif c == "@":
                self.next()
                self.parse_instrument_command()
            elif c == "|":
                self.next()
            elif self.char(c):
                pass
            elif c.isascii() and (c.isalpha() or c == "^"):
                self.next()
                self.parse_letter(c.lower())
            else:
                self.unexpected(c)

    def parse_hash(self) -> None:
        word = self.word("{")
        if not word:
            raise self.fail("'#' with no directive")
        if word[0] in DIGITS:
            # "#1r64/..." is a channel and its data, run together.
            digits = len(word) - len(word.lstrip("0123456789"))
            rest = word[digits:]
            joined = rest.lower().startswith("=continue")
            self.back(len(rest) - (len("=continue") if joined else 0))
            self.define_channel(int(word[:digits]), joined)
            return
        lower = word.lower()
        if lower == "spc":
            self.parse_spc_block()
        elif lower == "samples":
            self.parse_samples_block()
        elif lower == "instruments":
            self.parse_instruments_block()
        elif lower == "path":
            self.path = self.read_quoted("#path")
        elif not self.directive(word):
            raise self.fail(f"unknown directive #{word}")

    def define_channel(self, number: int, joined: bool = False) -> None:
        if self.loop_sub is not None or self.superloops:
            raise self.fail("a channel defined inside a loop")
        if self.patterns is not None:
            # With #patterns, #N names a track of the #tracks rows.
            while len(self.tracks) <= number:
                self.tracks.append([])
            self.defined_tracks.add(number)
            if joined:
                if self.last_track < 0:
                    raise self.fail(f"#{number}=continue with no channel before it")
                self.chain.append((number, self.last_track))
            self.enter_track(number)
            return
        if joined:
            raise self.fail("#N=continue needs #patterns and #tracks")
        if not 0 <= number <= 7:
            raise self.fail(f"channel #{number} out of range 0-7")
        section = max(self.voice_section[number], 1 if self.prelude_split else 0)
        self.section = section
        if self.voice_tracks[number][section] is None:
            self.voice_tracks[number][section] = len(self.tracks)
            self.tracks.append([])
        self.enter_track(self.voice_tracks[number][section])

    def enter_track(self, track: int) -> None:
        if not self.saw_channel:
            self.tracks[track].extend(self.prelude)
            self.prelude = []
        self.saw_channel = True
        self.last_track = track
        self.ch = self.channel_state_for(track)

    def parse_intro_marker(self) -> None:
        if self.order is not None:
            raise self.fail("'/' belongs inside #patterns when the song has them")
        if self.loop_sub is not None:
            raise self.fail("'/' inside a loop")
        ch = self.channel()
        if not self.saw_channel and ch.track == PRELUDE:
            # Commands before every channel, then '/': they play once, as
            # voice 0's intro, and each channel after is loop content.
            ch.track = len(self.tracks)
            self.tracks.append(self.prelude)
            self.prelude = []
            self.voice_tracks[0][0] = ch.track
            self.prelude_split = self.has_intro = True
            return
        if self.section == 1:
            raise self.fail("a second '/' on the same channel")
        voice = next(
            (v for v, t in enumerate(self.voice_tracks) if t[0] == ch.track), None
        )
        if voice is None:
            raise self.fail("'/' outside a channel")
        self.section = self.voice_section[voice] = 1
        ch.track = self.voice_tracks[voice][1] = len(self.tracks)
        self.tracks.append([])
        self.has_intro = True
        ch.prev_ticks = ch.prev_q = -1
        ch.row_known = False

    # --- Blocks ---------------------------------------------------------------

    def open_brace(self, what: str) -> None:
        self.expect("{", f"to open {what}")

    def closed(self) -> bool:
        """Whether a block's ``}`` is next, read if so."""
        self.skip_space()
        if self.peek() == "}":
            self.next()
            return True
        if self.at_end():
            raise self.fail("a block is never closed with '}'")
        return False

    def parse_spc_block(self) -> None:
        self.open_brace("#spc")
        fields = {"title", "game", "author", "comment", "length"}
        while not self.closed():
            if self.peek() != "#":
                raise self.fail("expected a #field inside #spc")
            self.next()
            field = self.word()
            value = self.read_quoted(f"#spc #{field}")
            if field.lower() in fields:
                self.meta[field.lower()] = value
            elif field.lower() != "dumper":
                self.note(report.OTHER, f"#spc #{field} ignored")

    def parse_samples_block(self) -> None:
        self.open_brace("#samples")
        while not self.closed():
            c = self.peek()
            if c == "#":
                self.next()
                self.sample_group(self.word())
            elif c == '"':
                self.sample_file(self.read_quoted("#samples entry"))
            else:
                raise self.fail(f"unexpected '{c}' inside #samples")

    def parse_instruments_block(self) -> None:
        self.open_brace("#instruments")
        while not self.closed():
            c = self.peek()
            start = len(self.instruments)
            if c == '"':
                name = self.read_quoted("#instruments sample")
                entry = self.local_entry(self.add_sample(name))
                self.read_row_tail(LOCAL, entry, f'custom "{name}"')
            elif not self.instrument_entry(c):
                raise self.fail(f"unexpected '{c}' inside #instruments")
            self.custom_rows.extend(range(start, len(self.instruments)))

    # --- Other forms ----------------------------------------------------------

    def parse_paren(self) -> None:
        self.skip_space()
        if self.paren():
            return
        self.expand()
        label = ""
        while self.peek().isascii() and (self.peek().isalnum() or self.peek() == "_"):
            label += self.next()
        if not label:
            raise self.fail("expected a label inside '(...)'")
        self.expect(")", f"to close the label ({label}")
        # A label already defined is a call, whatever follows it.
        if label in self.label_subs:
            count = 1
            self.expand()
            self.skip_blanks()
            if self.peek() in DIGITS:
                count = self.read_int("loop count")
            self.channel()
            self.call_sub(self.label_subs[label], count)
            return
        self.skip_space()
        if self.peek() != "[":
            raise self.fail(f"label loop ({label}) is not defined yet")
        self.pending_label = label

    def parse_bang(self) -> None:
        word = ""
        while self.peek().isascii() and (self.peek().isalpha() or self.peek() == "_"):
            word += self.next()
        if word.lower() != "print":
            raise self.fail(f"unknown !{word}")
        self.note(report.OTHER, f"print: {self.read_quoted('!print')}")

    def parse_instrument_command(self) -> None:
        doubled = self.peek() == "@"
        if doubled:
            self.next()
        number = self.try_int()
        if number is None:
            raise self.no_instrument_number()
        self.channel()
        self.instrument_command(number, doubled)

    def parse_letter(self, letter: str) -> None:
        if letter in NOTE_SEMITONES or letter in "r^":
            self.channel()
            self.parse_note(letter)
            return
        ch = self.channel()
        if letter == "o":
            self.set_octave(self.read_int("octave"), self.octaves)
        elif letter == "l":
            ch.default_length = self.read_default_length()
        elif letter == "h":
            ch.transpose = self.read_int("transpose", signed=True)
        elif letter == "q":
            digits = self.hex_digits()
            if len(digits) not in self.q_digits:
                raise self.fail("q needs two hex digits, gate then velocity")
            if int(digits, 16) > FULL:
                raise self.fail(f"q{digits}: the gate digit must be 0-7")
            ch.q = int(digits, 16)
            # A q written is always written out, even unchanged.
            ch.prev_q = -1
        elif letter == "v":
            ticks, volume = self.read_fade("volume")
            self.set_volume(to_byte(self, volume, "volume"), ticks)
        elif letter == "w":
            ticks, volume = self.read_fade("global volume")
            volume = to_byte(self, volume, "global volume")
            if ticks is None:
                self.command(audio.MASTER_VOLUME, volume)
            else:
                self.command(audio.MASTER_VOLUME_FADE, ticks, volume)
        elif letter == "t":
            ticks, tempo = self.read_fade("tempo")
            tempo = to_byte(self, self.div_t(tempo, "tempo"), "tempo")
            if ticks is None:
                self.command(audio.TEMPO, tempo)
            else:
                self.command(audio.TEMPO_FADE, ticks, tempo)
        elif letter == "y":
            self.parse_pan()
        elif letter == "p":
            delay, rate, depth = self.read_lfo("vibrato")
            self.command(
                audio.VIBRATO,
                to_byte(self, self.div_t(delay, "delay"), "vibrato delay"),
                to_byte(self, self.mult_t(rate), "vibrato rate"),
                to_byte(self, depth, "vibrato depth"),
            )
        else:
            self.letter(letter, ch)

    def parse_pan(self) -> None:
        pan = self.read_int("pan")
        if pan > 20:
            self.note(report.OTHER, f"pan y{pan} out of range 0-20")
        value = pan & 0x3F
        self.skip_space()
        if self.peek() == ",":
            self.next()
            left = self.read_int("surround left")
            right = self.read_comma_int("surround right")
            if left > 1 or right > 1:
                raise self.fail("y surround flags must be 0 or 1")
            first, second = self.surround
            value |= (first if left else 0) | (second if right else 0)
        self.command(audio.PAN, value)

    def read_lfo(self, what: str) -> tuple[int, int, int]:
        """``rate,depth`` or ``delay,rate,depth``."""
        first = self.read_int(f"{what} rate")
        second = self.read_comma_int(f"{what} depth")
        self.skip_space()
        if self.peek() != ",":
            return 0, first, second
        self.next()
        return first, second, self.read_int(f"{what} depth")

    def compile_fragment(self, body: Excerpt, what: str) -> tuple[Event, ...]:
        """``body`` read in the current channel, its events returned rather
        than emitted; it may hold no note."""
        saved = self.src, self.origins, self.names, self.pos
        self.fragment = []
        # Expanding changes origins in place, and a body is read again.
        self.src, self.origins, self.names = body.src, list(body.origins), body.names
        self.pos = 0
        self.run()
        captured = self.fragment
        self.fragment = None
        self.src, self.origins, self.names, self.pos = saved
        if any(isinstance(e, Length | Note | Tie | Rest | Drum) for e in captured):
            raise self.fail(f"{what}: a remote code cannot hold notes")
        return tuple(captured)

    # --- The end --------------------------------------------------------------

    def finish(self) -> Compiled:
        if self.loop_sub is not None:
            raise self.fail("a '[' loop is never closed")
        if self.superloops:
            raise self.fail("a '[[' superloop is never closed")
        patterns, order, loop = self.shape()
        if all(not t for t in self.tracks):
            if self.prelude:
                raise self.fail("music before any channel, and no channel #0-#7")
            raise self.fail("the song has no music data")
        files = dict.fromkeys(
            n.bank if isinstance(n, BankSlot) else n
            for n in self.listed_samples
            if not isinstance(n, int)
        )
        unused = [
            n for n in files if n not in self.sample_by_name and n not in self.banks
        ]
        if unused:
            self.note(
                report.SAMPLE,
                f"#samples entries never used, left out: {', '.join(unused)}",
            )
        for row in self.instruments:
            if row.source == LOCAL and row.value >= len(self.directory):
                raise self.fail(
                    f"instrument row {row.origin} names local sample entry "
                    f"{row.value}, past the {len(self.directory)} the song lists"
                )
        kept = sorted(
            {t for p in patterns for t in p if t is not None}
            | {t for pair in self.chain for t in pair}
        )
        number = {old: new for new, old in enumerate(kept)}
        delays = [
            e.args[0]
            for stream in (*self.tracks, *self.subs)
            for e in stream
            if isinstance(e, Command) and e.op == audio.ECHO_PARAMS
        ]
        return Compiled(
            origin=self.dialect,
            meta=Meta(**self.meta),
            tracks=tuple(tuple(self.tracks[t]) for t in kept),
            subroutines=tuple(tuple(s) for s in self.subs),
            patterns=tuple(
                tuple(None if t is None else number[t] for t in p) for p in patterns
            ),
            order=tuple(order),
            loop=loop,
            continuations=tuple((number[t], number[p]) for t, p in self.chain),
            instruments=tuple(self.instruments),
            directory=tuple(self.directory),
            samples=tuple(self.samples),
            echo=max(delays, default=None),
            report=self.report.lines(),
        )

    def duration(self, events: list[Event], length: int = 0) -> tuple[int, int]:
        """The ticks ``events`` play, entered holding ``length``, and the
        length they leave: called bodies count once per play. A call of count
        0 plays its body once and ends the pattern, as
        ``CODE_music_voice_fetch_next_event`` reads a zero count. A track of
        no ticks ends at the tick it starts."""
        ticks = 0
        for e in events:
            if isinstance(e, Length):
                length = e.ticks
            elif isinstance(e, Note | Rest | Tie | Drum):
                ticks += length
            elif isinstance(e, Call):
                for _ in range(e.count or 1):
                    played, length = self.duration(self.subs[e.target], length)
                    ticks += played
                if not e.count:
                    break
        return ticks, length

    def ticks(self, track: int) -> int:
        return self.duration(self.tracks[track])[0]

    def pad_unplayed(self, pattern: list[int | None]) -> None:
        """Give each track of ``pattern`` that has commands and no ticks a
        rest to the pattern's end, when another track has ticks: the driver
        ends a pattern with its first track to end, so one of no ticks would
        end it before any other plays. The pattern lasts its shortest timed
        track, padded or not."""
        made = [t for t in pattern if t is not None and self.tracks[t]]
        timed = [n for n in map(self.ticks, made) if n]
        if timed:
            for t in made:
                if not self.ticks(t):
                    self.tracks[t] += self.padding(min(timed))

    def padding(self, ticks: int) -> list[Event]:
        """A rest of ``ticks`` from a track's fresh state: a rest tied on in
        :data:`SPLIT`-tick steps, or, where fewer bytes, calls of the song's
        :data:`SPLIT`-tick rest body and a rest for what they leave."""
        ties = self.timed_rest(ticks)
        calls = min(ticks // SPLIT, 0xFF)
        if calls < 2:
            return ties
        body = self.timed_rest(SPLIT)
        left = ticks - calls * SPLIT
        compact = [Call(-1, calls)] + (self.timed_rest(left, SPLIT) if left else [])
        cost = _size(compact) + (0 if self.rest_body is not None else _size(body) + 1)
        if cost >= _size(ties):
            return ties
        if self.rest_body is None:
            self.rest_body = len(self.subs)
            self.subs.append(body)
        compact[0] = Call(self.rest_body, calls)
        return compact

    def timed_rest(self, ticks: int, length: int = -1) -> list[Event]:
        """A rest of ``ticks`` as :meth:`emit_timed` writes it on a fresh
        channel holding ``length`` at full gate (-1 for none known)."""
        saved = self.ch, self.fragment
        self.ch = Channel(PRELUDE, self.default_length)
        if length >= 0:
            self.ch.prev_ticks, self.ch.prev_q = length, self.ch.q
        self.fragment = []
        self.emit_timed(Rest(), ticks)
        made = self.fragment
        self.ch, self.fragment = saved
        return made

    def check_ticks(
        self, patterns: list[list[int | None]], order: list[int], loop: int | None
    ) -> None:
        """Refuse a song of no ticks, and one that loops to a pattern of none:
        the driver would replay that pattern within one tick without end."""

        def ticks(pattern: list[int | None]) -> bool:
            return any(self.ticks(t) for t in pattern if t is not None)

        if not any(map(ticks, patterns)):
            raise self.fail("the song has no music data: no note, rest, tie or drum")
        if loop is not None and not ticks(patterns[order[loop]]):
            raise self.fail(
                "the loop after '/' has no note, rest, tie or drum: the driver "
                "would repeat it without end"
            )

    def shape(self) -> tuple[list[list[int | None]], list[int], int | None]:
        """The patterns, the order and the loop entry. A track nothing was
        written to is a silent voice: an empty track would end its pattern
        as soon as it starts."""

        def track(t: int | None) -> int | None:
            return t if t is not None and self.tracks[t] else None

        if self.patterns is None and self.order is None:
            for section in (0, 1):
                self.pad_unplayed([v[section] for v in self.voice_tracks])
            # A pattern no voice plays in would never end, so an empty intro
            # is left out and an empty loop ends the song.
            intro = [track(v[0]) for v in self.voice_tracks]
            body = [track(v[1]) for v in self.voice_tracks]
            if not self.has_intro or not any(t is not None for t in body):
                shape = [intro], [0], None if self.no_loop or self.has_intro else 0
            elif not any(t is not None for t in intro):
                shape = [body], [0], None if self.no_loop else 0
            else:
                shape = [intro, body], [0, 1], None if self.no_loop else 1
            self.check_ticks(*shape)
            return shape
        if self.patterns is None or self.order is None:
            raise self.fail("#patterns and #tracks must both be defined")
        patterns: list[list[int | None]] = []
        for row in self.patterns:
            voices: list[int | None] = []
            for t in row:
                if t >= 0 and t not in self.defined_tracks:
                    self.note(
                        report.OTHER, f"track {t} is in #tracks but has no #{t}: silent"
                    )
                voices.append(track(t) if t in self.defined_tracks else None)
            patterns.append(voices)
        listed = list(self.order)
        no_loop = self.no_loop
        if listed[-1] == 0:
            listed.pop()
            no_loop = True
        order = []
        for at, n in enumerate(listed, 1):
            if not 1 <= n <= len(patterns):
                raise self.fail(
                    f"#patterns entry {n} (number {at}) is outside 1-{len(patterns)}",
                    self.order_at,
                )
            order.append(n - 1)
        loop = None if no_loop else (self.order_loop or 0)
        if loop is not None and loop >= len(order):
            loop = 0
        return patterns, order, loop


def _size(events: list[Event]) -> int:
    """The bytes ``events`` take in a track, without its end."""
    return len(encode_track(events, lambda _: 0)) - 1


def _signed(byte: int) -> int:
    return (byte & 0xFF ^ 0x80) - 0x80
