"""The ``.spc`` file: a snapshot of the SNES sound system, read and written.

Version 0.30's layout: a header naming the format, the SPC700's registers, an
ID666 tag block, the 64 KB of audio RAM, the S-DSP's 128 registers, and the 64
bytes of RAM under the IPL ROM at ``$FFC0``, which a player maps in when the
snapshot's control register hides the ROM. Of the tags, the fields at the same
offsets in the text and the binary ID666 forms are read: title, game, dumper
and comment. :func:`cold_boot` and :func:`sample_image` compose one that
plays a song, a sound or a sample. What a snapshot holds and how one is read
for its songs is ``docs/yi/audio-spc.md``.

Ported from shiny-egg's ``spc.ts`` and ``spc-import.ts`` (GPL-3.0).
Stdlib-only and Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from yi_tools.audio import ARAM_SIZE

MAGIC = b"SNES-SPC700 Sound File Data"
#: What :func:`write` puts in the header: the magic, its version, and the two
#: bytes 26 that close it.
HEADER = MAGIC + b" v0.30\x1a\x1a"
SIZE = 0x10200
DSP_SIZE = 0x80
EXTRA_SIZE = 0x40

_PC = 0x25
_REGISTERS = 0x27
_HAS_TAGS = 0x23
_VERSION = 0x24
#: The header byte saying the tag block is there (27 says it is not).
_TAGS_PRESENT = 26
_RAM = 0x100
_DSP = 0x10100
_EXTRA = 0x101C0
#: ``(offset, size)`` of each tag :class:`Tags` carries.
_TAG_FIELDS = {
    "title": (0x2E, 32),
    "game": (0x4E, 32),
    "dumper": (0x6E, 16),
    "comment": (0x7E, 32),
}


class SpcError(ValueError):
    """A file that is not a whole ``.spc``, or a snapshot one cannot hold."""


@dataclass(frozen=True)
class Tags:
    title: str = ""
    game: str = ""
    dumper: str = ""
    comment: str = ""


@dataclass(frozen=True)
class Spc:
    """One snapshot. ``memory`` is audio RAM as the file holds it at ``$0100``,
    ``extra`` the RAM under the IPL ROM, ``None`` for ``memory``'s own last 64
    bytes."""

    memory: bytes
    dsp: bytes = bytes(DSP_SIZE)
    pc: int = 0
    a: int = 0
    x: int = 0
    y: int = 0
    psw: int = 0
    sp: int = 0xEF
    tags: Tags = field(default_factory=Tags)
    extra: bytes | None = None


def parse(data: bytes, name: str) -> Spc:
    """The snapshot in ``data``, or :class:`SpcError` naming ``name`` when it
    is not a ``.spc`` or stops short of one."""
    if not data.startswith(MAGIC):
        raise SpcError(f"{name} is not a .spc: it does not start with {MAGIC!r}")
    if len(data) < SIZE:
        raise SpcError(
            f"{name} is a truncated .spc: {len(data):,} bytes, where the format "
            f"has {SIZE:,}"
        )
    tags = Tags()
    if data[_HAS_TAGS] == _TAGS_PRESENT:
        tags = Tags(
            **{
                key: _text(data[at : at + size])
                for key, (at, size) in _TAG_FIELDS.items()
            }
        )
    a, x, y, psw, sp = data[_REGISTERS : _REGISTERS + 5]
    return Spc(
        memory=bytes(data[_RAM : _RAM + ARAM_SIZE]),
        dsp=bytes(data[_DSP : _DSP + DSP_SIZE]),
        pc=data[_PC] | data[_PC + 1] << 8,
        a=a,
        x=x,
        y=y,
        psw=psw,
        sp=sp,
        tags=tags,
        extra=bytes(data[_EXTRA : _EXTRA + EXTRA_SIZE]),
    )


def write(spc: Spc) -> bytes:
    """``spc`` as a version 0.30 file, its tags in the text form."""
    if len(spc.memory) != ARAM_SIZE:
        raise SpcError(f"audio RAM is {len(spc.memory):,} bytes, not {ARAM_SIZE:,}")
    if len(spc.dsp) != DSP_SIZE:
        raise SpcError(f"the DSP registers are {len(spc.dsp)} bytes, not {DSP_SIZE}")
    extra = spc.memory[-EXTRA_SIZE:] if spc.extra is None else spc.extra
    if len(extra) != EXTRA_SIZE:
        raise SpcError(f"the RAM under the IPL ROM is {len(extra)} bytes, not 64")
    out = bytearray(SIZE)
    out[: len(HEADER)] = HEADER
    out[_HAS_TAGS] = _TAGS_PRESENT
    out[_VERSION] = 30
    out[_PC : _PC + 2] = spc.pc.to_bytes(2, "little")
    out[_REGISTERS : _REGISTERS + 5] = bytes((spc.a, spc.x, spc.y, spc.psw, spc.sp))
    for key, (at, size) in _TAG_FIELDS.items():
        text = getattr(spc.tags, key).encode("latin-1")
        if len(text) > size:
            raise SpcError(f"the {key} tag is {len(text)} bytes, past its {size}")
        out[at : at + len(text)] = text
    out[_RAM : _RAM + ARAM_SIZE] = spc.memory
    out[_DSP : _DSP + DSP_SIZE] = spc.dsp
    out[_EXTRA : _EXTRA + EXTRA_SIZE] = extra
    return bytes(out)


#: Where a ``.spc`` holds what the SPC700 reads from its four input ports: a
#: player latches audio RAM's ``$F4-$F7`` there as it loads.
PORTS = 0xF4
#: The ports a song and a sound effect are asked for on
#: (``docs/yi/engine-core.md`` §7.0.1).
SONG_PORT, SOUND_PORT = 0, 3
#: The boot's ``MOV A, #$F0`` / ``MOV $F1, A``, which clears the input ports,
#: as the cartridge assembles it and as custom-audio does; the cold-boot image
#: writes ``$00`` over the immediate so the ports it holds survive the boot.
BOOT_PORT_CLEARS = (bytes.fromhex("e8f0c5f100"), bytes.fromhex("e8f0c4f1"))


def cold_boot(
    memory: bytes,
    boot: int,
    song: int | None = None,
    sound: int | None = None,
    tags: Tags = Tags(),
) -> Spc:
    """A snapshot that boots the sound engine over ``memory``, the audio RAM
    a route of uploads leaves (:func:`yi_tools.audio.residency`), at
    ``boot`` (``CODE_spc_engine_boot``), and starts song ``song`` or sound
    effect ``sound`` as the 65816 asks for one, on its port. The boot's port
    clear is patched out (:data:`BOOT_PORT_CLEARS`), as the ``.spc`` reader
    tolerates; nothing else differs from what the route uploaded."""
    if (song is None) == (sound is None):
        raise SpcError("a cold-boot image starts one song or one sound effect")
    held = bytearray(memory)
    if len(held) != ARAM_SIZE:
        raise SpcError(f"audio RAM is {len(held):,} bytes, not {ARAM_SIZE:,}")
    sites = [
        at
        for clear in BOOT_PORT_CLEARS
        for at in range(boot, ARAM_SIZE - len(clear) + 1)
        if held[at : at + len(clear)] == clear
    ]
    if not sites:
        raise SpcError(f"no port clear follows the engine's boot at ${boot:04X}")
    held[min(sites) + 1] = 0x00
    held[PORTS : PORTS + 4] = bytes(4)
    if song is not None:
        held[PORTS + SONG_PORT] = song
    else:
        held[PORTS + SOUND_PORT] = sound
    return Spc(bytes(held), pc=boot, tags=tags)


#: Where :func:`sample_image` puts its directory (a page), its program and
#: its sample.
_SAMPLE_DIRECTORY = 0x0200
_SAMPLE_PROGRAM = 0x0300
_SAMPLE_DATA = 0x0400
#: The pitch register's value that plays a sample at 32 kHz, its own rate;
#: the register holds 14 bits.
UNIT_PITCH = 0x1000
MAX_PITCH = 0x3FFF


def sample_image(sample: bytes, loop: int, pitch: int = UNIT_PITCH) -> Spc:
    """A snapshot that plays the BRR ``sample`` on voice 0 at ``pitch`` and
    full volume, looping from byte ``loop`` when its end block says so: a
    program of its own writes the DSP's registers, keys the voice on and
    waits, with no sound engine."""
    if not 0 < pitch <= MAX_PITCH:
        raise SpcError(f"pitch ${pitch:04X} is not one the DSP holds")
    if _SAMPLE_DATA + len(sample) > ARAM_SIZE - EXTRA_SIZE:
        raise SpcError(f"a sample of {len(sample):,} bytes does not fit audio RAM")
    writes = (
        (0x6C, 0x20),  # FLG: unmuted, echo writes off
        (0x0C, 0x7F),  # main volume, left and right
        (0x1C, 0x7F),
        (0x2C, 0x00),  # echo volume
        (0x3C, 0x00),
        (0x4D, 0x00),  # EON, NON, PMON: none
        (0x3D, 0x00),
        (0x2D, 0x00),
        (0x5D, _SAMPLE_DIRECTORY >> 8),  # DIR
        (0x00, 0x7F),  # voice 0: volume, pitch, sample, GAIN at its top
        (0x01, 0x7F),
        (0x02, pitch & 0xFF),
        (0x03, pitch >> 8),
        (0x04, 0x00),
        (0x05, 0x00),
        (0x07, 0x7F),
        (0x5C, 0x00),  # KOF, then KON voice 0
        (0x4C, 0x01),
    )
    program = bytearray()
    for register, value in writes:
        # MOV $F2, #register ; MOV $F3, #value
        program += bytes((0x8F, register, 0xF2, 0x8F, value, 0xF3))
    program += bytes((0x2F, 0xFE))  # BRA to itself
    memory = bytearray(ARAM_SIZE)
    memory[_SAMPLE_DIRECTORY : _SAMPLE_DIRECTORY + 4] = _SAMPLE_DATA.to_bytes(
        2, "little"
    ) + (_SAMPLE_DATA + loop).to_bytes(2, "little")
    memory[_SAMPLE_PROGRAM : _SAMPLE_PROGRAM + len(program)] = program
    memory[_SAMPLE_DATA : _SAMPLE_DATA + len(sample)] = sample
    return Spc(bytes(memory), pc=_SAMPLE_PROGRAM)


def _text(field_bytes: bytes) -> str:
    return field_bytes.split(b"\x00", 1)[0].decode("latin-1").strip()
