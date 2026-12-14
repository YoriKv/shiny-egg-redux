"""AddMusicY's dialect, written for this driver: its letter commands,
``#patterns``/``#tracks`` for the song's shape, ``#local_samples``,
``#instruments`` with ``#default``/``#fg_set`` and raw rows, ``?`` variables
and ``%`` value macros (expanded before, :mod:`~yi_tools.mml.text`). Raw
``$`` commands are this driver's own and pass through as written.
"""

from __future__ import annotations

from yi_tools import audio
from yi_tools.mml import report
from yi_tools.mml.core import Channel, Compiler
from yi_tools.mml.scanner import DIGITS, MmlError, to_byte
from yi_tools.sequence import LOCAL, NOISE, STOCK, Command, Instrument

#: ``~x``: the command that turns an effect off.
OFF = {
    "p": audio.VIBRATO_OFF,
    "u": audio.TREMOLO_OFF,
    "m": audio.PITCH_ENVELOPE_OFF,
    "n": audio.PITCH_ENVELOPE_OFF,
    "x": audio.ECHO_OFF,
    "z": audio.ECHO_OFF,
}
#: ``sN,x``: the fade a duration starts.
FADES = {
    "t": audio.TEMPO_FADE,
    "v": audio.VOLUME_FADE,
    "w": audio.MASTER_VOLUME_FADE,
    "y": audio.PAN_FADE,
}


class AmyCompiler(Compiler):
    dialect = "amy"
    default_length = 16

    def loop_sticky_reset(self, ch: Channel) -> None:
        # AddMusicY's '[' forgets the length only.
        ch.prev_ticks = -1

    # --- Directives -----------------------------------------------------------

    def directive(self, word: str) -> bool:
        lower = word.lower()
        if lower == "local_samples":
            self.open_brace("#local_samples")
            while not self.closed():
                if self.peek() != '"':
                    raise self.fail(f"unexpected '{self.peek()}' inside #local_samples")
                # Each listing is an entry of its own, a repeated name too.
                self.add_entry(
                    self.add_sample(self.read_quoted("#local_samples entry"))
                )
        elif lower == "patterns":
            self.parse_patterns()
        elif lower == "tracks":
            self.parse_tracks()
        else:
            return False
        return True

    def parse_patterns(self) -> None:
        if self.saw_channel:
            raise self.fail("#patterns must come before any channel")
        self.order_line = self.line
        self.open_brace("#patterns")
        order: list[int] = []
        loop = None
        while not self.closed():
            c = self.peek()
            if c == "/":
                self.next()
                if loop is not None:
                    raise self.fail("more than one '/' in #patterns")
                loop = len(order)
            elif c in DIGITS:
                order.append(self.read_int("pattern number"))
            else:
                raise self.fail(f"unexpected '{c}' inside #patterns")
        if not order:
            raise self.fail("#patterns is empty")
        self.order, self.order_loop = order, loop
        if self.patterns is None:
            self.patterns = []

    def parse_tracks(self) -> None:
        if self.saw_channel:
            raise self.fail("#tracks must come before any channel")
        self.open_brace("#tracks")
        rows: list[list[int]] = []
        row: list[int] = []
        while True:
            self.skip_blanks()
            c = self.peek()
            if c in ("\n", "\r", "}"):
                self.next()
                if row:
                    if len(row) != 8:
                        raise self.fail(f"a #tracks row has {len(row)} entries, not 8")
                    rows.append(row)
                    row = []
                if c == "}":
                    break
            elif c in DIGITS or c == "-":
                row.append(self.read_int("track number", signed=True))
            elif self.at_end():
                raise self.fail("#tracks is never closed with '}'")
            else:
                raise self.fail(f"unexpected '{c}' inside #tracks")
        if not rows:
            raise self.fail("#tracks is empty")
        self.patterns = rows

    # --- Instruments ----------------------------------------------------------

    def instrument_entry(self, c: str) -> bool:
        if c == "#":
            self.next()
            name = self.word().lower()
            if name == "default":
                self.copy_rows(self.target.default_rows, 24, "#default")
            elif name == "fg_set":
                self.copy_rows(self.target.add_on_rows, 4, "#fg_set")
                self.note(
                    report.INSTRUMENT,
                    "#fg_set rows name the add-on samples ($18-$1B): only right where "
                    "the level's set uploads that pack",
                )
            else:
                raise self.fail(f"unknown instrument set #{name}")
            return True
        if c == "$":
            first = self.read_hex_byte("instrument row byte 1")
            source, value = self.source_of(first)
            self.read_row_tail(source, value, f"raw row {len(self.instruments)}")
            return True
        if c == "@":
            raise self.fail("@N #instruments rows are AddmusicK syntax")
        return False

    def source_of(self, first: int) -> tuple[str, int]:
        """What a row's first byte names in AddMusicY's numbering, where the
        song's own samples start at the target's first local entry."""
        if first & audio.NOISE:
            return NOISE, first & 0x7F
        if first >= self.target.local_base:
            return LOCAL, first - self.target.local_base
        return STOCK, first

    def copy_rows(self, rows: bytes | None, count: int, what: str) -> None:
        size = audio.INSTRUMENT_SIZE
        if rows is None or len(rows) != count * size:
            raise self.fail(
                f"{what} needs the stock instrument rows, which "
                f"{self.target.name} lacks"
            )
        for at in range(count):
            record = rows[at * size : at * size + size]
            # The rows name the stock layout's entries, the add-on's too.
            source, value = (
                (NOISE, record[0] & 0x7F)
                if record[0] & audio.NOISE
                else (STOCK, record[0])
            )
            self.add_instrument(
                Instrument.of_record(record, source, value, f"{what} row {at}")
            )

    def set_instrument(self, number: int) -> None:
        # @N indexes the table directly.
        if number >= len(self.instruments):
            self.warn_once(
                f"row-{number}",
                f"@{number} is past the {len(self.instruments)}-row instrument table: "
                "written as it is, it plays whatever audio RAM holds there",
                report.INSTRUMENT,
            )
        self.command(audio.SET_INSTRUMENT, to_byte(self, number, "instrument"))
        ch = self.channel()
        ch.row, ch.fixed_note = number, None

    def no_instrument_number(self) -> MmlError:
        return self.fail(
            "@kitname drum kits are not supported: write the instruments out"
        )

    # --- Letters --------------------------------------------------------------

    def char(self, c: str) -> bool:
        if c == "&":
            self.next()
            delay = self.read_int("slide delay")
            length = self.read_comma_int("slide length")
            note = self.read_comma_int("slide note")
            if not 0 <= note <= 71:
                self.note(report.OTHER, f"&{delay},{length},{note}: note outside 0-71")
            self.command(
                audio.PITCH_SLIDE,
                to_byte(self, delay, "slide delay"),
                to_byte(self, length, "slide length"),
                audio.NOTES.start + (note & 0x7F),
            )
        elif c == "~":
            self.next()
            which = self.next().lower()
            if which not in OFF:
                raise self.fail(f"'~{which}' is not a command that turns an effect off")
            self.channel()
            self.command(OFF[which])
        elif c == "?":
            raise self.fail("'?' with no variable name after it")
        else:
            return False
        return True

    def unexpected(self, c: str) -> None:
        # AddMusicY skips a character it does not know, and files carry some.
        self.warn_once(f"junk-{c}", f"stray '{c}' ignored, as AddMusicY skips it")
        self.next()

    def letter(self, letter: str, ch: Channel) -> None:
        if letter in "mn":
            delay = self.read_int("pitch envelope delay")
            length = self.read_comma_int("pitch envelope length")
            semitones = self.read_comma_int("pitch envelope semitones", signed=True)
            op = audio.PITCH_ENVELOPE_TO if letter == "m" else audio.PITCH_ENVELOPE_FROM
            self.command(
                op,
                to_byte(self, delay, "delay"),
                to_byte(self, length, "length"),
                to_byte(self, semitones, "semitones"),
            )
        elif letter == "i":
            self.command(
                audio.FINE_TUNE, to_byte(self, self.read_int("fine tune"), "fine tune")
            )
        elif letter in "jk":
            value = self.read_int("key", signed=True)
            op = audio.TRANSPOSE if letter == "j" else audio.VOICE_TRANSPOSE
            self.command(op, to_byte(self, value, "key"))
        elif letter == "u":
            delay, rate, depth = self.read_lfo("tremolo")
            self.command(
                audio.TREMOLO,
                to_byte(self, delay, "delay"),
                to_byte(self, rate, "rate"),
                to_byte(self, depth, "depth"),
            )
        elif letter == "s":
            self.parse_fade()
        elif letter == "x":
            self.skip_space()
            bits = ""
            while self.peek() in ("0", "1"):
                bits += self.next()
            if not 1 <= len(bits) <= 8:
                raise self.fail("x needs 1 to 8 binary voice bits")
            left = self.read_comma_int("echo volume left", signed=True)
            right = self.read_comma_int("echo volume right", signed=True)
            self.command(
                audio.ECHO_ON,
                int(bits, 2),
                to_byte(self, left, "echo left"),
                to_byte(self, right, "echo right"),
            )
        elif letter == "z":
            delay = self.clamp_echo_delay(self.read_int("echo delay"))
            feedback = self.read_comma_int("echo feedback", signed=True)
            fir = self.read_comma_int("FIR set")
            if fir > 3:
                self.note(
                    report.ECHO, f"FIR set {fir} clamped to 3: this driver has four"
                )
                fir = 3
            self.command(
                audio.ECHO_PARAMS, delay, to_byte(self, feedback, "feedback"), fir
            )
        else:
            raise self.fail(f"unknown command '{letter}'")

    def parse_fade(self) -> None:
        ticks = to_byte(self, self.read_int("fade length"), "fade length")
        self.skip_space()
        if self.peek() != ",":
            raise self.fail("s needs ',' and what it fades")
        self.next()
        self.skip_space()
        which = self.next().lower()
        if which == "p":
            self.command(audio.VIBRATO_FADE, ticks)
        elif which in FADES:
            target = self.read_int("fade target")
            self.command(FADES[which], ticks, to_byte(self, target, "fade target"))
        elif which == "x":
            left = self.read_int("echo left", signed=True)
            right = self.read_comma_int("echo right", signed=True)
            self.command(
                audio.ECHO_VOLUME_FADE,
                ticks,
                to_byte(self, left, "echo left"),
                to_byte(self, right, "echo right"),
            )
        else:
            raise self.fail(f"s does not fade '{which}'")

    # --- Hex commands ---------------------------------------------------------

    def hex(self, op: int) -> None:
        if op not in audio.HANDLERS:
            raise self.fail(
                f"raw ${op:02X} is no voice command ($E0-$FA): write notes and "
                "lengths as MML"
            )
        if op == audio.CALL_SUBROUTINE:
            raise self.fail("raw $EF calls are the compiler's: write [ ] loops")
        count = audio.HANDLERS[op][1]
        args = [
            self.read_hex_byte(f"${op:02X} operand {n}") for n in range(1, count + 1)
        ]
        if op == audio.ECHO_PARAMS:
            args[0] = self.clamp_echo_delay(args[0])
        if op == audio.SET_INSTRUMENT and args[0] < len(self.instruments):
            self.channel().row = args[0]
        self.push(Command(op, tuple(args)))
