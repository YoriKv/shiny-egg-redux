"""The ctypes mirrors of MesenCore's headers: its enums, its structures and
the constants that go with them. Importing this loads no library.

Every structure here is transcribed from the headers of the commit
``packaging/mesen-pin.json`` names, and its size and offsets are held against a
probe compiled from those headers (:mod:`yi_tools.emu.layout`). A header
describes a binary only when it is that binary's source, so a core built from
another revision is not supported.
"""

from __future__ import annotations

import ctypes
from enum import IntEnum


class MemoryType(IntEnum):
    """The entries of ``Core/Shared/MemoryType.h`` this package reads.

    Ordinals, not an API: :func:`~yi_tools.emu.core.verify_memory_sizes`
    checks the ones the SNES fixes against a loaded core, so a shifted enum
    fails at load instead of reading one memory and calling it another.
    """

    #: The 65816's 24-bit bus, mirrors and registers included.
    SNES_MEMORY = 0
    #: The SPC700's own bus, ARAM with its I/O page and IPL ROM.
    SPC_MEMORY = 1
    #: The SuperFX's own bus, as the GSU addresses it.
    GSU_MEMORY = 4
    #: The cartridge image, by file offset.
    SNES_PRG_ROM = 14
    #: 128 KB: ``$7E:0000`` is 0, ``$7F:0000`` is ``$10000``.
    SNES_WORK_RAM = 15
    SNES_SAVE_RAM = 16
    SNES_VIDEO_RAM = 17
    SNES_SPRITE_RAM = 18
    SNES_CG_RAM = 19
    SNES_REGISTER = 20
    #: The SPC700's 64 KB, ARAM: the sound engine, songs and samples.
    SPC_RAM = 21
    #: The S-DSP's 128 registers, as ``$F2``/``$F3`` address them.
    SPC_DSP_REGISTERS = 23
    #: The SuperFX cartridge RAM, ``$70:0000`` upward on the 65816's bus.
    GSU_WORK_RAM = 28


#: What the SNES fixes, and therefore what a correctly numbered enum reports.
EXPECTED_SIZES = {
    MemoryType.SNES_WORK_RAM: 0x20000,
    MemoryType.SNES_VIDEO_RAM: 0x10000,
    MemoryType.SNES_SPRITE_RAM: 0x220,
    MemoryType.SNES_CG_RAM: 0x200,
    MemoryType.SPC_RAM: 0x10000,
    MemoryType.SPC_DSP_REGISTERS: 0x80,
}

#: Short names for the memories, as the CLI and :func:`memory_type` take them.
MEMORY_NAMES = {
    "bus": MemoryType.SNES_MEMORY,
    "gsubus": MemoryType.GSU_MEMORY,
    "rom": MemoryType.SNES_PRG_ROM,
    "wram": MemoryType.SNES_WORK_RAM,
    "sram": MemoryType.SNES_SAVE_RAM,
    "vram": MemoryType.SNES_VIDEO_RAM,
    "oam": MemoryType.SNES_SPRITE_RAM,
    "cgram": MemoryType.SNES_CG_RAM,
    "gsuram": MemoryType.GSU_WORK_RAM,
    "aram": MemoryType.SPC_RAM,
    "dsp": MemoryType.SPC_DSP_REGISTERS,
}


def memory_type(name: str | MemoryType) -> MemoryType:
    if isinstance(name, MemoryType):
        return name
    try:
        return MEMORY_NAMES[name.lower()]
    except KeyError:
        raise ValueError(
            f"unknown memory {name!r}; one of {', '.join(MEMORY_NAMES)}"
        ) from None


class CpuType(IntEnum):
    """``Core/Shared/CpuType.h``: the processors a SuperFX cartridge has."""

    SNES = 0
    SPC = 1
    GSU = 4


#: The trace log's row format per CPU, each led by its CPU's tag
#: (:mod:`yi_tools.emu.trace` reads the rows back).
DEFAULT_FORMATS = {
    CpuType.SNES: "65816 [Disassembly][EffectiveAddress] [Align,52] "
    "A:[A,4h] X:[X,4h] Y:[Y,4h] S:[SP,4h] D:[D,4h] DB:[DB,2h] P:[P,h] "
    "V:[Scanline,3] H:[HClock,4] F:[FrameCount]",
    CpuType.GSU: "GSU [Disassembly][EffectiveAddress] [Align,44] "
    + " ".join(f"R{i}:[R{i},4h]" for i in range(16))
    + " SFR:[SFR,h]",
    CpuType.SPC: "SPC [Disassembly][EffectiveAddress] [Align,40] "
    "A:[A,2h] X:[X,2h] Y:[Y,2h] S:[SP,2h] P:[P,h]",
}


class StepType(IntEnum):
    """``StepType`` in ``Core/Debugger/DebugTypes.h``."""

    INSTRUCTION = 0
    PPU_FRAME = 6
    SPECIFIC_SCANLINE = 7


#: ``EmulationFlags`` in ``Core/Shared/SettingTypes.h``.
FLAG_MAXIMUM_SPEED = 0x04
FLAG_CONSOLE_MODE = 0x10

#: ``ControllerType::SnesController`` and ``RamState::AllZeros``.
CONTROLLER_SNES = 1
RAM_ALL_ZEROS = 1

#: ``ConsoleNotificationType`` entries (``Core/Shared/Interfaces/
#: INotificationListener.h``), ordinals like :class:`MemoryType`: the end of
#: each emulated frame, on the emulation thread, and a picture for the
#: software renderer, on the render thread. ``CodeBreak`` is every stop in
#: the debugger, on the thread that stopped, a :class:`BreakEvent` its
#: parameter.
NOTIFY_CODE_BREAK = 5
NOTIFY_PPU_FRAME_DONE = 7
NOTIFY_REFRESH_SOFTWARE_RENDERER = 22
#: ``void(int type, void* parameter)``, as ``RegisterNotificationCallback``
#: takes it.
NOTIFICATION_CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p)


class CpuState(ctypes.Structure):
    """``SnesCpuState`` (``Core/SNES/SnesCpuTypes.h``). ``BaseState`` is empty."""

    _fields_ = (
        ("cycle_count", ctypes.c_uint64),
        ("a", ctypes.c_uint16),
        ("x", ctypes.c_uint16),
        ("y", ctypes.c_uint16),
        ("sp", ctypes.c_uint16),
        ("d", ctypes.c_uint16),
        ("pc", ctypes.c_uint16),
        ("k", ctypes.c_uint8),
        ("dbr", ctypes.c_uint8),
        ("ps", ctypes.c_uint8),
        ("emulation_mode", ctypes.c_bool),
        ("nmi_flag_counter", ctypes.c_uint8),
        ("irq_lock", ctypes.c_bool),
        ("need_nmi", ctypes.c_bool),
        ("irq_source", ctypes.c_uint8),
        ("prev_irq_source", ctypes.c_uint8),
        ("stop_state", ctypes.c_uint8),
    )

    @property
    def address(self) -> int:
        """The 24-bit program counter."""
        return (self.k << 16) | self.pc

    @address.setter
    def address(self, value: int) -> None:
        self.pc = value & 0xFFFF
        self.k = (value >> 16) & 0xFF

    def __repr__(self) -> str:
        return (
            f"CpuState(pc=${self.address:06X} a=${self.a:04X} x=${self.x:04X} "
            f"y=${self.y:04X} sp=${self.sp:04X} d=${self.d:04X} db=${self.dbr:02X} "
            f"p=${self.ps:02X})"
        )


class GsuFlags(ctypes.Structure):
    """``GsuFlags`` (``Core/SNES/Coprocessors/GSU/GsuTypes.h``): the SFR bits."""

    _fields_ = tuple(
        (name, ctypes.c_bool)
        for name in (
            "zero",
            "carry",
            "sign",
            "overflow",
            "running",
            "rom_read_pending",
            "alt1",
            "alt2",
            "imm_low",
            "imm_high",
            "prefix",
            "irq",
        )
    )


class GsuPixelCache(ctypes.Structure):
    _fields_ = (
        ("x", ctypes.c_uint8),
        ("y", ctypes.c_uint8),
        ("pixels", ctypes.c_uint8 * 8),
        ("valid_bits", ctypes.c_uint8),
    )


class GsuState(ctypes.Structure):
    """``GsuState`` (``Core/SNES/Coprocessors/GSU/GsuTypes.h``): the SuperFX."""

    _fields_ = (
        ("cycle_count", ctypes.c_uint64),
        ("r", ctypes.c_uint16 * 16),
        ("sfr", GsuFlags),
        ("register_latch", ctypes.c_uint8),
        ("program_bank", ctypes.c_uint8),
        ("rom_bank", ctypes.c_uint8),
        ("ram_bank", ctypes.c_uint8),
        ("irq_disabled", ctypes.c_bool),
        ("high_speed_mode", ctypes.c_bool),
        ("clock_select", ctypes.c_bool),
        ("backup_ram_enabled", ctypes.c_bool),
        ("screen_base", ctypes.c_uint8),
        ("color_gradient", ctypes.c_uint8),
        ("plot_bpp", ctypes.c_uint8),
        ("screen_height", ctypes.c_uint8),
        ("gsu_ram_access", ctypes.c_bool),
        ("gsu_rom_access", ctypes.c_bool),
        ("cache_base", ctypes.c_uint16),
        ("plot_transparent", ctypes.c_bool),
        ("plot_dither", ctypes.c_bool),
        ("color_high_nibble", ctypes.c_bool),
        ("color_freeze_high", ctypes.c_bool),
        ("obj_mode", ctypes.c_bool),
        ("color_reg", ctypes.c_uint8),
        ("src_reg", ctypes.c_uint8),
        ("dest_reg", ctypes.c_uint8),
        ("rom_read_buffer", ctypes.c_uint8),
        ("rom_delay", ctypes.c_uint8),
        ("program_read_buffer", ctypes.c_uint8),
        ("ram_write_address", ctypes.c_uint16),
        ("ram_write_value", ctypes.c_uint8),
        ("ram_delay", ctypes.c_uint8),
        ("ram_address", ctypes.c_uint16),
        ("primary_cache", GsuPixelCache),
        ("secondary_cache", GsuPixelCache),
    )

    @property
    def address(self) -> int:
        """PBR:R15, the 24-bit program counter."""
        return (self.program_bank << 16) | self.r[15]

    def __repr__(self) -> str:
        regs = " ".join(f"r{i}=${v:04X}" for i, v in enumerate(self.r))
        return f"GsuState(pbr=${self.program_bank:02X} {regs})"


class Mode7Config(ctypes.Structure):
    """``Mode7Config`` (``Core/SNES/SnesPpuTypes.h``)."""

    _fields_ = (
        ("matrix", ctypes.c_int16 * 4),
        ("hscroll", ctypes.c_int16),
        ("vscroll", ctypes.c_int16),
        ("center_x", ctypes.c_int16),
        ("center_y", ctypes.c_int16),
        ("value_latch", ctypes.c_uint8),
        ("large_map", ctypes.c_bool),
        ("fill_with_tile0", ctypes.c_bool),
        ("horizontal_mirroring", ctypes.c_bool),
        ("vertical_mirroring", ctypes.c_bool),
        ("hscroll_latch", ctypes.c_int16),
        ("vscroll_latch", ctypes.c_int16),
    )


class LayerConfig(ctypes.Structure):
    """``LayerConfig``: one background's BGnSC, its BGnNBA nibble, its scroll
    and its BGMODE tile-size bit. The addresses are VRAM word addresses."""

    _fields_ = (
        ("tilemap_address", ctypes.c_uint16),
        ("chr_address", ctypes.c_uint16),
        ("hscroll", ctypes.c_uint16),
        ("vscroll", ctypes.c_uint16),
        ("double_width", ctypes.c_bool),
        ("double_height", ctypes.c_bool),
        ("large_tiles", ctypes.c_bool),
    )


class WindowConfig(ctypes.Structure):
    """``WindowConfig``: one window's edges and the layers it masks."""

    _fields_ = (
        ("active_layers", ctypes.c_bool * 6),
        ("inverted_layers", ctypes.c_bool * 6),
        ("left", ctypes.c_uint8),
        ("right", ctypes.c_uint8),
    )


class PpuState(ctypes.Structure):
    """``SnesPpuState`` (``Core/SNES/SnesPpuTypes.h``): the PPU's registers as
    the core holds them, decoded. ``BaseState`` is empty; the enums are
    ``int``."""

    _fields_ = (
        ("cycle", ctypes.c_uint16),
        ("scanline", ctypes.c_uint16),
        ("hclock", ctypes.c_uint16),
        ("frame_count", ctypes.c_uint32),
        ("forced_blank", ctypes.c_bool),
        ("screen_brightness", ctypes.c_uint8),
        ("mode7", Mode7Config),
        ("bg_mode", ctypes.c_uint8),
        ("mode1_bg3_priority", ctypes.c_bool),
        ("main_screen_layers", ctypes.c_uint8),
        ("sub_screen_layers", ctypes.c_uint8),
        ("layers", LayerConfig * 4),
        ("window", WindowConfig * 2),
        ("mask_logic", ctypes.c_int32 * 6),
        ("window_mask_main", ctypes.c_bool * 5),
        ("window_mask_sub", ctypes.c_bool * 5),
        ("vram_address", ctypes.c_uint16),
        ("vram_increment_value", ctypes.c_uint8),
        ("vram_address_remapping", ctypes.c_uint8),
        ("vram_addr_increment_on_second_reg", ctypes.c_bool),
        ("vram_read_buffer", ctypes.c_uint16),
        ("ppu1_open_bus", ctypes.c_uint8),
        ("ppu2_open_bus", ctypes.c_uint8),
        ("cgram_address", ctypes.c_uint8),
        ("internal_cgram_address", ctypes.c_uint8),
        ("cgram_write_buffer", ctypes.c_uint8),
        ("cgram_address_latch", ctypes.c_bool),
        ("mosaic_size", ctypes.c_uint8),
        ("mosaic_enabled", ctypes.c_uint8),
        ("oam_ram_address", ctypes.c_uint16),
        ("internal_oam_address", ctypes.c_uint16),
        ("oam_mode", ctypes.c_uint8),
        ("oam_base_address", ctypes.c_uint16),
        ("oam_address_offset", ctypes.c_uint16),
        ("enable_oam_priority", ctypes.c_bool),
        ("ext_bg_enabled", ctypes.c_bool),
        ("hi_res_mode", ctypes.c_bool),
        ("screen_interlace", ctypes.c_bool),
        ("obj_interlace", ctypes.c_bool),
        ("overscan_mode", ctypes.c_bool),
        ("direct_color_mode", ctypes.c_bool),
        ("color_math_clip_mode", ctypes.c_int32),
        ("color_math_prevent_mode", ctypes.c_int32),
        ("color_math_add_subscreen", ctypes.c_bool),
        ("color_math_enabled", ctypes.c_uint8),
        ("color_math_subtract_mode", ctypes.c_bool),
        ("color_math_halve_result", ctypes.c_bool),
        ("fixed_color", ctypes.c_uint16),
    )


class TraceLoggerOptions(ctypes.Structure):
    """``TraceLoggerOptions`` (``Core/Debugger/ITraceLogger.h``)."""

    _fields_ = (
        ("enabled", ctypes.c_bool),
        ("indent_code", ctypes.c_bool),
        ("use_labels", ctypes.c_bool),
        ("condition", ctypes.c_char * 1000),
        ("format", ctypes.c_char * 1000),
    )


class TraceRow(ctypes.Structure):
    """``TraceRow`` (``Core/Debugger/ITraceLogger.h``): one instruction of a
    trace logger's ring, formatted when it is read."""

    _fields_ = (
        ("pc", ctypes.c_uint32),
        ("cpu", ctypes.c_uint8),
        ("byte_code", ctypes.c_uint8 * 8),
        ("byte_code_size", ctypes.c_uint8),
        ("log_size", ctypes.c_uint32),
        ("log", ctypes.c_char * 500),
    )


class AddressCounters(ctypes.Structure):
    """``AddressCounters`` (``Core/Debugger/MemoryAccessCounter.h``): the master
    clock at an address's last read, write and execute, and how many of each."""

    _fields_ = (
        ("read_stamp", ctypes.c_uint64),
        ("write_stamp", ctypes.c_uint64),
        ("exec_stamp", ctypes.c_uint64),
        ("read_count", ctypes.c_uint32),
        ("write_count", ctypes.c_uint32),
        ("exec_count", ctypes.c_uint32),
    )


class MemoryOperation(ctypes.Structure):
    """``MemoryOperationInfo`` (``Core/Debugger/DebugTypes.h``)."""

    _fields_ = (
        ("address", ctypes.c_uint32),
        ("value", ctypes.c_int32),
        ("type", ctypes.c_int32),
        ("memory_type", ctypes.c_int32),
    )


class InstructionProgress(ctypes.Structure):
    """``CpuInstructionProgress`` (``Core/Debugger/DebugTypes.h``): the
    debugger's record of the instruction a CPU is in. ``start_cycle`` is the
    CPU's cycle count when the instruction began."""

    _fields_ = (
        ("start_cycle", ctypes.c_uint64),
        ("current_cycle", ctypes.c_uint64),
        ("last_op_code", ctypes.c_uint32),
        ("last_operation", MemoryOperation),
    )


class Breakpoint(ctypes.Structure):
    """``Breakpoint`` (``Core/Debugger/Breakpoint.h``), as ``SetBreakpoints``
    takes an array of them. ``memory_type`` 0 with ``cpu_type`` 0 is the
    65816's bus; the GSU's is :attr:`MemoryType.GSU_MEMORY` with CPU 4."""

    _fields_ = (
        ("id", ctypes.c_uint32),
        ("cpu_type", ctypes.c_uint8),
        ("memory_type", ctypes.c_int32),
        ("type", ctypes.c_int32),
        ("start", ctypes.c_int32),
        ("end", ctypes.c_int32),
        ("enabled", ctypes.c_bool),
        ("mark_event", ctypes.c_bool),
        ("ignore_dummy_operations", ctypes.c_bool),
        ("condition", ctypes.c_char * 1000),
    )


#: ``BreakpointTypeFlags::Write`` and ``::Execute``.
BREAK_ON_WRITE = 2
BREAK_ON_EXECUTE = 4

#: ``BreakSource::BreakOnBrk``, ``::BreakOnCop``, ``::BreakOnWdm`` and
#: ``::BreakOnStp`` (``Core/Debugger/DebugTypes.h``), by the instruction each
#: stops before.
BREAK_SOURCES = {7: "BRK", 8: "COP", 9: "WDM", 10: "STP"}
#: ``DebuggerFlags::SnesDebuggerEnabled`` (``Core/Shared/SettingTypes.h``):
#: what ``SnesDebugger`` checks before breaking on an opcode.
DEBUGGER_FLAG_SNES = 1 << 0


class AddressInfo(ctypes.Structure):
    """``AddressInfo`` (``Core/Debugger/AddressInfo.h``): an address in one
    memory."""

    _fields_ = (("address", ctypes.c_int32), ("memory_type", ctypes.c_int32))


#: ``StackFrameFlags`` (``Core/Debugger/DebugTypes.h``): a frame an
#: interrupt pushed, not a ``JSR``/``JSL``.
FRAME_NMI = 1
FRAME_IRQ = 2


class StackFrameInfo(ctypes.Structure):
    """``StackFrameInfo`` (``Core/Debugger/DebugTypes.h``): one frame of the
    debugger's call stack; ``source`` the call's address, ``target`` where it
    went, both on the CPU's bus."""

    _fields_ = (
        ("source", ctypes.c_uint32),
        ("abs_source", AddressInfo),
        ("target", ctypes.c_uint32),
        ("abs_target", AddressInfo),
        ("return_address", ctypes.c_uint32),
        ("return_stack_pointer", ctypes.c_uint32),
        ("abs_return", AddressInfo),
        ("flags", ctypes.c_int32),
    )


class BreakEvent(ctypes.Structure):
    """``BreakEvent`` (``Core/Debugger/DebugTypes.h``): what ``CodeBreak``
    points at."""

    _fields_ = (
        ("source", ctypes.c_int32),
        ("source_cpu", ctypes.c_uint8),
        ("operation", MemoryOperation),
        ("breakpoint_id", ctypes.c_int32),
    )


#: ``DebugConfig``'s fields before ``GbaDisMode``, all ``bool``, in order.
_DEBUG_FLAGS = (
    "break_on_uninit_read",
    "show_jump_labels",
    "draw_partial_frame",
    "show_verified_data",
    "disassemble_verified_data",
    "show_unidentified_data",
    "disassemble_unidentified_data",
    "use_lower_case_disassembly",
    "show_memory_values",
    "auto_reset_cdl",
    "use_predictive_breakpoints",
    "single_breakpoint_per_instruction",
    "snes_break_on_brk",
    "snes_break_on_cop",
    "snes_break_on_wdm",
    "snes_break_on_stp",
    "snes_break_on_invalid_ppu_access",
    "snes_break_on_read_during_auto_joy",
    "snes_use_alt_spc_op_names",
    "snes_ignore_dsp_read_writes",
    "spc_break_on_brk",
    "spc_break_on_stp_sleep",
    "gb_break_on_invalid_oam_access",
    "gb_break_on_invalid_vram_access",
    "gb_break_on_disable_lcd_outside_vblank",
    "gb_break_on_invalid_op_code",
    "gb_break_on_nop_load",
    "gb_break_on_oam_corruption",
    "nes_break_on_brk",
    "nes_break_on_unofficial_op_code",
    "nes_break_on_unstable_op_code",
    "nes_break_on_cpu_crash",
    "nes_break_on_bus_conflict",
    "nes_break_on_decayed_oam_read",
    "nes_break_on_ppu_scroll_glitch",
    "nes_break_on_ext_output_mode",
    "nes_break_on_invalid_vram_access",
    "nes_break_on_invalid_oam_write",
    "nes_break_on_dma_input_read",
    "pce_break_on_brk",
    "pce_break_on_unofficial_op_code",
    "pce_break_on_invalid_vram_address",
    "sms_break_on_nop_load",
    "gba_break_on_nop_load",
    "gba_break_on_invalid_op_code",
    "gba_break_on_unaligned_mem_access",
)


class DebugConfig(ctypes.Structure):
    """``DebugConfig`` (``Core/Shared/SettingTypes.h``), passed whole by value
    to ``SetDebugConfig``: every field is here so the one set lands where the
    core reads it, and a fresh one holds the core's defaults but
    ``script_timeout``, which nothing here runs."""

    _fields_ = (
        *((name, ctypes.c_bool) for name in _DEBUG_FLAGS),
        ("gba_dis_mode", ctypes.c_uint8),
        ("ws_break_on_invalid_op_code", ctypes.c_bool),
        ("script_allow_io_os_access", ctypes.c_bool),
        ("script_allow_network_access", ctypes.c_bool),
        ("script_timeout", ctypes.c_uint32),
    )


class WriteLogEntry(ctypes.Structure):
    """``WriteLogEntry``, from ``packaging/mesen-patches/0002-memory-write-log``."""

    _fields_ = (
        ("master_clock", ctypes.c_uint64),
        ("address", ctypes.c_uint32),
        ("padding", ctypes.c_uint32),
    )


BUTTONS = (
    "a",
    "b",
    "x",
    "y",
    "l",
    "r",
    "mic",
    "unused",
    "up",
    "down",
    "left",
    "right",
    "select",
    "start",
)


class ControllerState(ctypes.Structure):
    """``DebugControllerState`` (``Core/Debugger/DebugTypes.h``). ``mic`` and
    ``unused`` are not SNES buttons; the d-pad is up/down/left/right."""

    _fields_ = tuple((name, ctypes.c_bool) for name in BUTTONS)


#: ``KeyMapping``: 123 key codes, opaque here; never set.
KeyMapping = ctypes.c_uint16 * 123


class KeyMappingSet(ctypes.Structure):
    _fields_ = (
        ("mapping1", KeyMapping),
        ("mapping2", KeyMapping),
        ("mapping3", KeyMapping),
        ("mapping4", KeyMapping),
        ("turbo_speed", ctypes.c_uint32),
    )


class ControllerConfig(ctypes.Structure):
    _fields_ = (("keys", KeyMappingSet), ("type", ctypes.c_int32))


class SnesConfig(ctypes.Structure):
    """``SnesConfig`` (``Core/Shared/SettingTypes.h``), pushed before a load."""

    _fields_ = (
        ("port1", ControllerConfig),
        ("port2", ControllerConfig),
        ("port1_sub_ports", ControllerConfig * 4),
        ("port2_sub_ports", ControllerConfig * 4),
        ("region", ctypes.c_int32),
        ("allow_invalid_input", ctypes.c_bool),
        ("high_res_blend_mode", ctypes.c_int32),
        ("hide_bg_layer1", ctypes.c_bool),
        ("hide_bg_layer2", ctypes.c_bool),
        ("hide_bg_layer3", ctypes.c_bool),
        ("hide_bg_layer4", ctypes.c_bool),
        ("hide_sprites", ctypes.c_bool),
        ("disable_frame_skipping", ctypes.c_bool),
        ("force_fixed_resolution", ctypes.c_bool),
        ("overscan", ctypes.c_uint32 * 4),
        ("interpolation_type", ctypes.c_int32),
        ("channel_volumes", ctypes.c_uint32 * 8),
        ("enable_random_power_on_state", ctypes.c_bool),
        ("enable_strict_board_mappings", ctypes.c_bool),
        ("ram_power_on_state", ctypes.c_int32),
        ("spc_clock_speed_adjustment", ctypes.c_int32),
        ("ppu_extra_scanlines_before_nmi", ctypes.c_uint32),
        ("ppu_extra_scanlines_after_nmi", ctypes.c_uint32),
        ("gsu_clock_speed", ctypes.c_uint32),
        ("bsx_custom_date", ctypes.c_int64),
    )

    @classmethod
    def investigation(cls) -> SnesConfig:
        """The header's defaults, changed where a repeatable run needs it.

        - **RAM powers on zeroed.** The header's default is ``Random``, drawn
          from an unseeded generator: two boots would differ before the first
          instruction.
        - **Every frame is rendered.** At maximum speed the PPU otherwise skips
          rendering any frame that comes within 10 ms of the last one, so a
          captured frame would be a stale picture.
        - **A pad in port 1**, so button overrides reach a device.
        """
        config = cls()
        config.port1.type = CONTROLLER_SNES
        config.channel_volumes = (ctypes.c_uint32 * 8)(*([100] * 8))
        config.gsu_clock_speed = 100
        config.bsx_custom_date = -1
        config.ram_power_on_state = RAM_ALL_ZEROS
        config.disable_frame_skipping = True
        return config


class PreferencesConfig(ctypes.Structure):
    """``PreferencesConfig`` (``Core/Shared/SettingTypes.h``)."""

    _fields_ = (
        ("show_fps", ctypes.c_bool),
        ("show_frame_counter", ctypes.c_bool),
        ("show_game_timer", ctypes.c_bool),
        ("show_lag_counter", ctypes.c_bool),
        ("show_debug_info", ctypes.c_bool),
        ("disable_osd", ctypes.c_bool),
        ("allow_background_input", ctypes.c_bool),
        ("pause_on_movie_end", ctypes.c_bool),
        ("show_movie_icons", ctypes.c_bool),
        ("show_turbo_rewind_icons", ctypes.c_bool),
        ("disable_game_selection_screen", ctypes.c_bool),
        ("hud_size", ctypes.c_int32),
        ("auto_save_state_delay", ctypes.c_uint32),
        ("rewind_buffer_size", ctypes.c_uint32),
        ("save_folder_override", ctypes.c_char_p),
        ("save_state_folder_override", ctypes.c_char_p),
        ("screenshot_folder_override", ctypes.c_char_p),
    )

    @classmethod
    def quiet(cls) -> PreferencesConfig:
        """No rewind history, no autosave, no on-screen display."""
        return cls(disable_osd=True, disable_game_selection_screen=True)


class AudioConfig(ctypes.Structure):
    """``AudioConfig`` (``Core/Shared/SettingTypes.h``), pushed to a core with
    sound.

    ``AudioDevice`` defaults to null, and the Windows sound manager builds a
    ``std::string`` from it at the end of every frame: without a config the
    first frame of sound is an access violation. An empty name matches no
    device, which is the default output."""

    _fields_ = (
        ("audio_device", ctypes.c_char_p),
        ("enable_audio", ctypes.c_bool),
        ("disable_dynamic_sample_rate", ctypes.c_bool),
        ("master_volume", ctypes.c_uint32),
        ("sample_rate", ctypes.c_uint32),
        ("audio_latency", ctypes.c_uint32),
        ("mute_sound_in_background", ctypes.c_bool),
        ("reduce_sound_in_background", ctypes.c_bool),
        ("reduce_sound_in_fast_forward", ctypes.c_bool),
        ("volume_reduction", ctypes.c_uint32),
        ("reverb_enabled", ctypes.c_bool),
        ("reverb_strength", ctypes.c_uint32),
        ("reverb_delay", ctypes.c_uint32),
        ("cross_feed_enabled", ctypes.c_bool),
        ("cross_feed_ratio", ctypes.c_uint32),
        ("enable_equalizer", ctypes.c_bool),
        ("band_gains", ctypes.c_double * 20),
        ("audio_player_enable_track_length", ctypes.c_bool),
        ("audio_player_track_length", ctypes.c_uint32),
        ("audio_player_auto_detect_silence", ctypes.c_bool),
        ("audio_player_silence_delay", ctypes.c_uint32),
    )

    @classmethod
    def playing(cls, device: ctypes.c_char_p, enabled: bool) -> AudioConfig:
        """The header's defaults, with ``device``, and the sound fed to it
        when ``enabled``. Mesen plays a ``.spc`` as a music player that moves
        on to the next file in its folder after a track length or three
        seconds of silence; both are off, so a song loops as its engine loops
        it and an effect ends in its own silence. A cartridge has no
        player."""
        return cls(
            audio_device=device,
            enable_audio=enabled,
            master_volume=100,
            sample_rate=48000,
            audio_latency=60,
            reduce_sound_in_background=True,
            volume_reduction=75,
            audio_player_enable_track_length=False,
            audio_player_track_length=120,
            audio_player_auto_detect_silence=False,
            audio_player_silence_delay=3,
        )


class RendererSurface(ctypes.Structure):
    """``SoftwareRendererSurface``, declared in
    ``Core/Shared/Video/SoftwareRenderer.cpp`` rather than a header, so not
    held by the layout probe. ``buffer`` is ``0xAARRGGBB`` words."""

    _fields_ = (
        ("buffer", ctypes.POINTER(ctypes.c_uint32)),
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("is_dirty", ctypes.c_bool),
    )


class RendererFrame(ctypes.Structure):
    """``SoftwareRendererFrame``: the picture, then Mesen's on-screen display
    and the Lua HUD, which are not read."""

    _fields_ = (
        ("frame", RendererSurface),
        ("emu_hud", RendererSurface),
        ("script_hud", RendererSurface),
    )
