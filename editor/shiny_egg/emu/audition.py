"""Hearing audio: a ``.spc`` played by the core's own SPC playback.

The third thing a child can be. A render child reads a cartridge and a play
child runs one; this one opens no cartridge. It is handed ``.spc`` files one
at a time -- a cold-boot image the Audio window composed
(:func:`yi_tools.spc.cold_boot`) -- and Mesen opens each as a console of its
own: the SPC700 resumes from the file's registers over its audio RAM, the
65816 stops immediately, and the sound device plays what the DSP mixes, at the
console's speed.

A core is built with sound at construction and a process holds one, so this
is a child of its own beside the canvas's and the test run's. The core's
music player holds the track (:meth:`yi_tools.emu.structs.AudioConfig.playing`):
a song loops as its engine loops it and an effect ends in its own silence.
Runs in the child only.
"""

from __future__ import annotations

from pathlib import Path

from yi_tools.emu.core import MesenCore


class AuditionSession:
    """One sound-only core, playing ``.spc`` files one after another."""

    def __init__(self) -> None:
        self._core: MesenCore | None = None
        #: The file playing, ``None`` before the first and after a stop.
        self.playing: Path | None = None

    def open(self) -> dict:
        """Make the core, silent."""
        self._core = MesenCore(audio=True)
        return {"boot": "audition"}

    def play(self, path: Path) -> None:
        """Open ``path`` and let it sound, replacing what was playing. The
        load stops after one instruction; the rest runs free at the console's
        speed with the sound on."""
        core = self._core
        self.stop()
        core.load_spc(path)
        core.set_maximum_speed(False)
        core.set_sound(True)
        core.run_free()
        self.playing = path

    def stop(self) -> None:
        """Silence, the file left open: the next play replaces it."""
        if self.playing is None:
            return
        self._core.halt()
        self._core.set_sound(False)
        self.playing = None

    def close(self) -> None:
        if self._core is not None:
            self._core.release()
            self._core = None
