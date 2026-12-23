"""AddmusicK's dialect: a package's ``.txt`` with ``#amk N``, whose raw
``$`` commands are AddmusicK's (SMW's driver's) and are translated to this
driver's, SMW's stock instruments ``@0``-``@29`` played from the SMW sample
files the package supplies, remote codes, ``#option`` and the rest of its
directives. What the driver has no command for goes through
:meth:`~yi_tools.mml.core.Compiler.gap`.

Octave, default length and triplet are the file's: ``#N`` carries them into
the channel it enters, ends ``h``, and leaves the rest of a channel's state
as that channel had it. ``"name=value"`` holds for the text after it.
"""

from __future__ import annotations

from yi_tools import audio, brr
from yi_tools.mml import report, smw
from yi_tools.mml.core import (
    NOTE_SEMITONES,
    Arpeggio,
    BankSlot,
    Channel,
    Compiler,
    Reader,
)
from yi_tools.mml.scanner import Excerpt
from yi_tools.mml.target import Target
from yi_tools.mml.text import round_half_up
from yi_tools.sequence import LOCAL, NOISE, Event, Instrument, Note, Tie

#: ``@30`` is the first custom instrument, row 0 of the song's table.
FIRST_CUSTOM = 30
#: The newest ``#amk`` version whose syntax this reads.
NEWEST = 4
#: The voices AddmusicK writes every percussion note as a drum hit for; on
#: the others only the first after its ``@`` is.
DRUM_VOICES = (6, 7)
#: The instrument of a channel whose drum hit is written.
HIT = 0xFF


def _hex(value: int) -> str:
    return f"${value:02X}"


def _is_drum(instrument: int) -> bool:
    return smw.FIRST_PERCUSSION <= instrument <= smw.LAST


class AmkCompiler(Compiler):
    dialect = "amk"
    octaves = range(0, 7)
    shifted_octaves = range(-1, 8)
    q_digits = (1, 2)
    surround = (0x80, 0x40)

    def __init__(self, file: str, read: Reader, target: Target) -> None:
        super().__init__(file, read, target)
        self.version = 2
        self.remote_bodies: dict[str, Excerpt] = {}
        self.voices: dict[int, Channel] = {}
        #: The semitones taken off a note by its instrument, which
        #: ``tuning[N]=`` sets.
        self.transposes = dict(enumerate(smw.TRANSPOSE))
        #: The channel's instrument at the open ``[``.
        self.loop_instrument = 0
        #: A ``#samples`` group whose samples are not known here.
        self.unknown_group: str | None = None

    def channel_state_for(self, track: int) -> Channel:
        voice = next(v for v, t in enumerate(self.voice_tracks) if track in t)
        current = self.channel()
        if not self.voices:
            # What came before the first channel went to its track, or to
            # voice 0's intro.
            self.voices[0 if self.prelude_split else voice] = current
        ch = self.voices.setdefault(voice, Channel(track, self.default_length))
        ch.track, ch.voice = track, voice
        ch.octave, ch.default_length = current.octave, current.default_length
        ch.triplet = current.triplet
        ch.transpose = None
        ch.prev_ticks = ch.prev_q = -1
        return ch

    # --- Directives -----------------------------------------------------------

    def directive(self, word: str) -> bool:
        lower = word.lower()
        if lower.startswith("amk="):
            self.back(len(word) - 3)
            lower = "amk"
        if lower == "amk":
            self.skip_blanks()
            if self.peek() == "=":
                self.next()
            self.version = self.read_int("#amk version")
            if self.version < 2:
                self.warn_once(
                    "amk1",
                    "#amk 1 song: written for SMW's quieter velocity table; its "
                    "velocities play louder here",
                    report.VOLUME,
                )
            if self.version > NEWEST:
                self.note(
                    report.OTHER,
                    f"#amk {self.version} is newer than this reader ({NEWEST}): read "
                    f"as #amk {NEWEST}",
                )
        elif lower in ("am4", "amm"):
            raise self.fail(
                f"#{lower}: older Addmusic dialects are not supported; port the song "
                "with AddmusicK first"
            )
        elif lower in ("local_samples", "patterns", "tracks"):
            raise self.fail(f"#{lower} is an AddMusicY block")
        elif lower == "option":
            self.parse_option()
        elif lower == "halvetempo":
            self.before_channels("#halvetempo")
            self.tempo_ratio = min(256, self.tempo_ratio * 2)
        elif lower == "tempoimmunity":
            self.tempo_immunity()
        elif lower == "pad":
            self.skip_space()
            self.word()
            self.note(report.OTHER, "#pad ignored: the layout places the song")
        elif lower == "louder":
            self.note(
                report.VOLUME, "#louder ignored: this driver's velocities are louder"
            )
        elif lower.startswith("tuning["):
            # AddmusicK knows no #tuning, and reads what follows the # as music.
            self.back(len(word))
            self.parse_tuning()
        else:
            return False
        return True

    def before_channels(self, what: str) -> None:
        if self.saw_channel:
            raise self.fail(f"{what} must come before the channels")

    def parse_option(self) -> None:
        self.skip_space()
        option = self.word()
        lower = option.lower()
        if lower == "noloop":
            self.no_loop = True
        elif lower == "nspcvtable":
            pass
        elif lower == "smwvtable":
            self.note(
                report.VOLUME,
                "#option smwvtable: SMW's velocity table is not written; the song "
                "plays louder",
            )
        elif lower == "tempoimmunity":
            self.tempo_immunity()
        elif lower == "amk109hotpatch" and self.version >= 4:
            self.hot_patch()
        elif lower == "dividetempo":
            self.before_channels("#option dividetempo")
            ratio = self.read_int("dividetempo ratio")
            if not 1 <= ratio <= 256:
                raise self.fail(f"dividetempo ratio {ratio} out of range 1-256")
            self.tempo_ratio = ratio
        else:
            raise self.fail(f"unknown #option {option}")

    def tempo_immunity(self) -> None:
        self.note(report.TIMING, "#option tempoimmunity ignored: no tempo hike here")

    def hot_patch(self) -> None:
        self.warn_once(
            "hot-patch",
            "hot patches ($FA $7F, $FA $FE, #option amk109hotpatch) ignored: they "
            "change AddmusicK's own driver",
        )

    # --- Instruments ----------------------------------------------------------

    def instrument_entry(self, c: str) -> bool:
        if c == "@":
            self.next()
            number = self.read_int("stock instrument")
            if number in smw.NO_SAMPLE or not 0 <= number <= smw.LAST:
                raise self.fail(
                    f"@{number}: only @0-@18 and @21-@29 seed an instrument"
                )
            # A percussion seed lends its sample; written notes play as written.
            entry = self.smw_entry(smw.row(number)[0], f"@{number}")
            custom = FIRST_CUSTOM + len(self.custom_rows)
            self.read_row_tail(LOCAL, entry, f"@{custom} from SMW @{number}")
            return True
        if c.lower() == "n":
            self.next()
            clock = self.read_noise_clock()
            self.read_row_tail(NOISE, clock, f"noise n{clock:02X}")
            return True
        if c == "$":
            raise self.fail(
                'an AddmusicK #instruments row starts with a "sample.brr", @N or nXX'
            )
        return False

    def smw_entry(self, sample: int, what: str) -> int:
        """The local entry of SMW sample ``sample``, from the package's file."""
        name = smw.SAMPLE_FILES[sample]
        index = self.add_sample(name, f"SMW {what} plays the SMW sample of this name")
        self.warn_once(
            f"smw-{sample}",
            f"SMW {what} plays the SMW sample {self.samples[index].name}",
            report.INSTRUMENT,
        )
        return self.local_entry(index)

    def read_noise_clock(self) -> int:
        digits = self.hex_digits()
        if not digits or int(digits, 16) > 0x1F:
            raise self.fail(f"noise clock n{digits} is not a hex number 0-1F")
        return int(digits, 16)

    def instrument_command(self, number: int, doubled: bool) -> None:
        # @19-@29 write no command: a percussion instrument is selected by
        # its drum hit, and @19 and @20 select nothing. @@ always writes one.
        if doubled or not smw.LAST_MELODIC < number < FIRST_CUSTOM:
            self.select_instrument(number)
        elif not _is_drum(number):
            self.warn_once(
                f"stock-{number}",
                f"@{number} selects no instrument in AddmusicK: ignored",
                report.INSTRUMENT,
            )
        self.channel().instrument = number

    def select_instrument(self, number: int) -> None:
        """Select ``number``'s row, as ``$DA`` does: the notes stay written
        for the last ``@``'s instrument."""
        if smw.LAST_ROW < number < FIRST_CUSTOM:
            self.warn_once(
                f"row-{number}",
                f"$DA {_hex(number)} (@@{number}) is past the driver's instrument "
                "table in AddmusicK: ignored",
                report.INSTRUMENT,
            )
            return
        if number < FIRST_CUSTOM:
            self.select_row(self.stock_row(number))
            return
        custom = number - FIRST_CUSTOM
        if custom >= len(self.custom_rows):
            raise self.fail(
                f"@{number}: only {len(self.custom_rows)} custom instruments are "
                f"defined (they start at @{FIRST_CUSTOM})"
            )
        self.select_row(self.custom_rows[custom])

    def stock_row(self, number: int) -> int:
        """The song's row for stock ``@number``."""
        sample, adsr1, adsr2, gain, whole, part = smw.row(number)
        entry = self.smw_entry(sample, f"@{number}")
        return self.shared_row(
            Instrument(
                LOCAL, entry, adsr1, adsr2, gain, whole << 8 | part, f"SMW @{number}"
            )
        )

    def default_transpose(self, ch: Channel) -> int:
        return -self.transposes.get(ch.instrument, 0)

    def note_head(self, note: int) -> Note:
        """A percussion instrument's first note is a drum hit: the drum's row
        selected and its own note played. The notes after it are plain notes
        on that row, except on :data:`DRUM_VOICES`."""
        ch = self.channel()
        drum = ch.instrument
        if not _is_drum(drum):
            return Note(note)
        row = self.stock_row(drum)
        if ch.row != row or not ch.row_known or ch.envelope is not None:
            self.select_row(row)
        if ch.voice not in DRUM_VOICES:
            ch.instrument = HIT
        return Note(smw.PERCUSSION[drum - smw.FIRST_PERCUSSION][6])

    # A loop body starts with the instrument of the channel it is in, and
    # leaves the channel's as it was, though the driver holds the body's.
    def begin_loop(self) -> None:
        super().begin_loop()
        self.loop_instrument = self.channel().instrument

    def end_loop(self) -> None:
        super().end_loop()
        self.channel().instrument = self.loop_instrument

    def adopt_sub_sticky(self, sub: int) -> None:
        # A call leaves the channel's own q: the next note writes it again.
        ch = self.channel()
        q = ch.q
        super().adopt_sub_sticky(sub)
        ch.q = q

    # --- Samples --------------------------------------------------------------

    def sample_group(self, name: str) -> None:
        if name in smw.GROUPS:
            self.listed_samples.extend(smw.SAMPLE_FILES)
        else:
            self.unknown_group = name

    def sample_file(self, name: str) -> None:
        if name.endswith(brr.BANK_SUFFIX):
            # Every slot takes a number, an empty one too.
            self.listed_samples.extend(
                BankSlot(name, slot) for slot in range(brr.BANK_SLOTS)
            )
        else:
            super().sample_file(name)

    # --- ( forms --------------------------------------------------------------

    def paren(self) -> bool:
        c = self.peek()
        if c == "!":
            self.next()
            self.parse_remote()
        elif c == "@":
            self.next()
            self.parse_stock_sample_load()
        elif c == '"':
            name = self.read_quoted("sample load")
            multiplier = self.read_sample_load_tail()
            entry = self.local_entry(self.add_sample(name))
            self.load_sample_row(entry, multiplier, f'sample load "{name}"')
            self.sample_load_note()
        else:
            return False
        return True

    def read_sample_load_tail(self) -> int:
        self.skip_space()
        if self.peek() == ",":
            self.next()
        multiplier = self.read_hex_byte("sample-load pitch multiplier")
        self.expect(")", "after a sample load")
        return multiplier

    def sample_load_note(self) -> None:
        self.warn_once(
            "sample-load",
            'sample loads ("sample", $XX) become instrument rows of their own',
            report.INSTRUMENT,
        )

    def parse_stock_sample_load(self) -> None:
        number = self.read_int("sample-load instrument")
        if number in smw.NO_SAMPLE or not 0 <= number <= smw.LAST:
            raise self.fail(f"(@{number}, ...): not a stock instrument")
        multiplier = self.read_sample_load_tail()
        entry = self.smw_entry(smw.row(number)[0], f"@{number}")
        self.load_sample_row(entry, multiplier, f"(@{number}, {_hex(multiplier)})")
        self.sample_load_note()

    def parse_remote(self) -> None:
        self.skip_space()
        if self.peek() == "!" and self.version >= 3:
            self.next()
            self.parse_remote_off()
            return
        self.expand()
        name = ""
        while self.peek().isascii() and (self.peek().isalnum() or self.peek() == "_"):
            name += self.next()
        self.skip_space()
        if self.peek() == ")":
            self.next()
            self.skip_space()
            if self.peek() != "[":
                raise self.fail(f"remote code (!{name}) needs a body or arguments")
            self.next()
            start = self.pos
            while not self.at_end() and self.peek() != "]":
                self.next()
            if self.at_end():
                raise self.fail(f"remote code (!{name}) is never closed with ']'")
            self.remote_bodies[name] = self.excerpt(start, self.pos)
            self.next()
            return
        if self.peek() != ",":
            raise self.fail(f"expected ',' or ')' in the remote call (!{name}")
        self.next()
        kind = self.read_int("remote event type", signed=True)
        self.skip_space()
        if self.peek() == ",":
            # The timing of a timed event, read to step over it.
            self.next()
            self.skip_space()
            if self.peek() == "=":
                self.next()
                self.read_int("remote timing ticks")
            elif self.peek() == "$":
                self.read_hex_byte("remote timing")
            else:
                self.read_int("remote timing")
        self.expect(")", f"to close the remote call (!{name}")
        self.channel()
        if kind == 0:
            self.gap("remote_key_on", None)
        elif kind in (-1, 4):
            if name not in self.remote_bodies:
                raise self.fail(f"remote code (!{name}) is not defined")
            events = self.compile_fragment(
                self.remote_bodies[name], f"remote (!{name})"
            )
            if kind == -1:
                self.gap("remote_key_on", events)
            else:
                self.events.extend(events)
        else:
            self.gap("remote_timed", kind)

    def parse_remote_off(self) -> None:
        """``(!!n)``: ``0`` turns every remote code off, ``-1`` the key-on
        one, anything else the others."""
        kind = self.read_int("remote kind to turn off", signed=True)
        self.expect(")", "to close (!!")
        self.channel()
        if kind in (0, -1):
            self.gap("remote_key_on", None)
        if kind != -1:
            self.gap("remote_timed", None)

    # --- Letters and notes ----------------------------------------------------

    def char(self, c: str) -> bool:
        if c == "?":
            self.next()
            # ?1 and ?2 set flags AddmusicK never reads.
            if self.try_int() in (None, 0):
                self.no_loop = True
        elif c == '"':
            self.next()
            self.parse_replacement()
        elif c in "tT" and self.src.startswith("uning[", self.pos + 1):
            self.parse_tuning()
        else:
            return False
        return True

    def parse_tuning(self) -> None:
        """``tuning[N]=a,b,...``: the semitones taken off the notes of
        instrument ``N``, then of those after it."""
        self.pos += len("tuning[")
        number = self.read_int("tuning instrument")
        self.expect("]", "after the tuning instrument")
        self.expect("=", "after tuning[N]")
        while True:
            if number > 0xFF:
                raise self.fail(f"tuning[{number}]: instruments end at 255")
            self.transposes[number] = self.read_int("tuning semitones", signed=True)
            number += 1
            self.skip_space()
            if self.peek() != ",":
                return
            self.next()

    def parse_replacement(self) -> None:
        """``"name=value"``, its first quote consumed; ``\\"`` is a quote."""
        text = ""
        while self.peek() != '"':
            if self.at_end():
                raise self.fail('a "name=value" is never closed with a quote')
            if self.src.startswith('\\"', self.pos):
                self.next()
            text += self.next()
        name, equals, value = text.partition("=")
        name = name.rstrip()
        if not equals or not name:
            raise self.fail(f'"{text}" is no "name=value" replacement')
        self.next()
        self.names = self.names.define(name, value.lstrip())

    def modified(self, ticks: int, triplet: bool) -> int:
        ticks = self.dotted(ticks)
        return round_half_up(ticks * 2 / 3) if triplet else ticks

    def counted(self, ticks: int) -> int:
        if self.version < 4:
            return super().counted(ticks)
        return self.modified(ticks, self.channel().triplet)

    def read_default_length(self) -> int:
        if self.version < 4:
            return super().read_default_length()
        self.expand()
        self.skip_space()
        if self.peek() == "=":
            self.next()
            ticks = self.read_int("default length ticks")
        else:
            ticks = super().read_default_length()
        return self.dotted(ticks)

    def read_fade(self, what: str) -> tuple[int | None, int]:
        value = self.read_int(what)
        if self.version < 3:
            return None, value
        self.skip_space()
        if self.peek() != ",":
            return None, value
        self.next()
        if value > 0xFF:
            raise self.fail(f"{what} fade over {value} ticks, past 255")
        return self.div_t(value, "fade"), self.read_int(what)

    def letter(self, letter: str, ch: Channel) -> None:
        if letter == "n":
            self.gap("noise", self.read_noise_clock())
        elif letter in "ijkmsuxz":
            raise self.fail(f"'{letter}' is not an AddmusicK command")
        else:
            super().letter(letter, ch)

    def after_note(self, head: Event, ticks: int) -> bool:
        """``c4&d4``: the first note, then a slide to the second over its
        length, as ``$F9`` and a tie."""
        self.skip_to_command()
        if self.peek() != "&" or not isinstance(head, Note):
            return False
        self.next()
        self.skip_to_command()
        letter = self.next().lower()
        if letter not in NOTE_SEMITONES:
            raise self.fail("expected a note after '&'")
        target = self.read_note_byte(letter)
        ticks2 = self.read_duration()
        self.emit_timed(head, ticks, continued=True)
        self.command(audio.PITCH_SLIDE, 0, min(0x7F, ticks2), target)
        self.emit_timed(Tie(), ticks2)
        self.warn_once(
            "portamento",
            "'&' portamento written as the note and a $F9 slide over the second "
            "note's length: check it by ear",
            report.TIMING,
        )
        return True

    def read_note_or_hex(self, what: str) -> int:
        """``$DD``'s target: a hex byte, or a note, which may follow ``o``,
        ``<`` and ``>`` that change the channel's octave."""
        self.skip_to_command()
        value = self.try_hex_byte()
        if value is not None:
            return value
        ch = self.channel()
        while True:
            self.skip_to_command()
            c = self.peek()
            if c == "o":
                self.next()
                self.set_octave(self.read_int("octave"), self.octaves)
            elif c in ("<", ">"):
                self.next()
                octave = ch.octave + (1 if c == ">" else -1)
                self.set_octave(octave, self.shifted_octaves)
            else:
                break
        letter = self.next().lower()
        if letter not in NOTE_SEMITONES:
            raise self.fail(f"expected a note or a hex byte for {what}")
        return self.read_note_byte(letter)

    # --- Hex commands ---------------------------------------------------------

    def operand(self, what: str) -> int:
        """A hex command's next byte, which a name may stand for."""
        self.skip_to_command()
        return self.read_hex_byte(what)

    def hex(self, op: int) -> None:
        arg = self.operand

        def fade(what: str) -> int:
            return self.div_t(arg(what), "fade")

        def delay() -> int:
            return self.div_t(arg("delay"), "delay")

        if op == 0xDA:
            self.select_instrument(arg("instrument"))
        elif op == 0xDB:
            self.command(audio.PAN, arg("pan"))
        elif op == 0xDC:
            self.command(audio.PAN_FADE, fade("fade ticks"), arg("pan"))
        elif op == 0xDD:
            wait, length = delay(), fade("bend length")
            self.command(
                audio.PITCH_SLIDE, wait, length, self.read_note_or_hex("bend target")
            )
        elif op == 0xDE:
            self.command(audio.VIBRATO, delay(), self.mult_t(arg("rate")), arg("depth"))
        elif op == 0xDF:
            self.command(audio.VIBRATO_OFF)
        elif op == 0xE0:
            self.command(audio.MASTER_VOLUME, arg("volume"))
        elif op == 0xE1:
            self.command(audio.MASTER_VOLUME_FADE, fade("fade ticks"), arg("volume"))
        elif op == 0xE2:
            self.command(audio.TEMPO, self.div_t(arg("tempo"), "tempo"))
        elif op == 0xE3:
            ticks = fade("fade ticks")
            self.command(audio.TEMPO_FADE, ticks, self.div_t(arg("tempo"), "tempo"))
        elif op == 0xE4:
            self.command(audio.TRANSPOSE, arg("semitones"))
        elif op == 0xE5:
            self.command(audio.TREMOLO, delay(), self.mult_t(arg("rate")), arg("depth"))
        elif op == 0xE6:
            # $00 starts a superloop, anything else ends it, one pass fewer
            # than it plays.
            repeats = arg("subloop operand")
            if repeats == 0:
                self.begin_superloop()
            else:
                self.end_superloop(repeats + 1)
        elif op in (0xE7, 0xE8):
            ticks = fade("fade ticks") if op == 0xE8 else None
            self.set_volume(arg("volume"), ticks)
        elif op == 0xE9:
            raise self.fail("raw $E9 loops are the compiler's: write [ ] instead")
        elif op == 0xEA:
            self.command(audio.VIBRATO_FADE, fade("fade ticks"))
        elif op == 0xEB:
            # This driver's $F1 bends from the note to note + offset, as $EB.
            wait, length = delay(), fade("length")
            self.command(audio.PITCH_ENVELOPE_TO, wait, length, arg("semitones"))
        elif op == 0xEC:
            # $EC bends from note + offset to the note; $F2 from note - offset.
            wait, length = delay(), fade("length")
            self.command(
                audio.PITCH_ENVELOPE_FROM, wait, length, -arg("semitones") & 0xFF
            )
        elif op == 0xED:
            first = arg("ADSR or $80")
            if first >= 0x80:
                self.gap("gain", arg("GAIN"))
            else:
                self.gap("adsr", first, arg("sustain and release"))
        elif op == 0xEE:
            self.command(audio.FINE_TUNE, arg("tuning"))
        elif op == 0xEF:
            self.command(audio.ECHO_ON, arg("echo voices"), arg("left"), arg("right"))
        elif op == 0xF0:
            self.command(audio.ECHO_OFF)
        elif op == 0xF1:
            echo = self.clamp_echo_delay(arg("echo delay"))
            feedback = arg("feedback")
            self.command(audio.ECHO_PARAMS, echo, feedback, self.fir_set(arg("FIR")))
        elif op == 0xF2:
            self.command(
                audio.ECHO_VOLUME_FADE, fade("fade ticks"), arg("left"), arg("right")
            )
        elif op == 0xF3:
            self.listed_sample_load(arg("sample number"), arg("pitch multiplier"))
        elif op == 0xF4:
            self.hex_f4(arg("$F4 subcommand"))
        elif op == 0xF5:
            self.gap("fir", tuple(arg(f"FIR coefficient {n}") for n in range(8)))
        elif op == 0xF6:
            self.gap("dsp_write", arg("DSP register"), arg("value"))
        elif op == 0xF7:
            for what in ("address low", "address high", "value"):
                arg(what)
            self.warn_once("aram-write", "$F7 audio RAM writes dropped", report.ECHO)
        elif op == 0xF8:
            self.gap("noise", arg("noise clock"))
        elif op == 0xF9:
            arg("first byte")
            arg("second byte")
            self.warn_once("data-send", "$F9 data sends to SMW dropped")
        elif op == 0xFA:
            self.hex_fa(arg("$FA subcommand"))
        elif op == 0xFB:
            self.hex_fb(arg("$FB count"))
        elif op == 0xFC:
            self.hex_fc()
        elif op == 0xFD:
            self.command(audio.TREMOLO_OFF)
        elif op == 0xFE:
            self.command(audio.PITCH_ENVELOPE_OFF)
        else:
            raise self.fail(f"hex {_hex(op)} is not an AddmusicK command")

    def fir_set(self, index: int) -> int:
        if index > 3:
            self.note(
                report.ECHO, f"FIR set {index} clamped to 3: this driver has four"
            )
            return 3
        return index

    def listed_sample_load(self, number: int, multiplier: int) -> None:
        """``$F3``: the sample ``number`` of the ``#samples`` list, which
        without a ``#samples`` is the ``#default`` group."""
        if self.unknown_group is not None:
            raise self.fail(
                f"$F3 with the #samples group #{self.unknown_group}: its samples are "
                'not known here, and $F3 counts them; write ("file.brr", $XX) instead'
            )
        listed = self.listed_samples or list(smw.SAMPLE_FILES)
        if number >= len(listed):
            raise self.fail(f"$F3 sample {_hex(number)} is past the #samples list")
        sample = listed[number]
        if isinstance(sample, int):
            entry = self.smw_entry(sample, f"$F3 {_hex(number)}")
            what = f"$F3 load {_hex(number)}"
        elif isinstance(sample, BankSlot):
            entry = self.local_entry(self.add_bank_sample(sample))
            what = f'$F3 load "{sample}"'
        else:
            entry = self.local_entry(self.add_sample(sample))
            what = f'$F3 load "{sample}"'
        self.load_sample_row(entry, multiplier, what)

    def load_sample_row(self, entry: int, multiplier: int, what: str) -> None:
        """Select a copy of the channel's row playing the song's directory
        ``entry`` at pitch multiplier ``multiplier``."""
        self.synthetic_row(
            lambda row: Instrument(
                LOCAL, entry, row.adsr1, row.adsr2, row.gain, multiplier << 8
            ),
            what,
        )

    def hex_f4(self, sub: int) -> None:
        if sub in (0x00, 0x06):
            self.warn_once("yoshi-drums", "$F4 Yoshi drums are SMW's: dropped")
        elif sub == 0x01:
            self.gap("legato")
        elif sub == 0x02:
            self.gap("light_staccato")
        elif sub == 0x03:
            self.gap("echo_toggle")
        elif sub == 0x05:
            self.warn_once("snes-sync", "$F4 $05 SNES sync is SMW's: dropped")
        elif sub == 0x07:
            self.warn_once(
                "tempo-hike",
                "$F4 $07 tempo hike immunity ignored: no tempo hike here",
                report.TIMING,
            )
        elif sub == 0x08:
            pass
        elif sub == 0x09:
            ch = self.channel()
            if ch.row >= 0:
                self.command(audio.SET_INSTRUMENT, ch.row)
                ch.envelope = None
        else:
            raise self.fail(f"$F4 {_hex(sub)} is no AddmusicK subcommand")

    def hex_fa(self, sub: int) -> None:
        arg = self.operand
        if sub == 0x00:
            self.gap("pitch_modulation", arg("pitch modulation voices"))
        elif sub in (0x01, 0x05):
            self.gap("gain", arg("GAIN"))
        elif sub == 0x02:
            self.command(audio.VOICE_TRANSPOSE, arg("semitones"))
        elif sub == 0x03:
            self.gap("amplify", arg("amplify"))
        elif sub == 0x04:
            self.gap("echo_reserve", arg("echo delay"))
        elif sub == 0x06:
            arg("velocity table")
            self.warn_once(
                "velocity-table",
                "$FA $06 velocity table switch ignored: this driver plays its own",
                report.VOLUME,
            )
        elif sub == 0x7F:
            arg("hot patch")
            self.hot_patch()
        elif sub == 0xFE:
            # A byte with its high bit set has another after it.
            while arg("hot patch bits") >= 0x80:
                pass
            self.hot_patch()
        else:
            raise self.fail(f"$FA {_hex(sub)} is no AddmusicK subcommand")

    def hex_fb(self, count: int) -> None:
        if count == 0x00:
            self.gap("arpeggio", None)
            return
        step = self.div_t(self.operand("$FB note length"), "duration")
        if count == 0x80:
            spec = Arpeggio(step, (0, self.operand("trill offset")), once=False)
        elif count == 0x81:
            spec = Arpeggio(step, (self.operand("glissando step"),), once=True)
        else:
            offsets = tuple(
                self.operand(f"arpeggio note {n}") for n in range(1, count + 1)
            )
            spec = Arpeggio(step, offsets, once=False)
        self.gap("arpeggio", spec)

    def hex_fc(self) -> None:
        if self.version < 2:
            self.operand("gain delay")
            self.operand("gain value")
            self.warn_once(
                "anticipation-gain",
                "$FC anticipation gain (before #amk 2) has no hook here: dropped",
            )
            return
        for what in ("address low", "address high", "event type", "delay"):
            self.operand(what)
        self.warn_once(
            "raw-fc", "raw $FC remote commands dropped: write (!n)[...] instead"
        )
