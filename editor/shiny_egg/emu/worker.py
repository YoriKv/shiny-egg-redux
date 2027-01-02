"""The emulator worker's process: serve requests until the pipe closes.

Started as ``python -m shiny_egg --emu-worker``. Standard input and output
are the protocol's; anything else this process prints goes to stderr, where
the supervisor keeps the tail for the error that reports a death.

The open says which session the child holds: a :class:`Session` that draws
levels, a :class:`PlaySession` that plays one, or an
:class:`AuditionSession` that plays ``.spc`` files. A thread of its own reads
the pipe, so a play child applies a press the moment it is read while the
serving thread holds a pump's reply open.
"""

from __future__ import annotations

import faulthandler
import os
import queue
import sys
import threading
import traceback
from pathlib import Path
from typing import BinaryIO

from shiny_egg.emu import protocol
from shiny_egg.emu.audition import AuditionSession
from shiny_egg.emu.crash_reading import Hung
from shiny_egg.emu.play import PlaySession
from shiny_egg.emu.session import NotDrawn, Refused, Session
from yi_tools.emu.core import CoreBroke


def main() -> int:
    # The protocol keeps the real stdout; file descriptor 1 becomes stderr, so
    # a print from the core or from Python cannot land inside a frame.
    replies = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    # A native fault leaves its stack on stderr.
    faulthandler.enable()
    held = _Held()
    inbox: queue.SimpleQueue = queue.SimpleQueue()
    threading.Thread(
        target=_read_requests, args=(sys.stdin.buffer, held, inbox), daemon=True
    ).start()
    try:
        while (message := inbox.get()) is not None:
            try:
                header, blobs = held.serve(protocol.decode_request(*message))
            except NotDrawn as refusal:
                protocol.write_message(
                    replies,
                    *protocol.encode_not_drawn(
                        str(refusal), refusal.mode, refusal.tables
                    ),
                )
            except Refused as refusal:
                protocol.write_message(replies, {"ok": False, "error": str(refusal)})
            except (CoreBroke, Hung) as stopped:
                # The child lives: the cartridge stopped, not the worker.
                protocol.write_message(replies, protocol.encode_crash(stopped.report))
            except Exception as error:  # noqa: BLE001 - reported, and the child lives
                traceback.print_exc()
                protocol.write_message(
                    replies,
                    {"ok": False, "error": f"{type(error).__name__}: {error}"},
                )
            else:
                protocol.write_message(replies, {"ok": True, **header}, blobs)
        return 0
    finally:
        held.close()


class _Held:
    """The child's one session, made by the open."""

    def __init__(self) -> None:
        self.session: Session | AuditionSession | None = None
        #: A press that raised on the reading thread, which has no reply to
        #: say it in: the next pump raises it.
        self.press_failure: Exception | None = None

    def serve(self, request: protocol.Request) -> tuple[dict, list[bytes]]:
        if isinstance(request, protocol.Open):
            if self.session is not None:
                raise Refused("this worker has a ROM open already")
            if request.mode == protocol.MODE_AUDITION:
                self.session = AuditionSession()
                return protocol.encode_opened(self.session.open())
            self.session = (
                PlaySession(request.audio)
                if request.mode == protocol.MODE_PLAY
                else Session()
            )
            return protocol.encode_opened(self.session.open(request.rom))
        if isinstance(request, protocol.Audition | protocol.Silence):
            if not isinstance(self.session, AuditionSession):
                raise Refused("this worker does not audition")
            if isinstance(request, protocol.Audition):
                self.session.play(Path(request.spc))
            else:
                self.session.stop()
            return {}, []
        if isinstance(request, protocol.ShowPatches):
            if self.session is None:
                raise Refused("this worker has no ROM open")
            self.session.show_patches(dict(request.patches))
            return {}, []
        if isinstance(
            request,
            protocol.EnterLevel
            | protocol.EnterMap
            | protocol.EnterTitle
            | protocol.PowerOn
            | protocol.Pump
            | protocol.Peek
            | protocol.Idle
            | protocol.Advance
            | protocol.Give
            | protocol.FillStars
            | protocol.SetInvincible
            | protocol.SetMuted
            | protocol.PassBreak
            | protocol.SetDebugging
            | protocol.SetSuperFXTrace,
        ):
            return self._play(request)
        session = self.session
        if session is None or isinstance(session, PlaySession):
            raise Refused("this worker does not draw levels")
        if isinstance(request, protocol.KeepLevels):
            session.keep_levels(frozenset(request.levels))
            return {}, []
        if isinstance(request, protocol.DrawPlayer):
            return protocol.encode_drawn_player(session.draw_player())
        if isinstance(request, protocol.CheckIntro):
            return protocol.encode_intro(session.check_intro(request.numbers))
        if isinstance(request, protocol.DrawSprites):
            return protocol.encode_arts(
                session.sprite_art(
                    request.level,
                    request.world,
                    request.stream,
                    request.seed,
                    request.sprites,
                    request.wanted,
                    dict(request.changed),
                    request.bg2_rates,
                )
            )
        return protocol.encode_snapshot(
            session.load(
                request.level,
                request.world,
                request.stream,
                request.seed,
                request.files,
                request.palettes,
                request.tilesets,
            )
        )

    def _play(self, request: protocol.Request) -> tuple[dict, list[bytes]]:
        session = self.session
        if not isinstance(session, PlaySession):
            raise Refused("this worker does not play levels")
        if isinstance(request, protocol.EnterLevel):
            # A prepare is an EnterLevel that stops short.
            how = (
                session.prepare
                if isinstance(request, protocol.PrepareLevel)
                else session.enter
            )
            return protocol.encode_entry(
                how(
                    request.world,
                    request.slot,
                    request.seed,
                    request.levels,
                    request.start,
                    request.clean,
                    request.loadout,
                )
            )
        if isinstance(request, protocol.EnterMap):
            return protocol.encode_entry(
                session.enter_map(
                    request.world,
                    request.worlds,
                    request.levels,
                    request.hasty,
                    request.items,
                )
            )
        if isinstance(request, protocol.EnterTitle):
            return protocol.encode_entry(
                session.enter_title(
                    request.world,
                    request.cleared,
                    request.stars,
                    request.final_cleared,
                    request.levels,
                )
            )
        if isinstance(request, protocol.PowerOn):
            return protocol.encode_entry(session.power_on(request.levels))
        if isinstance(request, protocol.Pump):
            failure, self.press_failure = self.press_failure, None
            if failure is not None:
                raise RuntimeError(
                    f"a press failed: {type(failure).__name__}: {failure}"
                ) from failure
            return protocol.encode_pumped(
                session.pump(
                    request.seen, request.paused, request.reads, request.superfx
                )
            )
        if isinstance(request, protocol.Peek):
            return {}, [session.peek(request.memory, request.offset, request.length)]
        if isinstance(request, protocol.Advance):
            session.advance()
            return {}, []
        if isinstance(request, protocol.Give):
            return protocol.encode_declined(session.give(request.item))
        if isinstance(request, protocol.FillStars):
            return protocol.encode_declined(session.fill_stars())
        if isinstance(request, protocol.SetInvincible):
            session.set_invincible(request.on)
            return {}, []
        if isinstance(request, protocol.SetMuted):
            session.set_muted(request.on)
            return {}, []
        if isinstance(request, protocol.PassBreak):
            session.pass_break()
            return {}, []
        if isinstance(request, protocol.SetDebugging):
            session.set_debugging(request.on)
            return {}, []
        if isinstance(request, protocol.SetSuperFXTrace):
            session.set_superfx_trace(request.on)
            return {}, []
        session.idle()
        return {}, []

    def hold_buttons(self, buttons: int) -> None:
        """A press, on the reading thread. Before a play session is open there
        is no pad, and it is dropped. One that raises is kept for the next
        pump, the first kept until then."""
        if isinstance(self.session, PlaySession) and self.session.opened:
            try:
                self.session.set_buttons(buttons)
            except Exception as error:  # noqa: BLE001 - raised by the next pump
                if self.press_failure is None:
                    self.press_failure = error

    def close(self) -> None:
        if self.session is not None:
            self.session.close()


def _read_requests(stream: BinaryIO, held: _Held, inbox: queue.SimpleQueue) -> None:
    """Read the pipe until it closes: a press is applied here and answered by
    nothing (a failed one by the next pump), everything else queued for the
    serving thread in order, and the end of the stream queued as ``None``."""
    while True:
        try:
            header, blobs = protocol.read_message(stream)
        except protocol.ProtocolError:
            inbox.put(None)
            return
        if header.get("op") == protocol.HoldButtons.op:
            held.hold_buttons(int(header["buttons"]))
            continue
        inbox.put((header, blobs))
