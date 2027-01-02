"""Whether each music ID locks the pause menu's items: a project's choices in
``music/items.ids.json``, and the values they take in ``DATA_item_denial_table``
(``docs/yi/audio-songs.md``).

The file is a JSON object of music ID to :data:`UNLOCKED`, :data:`LOCKED` or
:data:`INHERIT`, which leaves the items as they are when the music loads:
unlocked at a level's load, which clears the flag first. It lists those that
differ from the game's own alone (:func:`stock_lock`), and a folder with none
has no file.

The table's entries are defines of ``MusicIDs/ItemDenial.asm``
(:data:`INCLUDED`), which every build reads from the include path: a build with
choices writes its own (:func:`write_defines`) ahead of the source's, which has
the game's.

Standard library only.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

from yi_tools import asm_lex
from yi_tools.custom_songs import (
    ITEM_LOCKS_FILE,
    SETTINGS,
    STOCK_ITEM_DENIAL,
    CustomSongError,
    spelled,
)
from yi_tools.paths import DEFAULTS, GAME_FOLDER, write_overlay
from yi_tools.project_file import json_object, read_text

UNLOCKED, LOCKED, INHERIT = "unlocked", "locked", "inherit"
#: Each choice's value in the table.
FLAGS = {UNLOCKED: 0x00, LOCKED: 0x01, INHERIT: 0xFF}

#: The defines as the include path names them, as the source holds them, and a
#: build's include root for them.
INCLUDED = PurePosixPath("MusicIDs/ItemDenial.asm")
DEFAULT = PurePosixPath(GAME_FOLDER, DEFAULTS) / INCLUDED
ROOT_DIR = ".music-ids"


def stock_lock(setting: int) -> str:
    """The game's own choice for music ID ``setting``: the cartridge's table's,
    and unlocked for an added one."""
    locked = setting < len(STOCK_ITEM_DENIAL) and STOCK_ITEM_DENIAL[setting]
    return LOCKED if locked else UNLOCKED


def lock_of(locks: Mapping[int, str], setting: int) -> str:
    """Music ID ``setting``'s choice, ``locks`` a project's."""
    return locks.get(setting, stock_lock(setting))


def parse_locks(path: Path, text: str) -> dict[int, str]:
    """The choices ``text`` holds, ``path`` its file, by music ID, ascending:
    refused by name for a file that is not a JSON object, a key that is not a
    music ID and a value that is not a choice."""
    held = json_object(path, text, CustomSongError)
    by_name = {spelled(setting): setting for setting in SETTINGS}
    for key, value in held.items():
        if key not in by_name:
            raise CustomSongError(
                f"{path.name}: {json.dumps(key)} is not a music ID, written as "
                f'"{spelled(SETTINGS[0])}" to "{spelled(SETTINGS[-1])}"'
            )
        if value not in tuple(FLAGS):
            listed = ", ".join(json.dumps(one) for one in FLAGS)
            raise CustomSongError(
                f"{path.name}: {key} is {json.dumps(value)}, which is not one of "
                f"{listed}"
            )
    return {by_name[key]: held[key] for key in sorted(held)}


def read_locks(folder: Path) -> dict[int, str]:
    """The choices of the music folder ``folder`` (:func:`parse_locks`), none
    without the file."""
    path = folder / ITEM_LOCKS_FILE
    if not path.is_file():
        return {}
    return parse_locks(path, read_text(path, CustomSongError))


def write_locks(folder: Path, locks: Mapping[int, str]) -> Path:
    """Write ``locks`` to its file in the music folder ``folder``, less those
    that are the game's own; with none left, remove the file. That file."""
    path = folder / ITEM_LOCKS_FILE
    held = {
        spelled(setting): locks[setting]
        for setting in sorted(locks)
        if locks[setting] != stock_lock(setting)
    }
    if held:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(held, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    else:
        path.unlink(missing_ok=True)
    return path


# --- The build --------------------------------------------------------------------


def defines(locks: Mapping[int, str]) -> str:
    """``MusicIDs/ItemDenial.asm`` for ``locks``: a define for each music
    ID."""
    return "\n".join(
        [
            asm_lex.RULE,
            ";# MusicIDs/ItemDenial.asm -- each music ID's entry in "
            "DATA_item_denial_table: $00 the pause menu's items are",
            ";# unlocked, $01 locked, $FF left as they are when the music loads.",
            ";#",
            ";# Features_YI.asm includes this from the include path: a build of a "
            "project that changes any writes its own into",
            ";# its output directory (yi_tools/item_locks.py); Features/Defaults/ "
            "holds this one, the cartridge's. The table",
            ";# (Banks/Bank00.asm) reads $00-$0F's; the added music IDs', $14-$3F, "
            "are read by a custom-audio build's copy",
            ";# (CustomAudio/Songs.asm).",
            asm_lex.RULE,
            "",
            *(
                f"!ItemDenial{setting:02X} = ${FLAGS[lock_of(locks, setting)]:02X}"
                for setting in SETTINGS
            ),
            "",
        ]
    )


def write_defines(output_dir: Path, locks: Mapping[int, str]) -> Path | None:
    """Write :func:`defines` of ``locks`` into ``output_dir``/:data:`ROOT_DIR`
    and return that root for the include path; with none, clear it and return
    ``None``, so the source's own is read."""
    return write_overlay(
        output_dir, ROOT_DIR, INCLUDED, defines(locks) if locks else None
    )
