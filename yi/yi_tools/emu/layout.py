"""Holding the mirrored structures against the headers they mirror.

:data:`MIRRORS` names, for every ``ctypes`` structure in :mod:`yi_tools.emu.structs`,
the C++ type it mirrors and the C++ name of each field. From it,
:func:`probe_source` writes a C++ program that prints that type's size and
each field's offset as the compiler lays them out, and :func:`mismatches` holds
the program's output against the ``ctypes`` layout. ``packaging/
build_mesen_core.py`` compiles and runs the probe against the patched tree it
builds the core from, and refuses to install a core it disagrees with.
"""

from __future__ import annotations

import ctypes

from yi_tools.emu import structs

#: C++ type -> (mirror, ((C++ field, Python field), ...)), every field listed.
MIRRORS: dict[str, tuple[type[ctypes.Structure], tuple[tuple[str, str], ...]]] = {
    "SnesCpuState": (
        structs.CpuState,
        (
            ("CycleCount", "cycle_count"),
            ("A", "a"),
            ("X", "x"),
            ("Y", "y"),
            ("SP", "sp"),
            ("D", "d"),
            ("PC", "pc"),
            ("K", "k"),
            ("DBR", "dbr"),
            ("PS", "ps"),
            ("EmulationMode", "emulation_mode"),
            ("NmiFlagCounter", "nmi_flag_counter"),
            ("IrqLock", "irq_lock"),
            ("NeedNmi", "need_nmi"),
            ("IrqSource", "irq_source"),
            ("PrevIrqSource", "prev_irq_source"),
            ("StopState", "stop_state"),
        ),
    ),
    "GsuFlags": (
        structs.GsuFlags,
        tuple(
            (c, py)
            for c, py in zip(
                (
                    "Zero",
                    "Carry",
                    "Sign",
                    "Overflow",
                    "Running",
                    "RomReadPending",
                    "Alt1",
                    "Alt2",
                    "ImmLow",
                    "ImmHigh",
                    "Prefix",
                    "Irq",
                ),
                (name for name, _ in structs.GsuFlags._fields_),
                strict=True,
            )
        ),
    ),
    "GsuPixelCache": (
        structs.GsuPixelCache,
        (("X", "x"), ("Y", "y"), ("Pixels", "pixels"), ("ValidBits", "valid_bits")),
    ),
    "GsuState": (
        structs.GsuState,
        (
            ("CycleCount", "cycle_count"),
            ("R", "r"),
            ("SFR", "sfr"),
            ("RegisterLatch", "register_latch"),
            ("ProgramBank", "program_bank"),
            ("RomBank", "rom_bank"),
            ("RamBank", "ram_bank"),
            ("IrqDisabled", "irq_disabled"),
            ("HighSpeedMode", "high_speed_mode"),
            ("ClockSelect", "clock_select"),
            ("BackupRamEnabled", "backup_ram_enabled"),
            ("ScreenBase", "screen_base"),
            ("ColorGradient", "color_gradient"),
            ("PlotBpp", "plot_bpp"),
            ("ScreenHeight", "screen_height"),
            ("GsuRamAccess", "gsu_ram_access"),
            ("GsuRomAccess", "gsu_rom_access"),
            ("CacheBase", "cache_base"),
            ("PlotTransparent", "plot_transparent"),
            ("PlotDither", "plot_dither"),
            ("ColorHighNibble", "color_high_nibble"),
            ("ColorFreezeHigh", "color_freeze_high"),
            ("ObjMode", "obj_mode"),
            ("ColorReg", "color_reg"),
            ("SrcReg", "src_reg"),
            ("DestReg", "dest_reg"),
            ("RomReadBuffer", "rom_read_buffer"),
            ("RomDelay", "rom_delay"),
            ("ProgramReadBuffer", "program_read_buffer"),
            ("RamWriteAddress", "ram_write_address"),
            ("RamWriteValue", "ram_write_value"),
            ("RamDelay", "ram_delay"),
            ("RamAddress", "ram_address"),
            ("PrimaryCache", "primary_cache"),
            ("SecondaryCache", "secondary_cache"),
        ),
    ),
    "Mode7Config": (
        structs.Mode7Config,
        (
            ("Matrix", "matrix"),
            ("HScroll", "hscroll"),
            ("VScroll", "vscroll"),
            ("CenterX", "center_x"),
            ("CenterY", "center_y"),
            ("ValueLatch", "value_latch"),
            ("LargeMap", "large_map"),
            ("FillWithTile0", "fill_with_tile0"),
            ("HorizontalMirroring", "horizontal_mirroring"),
            ("VerticalMirroring", "vertical_mirroring"),
            ("HScrollLatch", "hscroll_latch"),
            ("VScrollLatch", "vscroll_latch"),
        ),
    ),
    "LayerConfig": (
        structs.LayerConfig,
        (
            ("TilemapAddress", "tilemap_address"),
            ("ChrAddress", "chr_address"),
            ("HScroll", "hscroll"),
            ("VScroll", "vscroll"),
            ("DoubleWidth", "double_width"),
            ("DoubleHeight", "double_height"),
            ("LargeTiles", "large_tiles"),
        ),
    ),
    "WindowConfig": (
        structs.WindowConfig,
        (
            ("ActiveLayers", "active_layers"),
            ("InvertedLayers", "inverted_layers"),
            ("Left", "left"),
            ("Right", "right"),
        ),
    ),
    "SnesPpuState": (
        structs.PpuState,
        (
            ("Cycle", "cycle"),
            ("Scanline", "scanline"),
            ("HClock", "hclock"),
            ("FrameCount", "frame_count"),
            ("ForcedBlank", "forced_blank"),
            ("ScreenBrightness", "screen_brightness"),
            ("Mode7", "mode7"),
            ("BgMode", "bg_mode"),
            ("Mode1Bg3Priority", "mode1_bg3_priority"),
            ("MainScreenLayers", "main_screen_layers"),
            ("SubScreenLayers", "sub_screen_layers"),
            ("Layers", "layers"),
            ("Window", "window"),
            ("MaskLogic", "mask_logic"),
            ("WindowMaskMain", "window_mask_main"),
            ("WindowMaskSub", "window_mask_sub"),
            ("VramAddress", "vram_address"),
            ("VramIncrementValue", "vram_increment_value"),
            ("VramAddressRemapping", "vram_address_remapping"),
            ("VramAddrIncrementOnSecondReg", "vram_addr_increment_on_second_reg"),
            ("VramReadBuffer", "vram_read_buffer"),
            ("Ppu1OpenBus", "ppu1_open_bus"),
            ("Ppu2OpenBus", "ppu2_open_bus"),
            ("CgramAddress", "cgram_address"),
            ("InternalCgramAddress", "internal_cgram_address"),
            ("CgramWriteBuffer", "cgram_write_buffer"),
            ("CgramAddressLatch", "cgram_address_latch"),
            ("MosaicSize", "mosaic_size"),
            ("MosaicEnabled", "mosaic_enabled"),
            ("OamRamAddress", "oam_ram_address"),
            ("InternalOamAddress", "internal_oam_address"),
            ("OamMode", "oam_mode"),
            ("OamBaseAddress", "oam_base_address"),
            ("OamAddressOffset", "oam_address_offset"),
            ("EnableOamPriority", "enable_oam_priority"),
            ("ExtBgEnabled", "ext_bg_enabled"),
            ("HiResMode", "hi_res_mode"),
            ("ScreenInterlace", "screen_interlace"),
            ("ObjInterlace", "obj_interlace"),
            ("OverscanMode", "overscan_mode"),
            ("DirectColorMode", "direct_color_mode"),
            ("ColorMathClipMode", "color_math_clip_mode"),
            ("ColorMathPreventMode", "color_math_prevent_mode"),
            ("ColorMathAddSubscreen", "color_math_add_subscreen"),
            ("ColorMathEnabled", "color_math_enabled"),
            ("ColorMathSubtractMode", "color_math_subtract_mode"),
            ("ColorMathHalveResult", "color_math_halve_result"),
            ("FixedColor", "fixed_color"),
        ),
    ),
    "TraceLoggerOptions": (
        structs.TraceLoggerOptions,
        (
            ("Enabled", "enabled"),
            ("IndentCode", "indent_code"),
            ("UseLabels", "use_labels"),
            ("Condition", "condition"),
            ("Format", "format"),
        ),
    ),
    "AddressCounters": (
        structs.AddressCounters,
        (
            ("ReadStamp", "read_stamp"),
            ("WriteStamp", "write_stamp"),
            ("ExecStamp", "exec_stamp"),
            ("ReadCounter", "read_count"),
            ("WriteCounter", "write_count"),
            ("ExecCounter", "exec_count"),
        ),
    ),
    "WriteLogEntry": (
        structs.WriteLogEntry,
        (
            ("MasterClock", "master_clock"),
            ("Address", "address"),
            ("Padding", "padding"),
        ),
    ),
    "MemoryOperationInfo": (
        structs.MemoryOperation,
        (
            ("Address", "address"),
            ("Value", "value"),
            ("Type", "type"),
            ("MemType", "memory_type"),
        ),
    ),
    "AddressInfo": (
        structs.AddressInfo,
        (("Address", "address"), ("Type", "memory_type")),
    ),
    "StackFrameInfo": (
        structs.StackFrameInfo,
        (
            ("Source", "source"),
            ("AbsSource", "abs_source"),
            ("Target", "target"),
            ("AbsTarget", "abs_target"),
            ("Return", "return_address"),
            ("ReturnStackPointer", "return_stack_pointer"),
            ("AbsReturn", "abs_return"),
            ("Flags", "flags"),
        ),
    ),
    "BreakEvent": (
        structs.BreakEvent,
        (
            ("Source", "source"),
            ("SourceCpu", "source_cpu"),
            ("Operation", "operation"),
            ("BreakpointId", "breakpoint_id"),
        ),
    ),
    "DebugConfig": (
        structs.DebugConfig,
        (
            *zip(
                (
                    "BreakOnUninitRead",
                    "ShowJumpLabels",
                    "DrawPartialFrame",
                    "ShowVerifiedData",
                    "DisassembleVerifiedData",
                    "ShowUnidentifiedData",
                    "DisassembleUnidentifiedData",
                    "UseLowerCaseDisassembly",
                    "ShowMemoryValues",
                    "AutoResetCdl",
                    "UsePredictiveBreakpoints",
                    "SingleBreakpointPerInstruction",
                    "SnesBreakOnBrk",
                    "SnesBreakOnCop",
                    "SnesBreakOnWdm",
                    "SnesBreakOnStp",
                    "SnesBreakOnInvalidPpuAccess",
                    "SnesBreakOnReadDuringAutoJoy",
                    "SnesUseAltSpcOpNames",
                    "SnesIgnoreDspReadWrites",
                    "SpcBreakOnBrk",
                    "SpcBreakOnStpSleep",
                    "GbBreakOnInvalidOamAccess",
                    "GbBreakOnInvalidVramAccess",
                    "GbBreakOnDisableLcdOutsideVblank",
                    "GbBreakOnInvalidOpCode",
                    "GbBreakOnNopLoad",
                    "GbBreakOnOamCorruption",
                    "NesBreakOnBrk",
                    "NesBreakOnUnofficialOpCode",
                    "NesBreakOnUnstableOpCode",
                    "NesBreakOnCpuCrash",
                    "NesBreakOnBusConflict",
                    "NesBreakOnDecayedOamRead",
                    "NesBreakOnPpuScrollGlitch",
                    "NesBreakOnExtOutputMode",
                    "NesBreakOnInvalidVramAccess",
                    "NesBreakOnInvalidOamWrite",
                    "NesBreakOnDmaInputRead",
                    "PceBreakOnBrk",
                    "PceBreakOnUnofficialOpCode",
                    "PceBreakOnInvalidVramAddress",
                    "SmsBreakOnNopLoad",
                    "GbaBreakOnNopLoad",
                    "GbaBreakOnInvalidOpCode",
                    "GbaBreakOnUnalignedMemAccess",
                ),
                structs._DEBUG_FLAGS,
                strict=True,
            ),
            ("GbaDisMode", "gba_dis_mode"),
            ("WsBreakOnInvalidOpCode", "ws_break_on_invalid_op_code"),
            ("ScriptAllowIoOsAccess", "script_allow_io_os_access"),
            ("ScriptAllowNetworkAccess", "script_allow_network_access"),
            ("ScriptTimeout", "script_timeout"),
        ),
    ),
    "CpuInstructionProgress": (
        structs.InstructionProgress,
        (
            ("StartCycle", "start_cycle"),
            ("CurrentCycle", "current_cycle"),
            ("LastOpCode", "last_op_code"),
            ("LastMemOperation", "last_operation"),
        ),
    ),
    "Breakpoint": (
        structs.Breakpoint,
        (
            ("_id", "id"),
            ("_cpuType", "cpu_type"),
            ("_memoryType", "memory_type"),
            ("_type", "type"),
            ("_startAddr", "start"),
            ("_endAddr", "end"),
            ("_enabled", "enabled"),
            ("_markEvent", "mark_event"),
            ("_ignoreDummyOperations", "ignore_dummy_operations"),
            ("_condition", "condition"),
        ),
    ),
    "DebugControllerState": (
        structs.ControllerState,
        tuple(
            zip(
                (
                    "A",
                    "B",
                    "X",
                    "Y",
                    "L",
                    "R",
                    "U",
                    "D",
                    "Up",
                    "Down",
                    "Left",
                    "Right",
                    "Select",
                    "Start",
                ),
                structs.BUTTONS,
                strict=True,
            )
        ),
    ),
    "KeyMappingSet": (
        structs.KeyMappingSet,
        (
            ("Mapping1", "mapping1"),
            ("Mapping2", "mapping2"),
            ("Mapping3", "mapping3"),
            ("Mapping4", "mapping4"),
            ("TurboSpeed", "turbo_speed"),
        ),
    ),
    "ControllerConfig": (
        structs.ControllerConfig,
        (("Keys", "keys"), ("Type", "type")),
    ),
    "SnesConfig": (
        structs.SnesConfig,
        (
            ("Port1", "port1"),
            ("Port2", "port2"),
            ("Port1SubPorts", "port1_sub_ports"),
            ("Port2SubPorts", "port2_sub_ports"),
            ("Region", "region"),
            ("AllowInvalidInput", "allow_invalid_input"),
            ("HighResBlendMode", "high_res_blend_mode"),
            ("HideBgLayer1", "hide_bg_layer1"),
            ("HideBgLayer2", "hide_bg_layer2"),
            ("HideBgLayer3", "hide_bg_layer3"),
            ("HideBgLayer4", "hide_bg_layer4"),
            ("HideSprites", "hide_sprites"),
            ("DisableFrameSkipping", "disable_frame_skipping"),
            ("ForceFixedResolution", "force_fixed_resolution"),
            ("Overscan", "overscan"),
            ("InterpolationType", "interpolation_type"),
            ("ChannelVolumes", "channel_volumes"),
            ("EnableRandomPowerOnState", "enable_random_power_on_state"),
            ("EnableStrictBoardMappings", "enable_strict_board_mappings"),
            ("RamPowerOnState", "ram_power_on_state"),
            ("SpcClockSpeedAdjustment", "spc_clock_speed_adjustment"),
            ("PpuExtraScanlinesBeforeNmi", "ppu_extra_scanlines_before_nmi"),
            ("PpuExtraScanlinesAfterNmi", "ppu_extra_scanlines_after_nmi"),
            ("GsuClockSpeed", "gsu_clock_speed"),
            ("BsxCustomDate", "bsx_custom_date"),
        ),
    ),
    "PreferencesConfig": (
        structs.PreferencesConfig,
        (
            ("ShowFps", "show_fps"),
            ("ShowFrameCounter", "show_frame_counter"),
            ("ShowGameTimer", "show_game_timer"),
            ("ShowLagCounter", "show_lag_counter"),
            ("ShowDebugInfo", "show_debug_info"),
            ("DisableOsd", "disable_osd"),
            ("AllowBackgroundInput", "allow_background_input"),
            ("PauseOnMovieEnd", "pause_on_movie_end"),
            ("ShowMovieIcons", "show_movie_icons"),
            ("ShowTurboRewindIcons", "show_turbo_rewind_icons"),
            ("DisableGameSelectionScreen", "disable_game_selection_screen"),
            ("HudSize", "hud_size"),
            ("AutoSaveStateDelay", "auto_save_state_delay"),
            ("RewindBufferSize", "rewind_buffer_size"),
            ("SaveFolderOverride", "save_folder_override"),
            ("SaveStateFolderOverride", "save_state_folder_override"),
            ("ScreenshotFolderOverride", "screenshot_folder_override"),
        ),
    ),
    "AudioConfig": (
        structs.AudioConfig,
        (
            ("AudioDevice", "audio_device"),
            ("EnableAudio", "enable_audio"),
            ("DisableDynamicSampleRate", "disable_dynamic_sample_rate"),
            ("MasterVolume", "master_volume"),
            ("SampleRate", "sample_rate"),
            ("AudioLatency", "audio_latency"),
            ("MuteSoundInBackground", "mute_sound_in_background"),
            ("ReduceSoundInBackground", "reduce_sound_in_background"),
            ("ReduceSoundInFastForward", "reduce_sound_in_fast_forward"),
            ("VolumeReduction", "volume_reduction"),
            ("ReverbEnabled", "reverb_enabled"),
            ("ReverbStrength", "reverb_strength"),
            ("ReverbDelay", "reverb_delay"),
            ("CrossFeedEnabled", "cross_feed_enabled"),
            ("CrossFeedRatio", "cross_feed_ratio"),
            ("EnableEqualizer", "enable_equalizer"),
            # Twenty doubles in the header, one array here: the first is held,
            # and the field after them holds the rest.
            ("Band1Gain", "band_gains"),
            ("AudioPlayerEnableTrackLength", "audio_player_enable_track_length"),
            ("AudioPlayerTrackLength", "audio_player_track_length"),
            ("AudioPlayerAutoDetectSilence", "audio_player_auto_detect_silence"),
            ("AudioPlayerSilenceDelay", "audio_player_silence_delay"),
        ),
    ),
}

#: C++ types mirrored as opaque arrays: only their size is held.
OPAQUE = {"KeyMapping": structs.KeyMapping}

HEADERS = (
    "SNES/SnesCpuTypes.h",
    "SNES/SnesPpuTypes.h",
    "SNES/Coprocessors/GSU/GsuTypes.h",
    "Debugger/ITraceLogger.h",
    "Debugger/MemoryAccessCounter.h",
    "Debugger/DebugTypes.h",
    "Shared/SettingTypes.h",
)


def probe_source() -> str:
    """A C++ program printing ``size T n`` and ``offset T.F n`` lines for
    every mirrored type and field; compile it with ``Core`` on the include
    path. ``Breakpoint`` keeps its fields private, so it is included with
    ``private`` made public, after the standard headers ``pch.h`` pulls in."""
    lines = [
        "// Generated by yi_tools.emu.layout.probe_source().",
        '#include "pch.h"',
        "#include <cstddef>",
        "#include <cstdio>",
        *(f'#include "{header}"' for header in HEADERS),
        "#define private public",
        '#include "Debugger/Breakpoint.h"',
        "#undef private",
        "int main()",
        "{",
    ]
    for name in OPAQUE:
        lines.append(f'\tprintf("size {name} %zu\\n", sizeof({name}));')
    for name, (_, fields) in MIRRORS.items():
        lines.append(f'\tprintf("size {name} %zu\\n", sizeof({name}));')
        for c_name, _ in fields:
            key = f"offset {name}.{c_name}"
            lines.append(f'\tprintf("{key} %zu\\n", offsetof({name}, {c_name}));')
    lines += ["\treturn 0;", "}", ""]
    return "\n".join(lines)


def expected() -> dict[str, int]:
    """What the probe prints if the mirrors are right, keyed as it prints."""
    values = {f"size {name}": ctypes.sizeof(mirror) for name, mirror in OPAQUE.items()}
    for name, (mirror, fields) in MIRRORS.items():
        values[f"size {name}"] = ctypes.sizeof(mirror)
        for c_name, py_name in fields:
            values[f"offset {name}.{c_name}"] = getattr(mirror, py_name).offset
    return values


def mismatches(probe_output: str) -> list[str]:
    """Each line where the probe's layout and the ``ctypes`` one differ."""
    measured = {}
    for line in probe_output.splitlines():
        key, _, value = line.rpartition(" ")
        if key:
            measured[key] = int(value)
    wrong = []
    for key, value in expected().items():
        if key not in measured:
            wrong.append(f"{key}: not measured")
        elif measured[key] != value:
            wrong.append(f"{key}: header {measured[key]}, yi_tools.emu {value}")
    return wrong


def unmirrored_fields() -> list[str]:
    """``ctypes`` fields :data:`MIRRORS` does not name: every one must be."""
    missing = []
    for name, (mirror, fields) in MIRRORS.items():
        named = {py for _, py in fields}
        missing += [f"{name}.{f}" for f, *_ in mirror._fields_ if f not in named]
    return missing
