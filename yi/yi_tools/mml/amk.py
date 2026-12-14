"""AddmusicK's dialect: a package's ``.txt`` with ``#amk N``, whose raw
``$`` commands are AddmusicK's (SMW's driver's) and are translated to this
driver's, SMW's stock instruments ``@0``-``@29`` played from the SMW sample
files the package supplies, remote codes, ``#option`` and the rest of its
directives. What the driver has no command for goes through
:meth:`~yi_tools.mml.core.Compiler.gap`.
"""

from __future__ import annotations

from yi_tools import audio
from yi_tools.mml import report, smw
from yi_tools.mml.core import NOTE_SEMITONES, Arpeggio, Channel, Compiler, Reader
from yi_tools.mml.scanner import DIGITS, to_byte
from yi_tools.mml.target import Target
from yi_tools.mml.text import round_half_up
from yi_tools.sequence import LOCAL, NOISE, Event, Instrument, Note, Tie

#: ``@30`` is the first custom instrument, row 0 of the song's table.
FIRST_CUSTOM = 30
#: The newest ``#amk`` version whose syntax this reads.
NEWEST = 4


def _hex(value: int) -> str:
    return f"${value:02X}"


class AmkCompiler(Compiler):
    dialect = "amk"

    def __init__(self, file: str, read: Reader, target: Target) -> None:
        super().__init__(file, read, target)
        self.version = 2
        self.remote_bodies: dict[str, str] = {}
        #: AddmusicK keeps a channel's octave, length and q across its #N.
        self.saved: dict[int, Channel] = {}

    def channel_state_for(self, track: int) -> Channel:
        saved = self.saved.get(track)
        if saved is not None:
            saved.transpose = 0
            saved.prev_ticks = saved.prev_q = -1
            return saved
        self.saved[track] = Channel(track, self.default_length)
        return self.saved[track]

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
        elif lower == "pad":
            self.skip_space()
            self.word()
            self.note(report.OTHER, "#pad ignored: the layout places the song")
        elif lower == "louder":
            self.note(
                report.VOLUME, "#louder ignored: this driver's velocities are louder"
            )
        elif lower.startswith("tuning"):
            while not self.at_end() and self.peek() != "\n":
                self.next()
            self.warn_once(
                "tuning",
                "tuning[N]= overrides are not supported: the stock instruments "
                "play at their own transpose",
                report.INSTRUMENT,
            )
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
            self.note(
                report.TIMING, "#option tempoimmunity ignored: no tempo hike here"
            )
        elif lower == "dividetempo":
            self.before_channels("#option dividetempo")
            ratio = self.read_int("dividetempo ratio")
            if not 1 <= ratio <= 256:
                raise self.fail(f"dividetempo ratio {ratio} out of range 1-256")
            self.tempo_ratio = ratio
        else:
            raise self.fail(f"unknown #option {option}")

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
            digits = self.hex_digits()
            if not digits or int(digits, 16) > 0x1F:
                raise self.fail(f"noise clock n{digits} is not a hex number 0-1F")
            self.read_row_tail(NOISE, int(digits, 16), f"noise n{digits}")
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

    def set_instrument(self, number: int) -> None:
        if number < FIRST_CUSTOM:
            self.set_stock_instrument(number)
            return
        custom = number - FIRST_CUSTOM
        if custom >= len(self.custom_rows):
            raise self.fail(
                f"@{number}: only {len(self.custom_rows)} custom instruments are "
                f"defined (they start at @{FIRST_CUSTOM})"
            )
        self.select_row(self.custom_rows[custom])

    def set_stock_instrument(self, number: int) -> None:
        if number in smw.NO_SAMPLE:
            self.warn_once(
                f"stock-{number}",
                f"@{number} names no sample in AddmusicK: ignored",
                report.INSTRUMENT,
            )
            return
        if number > smw.LAST:
            raise self.fail(f"@{number} is no stock instrument")
        row = smw.row(number)
        what = f"@{number}"
        entry = self.smw_entry(row[0], what)
        if number >= smw.FIRST_PERCUSSION:
            tuning = row[4] << 8 | row[5]
            fixed = smw.PERCUSSION[number - smw.FIRST_PERCUSSION][6]
        else:
            semitones = -smw.TRANSPOSE[number]
            tuning = self.multiplier(
                (row[4] + row[5] / 256) * 2 ** (semitones / 12), what
            )
            fixed = None
        stock = Instrument(LOCAL, entry, row[1], row[2], row[3], tuning, f"SMW {what}")
        self.select_row(self.shared_row(stock), fixed)

    def multiplier(self, value: float, what: str) -> int:
        """A pitch multiplier as the row's two bytes, whole then 1/256ths."""
        if value >= 256:
            self.note(
                report.INSTRUMENT,
                f"{what}: tuning {value:.2f} clamped to the multiplier's ceiling",
            )
            return 0xFFFF
        return min(0xFFFF, max(1, round_half_up(value * 256)))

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
            self.load_sample_row(name, multiplier, f'sample load "{name}"')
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
        ch = self.channel()
        if ch.row < 0:
            self.warn_once(
                "sample-load-first",
                "a sample load before any instrument: dropped",
                report.INSTRUMENT,
            )
            return
        row = smw.row(number)
        entry = self.smw_entry(row[0], f"@{number}")
        base = self.instruments[ch.row]
        load = Instrument(
            LOCAL,
            entry,
            base.adsr1,
            base.adsr2,
            base.gain,
            multiplier << 8,
            f"(@{number}, {_hex(multiplier)})",
        )
        self.select_row(self.shared_row(load))
        self.sample_load_note()

    def parse_remote(self) -> None:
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
            body = ""
            while not self.at_end() and self.peek() != "]":
                body += self.next()
            if self.at_end():
                raise self.fail(f"remote code (!{name}) is never closed with ']'")
            self.next()
            self.remote_bodies[name] = body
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

    # --- Letters and notes ----------------------------------------------------

    def char(self, c: str) -> bool:
        if c != "?":
            return False
        self.next()
        self.skip_space()
        if self.peek() in DIGITS:
            self.read_int("noloop argument")
        self.no_loop = True
        return True

    def letter(self, letter: str, ch: Channel) -> None:
        if letter == "n":
            digits = self.hex_digits()
            if not digits or int(digits, 16) > 0x1F:
                raise self.fail(f"noise clock n{digits} is not a hex number 0-1F")
            self.gap("noise", int(digits, 16))
        elif letter in "ijkmsuxz":
            raise self.fail(f"'{letter}' is not an AddmusicK command")
        else:
            super().letter(letter, ch)

    def after_note(self, head: Event, ticks: int) -> bool:
        """``c4&d4``: the first note, then a slide to the second over its
        length, as ``$F9`` and a tie."""
        self.skip_space()
        if self.peek() != "&" or not isinstance(head, Note):
            return False
        self.next()
        self.skip_space()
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
        value = self.try_hex_byte()
        if value is not None:
            return value
        ch = self.channel()
        while True:
            self.skip_space()
            c = self.peek()
            if c == "o":
                self.next()
                ch.octave = self.read_int("octave")
            elif c in ("<", ">"):
                self.next()
                ch.octave += 1 if c == ">" else -1
            else:
                break
            if not 1 <= ch.octave <= 6:
                raise self.fail(f"octave {ch.octave} out of range 1-6")
        letter = self.next().lower()
        if letter not in NOTE_SEMITONES:
            raise self.fail(f"expected a note or a hex byte for {what}")
        return self.read_note_byte(letter)

    # --- Hex commands ---------------------------------------------------------

    def hex(self, op: int) -> None:
        def arg(what: str) -> int:
            return self.read_hex_byte(what)

        def fade(what: str) -> int:
            return self.div_t(arg(what), "fade")

        def delay() -> int:
            return self.div_t(arg("delay"), "delay")

        if op == 0xDA:
            self.set_instrument(arg("instrument"))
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
            arg("subloop operand")
            self.warn_once("raw-e6", "raw $E6 subloops dropped: write [[ ]] instead")
        elif op in (0xE7, 0xE8):
            ticks = fade("fade ticks") if op == 0xE8 else None
            volume = arg("volume")
            ch = self.channel()
            ch.volume, ch.volume_set = volume, True
            folded = to_byte(self, self.fold_volume(volume), "volume")
            if ticks is None:
                self.command(audio.VOLUME, folded)
            else:
                self.command(audio.VOLUME_FADE, ticks, folded)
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
        if self.sample_group:
            raise self.fail(
                "$F3 with a #samples group: its numbers count SMW's group samples, "
                'which are not known here; write ("file.brr", $XX) instead'
            )
        if number >= len(self.listed_samples):
            raise self.fail(f"$F3 sample {_hex(number)} is past the #samples list")
        name = self.listed_samples[number]
        self.load_sample_row(name, multiplier, f'$F3 load "{name}"')

    def load_sample_row(self, name: str, multiplier: int, what: str) -> None:
        """Select a copy of the channel's row playing sample file ``name`` at
        pitch multiplier ``multiplier``."""
        entry = self.local_entry(self.add_sample(name))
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
        def arg(what: str) -> int:
            return self.read_hex_byte(what)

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
        else:
            raise self.fail(f"$FA {_hex(sub)} is no AddmusicK subcommand")

    def hex_fb(self, count: int) -> None:
        if count == 0x00:
            self.gap("arpeggio", None)
            return
        step = self.div_t(self.read_hex_byte("$FB note length"), "duration")
        if count == 0x80:
            spec = Arpeggio(step, (0, self.read_hex_byte("trill offset")), once=False)
        elif count == 0x81:
            spec = Arpeggio(step, (self.read_hex_byte("glissando step"),), once=True)
        else:
            offsets = tuple(
                self.read_hex_byte(f"arpeggio note {n}") for n in range(1, count + 1)
            )
            spec = Arpeggio(step, offsets, once=False)
        self.gap("arpeggio", spec)

    def hex_fc(self) -> None:
        if self.version < 2:
            self.read_hex_byte("gain delay")
            self.read_hex_byte("gain value")
            self.warn_once(
                "anticipation-gain",
                "$FC anticipation gain (before #amk 2) has no hook here: dropped",
            )
            return
        for what in ("address low", "address high", "event type", "delay"):
            self.read_hex_byte(what)
        self.warn_once(
            "raw-fc", "raw $FC remote commands dropped: write (!n)[...] instead"
        )
