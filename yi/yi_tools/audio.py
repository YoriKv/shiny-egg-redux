"""The audio the cartridge uploads to the SPC700, read without running it:
the upload streams, the block sets that pick them, what ARAM holds after a
route of uploads, and the songs and sound effects in it.

**Streams.** ``DATA_SPC_ptr`` names each stream by a block ID, the byte
offset of its row there. A stream is chunks, ``dw size, dw aram_dest`` then
``size`` bytes, ended by a zero size and the address the engine starts at
(``CODE_SPC700Upload``). The 65816 reads it through a long pointer and a
16-bit index, so a stream may run on into the next 64 KB of the image. A
build with custom-audio and MSU-1 data keeps its songs' streams in the data
file: their entries are file rows (:data:`yi_tools.msu.FILE_ROW`), and
:func:`read_tables` reads them from the file's bytes.

**Block sets.** ``CODE_upload_music_data`` takes a music setting (``$00-$13``),
reads ``DATA_spc_block_set_indexes[setting + 1]`` for a row of
``DATA_spc_data_blocks`` and uploads each slot's block that differs from the
same slot of the last row (``!RAM_YI_Global_LoadedSPCBlocks``); a setting equal
to the last one uploads nothing. A block writes only its own chunks, so ARAM
is every upload along the route, the later over the earlier
(:func:`residency`).

**Songs and sound effects** are read as ``SPC700_Engine_YI.asm``'s code reads
them, at the ARAM addresses of its labels, from the sound engine pass's symbol
file (:func:`yi_tools.build_outputs.engine_symbols_path`, :class:`EngineAddresses`); a
label missing there raises by name. A song (:func:`walk_song`) is a phrase list of
pattern pointers and loops; a pattern is eight track pointers; a track is
durations, notes and the voice commands ``$E0-$FA``, whose operand counts are
the engine's own table (:data:`HANDLERS` is what each handler was read to
fetch); an engine built with custom-audio adds ``$FB-$FE``
(:data:`CUSTOM_HANDLERS`) and a second level of subroutine call. A sound
effect (:func:`walk_sfx`) is a script of durations, volumes, notes and three
commands. A byte the code would run into that this reader was
not confirmed against raises :class:`AudioError` where it is met.

Reads only; stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

from yi_tools import custom_songs
from yi_tools.msu import FILE_ROW
from yi_tools.rom_map import rom_offset, table

#: The labels this module reads the 65816 side's tables by, each table running
#: up to the next.
TABLE_LABELS = (
    "DATA_SPC_ptr",
    "DATA_spc_data_blocks",
    "DATA_item_denial_table",
    "DATA_spc_block_set_indexes",
    "CODE_set_level_music",
)
#: Where a build with custom songs puts its copies of the same tables, which
#: the code reads instead (:mod:`yi_tools.audio_songs`), the last the copy of
#: ``DATA_01B24B`` that follows them.
CUSTOM_TABLE_LABELS = (
    "CustomAudio_StreamPointers",
    "CustomAudio_BlockSets",
    "CustomAudio_ItemDenial",
    "CustomAudio_BlockSetIndexes",
    "CustomAudio_EntrySongs",
)
#: The end of that last copy; a ROM on disk may have the copy without it,
#: its entries ending before the added settings
#: (:data:`yi_tools.custom_songs.ADDED_SETTINGS`).
CUSTOM_ENTRY_SONGS_END = "CustomAudio_EntrySongs_End"


def table_addresses(address_of: Callable[[str], int | None]) -> dict[str, int]:
    """The addresses :func:`read_tables` reads, by :data:`TABLE_LABELS`:
    ``address_of`` a label's, ``None`` for none; the copies of a build with
    custom songs where it has them."""
    moved = address_of(CUSTOM_TABLE_LABELS[0]) is not None
    found = {}
    for name, label in zip(
        TABLE_LABELS, CUSTOM_TABLE_LABELS if moved else TABLE_LABELS, strict=True
    ):
        address = address_of(label)
        if address is None:
            raise AudioError(f"the build has no label {label}")
        found[name] = address
    return found


ARAM_SIZE = 0x10000
#: The first byte of the page the IPL ROM shadows when it is mapped in.
TOP = 0xFFC0
#: An empty slot of a block-set row.
EMPTY = 0xFF

#: The settings ``CODE_upload_music_data`` takes on the cartridge: ``$00-$0F``
#: from a level header, the rest passed by the code that names them. A
#: custom-audio build's tables go on past them
#: (:data:`yi_tools.custom_songs.ADDED_SETTINGS`; :attr:`Tables.row_of`).
SETTINGS = range(0x14)
#: The setting a reset and game over upload: the engine stream, which holds
#: the title's song and samples in the cartridge, and under custom-audio the
#: title's own stream after it (:func:`title_block`).
RESET = custom_songs.RESET
#: The callers that pass a setting of their own, as ``LDX.b #setting`` before
#: ``JSL CODE_set_level_music`` (or a store before ``CODE_upload_music_data``).
EVENTS = {
    0x06: "bonus game (CODE_gm2a_load_bonus_game)",
    0x0C: "Baby Bowser fight (CODE_0DD300, DATA_baby_bowser_phase_ptrs)",
    0x10: "reset (CODE_yi_reset) and game over (DATA_game_over_phase_ptrs)",
    0x11: "intro (CODE_gm38_load_intro_cutscene) and Welcome to Yoshi's Island "
    "(CODE_load_level_data_pointers)",
    0x12: "world map (CODE_gm20_prepare_overworld)",
    0x13: "credits (CODE_gm1b_load_credits)",
}
#: How a route names the settings above besides by number.
EVENT_NAMES = {
    "bonus": 0x06,
    "bowser": custom_songs.BOWSER,
    "reset": RESET,
    "intro": custom_songs.INTRO,
    "map": custom_songs.MAP,
    "credits": custom_songs.ENDING,
}

# --- What the engine's code fixes -------------------------------------------

#: The IDs ``CODE_music_global_opcode_dispatch`` loads a song for; song ID n's
#: phrase list pointer is the word ``2(n - 1)`` past
#: ``DATA_title_screen_song_pointers`` (``CODE_music_load_song``), and a high
#: byte of 0 is no song.
SONG_IDS = range(0x01, 0x14)
#: The voice commands, indexing ``DATA_seq_voice_opcode_handlers`` and
#: ``DATA_seq_voice_opcode_arg_counts`` from ``FIRST_COMMAND``
#: (``CODE_seq_voice_opcode_dispatch``).
FIRST_COMMAND = 0xE0
#: Each command's handler, by label, and the operands it was read to take:
#: the dispatcher fetches the first when the count is nonzero, and each
#: handler fetches the rest itself.
HANDLERS = {
    0xE0: ("CODE_voice_set_instrument", 1),
    0xE1: ("CODE_voice_pan_set", 1),
    0xE2: ("CODE_voice_pan_fade_set", 2),
    0xE3: ("CODE_voice_vibrato_set", 3),
    0xE4: ("CODE_voice_vibrato_off", 0),
    0xE5: ("CODE_music_master_volume_set", 1),
    0xE6: ("CODE_music_master_volume_fade_set", 2),
    0xE7: ("CODE_music_tempo_set", 1),
    0xE8: ("CODE_music_tempo_fade_set", 2),
    0xE9: ("CODE_music_transpose_set", 1),
    0xEA: ("CODE_voice_transpose_set", 1),
    0xEB: ("CODE_voice_tremolo_set", 3),
    0xEC: ("CODE_voice_tremolo_off", 0),
    0xED: ("CODE_voice_volume_set", 1),
    0xEE: ("CODE_voice_volume_fade_set", 2),
    0xEF: ("CODE_seq_voice_call_subroutine", 3),
    0xF0: ("CODE_voice_vibrato_fade_set", 1),
    0xF1: ("CODE_voice_pitch_envelope_to_set", 3),
    0xF2: ("CODE_voice_pitch_envelope_from_set", 3),
    0xF3: ("CODE_voice_pitch_envelope_off", 0),
    0xF4: ("CODE_voice_fine_tune_set", 1),
    0xF5: ("CODE_music_echo_on", 3),
    0xF6: ("CODE_music_echo_off", 0),
    0xF7: ("CODE_music_echo_params_set", 3),
    0xF8: ("CODE_music_echo_vol_slide_set", 3),
    0xF9: ("CODE_voice_pitch_slide_set", 3),
    0xFA: ("CODE_voice_set_drum_bank", 1),
}
#: Each command by what its handler in :data:`HANDLERS` does.
SET_INSTRUMENT = 0xE0
PAN = 0xE1
PAN_FADE = 0xE2
VIBRATO = 0xE3
VIBRATO_OFF = 0xE4
MASTER_VOLUME = 0xE5
MASTER_VOLUME_FADE = 0xE6
TEMPO = 0xE7
TEMPO_FADE = 0xE8
TRANSPOSE = 0xE9
VOICE_TRANSPOSE = 0xEA
TREMOLO = 0xEB
TREMOLO_OFF = 0xEC
VOLUME = 0xED
VOLUME_FADE = 0xEE
CALL_SUBROUTINE = 0xEF
VIBRATO_FADE = 0xF0
PITCH_ENVELOPE_TO = 0xF1
PITCH_ENVELOPE_FROM = 0xF2
PITCH_ENVELOPE_OFF = 0xF3
FINE_TUNE = 0xF4
ECHO_ON = 0xF5
ECHO_OFF = 0xF6
ECHO_VOLUME_FADE = 0xF8
PITCH_SLIDE = 0xF9
SET_DRUM_BASE = 0xFA
#: The custom-audio feature's commands (``SPC700_Engine_YI.asm`` under
#: ``!Define_YI_Feature_CustomAudio``): an option and its value; amplify; the
#: eight FIR coefficients; ADSR1, ADSR2 and GAIN.
OPTION = 0xFB
AMPLIFY = 0xFC
FIR = 0xFD
ENVELOPE = 0xFE
#: :data:`OPTION`'s kinds: the echo buffer's end page, for the ``$F7`` after
#: it; then three toggles, their value 0.
OPTION_ECHO_END = 0x00
OPTION_LEGATO = 0x01
OPTION_LIGHT_STACCATO = 0x02
OPTION_ECHO_TOGGLE = 0x03
#: The custom-audio engine's commands: :data:`HANDLERS` with the instrument
#: and call commands entering ahead of the stock handlers, then its own; its
#: tables run on to ``$FF``, which is free, a ``RET``.
CUSTOM_HANDLERS = HANDLERS | {
    SET_INSTRUMENT: ("CODE_custom_set_instrument", 1),
    CALL_SUBROUTINE: ("CODE_custom_call_subroutine", 3),
    OPTION: ("CODE_custom_option", 2),
    AMPLIFY: ("CODE_custom_amplify", 1),
    FIR: ("CODE_custom_fir", 8),
    ENVELOPE: ("CODE_custom_envelope", 3),
}
#: The label that marks an engine as the custom-audio one.
CUSTOM_LABEL = "CODE_custom_option"
#: The custom-audio engine's ``MOV dp,#imm`` that sets the stock songs' echo
#: end page at a song's start: the page is its second byte.
CUSTOM_ECHO_END_LABEL = "CODE_custom_song_start_echo_end"
#: How deep subroutine calls nest: one in the stock engine, two in the
#: custom-audio one (``CODE_custom_call_subroutine``).
STOCK_CALL_DEPTH = 1
CUSTOM_CALL_DEPTH = 2
#: The notes, ``$80`` being octave 1's C; then a tie, which keeps the note
#: sounding, and a rest. Neither keys on (``CODE_spc_channel_note_decode``).
NOTES = range(0x80, 0xC8)
TIE = 0xC8
REST = 0xC9
#: ``$F7`` sets the echo delay (EDL), its first operand, then the feedback and
#: the FIR set (``CODE_music_echo_params_set``).
ECHO_PARAMS = 0xF7
#: Notes from here on pick an instrument, ``note - DRUMS + drum base``, as an
#: instrument of ``$80`` and up does (``CODE_voice_set_instrument``).
DRUMS = 0xCA
#: Instrument records are 6 bytes, the first the sample (bit 7: noise, no
#: sample); directory entries 4, the sample's start then its loop.
INSTRUMENT_SIZE = 6
NOISE = 0x80

#: Every sound ID: ``DATA_sfx_chain_table`` has a byte for each from ``$01``.
SFX_IDS = range(0x01, 0xD0)
#: What port 3 may start (``CODE_sfx_mailbox_poll``); the rest only the chain.
PORT_SFX_IDS = range(0x01, 0xC0)
#: ``CODE_sfx_script_dispatch_opcode``'s three commands; any other byte from
#: ``$80`` goes to the note decoder.
SFX_SET_INSTRUMENT = 0xE0
SFX_PITCH_SLIDE = 0xF1
SFX_KEY_ON_PITCHED = 0xF9
SFX_NOTES = range(0x80, 0xE0)
#: ``DATA_voice7_instrument_preset_table`` holds eight records whose first
#: byte is voice 7's sample (``CODE_apply_voice7_instrument_preset``).
VOICE7_PRESET_COUNT = 8

#: The engine labels :class:`EngineAddresses` reads, by its field.
ENGINE_LABELS = {
    "boot": "CODE_spc_engine_boot",
    "song_pointers": "DATA_title_screen_song_pointers",
    "handlers": "DATA_seq_voice_opcode_handlers",
    "counts": "DATA_seq_voice_opcode_arg_counts",
    "directory": "DATA_title_screen_sample_directory",
    "instruments": "DATA_title_screen_instrument_table",
    "instruments_end": "DATA_instrument_table_end",
    "note_table": "DATA_note_gate_and_velocity_table",
    "sfx_code": "DATA_sfx_priority_group_table",
    "sfx_pointers_low": "DATA_sfx_script_ptrs_00_7F",
    "sfx_pointers_high": "DATA_sfx_script_ptrs_80_CF",
    "sfx_scripts": "DATA_sfx_scripts",
    "sfx_instruments": "DATA_sfx_instrument_table",
    "voice7_presets": "DATA_voice7_instrument_preset_table",
    "sfx_command": "CODE_sfx_script_op_e0_set_instrument",
    "sfx_chain": "DATA_sfx_chain_table",
}

SAMPLES = "samples"
SONG_DATA = "song data"
#: The kinds of the engine stream's chunks that hold its code.
ENGINE_CODE = "engine code"
SFX_CODE = "SFX data and code"
CODE_KINDS = (ENGINE_CODE, SFX_CODE)

#: A BRR block: a header whose bit 0 ends the sample, then eight bytes.
BRR_BLOCK = 9


class AudioError(ValueError):
    """Audio data this reader cannot read as the engine would."""


def _label(labels: Mapping[str, int], name: str) -> int:
    if name not in labels:
        raise AudioError(f"the sound engine's symbol file has no label {name}")
    return labels[name] & 0xFFFF


@dataclass(frozen=True)
class EngineAddresses:
    """The ARAM addresses of the engine's labels this module reads, and the
    regions a chunk is named by (``ARAM_Map_YI.asm``)."""

    boot: int
    #: Song ID ``$01``'s pointer.
    song_pointers: int
    handlers: int
    counts: int
    directory: int
    instruments: int
    #: Where the rows a song may index end.
    instruments_end: int
    note_table: int
    sfx_code: int
    #: Sound ID ``$00``'s script pointer, and ``$80``'s.
    sfx_pointers_low: int
    sfx_pointers_high: int
    sfx_scripts: int
    sfx_instruments: int
    voice7_presets: int
    sfx_command: int
    #: Sound ID ``$01``'s chain byte.
    sfx_chain: int
    #: The engine's commands, :data:`HANDLERS` or :data:`CUSTOM_HANDLERS`,
    #: and how deep its subroutine calls nest.
    commands: Mapping[int, tuple[str, int]]
    call_depth: int
    #: Each command's handler address, by :attr:`commands`' labels.
    handler_at: Mapping[int, int]
    #: ``(start, end, name)``, ``end`` exclusive. Any other chunk is samples
    #: when its stream's directory points into it, else song data.
    regions: tuple[tuple[int, int, str], ...]
    #: The page a stock song's echo buffer ends at: the directory's, or
    #: custom-audio's own (``!ARAM_SPC_StockEchoEnd``).
    echo_end_page: int

    def song_pointer_at(self, song: int) -> int:
        return self.song_pointers + 2 * (song - SONG_IDS.start)

    def sfx_pointer_at(self, sfx: int) -> int:
        if sfx < 0x80:
            return self.sfx_pointers_low + 2 * sfx
        return self.sfx_pointers_high + 2 * (sfx - 0x80)

    def chain_at(self, sfx: int) -> int:
        return self.sfx_chain + sfx - SFX_IDS.start

    def entry_at(self, entry: int) -> int:
        return self.directory + 4 * entry

    @property
    def entries(self) -> range:
        """The directory entries between the directory and the instruments."""
        return range((self.instruments - self.directory) // 4)

    def kind(self, stream: Stream, chunk: Chunk) -> str:
        """What ``chunk`` writes: a region's name, :data:`SAMPLES` or
        :data:`SONG_DATA`."""
        for start, end, name in self.regions:
            if start <= chunk.dest < end:
                if chunk.end > end:
                    raise AudioError(
                        f"block ${stream.block:02X}'s chunk ${chunk.dest:04X}-"
                        f"${chunk.end - 1:04X} runs past the {name} at ${end:04X}"
                    )
                return name
        starts = [
            _word(c.data, at)
            for c in stream.chunks
            if self.directory <= c.dest < self.instruments
            for at in range(0, len(c.data) - 3, 4)
        ]
        if any(chunk.dest <= start < chunk.end for start in starts):
            return SAMPLES
        return SONG_DATA


def read_engine(labels: Mapping[str, int], engine: Stream) -> EngineAddresses:
    """The addresses of the engine's labels in ``labels`` (the sound engine
    pass's symbol file), its regions from the chunks of ``engine``, the
    engine stream, that hold them. An engine built with custom-audio
    (:data:`CUSTOM_LABEL`) has its commands."""
    at = {field: _label(labels, name) for field, name in ENGINE_LABELS.items()}
    custom = CUSTOM_LABEL in labels
    commands = CUSTOM_HANDLERS if custom else HANDLERS

    def chunk_at(field: str) -> tuple[int, int]:
        for chunk in engine.chunks:
            if chunk.dest <= at[field] < chunk.end:
                return chunk.dest, chunk.end
        raise AudioError(
            f"the engine stream has no chunk holding {ENGINE_LABELS[field]} "
            f"(${at[field]:04X})"
        )

    named = [
        (*chunk_at("boot"), ENGINE_CODE),
        (*chunk_at("sfx_code"), SFX_CODE),
        (*chunk_at("sfx_command"), ENGINE_CODE),
        (*chunk_at("sfx_chain"), "SFX chain table"),
        (*chunk_at("note_table"), "note table"),
        (at["directory"], at["instruments"], "sample directory"),
        (
            at["song_pointers"],
            at["song_pointers"] + 2 * len(SONG_IDS),
            "song pointers",
        ),
    ]
    named.append((at["instruments"], at["instruments_end"], "instrument table"))
    handler_at = {
        command: _label(labels, name) for command, (name, _) in commands.items()
    }
    echo_end = at["directory"] >> 8
    if custom:
        operand = _label(labels, CUSTOM_ECHO_END_LABEL) + 1
        echo_end = next(
            c.data[operand - c.dest] for c in engine.chunks if c.dest <= operand < c.end
        )
    return EngineAddresses(
        **at,
        commands=commands,
        call_depth=CUSTOM_CALL_DEPTH if custom else STOCK_CALL_DEPTH,
        handler_at=handler_at,
        regions=tuple(sorted(named)),
        echo_end_page=echo_end,
    )


# --- Streams ------------------------------------------------------------------


@dataclass(frozen=True)
class Chunk:
    """One run of bytes a stream writes to ARAM."""

    dest: int
    data: bytes

    @property
    def end(self) -> int:
        return self.dest + len(self.data)


@dataclass(frozen=True)
class Stream:
    """One upload stream, by the block ID that names it."""

    block: int
    #: Its entry in ``DATA_SPC_ptr``: a bus address, or a file row.
    address: int
    chunks: tuple[Chunk, ...]
    #: Where the engine starts once it is uploaded.
    jump: int
    #: Its bytes in the image, or the data file, headers and terminator
    #: included.
    size: int

    @property
    def in_file(self) -> bool:
        """Whether it is in the MSU-1 data file rather than the image."""
        return bool(self.address & FILE_ROW)


def read_stream(
    image: bytes, address: int, block: int, data: bytes | None = None
) -> Stream:
    """The stream at bus ``address`` of ``image``, or at a file row's offset
    in the MSU-1 data file's bytes ``data``; :class:`AudioError` for a file
    row without them."""
    if address & FILE_ROW:
        if data is None:
            raise AudioError(
                f"block ${block:02X} is in the MSU-1 data file (${address:06X}), "
                "which was not read"
            )
        image, start = data, address & (FILE_ROW - 1)
    else:
        start = rom_offset(address)
        if start is None:
            raise AudioError(f"block ${block:02X} points at ${address:06X}, not ROM")
    at = start
    chunks = []
    while True:
        if at + 4 > len(image):
            raise AudioError(f"block ${block:02X} runs past its file's end")
        size, dest = _word(image, at), _word(image, at + 2)
        at += 4
        if size == 0:
            return Stream(block, address, tuple(chunks), dest, at - start)
        if dest + size > ARAM_SIZE or at + size > len(image):
            raise AudioError(
                f"block ${block:02X}'s chunk of {size} bytes at ARAM ${dest:04X} "
                f"runs past ARAM or the image"
            )
        chunks.append(Chunk(dest, bytes(image[at : at + size])))
        at += size


@dataclass(frozen=True)
class Tables:
    """The 65816 side: the streams and the block sets that upload them."""

    #: By block ID, in ``DATA_SPC_ptr``'s order.
    streams: Mapping[int, Stream]
    #: ``DATA_spc_data_blocks``' rows, four slots each, ``$FF`` empty.
    rows: tuple[tuple[int, ...], ...]
    #: Each setting's row, for the settings the build's table has.
    row_of: Mapping[int, int]
    addresses: EngineAddresses

    def settings_of(self, row: int) -> list[int]:
        return [setting for setting, at in self.row_of.items() if at == row]

    @property
    def engine(self) -> Stream:
        """The stream the reset uploads."""
        return _engine_stream(self.streams, self.rows, self.row_of)

    @property
    def global_pack(self) -> int:
        """The global sample pack's block: the world map's first."""
        return self.row_blocks(self.row_of[EVENT_NAMES["map"]])[0]

    def row_blocks(self, row: int) -> list[int]:
        return [block for block in self.rows[row] if block != EMPTY]

    def kind(self, stream: Stream, chunk: Chunk) -> str:
        return self.addresses.kind(stream, chunk)

    def song_blocks(self) -> list[int]:
        """The blocks whose stream writes song pointers, in block order."""
        return [
            block
            for block, stream in self.streams.items()
            if any(self.kind(stream, c) == "song pointers" for c in stream.chunks)
        ]

    def aram(self) -> Aram:
        """Empty ARAM read by this engine's addresses."""
        return Aram(self.addresses)


def title_block(tables: Tables) -> int | None:
    """The block the reset's row sends after the engine's: under
    custom-audio the title's song and samples, or a project's Title set's
    stream in their place; ``None`` for the cartridge's row, whose engine
    stream holds them."""
    blocks = tables.row_blocks(tables.row_of[RESET])
    return blocks[1] if len(blocks) > 1 else None


def _engine_stream(streams, rows, row_of) -> Stream:
    return streams[next(b for b in rows[row_of[RESET]] if b != EMPTY)]


def read_tables(
    image: bytes,
    names: Mapping[str, int],
    engine_labels: Mapping[str, int],
    data: bytes | None = None,
) -> Tables:
    """The tables of ``image``, by the addresses of :data:`TABLE_LABELS` in
    ``names``, and the engine's addresses by its labels in ``engine_labels``
    (:func:`read_engine`); a file row's stream from ``data``, the MSU-1 data
    file beside the image (:func:`read_stream`)."""
    pointers = table(image, names, "DATA_SPC_ptr", "DATA_spc_data_blocks")
    streams = {}
    for at in range(0, len(pointers), 3):
        block = at + 1
        address = int.from_bytes(pointers[at : at + 3], "little")
        streams[block] = read_stream(image, address, block, data)
    data = table(image, names, "DATA_spc_data_blocks", "DATA_item_denial_table")
    rows = tuple(tuple(data[at : at + 4]) for at in range(0, len(data), 4))
    for row in rows:
        unknown = [block for block in row if block != EMPTY and block not in streams]
        if unknown:
            raise AudioError(f"block set {list(row)} names no stream ${unknown[0]:02X}")
    indexes = table(image, names, "DATA_spc_block_set_indexes", "CODE_set_level_music")
    row_of = {}
    # The first entry is the sentinel; the table is as long as the build's.
    for setting, index in enumerate(indexes[1:]):
        if index % 4 or index // 4 >= len(rows):
            raise AudioError(f"setting ${setting:02X} indexes no row: ${index:02X}")
        row_of[setting] = index // 4
    engine = read_engine(engine_labels, _engine_stream(streams, rows, row_of))
    return Tables(streams, rows, row_of, engine)


# --- ARAM ---------------------------------------------------------------------


@dataclass
class Aram:
    """ARAM as uploads leave it: each byte's value and the block that wrote
    it, ``None`` for a byte no upload wrote; read by the engine's
    ``addresses``."""

    addresses: EngineAddresses
    memory: bytearray = field(default_factory=lambda: bytearray(ARAM_SIZE))
    writer: list[int | None] = field(default_factory=lambda: [None] * ARAM_SIZE)

    def upload(self, stream: Stream) -> None:
        for chunk in stream.chunks:
            self.memory[chunk.dest : chunk.end] = chunk.data
            self.writer[chunk.dest : chunk.end] = [stream.block] * len(chunk.data)

    def byte(self, address: int) -> int:
        if not 0 <= address < ARAM_SIZE or self.writer[address] is None:
            raise AudioError(
                f"reads ARAM ${address & 0xFFFF:04X}, which no upload wrote"
            )
        return self.memory[address]

    def word(self, address: int) -> int:
        return self.byte(address) | self.byte(address + 1) << 8

    def written(self, address: int, size: int = 1) -> bool:
        return all(self.writer[at] is not None for at in range(address, address + size))

    def runs(self) -> list[tuple[int, int, int | None]]:
        """``(start, end, writer)`` for each run of one writer, ``end``
        exclusive, unwritten runs included."""
        runs = []
        start = 0
        for at in range(1, ARAM_SIZE + 1):
            if at == ARAM_SIZE or self.writer[at] != self.writer[start]:
                runs.append((start, at, self.writer[start]))
                start = at
        return runs


@dataclass(frozen=True)
class Upload:
    """One ``CODE_upload_music_data`` along a route."""

    setting: int
    row: int
    #: The blocks it sent, in slot order (:func:`send_order` is the order
    #: they arrive in); none when nothing differed.
    blocks: tuple[int, ...]


def send_order(blocks: Sequence[int]) -> tuple[int, ...]:
    """``blocks``, a row's changed blocks in slot order, in the order
    ``CODE_SPC700Upload`` sends them: the first, then the rest from the last
    back. ``CODE_upload_music_data`` lists the streams at ``$0000`` in slot
    order and counts them in ``$0C``; the upload starts with the first and,
    at each stream's end, takes the one at ``$0003`` plus three times the
    count it decrements, so a later block overwrites what an earlier one
    wrote."""
    return (*blocks[:1], *reversed(blocks[1:]))


def residency(tables: Tables, route: Sequence[int]) -> tuple[Aram, list[Upload]]:
    """ARAM after the settings of ``route``, from a cold start (WRAM cleared,
    so no last setting and no last row)."""
    aram = tables.aram()
    uploads = []
    last_index = 0
    loaded = [0, 0, 0, 0]
    for setting in route:
        if setting not in tables.row_of:
            raise AudioError(f"no music setting ${setting:02X}")
        row = tables.row_of[setting]
        if setting + 1 == last_index:
            uploads.append(Upload(setting, row, ()))
            continue
        last_index = setting + 1
        sent = []
        for slot, block in enumerate(tables.rows[row]):
            if block == loaded[slot]:
                continue
            loaded[slot] = block
            if block != EMPTY:
                sent.append(block)
        for block in send_order(sent):
            aram.upload(tables.streams[block])
        uploads.append(Upload(setting, row, tuple(sent)))
    return aram, uploads


def echo_size(delay: int) -> int:
    """The bytes of the echo buffer the DSP writes at echo delay ``delay``:
    2 KB a step, 4 bytes at 0."""
    return 0x800 * delay or 4


def echo_buffer(delay: int, end_page: int) -> tuple[int, int]:
    """``(start, end)`` of the echo buffer at echo delay ``delay``, ``end``
    exclusive (:func:`echo_size`): ``CODE_music_dsp_echo_commit`` sets ESA to
    ``end_page`` less 8 per EDL step. A stock song's end page is
    :attr:`EngineAddresses.echo_end_page`; under custom-audio a song may name
    any (:data:`OPTION_ECHO_END`)."""
    start = ((end_page - 8 * delay) & 0xFF) << 8
    return start, start + echo_size(delay)


def resident_echo(aram: Aram) -> dict[int, list[int]]:
    """The echo delays the songs resident in ``aram`` set, each with its
    songs; stale songs are left out."""
    found: dict[int, list[int]] = {}
    for song in SONG_IDS:
        walked, stale = resident_song(aram, song)
        if walked is None or stale:
            continue
        for delay in sorted(walked.echo_delays):
            found.setdefault(delay, []).append(song)
    return dict(sorted(found.items()))


def alone(tables: Tables, block: int) -> Aram:
    """ARAM with the engine stream, then ``block``'s, over it: where a music
    block's songs are read on their own."""
    aram = tables.aram()
    aram.upload(tables.engine)
    if block != tables.engine.block:
        aram.upload(tables.streams[block])
    return aram


def song_pointer(aram: Aram, song: int) -> int | None:
    """Song ``song``'s phrase list in ``aram``; ``None`` when no upload wrote
    its pointer, or wrote no song there."""
    at = aram.addresses.song_pointer_at(song)
    if not aram.written(at, 2) or aram.byte(at + 1) == 0:
        return None
    return aram.word(at)


def resident_song(aram: Aram, song: int) -> tuple[Song | None, str | None]:
    """Song ``song`` in ``aram`` and, when it is stale, why: a pointer an
    earlier block left over data a later one wrote, read as a song (its
    bytes from another block than the pointer's) or not readable at all."""
    pointer = aram.addresses.song_pointer_at(song)
    try:
        walked = walk_song(aram, song)
    except AudioError as error:
        return None, f"pointer by ${aram.writer[pointer]:02X}, unreadable: {error}"
    if walked is None:
        return None, None
    writers = {aram.writer[at] for at in walked.reached} - {aram.writer[pointer]}
    if writers:
        return walked, (
            f"pointer by ${aram.writer[pointer]:02X}, data by "
            + " ".join(f"${w:02X}" for w in sorted(writers))
        )
    return walked, None


# --- Songs --------------------------------------------------------------------


@dataclass(frozen=True)
class Event:
    """One item of a track: a duration (with its optional gate and velocity
    byte), a note, or a command and its operands."""

    address: int
    kind: str
    data: bytes


@dataclass
class Song:
    """A song as its phrase list reaches it."""

    id: int
    address: int
    #: ``(address, kind, value)``: ``pattern`` and its pointer, ``loop`` and
    #: its count and target, ``end``.
    phrases: list[tuple[int, str, tuple[int, ...]]] = field(default_factory=list)
    #: Each pattern's eight track pointers, 0 for a voice it leaves silent.
    patterns: dict[int, tuple[int, ...]] = field(default_factory=dict)
    tracks: dict[int, list[Event]] = field(default_factory=dict)
    subroutines: dict[int, list[Event]] = field(default_factory=dict)
    #: Every ARAM byte it reaches.
    reached: set[int] = field(default_factory=set)
    #: Instruments ``$E0`` selects below ``$80``, and row 0 when a voice keys
    #: a note before its first ``$E0`` (:func:`plays_row_zero`); ``$E0``
    #: operands from ``$80`` and drum notes, which add the drum base; the drum
    #: bases ``$FA`` sets, with the 0 a song starts at.
    instruments: set[int] = field(default_factory=set)
    drums: set[int] = field(default_factory=set)
    drum_bases: set[int] = field(default_factory=lambda: {0})
    #: The echo delays ``$F7`` sets.
    echo_delays: set[int] = field(default_factory=set)

    def instruments_used(self) -> set[int]:
        found = set(self.instruments)
        for drum in self.drums:
            found |= {(drum - DRUMS + base) & 0xFF for base in self.drum_bases}
        return found


def walk_song(aram: Aram, song: int) -> Song | None:
    """Song ``song`` as resident in ``aram``, ``None`` when it has none.

    Every pattern a phrase list reaches, and every track to its end: a pattern
    ends when one voice's track does, so the bytes a longer track has past
    that point count as reached."""
    address = song_pointer(aram, song)
    if address is None:
        return None
    found = Song(song, address)
    pending = [address]
    seen: set[int] = set()
    while pending:
        at = pending.pop()
        while at not in seen:
            seen.add(at)
            word = aram.word(at)
            found.reached |= {at, at + 1}
            if word >> 8:
                found.phrases.append((at, "pattern", (word,)))
                _pattern(aram, found, word)
                at += 2
                continue
            if word == 0:
                found.phrases.append((at, "end", ()))
                break
            # $00nn then a target: CODE_music_global_loop_dbnz jumps back while
            # its count lasts, and a count past $80 never runs out.
            target = aram.word(at + 2)
            found.reached |= {at + 2, at + 3}
            found.phrases.append((at, "loop", (word, target)))
            pending.append(target)
            at += 4
            if word > 0x80:
                # The $0000 that closes the list after it is never read, and
                # counts with the list all the same.
                if aram.written(at, 2) and aram.word(at) == 0:
                    found.phrases.append((at, "end", ()))
                    found.reached |= {at, at + 1}
                break
    found.phrases.sort()
    if plays_row_zero(found, *play_order(aram, found)):
        found.instruments.add(0)
    return found


#: The most patterns :func:`play_order` writes out before it calls a phrase
#: list unreadable.
PLAY_ORDER_LIMIT = 0x10000


def play_order(aram: Aram, song: Song) -> tuple[list[int], int | None]:
    """The patterns ``song`` plays, by address, in order, and the entry of
    that list it loops back to, ``None`` when it ends.

    As ``CODE_music_voice_block_load`` reads the phrase list: one loop counter
    for the song, 0 at its start. A loop reloads it from its count once it has
    run out and jumps while it lasts, so a count ``n`` up to ``$80`` plays the
    body ``n + 1`` times and a count past ``$80`` never runs out. Loops are
    written out, and the repeat is the shortest that plays the same."""
    order: list[int] = []
    seen: dict[tuple[int, int], int] = {}
    at, counter = song.address, 0
    while (at, counter) not in seen:
        if len(order) > PLAY_ORDER_LIMIT:
            raise AudioError(
                f"song ${song.id:02X}: its phrase list at ${song.address:04X} plays "
                f"more than {PLAY_ORDER_LIMIT:,} patterns without repeating"
            )
        seen[at, counter] = len(order)
        word = aram.word(at)
        at += 2
        if word >> 8:
            order.append(word)
            continue
        if word == 0:
            return order, None
        counter = (counter - 1) & 0xFF
        if counter & 0x80:
            counter = word
        target = aram.word(at)
        at += 2
        if counter:
            at = target
    loop = seen[at, counter]
    while loop and order[loop - 1] == order[-1]:
        order.pop()
        loop -= 1
    tail = order[loop:]
    for period in range(1, len(tail)):
        if len(tail) % period == 0 and tail == tail[:period] * (len(tail) // period):
            del order[loop + period :]
            break
    return order, loop


def plays_row_zero(song: Song, order: Sequence[int], loop: int | None) -> bool:
    """Whether a voice keys a note under instrument row 0: a song starts every
    voice on it, and ``CODE_music_voice_header_apply`` sets it again at each
    pattern for a voice still on it. Each track is read to its end."""
    current = [0] * 8

    def play(events: list[Event], voice: int) -> bool:
        for event in events:
            byte = event.data[0]
            if event.kind == "command" and byte == SET_INSTRUMENT:
                current[voice] = event.data[1]
            elif event.kind == "command" and byte == CALL_SUBROUTINE:
                target = event.data[1] | event.data[2] << 8
                if play(song.subroutines[target], voice):
                    return True
            elif event.kind == "note" and byte >= DRUMS:
                current[voice] = byte
            elif event.kind == "note" and byte in NOTES and not current[voice]:
                return True
        return False

    # A second pass from the loop entry starts every voice on the instrument
    # each later pass starts it on.
    rounds = [*order, *order[loop:]] if loop is not None else order
    return any(
        play(song.tracks[track], voice)
        for pattern in rounds
        for voice, track in enumerate(song.patterns[pattern])
        if track >> 8
    )


def _pattern(aram: Aram, song: Song, address: int) -> None:
    if address in song.patterns:
        return
    voices = tuple(aram.word(address + 2 * voice) for voice in range(8))
    song.patterns[address] = voices
    song.reached |= set(range(address, address + 16))
    for track in voices:
        if track >> 8 and track not in song.tracks:
            song.tracks[track] = _track(aram, song, track, depth=0)


def _track(aram: Aram, song: Song, address: int, depth: int) -> list[Event]:
    """The events from ``address`` to its end, ``depth`` subroutine calls
    deep."""
    events = []
    at = address
    while True:
        byte = aram.byte(at)
        if byte == 0:
            events.append(Event(at, "end", b"\x00"))
            song.reached.add(at)
            return events
        if byte < 0x80:
            # A duration, then a gate and velocity byte when one below $80
            # follows (CODE_music_voice_note_decode).
            size = 2 if aram.byte(at + 1) < 0x80 else 1
            events.append(Event(at, "duration", _bytes(aram, at, size)))
            song.reached |= set(range(at, at + size))
            at += size
            if size == 2 and aram.byte(at) < 0x80:
                raise AudioError(
                    f"song ${song.id:02X}: ${aram.byte(at):02X} at ${at:04X} after a "
                    f"duration and its gate byte, where a note or command belongs"
                )
            continue
        if byte < FIRST_COMMAND:
            events.append(Event(at, "note", bytes([byte])))
            song.reached.add(at)
            if byte >= DRUMS:
                song.drums.add(byte)
            at += 1
            continue
        size = 1 + _operands(aram, byte, at, song.id)
        data = _bytes(aram, at, size)
        events.append(Event(at, "command", data))
        song.reached |= set(range(at, at + size))
        if byte == SET_INSTRUMENT:
            target = song.instruments if data[1] < 0x80 else song.drums
            target.add(data[1])
        elif byte == ECHO_PARAMS:
            song.echo_delays.add(data[1])
        elif byte == SET_DRUM_BASE:
            song.drum_bases.add(data[1])
        elif byte == CALL_SUBROUTINE:
            if depth == aram.addresses.call_depth:
                raise AudioError(
                    f"song ${song.id:02X}: a subroutine call at ${at:04X} inside a "
                    f"subroutine {depth} call(s) deep, which overwrites the return "
                    "the engine keeps"
                )
            target = data[1] | data[2] << 8
            if target not in song.subroutines:
                song.subroutines[target] = []
                song.subroutines[target] = _track(aram, song, target, depth + 1)
        at += size


def _operands(aram: Aram, command: int, at: int, song: int) -> int:
    """``command``'s operand count, read from the engine's table once its
    handler is the one the engine's commands (:data:`HANDLERS`,
    :data:`CUSTOM_HANDLERS`) confirm."""
    commands = aram.addresses.commands
    if command not in commands:
        raise AudioError(
            f"song ${song:02X}: command ${command:02X} at ${at:04X} is past the "
            f"engine's handler table"
        )
    index = command - FIRST_COMMAND
    handler = aram.word(aram.addresses.handlers + 2 * index)
    count = aram.byte(aram.addresses.counts + index)
    expected = aram.addresses.handler_at[command], commands[command][1]
    if (handler, count) != expected:
        name, operands = commands[command]
        raise AudioError(
            f"command ${command:02X}'s handler is ${handler:04X} with {count} "
            f"operands in the engine's tables, not {name} with {operands}, which "
            f"this reader was read against"
        )
    return count


def _bytes(aram: Aram, at: int, size: int) -> bytes:
    return bytes(aram.byte(at + n) for n in range(size))


# --- Sound effects --------------------------------------------------------------


@dataclass
class Sfx:
    """A sound effect's script, which runs straight to its end."""

    id: int
    address: int
    events: list[Event] = field(default_factory=list)
    #: The SFX instruments ``$E0`` selects.
    instruments: set[int] = field(default_factory=set)

    @property
    def reached(self) -> set[int]:
        return {e.address + n for e in self.events for n in range(len(e.data))}


def sfx_pointer(aram: Aram, sfx: int) -> int:
    return aram.word(aram.addresses.sfx_pointer_at(sfx))


def chained(aram: Aram, sfx: int) -> int:
    """The sound ``DATA_sfx_chain_table`` starts with ``sfx``, 0 for none."""
    return aram.byte(aram.addresses.chain_at(sfx))


def walk_sfx(aram: Aram, sfx: int) -> Sfx | None:
    """Sound ``sfx``'s script as ``CODE_sfx_script_step`` reads it, ``None``
    for an ID whose pointer is ``$0000``: no script, and the engine would read
    its own zero page."""
    if sfx not in SFX_IDS:
        raise AudioError(f"no sound ID ${sfx:02X}")
    found = Sfx(sfx, sfx_pointer(aram, sfx))
    if found.address == 0:
        return None
    at = found.address
    while True:
        byte = aram.byte(at)
        if byte == 0:
            found.events.append(Event(at, "end", b"\x00"))
            return found
        if byte < 0x80:
            # A duration, then up to two volume bytes below $80 (left, right).
            size = 1
            while size < 3 and aram.byte(at + size) < 0x80:
                size += 1
            found.events.append(Event(at, "duration", _bytes(aram, at, size)))
            at += size
            byte = aram.byte(at)
            if byte < 0x80:
                raise AudioError(
                    f"sound ${sfx:02X}: ${byte:02X} at ${at:04X} after a duration and "
                    f"two volumes, where a note or command belongs"
                )
        if byte == SFX_SET_INSTRUMENT:
            data = _bytes(aram, at, 2)
            found.instruments.add(data[1])
            kind = "command"
        elif byte == SFX_PITCH_SLIDE:
            data, kind = _bytes(aram, at, 4), "command"
        elif byte == SFX_KEY_ON_PITCHED:
            data, kind = _bytes(aram, at, 5), "command"
        elif byte in SFX_NOTES:
            data, kind = bytes([byte]), "note"
        else:
            raise AudioError(
                f"sound ${sfx:02X}: ${byte:02X} at ${at:04X} is no note and none of "
                f"the script's commands"
            )
        found.events.append(Event(at, kind, data))
        at += len(data)


# --- Samples ------------------------------------------------------------------


def sample_size(aram: Aram, start: int) -> int:
    """The bytes of the BRR sample at ``start``, through the block whose
    header ends it."""
    at = start
    while not aram.byte(at) & 1:
        at += BRR_BLOCK
    return at + BRR_BLOCK - start


def directory_entries(aram: Aram) -> dict[int, int]:
    """Each directory entry an upload wrote, and its sample's start."""
    return {
        entry: aram.word(aram.addresses.entry_at(entry))
        for entry in aram.addresses.entries
        if aram.written(aram.addresses.entry_at(entry), 4)
    }


def entry_runs(aram: Aram, entries: Iterable[int]) -> list[tuple[int, int]]:
    """The ``(start, end)`` runs of each of the directory entries ``entries``
    and of its sample."""
    found = []
    for entry in entries:
        at = aram.addresses.entry_at(entry)
        start = aram.word(at)
        found += [(at, at + 4), (start, start + sample_size(aram, start))]
    return found


def selected_entry(aram: Aram, table: int, row: int) -> int | None:
    """The directory entry record ``row`` of the instrument table at
    ``table`` plays, ``None`` for noise."""
    source = aram.byte(table + INSTRUMENT_SIZE * row)
    return None if source & NOISE else source


@dataclass(frozen=True)
class SampleUse:
    """Which resident directory entries what is resident selects."""

    #: Entry -> what selects it: ``song $07``, ``sound $3A``, ``voice 7``.
    selected: Mapping[int, tuple[str, ...]]
    #: Songs left out as :func:`resident_song` finds them stale, by ID.
    stale: Mapping[int, str]


def sample_use(aram: Aram) -> SampleUse:
    """The directory entries the resident songs, sound effects and voice-7
    presets select. A drum's instrument is counted under every drum base its
    song sets, so an entry left out is selected by none of them."""
    selected: dict[int, list[str]] = {}
    stale = {}

    def select(instrument_table: int, instrument: int, by: str) -> None:
        entry = selected_entry(aram, instrument_table, instrument)
        if entry is not None:
            selected.setdefault(entry, []).append(by)

    for song in SONG_IDS:
        walked, reason = resident_song(aram, song)
        if reason is not None:
            stale[song] = reason
        elif walked is not None:
            for instrument in sorted(walked.instruments_used()):
                select(aram.addresses.instruments, instrument, f"song ${song:02X}")
    for sfx in SFX_IDS:
        script = walk_sfx(aram, sfx)
        for instrument in sorted(script.instruments if script else ()):
            select(aram.addresses.sfx_instruments, instrument, f"sound ${sfx:02X}")
    for preset in range(VOICE7_PRESET_COUNT):
        select(aram.addresses.voice7_presets, preset, "voice 7")
    return SampleUse(
        {entry: tuple(dict.fromkeys(by)) for entry, by in selected.items()}, stale
    )


# --- What nothing reaches -----------------------------------------------------


def row_routes(tables: Tables) -> list[list[int]]:
    """A route to each block-set row: the reset, then the world map, then the
    row's first setting, cut where the row is reached; none for a row no
    setting names, such as a project's song that no setting plays."""
    routes = []
    for row in range(len(tables.rows)):
        route: list[int] = []
        if not tables.settings_of(row):
            routes.append(route)
            continue
        for setting in (*custom_songs.TO_MAP, tables.settings_of(row)[0]):
            route.append(setting)
            if tables.row_of[setting] == row:
                break
        routes.append(route)
    return routes


def unselected_samples(
    tables: Tables, routes: Iterable[Sequence[int]]
) -> dict[tuple[int, int], tuple[int, tuple[int, ...]]]:
    """The samples no entry pointing at them is selected for after any of
    ``routes``, where they are resident: ``(block, start)`` -> ``(size,
    entries)``. An entry whose sample start another block wrote is stale and
    left out (:func:`sample_use` says what selects)."""
    resident: dict[tuple[int, int], tuple[int, set[int]]] = {}
    used: set[tuple[int, int]] = set()
    for route in routes:
        aram, _ = residency(tables, route)
        selected = sample_use(aram).selected
        for entry, start in directory_entries(aram).items():
            if start == 0xFFFF or not aram.written(start):
                continue
            writer = aram.writer[start]
            if aram.writer[aram.addresses.entry_at(entry)] != writer:
                continue
            key = (writer, start)
            size, entries = resident.setdefault(key, (sample_size(aram, start), set()))
            entries.add(entry)
            if entry in selected:
                used.add(key)
    return {
        key: (size, tuple(sorted(entries)))
        for key, (size, entries) in sorted(resident.items())
        if key not in used
    }


def runs_of(addresses: Iterable[int]) -> list[tuple[int, int]]:
    """``(start, end)`` runs of ``addresses``, ``end`` exclusive."""
    runs: list[tuple[int, int]] = []
    for at in sorted(set(addresses)):
        if runs and runs[-1][1] == at:
            runs[-1] = (runs[-1][0], at + 1)
        else:
            runs.append((at, at + 1))
    return runs


def songs_of(tables: Tables, block: int) -> list[Song]:
    """The songs ``block`` carries, read over the engine: those whose
    pointers it writes to its own data. A project song's stream also points
    at songs kept from the world map, which are the world map block's, and
    points the IDs it keeps no song for at its own song, which is listed
    under each (:func:`yi_tools.audio_songs.upload_stream`)."""
    aram = alone(tables, block)
    stream = tables.streams[block]
    pointers = [c for c in stream.chunks if tables.kind(stream, c) == "song pointers"]
    songs = []
    for song in SONG_IDS:
        at = aram.addresses.song_pointer_at(song)
        if any(c.dest <= at and at + 2 <= c.end for c in pointers):
            address = song_pointer(aram, song)
            if address is not None and aram.writer[address] != block:
                continue
            walked = walk_song(aram, song)
            if walked is not None:
                songs.append(walked)
    return songs


def unreached_song_data(tables: Tables, block: int) -> list[tuple[int, int]]:
    """The runs of ``block``'s song data that no song it points at reaches."""
    stream = tables.streams[block]
    data = {
        at
        for chunk in stream.chunks
        if tables.kind(stream, chunk) == SONG_DATA
        for at in range(chunk.dest, chunk.end)
    }
    for song in songs_of(tables, block):
        data -= song.reached
    return runs_of(data)


def sfx_reach(aram: Aram) -> dict[int, set[int]]:
    """Each sound ID's script bytes, none for one without a script."""
    scripts = {sfx: walk_sfx(aram, sfx) for sfx in SFX_IDS}
    return {sfx: script.reached if script else set() for sfx, script in scripts.items()}


def reachable_sfx(aram: Aram) -> set[int]:
    """The IDs port 3 may start, and those the chain table starts with them."""
    found = set(PORT_SFX_IDS)
    pending = list(found)
    while pending:
        then = chained(aram, pending.pop())
        if then and then not in found:
            found.add(then)
            pending.append(then)
    return found


def never_written(tables: Tables) -> list[tuple[int, int]]:
    """The ARAM runs from the engine's start (``CODE_spc_engine_boot``) that no
    stream writes."""
    start = tables.addresses.boot
    written = bytearray(ARAM_SIZE)
    for stream in tables.streams.values():
        for chunk in stream.chunks:
            written[chunk.dest : chunk.end] = b"\x01" * len(chunk.data)
    return runs_of(at for at in range(start, ARAM_SIZE) if not written[at])


def own_samples(tables: Tables) -> Iterator[tuple[int, int, bytes, int]]:
    """Every sample a stream's own directory points into its own sample
    chunks: ``(block, entry, bytes, loop offset)``, the offset from the
    sample's start to where its entry loops."""
    for block, stream in tables.streams.items():
        aram = tables.aram()
        aram.upload(stream)
        samples = [c for c in stream.chunks if tables.kind(stream, c) == SAMPLES]
        for entry, start in directory_entries(aram).items():
            if any(c.dest <= start < c.end for c in samples):
                size = sample_size(aram, start)
                data = bytes(aram.memory[start : start + size])
                loop = aram.word(aram.addresses.entry_at(entry) + 2) - start
                yield block, entry, data, loop


def stream_samples(tables: Tables) -> dict[tuple[int, int], bytes]:
    """:func:`own_samples`' bytes, by ``(block, entry)``."""
    return {(block, entry): data for block, entry, data, _ in own_samples(tables)}


def unreached_sample_bytes(tables: Tables, block: int) -> list[tuple[int, int]]:
    """The runs of ``block``'s sample chunks that no sample its own directory
    points at covers."""
    stream = tables.streams[block]
    aram = tables.aram()
    aram.upload(stream)
    left = {
        at
        for chunk in stream.chunks
        if tables.kind(stream, chunk) == SAMPLES
        for at in range(chunk.dest, chunk.end)
    }
    for start in directory_entries(aram).values():
        if start in left:
            left -= set(range(start, start + sample_size(aram, start)))
    return runs_of(left)


#: The shortest repeated start of a chunk :func:`repeated_chunks` reports,
#: and the shortest whole chunk.
REPEAT_MIN = 256
REPEAT_WHOLE_MIN = 16


def repeated_chunks(tables: Tables) -> list[tuple[int, int, int, int]]:
    """Chunks that start with bytes an earlier stream of ``DATA_SPC_ptr``
    writes at the same ARAM address: ``(block, dest, size, earlier block)``
    for the earlier stream with the longest such start, when that is a whole
    chunk of :data:`REPEAT_WHOLE_MIN` bytes or more, or :data:`REPEAT_MIN`
    bytes or more of one."""
    found = []
    blocks = list(tables.streams)
    for index, block in enumerate(blocks):
        for chunk in tables.streams[block].chunks:
            best, same = 0, None
            for earlier in blocks[:index]:
                for other in tables.streams[earlier].chunks:
                    if not other.dest <= chunk.dest < other.end:
                        continue
                    theirs = other.data[chunk.dest - other.dest :]
                    size = 0
                    while size < min(len(theirs), len(chunk.data)) and (
                        theirs[size] == chunk.data[size]
                    ):
                        size += 1
                    if size > best:
                        best, same = size, earlier
            whole = best == len(chunk.data) >= REPEAT_WHOLE_MIN
            if same is not None and (whole or best >= REPEAT_MIN):
                found.append((block, chunk.dest, best, same))
    return found


def duplicate_samples(tables: Tables) -> list[tuple[tuple[int, int], ...]]:
    """Groups of stream samples with the same bytes, each group in block and
    entry order. A directory pointing two entries at one sample is not a
    duplicate: each sample counts once per stream."""
    by_bytes: dict[bytes, list[tuple[int, int]]] = {}
    for (block, entry), data in stream_samples(tables).items():
        keys = by_bytes.setdefault(data, [])
        if not any(other == block for other, _ in keys):
            keys.append((block, entry))
    return sorted(tuple(keys) for keys in by_bytes.values() if len(keys) > 1)


# --- Text ---------------------------------------------------------------------


def hex_span(start: int, end: int) -> str:
    """``$start-$last`` of a run whose ``end`` is exclusive."""
    return f"${start:04X}-${end - 1:04X}"


def hex_ids(ids: Iterable[int]) -> str:
    """``ids`` ascending, as ``$XX`` each."""
    return " ".join(f"${i:02X}" for i in sorted(ids))


def _word(data: bytes | bytearray, at: int) -> int:
    return data[at] | data[at + 1] << 8
