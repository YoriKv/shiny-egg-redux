"""What an AddmusicK construct becomes when the stock driver has no command
for it: each a policy by name, which :class:`~yi_tools.mml.target.Target`
maps and the front end calls through
:meth:`~yi_tools.mml.core.Compiler.gap`. Each leaves a line in the report.

A policy is called with the compiler and the construct's operands as read.
A driver that gains the command gets a policy that writes it:
:data:`CUSTOM_GAPS`, the custom-audio driver's.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from yi_tools import audio
from yi_tools.mml import report
from yi_tools.sequence import NOISE

if TYPE_CHECKING:
    from yi_tools.mml.core import Arpeggio, Compiler
    from yi_tools.sequence import Event


def remote_key_on(c: Compiler, events: tuple[Event, ...] | None) -> None:
    """``(!n, -1)``: the remote code is written before every note after it;
    ``(!n, 0)`` (``None``) stops that."""
    c.channel().key_on = events
    if events is not None:
        c.warn_once(
            "remote-key-on",
            "key-on remote codes are written out before every note: their bytes "
            "grow with the notes",
        )


def remote_timed(c: Compiler, kind: int) -> None:
    """``(!n, kind)`` for a timed or key-off event: dropped."""
    c.warn_once(
        f"remote-timed-{kind}",
        f"remote event type {kind} (timed or key-off) has no hook in this "
        "driver: dropped",
    )


def adsr(c: Compiler, adsr1: int, adsr2: int) -> None:
    """``$ED``: a copy of the channel's row with this envelope, selected."""
    c.synthetic_row(
        lambda row: replace(row, adsr1=0x80 | adsr1, adsr2=adsr2),
        f"adsr ${adsr1:02X} ${adsr2:02X}",
    )
    _envelope_note(c)


def gain(c: Compiler, value: int) -> None:
    """``$ED $80``, ``$FA $01``, ``$FA $05``: a copy of the channel's row
    with ADSR off and this GAIN, selected."""
    c.synthetic_row(
        lambda row: replace(row, adsr1=row.adsr1 & 0x7F, gain=value),
        f"gain ${value:02X}",
    )
    _envelope_note(c)


def _envelope_note(c: Compiler) -> None:
    c.warn_once(
        "envelope",
        "ADSR and GAIN changes become instrument rows of their own, selected "
        "with $E0 (the sample restarts with the next note as it would anyway)",
        report.INSTRUMENT,
    )


def noise(c: Compiler, clock: int) -> None:
    """``n``, ``$F8``: a copy of the channel's row playing noise at
    ``clock``, selected."""
    c.synthetic_row(
        lambda row: replace(row, source=NOISE, value=clock & 0x1F),
        f"noise ${clock:02X}",
    )


def legato(c: Compiler) -> None:
    c.warn_once(
        "legato",
        "$F4 $01 legato has no command here: notes key on again (heard on "
        "slides and runs)",
        report.TIMING,
    )


def light_staccato(c: Compiler) -> None:
    """``$F4 $02``, toggled: a note whose gate rings to the end of its slot
    is split into a note and a 2-tick tie, which rings it one tick longer
    as AddmusicK's toggle does (:meth:`Compiler.emit_timed`)."""
    c.light_staccato = not c.light_staccato
    if c.emitted_notes:
        c.warn_once(
            "staccato-mid",
            "$F4 $02 after notes: AddmusicK toggles light staccato for every "
            "channel when it plays; here it applies from this point of this "
            "channel",
            report.TIMING,
        )
    c.warn_once(
        "staccato",
        "$F4 $02 light staccato: full-gate notes are written as a note and a "
        "2-tick tie, ringing a tick longer as under AddmusicK (2-3 bytes a note)",
        report.TIMING,
    )


def light_staccato_dropped(c: Compiler) -> None:
    """``$F4 $02`` dropped, the policy to save the bytes the split costs."""
    c.warn_once(
        "staccato",
        "$F4 $02 light staccato not written: full-gate notes ring a tick "
        "shorter than under AddmusicK",
        report.TIMING,
    )


def echo_toggle(c: Compiler) -> None:
    c.warn_once(
        "echo-toggle",
        "$F4 $03 per-channel echo toggle dropped: set the channels in the echo "
        "command instead",
        report.ECHO,
    )


def fir(c: Compiler, coefficients: tuple[int, ...]) -> None:
    c.warn_once(
        "fir",
        "$F5 FIR coefficients dropped: this driver has four FIR sets, chosen "
        "by the echo command",
        report.ECHO,
    )


def dsp_write(c: Compiler, register: int, value: int) -> None:
    c.warn_once("dsp-write", "$F6 DSP writes dropped: no command for them", report.ECHO)


def pitch_modulation(c: Compiler, voices: int) -> None:
    c.warn_once(
        "pitch-modulation",
        "$FA $00 pitch modulation dropped: no command for it",
        report.ECHO,
    )


def amplify(c: Compiler, value: int) -> None:
    """``$FA $03``: folded into the channel's volume bytes from here on, and
    the current volume written again folded, since AddmusicK's driver scales
    the volume already set."""
    ch = c.channel()
    ch.amplify = value
    if ch.volume_set:
        c.command(audio.VOLUME, c.fold_volume(ch.volume))
    c.warn_once(
        "amplify",
        "$FA $03 amplify folded into the channel's volume (by its square root, "
        "as both drivers square the volume)",
        report.VOLUME,
    )


def echo_reserve(c: Compiler, delay: int) -> None:
    """``$FA $04``: nothing to write; reported past the target's limit."""
    if delay > c.target.echo_delay_limit:
        c.note(
            report.ECHO,
            f"$FA $04 reserves echo delay {delay}, past the "
            f"{c.target.echo_delay_limit} {c.target.name} allows",
        )


def arpeggio(c: Compiler, spec: Arpeggio | None) -> None:
    """``$FB``: each note after it written out as the short notes the
    arpeggio, trill or glissando plays; ``None`` turns it off."""
    c.channel().arpeggio = spec
    if spec is not None:
        c.warn_once(
            "arpeggio",
            "$FB arpeggio, trill and glissando are written out as short notes "
            "keyed on again (no command for them)",
            report.TIMING,
        )


# --- The custom-audio driver's commands (yi_tools.audio.CUSTOM_HANDLERS) ----


def _option(c: Compiler, kind: int) -> None:
    c.command(audio.OPTION, kind, 0)


def custom_legato(c: Compiler) -> None:
    """``$F4 $01``: the driver's legato toggle, for this channel."""
    _option(c, audio.OPTION_LEGATO)


def custom_light_staccato(c: Compiler) -> None:
    """``$F4 $02``: the driver's light staccato toggle, for every channel as
    AddmusicK's."""
    _option(c, audio.OPTION_LIGHT_STACCATO)


def custom_echo_toggle(c: Compiler) -> None:
    """``$F4 $03``: the driver's echo toggle, for this channel."""
    _option(c, audio.OPTION_ECHO_TOGGLE)


def custom_fir(c: Compiler, coefficients: tuple[int, ...]) -> None:
    """``$F5``: the eight coefficients, written as they are."""
    c.command(audio.FIR, *coefficients)


def custom_amplify(c: Compiler, value: int) -> None:
    """``$FA $03``: the driver's amplify, which scales the squared volume by
    ``1 + n/256`` as AddmusicK's does."""
    c.command(audio.AMPLIFY, value)


def _custom_envelope(
    c: Compiler, change: Callable[[tuple[int, int, int]], tuple]
) -> None:
    """The driver's envelope command, ``change`` made to the one the channel
    plays: its last one since an instrument command, else its row's."""
    ch = c.channel()
    if ch.envelope is None:
        if ch.row < 0:
            c.warn_once(
                "no-instrument:envelope",
                "an ADSR or GAIN change before any instrument was set: dropped",
                report.INSTRUMENT,
            )
            return
        row = c.instruments[ch.row]
        ch.envelope = (row.adsr1, row.adsr2, row.gain)
    ch.envelope = change(ch.envelope)
    c.command(audio.ENVELOPE, *ch.envelope)


def custom_adsr(c: Compiler, adsr1: int, adsr2: int) -> None:
    """``$ED``: the envelope command with ADSR on."""
    _custom_envelope(c, lambda env: (0x80 | adsr1, adsr2, env[2]))


def custom_gain(c: Compiler, value: int) -> None:
    """``$ED $80``, ``$FA $01``, ``$FA $05``: the envelope command with ADSR
    off and this GAIN."""
    _custom_envelope(c, lambda env: (env[0] & 0x7F, env[1], value))


def custom_echo_reserve(c: Compiler, delay: int) -> None:
    """``$FA $04``: nothing to write; the layout gives the echo buffer the
    delays the song sets (:mod:`yi_tools.audio_layout`)."""


#: The policies the custom-audio driver's commands change; the rest are
#: :data:`STOCK_GAPS`'.
CUSTOM_GAPS = {
    "legato": custom_legato,
    "light_staccato": custom_light_staccato,
    "echo_toggle": custom_echo_toggle,
    "fir": custom_fir,
    "amplify": custom_amplify,
    "adsr": custom_adsr,
    "gain": custom_gain,
    "echo_reserve": custom_echo_reserve,
}


STOCK_GAPS = {
    "remote_key_on": remote_key_on,
    "remote_timed": remote_timed,
    "adsr": adsr,
    "gain": gain,
    "noise": noise,
    "legato": legato,
    "light_staccato": light_staccato,
    "echo_toggle": echo_toggle,
    "fir": fir,
    "dsp_write": dsp_write,
    "pitch_modulation": pitch_modulation,
    "amplify": amplify,
    "echo_reserve": echo_reserve,
    "arpeggio": arpeggio,
}
